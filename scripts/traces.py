"""Record an actual successful and failed graph invocation; optionally share hosted traces."""

# ruff: noqa: E402 -- allow direct execution from a source checkout
import argparse
from datetime import date, timedelta
import json
from pathlib import Path
import sys
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from visitdesk.store import Store
from visitdesk.flow import build
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.tracers.base import BaseTracer
from langsmith import Client, trace, tracing_context


class RunTreeRecorder(BaseTracer):
    """Persist the same Run schema used by the LangSmith tracer, entirely locally."""

    def _persist_run(self, run):
        def export(node):
            fields = {
                "id",
                "trace_id",
                "parent_run_id",
                "name",
                "start_time",
                "end_time",
                "run_type",
                "inputs",
                "outputs",
                "tags",
            }
            item = json.loads(node.model_dump_json(include=fields))
            item["error"] = (
                node.error.split("Traceback")[0].strip() if node.error else None
            )
            item["child_runs"] = [export(child) for child in node.child_runs]
            return item

        self.snapshot = export(run)


class Recorder(BaseCallbackHandler):
    def __init__(self):
        self.events = []

    def record(self, event, run_id, parent_run_id=None, **data):
        self.events.append(
            {
                "event": event,
                "run_id": str(run_id),
                "parent": str(parent_run_id) if parent_run_id else None,
                **data,
            }
        )

    def on_chain_start(
        self, serialized, inputs, *, run_id, parent_run_id=None, name=None, **kwargs
    ):
        self.record("start", run_id, parent_run_id, name=name)

    def on_chain_end(self, outputs, *, run_id, parent_run_id=None, **kwargs):
        self.record("end", run_id, parent_run_id)

    def on_chain_error(self, error, *, run_id, parent_run_id=None, **kwargs):
        self.record("error", run_id, parent_run_id, error=str(error))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--hosted",
        action="store_true",
        help="Send the two mock traces to your LangSmith workspace.",
    )
    parser.add_argument(
        "--share",
        action="store_true",
        help="Create public review links for these two mock runs.",
    )
    parser.add_argument("--out", default=".runtime/traces")
    args = parser.parse_args()
    if args.share and not args.hosted:
        parser.error("--share requires --hosted")
    folder = Path(args.out)
    folder.mkdir(parents=True, exist_ok=True)
    client = Client() if args.hosted else None
    store = Store()
    store.initialize(str(date.today() + timedelta(days=1)))
    links = {}
    for name, visit in [("success", "V10"), ("failure", "UNKNOWN")]:
        callback = Recorder()
        tree = RunTreeRecorder()
        dispatch = build(store, callbacks=[callback, tree])
        run_id = uuid4()
        event = {
            "event_id": "trace-" + name,
            "visit_id": visit,
            "key": "1",
            "reply": "Fridge leaks; near Hall; 16:00",
        }
        result = None
        error = None
        try:
            with tracing_context(
                enabled=args.hosted, client=client, project_name="VisitDesk assessment"
            ):
                with trace(
                    "VisitDesk " + name,
                    run_id=run_id,
                    inputs=event,
                    client=client,
                    project_name="VisitDesk assessment",
                ) as root:
                    result = dispatch(event)
                    root.end(outputs={"decision": result["decision"]})
        except ValueError as exc:
            if name != "failure" or str(exc) != "Unknown visit ID":
                raise
            error = str(exc)
        if (name == "failure") != bool(error) or not callback.events:
            raise RuntimeError("Trace did not produce its expected outcome.")
        data = {
            "kind": "local LangSmith-compatible Run tree and LangChain callback events",
            "case": name,
            "input": event,
            "error": error,
            "result": result,
            "events": callback.events,
            "run_tree": tree.snapshot,
        }
        (folder / (name + ".json")).write_text(
            json.dumps(data, indent=2), encoding="utf-8"
        )
        if args.hosted:
            for attempt in range(10):
                try:
                    hosted = client.read_run(run_id)
                    if hosted.end_time is None:
                        raise RuntimeError("Hosted run is still processing.")
                    break
                except Exception:
                    if attempt == 9:
                        raise
                    time.sleep(1)
            if bool(hosted.error) != bool(error):
                raise RuntimeError("Hosted trace outcome did not match the local run.")
            links[name] = (
                str(client.share_run(run_id))
                if args.share
                else str(client.get_run_url(run=hosted))
            )
    if links:
        (folder / "langsmith-links.json").write_text(json.dumps(links, indent=2))
        print(json.dumps(links, indent=2))
    print("Trace captures:", folder)
    store.close()


if __name__ == "__main__":
    main()
