"""Run against dedicated, fresh mock PostgreSQL and MongoDB databases."""

# ruff: noqa: E402 -- allow direct execution from a source checkout
import json
import os
from pathlib import Path
import sys
from datetime import date, timedelta

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pymongo import MongoClient
from visitdesk.store import Store
from visitdesk.flow import build
from visitdesk.report import write_report


def main():
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--out", default=".runtime/verification")
    p.add_argument("--day", default=str(date.today() + timedelta(days=1)))
    p.add_argument("--model")
    args = p.parse_args()
    folder = Path(args.out)
    folder.mkdir(parents=True, exist_ok=True)
    store = Store(dsn=os.environ["DATABASE_URL"])
    uri = os.environ["MONGODB_URI"]
    store.initialize(args.day)
    dispatch = build(store, model=args.model)
    events = json.loads((ROOT / "data/mock_calls.json").read_text(encoding="utf-8"))
    expected = [
        "wrong_key",
        "no_answer",
        "human_review",
        "human_review",
        "human_review",
        "human_review",
        "human_review",
        "opt_out",
        "cancelled",
        "confirmed",
    ]
    texts = [
        "# Assessment results",
        "",
        "| Case | Input | Observed decision | Passed |",
        "|---|---|---|---|",
    ]
    for e, outcome in zip(events, expected):
        result = dispatch(e)
        assert result["decision"]["outcome"] == outcome, (e, result)
        assert result["decision"]["reason"]
        if e["visit_id"] == "V06":
            assert result["decision"]["priority"] == "urgent"
        if e["visit_id"] == "V07":
            assert result["faq"]["source"] is None
        if e["visit_id"] == "V09":
            assert result["decision"]["promoted"]["visit"] == "W01"
        if e["visit_id"] == "V10":
            assert result["extracted"]["slot"] == "16:00"
        texts.append(
            f"| {e['visit_id']} | {e['title']} | {outcome} · {result['decision']['reason']} | Yes |"
        )
    assert store.sync(uri) == 5
    schedule = store.schedule(args.day)
    assert len(schedule) == len({(r["technician"], r["slot"]) for r in schedule}) == 10
    assert (
        store.one("SELECT COUNT(*) AS n FROM audit_outbox WHERE delivered=0")["n"] == 0
    )
    with MongoClient(uri) as client:
        coll = client[os.getenv("MONGO_DATABASE", "visitdesk")].call_audits
        assert coll.count_documents({}) == 10
        db_proof = {
            "postgres_version": store.one("SELECT version() AS v")["v"],
            "mongo_version": client.server_info()["version"],
            "tomorrow_by_technician": schedule,
            "saved_mongo_document": coll.find_one({"_id": "demo-10"}),
            "mongo_handoff_query_results": list(
                coll.find(
                    {"decision.handoff": True},
                    {"visit_id": 1, "decision.priority": 1, "decision.reason": 1},
                ).sort("_id", 1)
            ),
            "delivered_outbox": 10,
            "model": args.model or "deterministic bilingual extractor",
        }
    (folder / "database-proof.json").write_text(
        json.dumps(db_proof, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (folder / "test-results.md").write_text("\n".join(texts) + "\n", encoding="utf-8")
    write_report(folder, store, args.day, "LangGraph · PostgreSQL + MongoDB")
    store.close()
    print(
        f"Verified 10 call outcomes, 10 technician allocations and 5 MongoDB handoffs. Evidence in {folder}"
    )


if __name__ == "__main__":
    main()
