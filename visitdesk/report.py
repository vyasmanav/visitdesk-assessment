"""Write a self-contained, offline HTML replay from committed call records."""

import json
from pathlib import Path
from .store import ROOT


def write_report(folder, store, day, engine):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    calls = store.audits()
    rows = store.schedule(day)
    payload = {"day": day, "engine": engine, "calls": calls, "schedule": rows}
    (folder / "run.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    template = (ROOT / "docs/report-template.html").read_text(encoding="utf-8")
    embedded = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")
    (folder / "dispatch.html").write_text(
        template.replace("REPORT_DATA", embedded), encoding="utf-8"
    )
