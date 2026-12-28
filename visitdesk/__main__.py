import argparse
from datetime import date, timedelta
import json
import os
from pathlib import Path
import sys
import uuid
from .flow import build, MENU, ASK
from .language import classify, faq_answer
from .store import ROOT, Store
from .report import write_report


def main():
    parser = argparse.ArgumentParser(description="VisitDesk mock repair dispatch")
    parser.add_argument("command", choices=["demo", "call", "sync", "schedule"])
    parser.add_argument("--engine", choices=["text", "graph"], default="graph")
    parser.add_argument("--day", default=str(date.today() + timedelta(days=1)))
    parser.add_argument("--db", default=".runtime/visitdesk.sqlite")
    parser.add_argument("--out", default=".runtime/report")
    parser.add_argument("--visit", default="V10")
    parser.add_argument(
        "--model", help="LangChain model ID, e.g. openai:gpt-4o-mini. Omit for rules."
    )
    args = parser.parse_args()
    date.fromisoformat(args.day)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    dsn = os.getenv("DATABASE_URL")
    uri = os.getenv("MONGODB_URI")
    Path(args.db).parent.mkdir(parents=True, exist_ok=True)
    store = Store(args.db, dsn)
    try:
        store.initialize(args.day)
        if args.command == "sync":
            if not uri:
                parser.error("Set MONGODB_URI to sync the audit outbox.")
            print("MongoDB human-review documents:", store.sync(uri))
            return
        if args.command == "schedule":
            print(json.dumps(store.schedule(args.day), indent=2))
            return
        dispatch = build(store, args.engine, args.model)
        if args.command == "demo":
            events = json.loads(
                (ROOT / "data/mock_calls.json").read_text(encoding="utf-8")
            )
        else:
            customer = store.one(
                "SELECT c.opted_out,v.status FROM customers c JOIN visits v ON c.id=v.customer_id WHERE v.id=?",
                (args.visit,),
            )
            if not customer:
                parser.error("Unknown visit ID.")
            key, reply, follow = "", "", ""
            if not customer["opted_out"] and customer["status"] != "cancelled":
                print(MENU)
                key = input("Key (Enter = no answer): ").strip()
                if key in ("1", "3"):
                    print(ASK)
                    reply = input("Customer: ").strip()
                    if classify(reply) == "question":
                        match = faq_answer(reply, args.model)
                        if match:
                            print(match["answer"], "\n", ASK)
                            follow = input("Customer: ").strip()
            events = [
                {
                    "event_id": str(uuid.uuid4()),
                    "visit_id": args.visit,
                    "key": key,
                    "reply": reply,
                    "faq_reply": follow,
                }
            ]
        for event in events:
            doc = dispatch(event)
            choice = doc["decision"]
            print(f"{doc['visit_id']:4}  {choice['outcome']:13}  {choice['reason']}")
            if choice["promoted"]:
                print(
                    "      Waitlist:",
                    choice["promoted"]["visit"],
                    "takes",
                    choice["promoted"]["slot"],
                )
        if uri:
            try:
                print("MongoDB human-review documents:", store.sync(uri))
            except Exception as exc:
                print(
                    f"MongoDB sync pending ({type(exc).__name__}). Retry with the sync command.",
                    file=sys.stderr,
                )
        write_report(args.out, store, args.day, args.engine)
        print("Open", Path(args.out) / "dispatch.html")
    finally:
        store.close()


if __name__ == "__main__":
    main()
