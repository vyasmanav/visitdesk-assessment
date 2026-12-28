"""One SQL transaction per call. Mongo consumes the durable SQL audit outbox."""

import json
import os
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SLOTS = ("09:00", "11:00", "14:00", "16:00")


class Store:
    def __init__(self, local_path=None, dsn=None):
        self.pg = bool(dsn)
        if self.pg:
            import psycopg
            from psycopg.rows import dict_row

            self.db = psycopg.connect(dsn, row_factory=dict_row, autocommit=True)
        else:
            self.db = sqlite3.connect(local_path or ":memory:", timeout=15)
            self.db.row_factory = sqlite3.Row
            self.db.execute("PRAGMA foreign_keys=ON")

    def transaction(self):
        return self.db.transaction() if self.pg else self.db

    def run(self, sql, args=()):
        return self.db.execute(sql.replace("?", "%s") if self.pg else sql, args)

    def rows(self, sql, args=()):
        return [dict(row) for row in self.run(sql, args).fetchall()]

    def one(self, sql, args=()):
        rows = self.rows(sql, args)
        return rows[0] if rows else None

    def initialize(self, day):
        with self.transaction():
            for statement in (ROOT / "data/schema.sql").read_text().split(";"):
                if statement.strip():
                    self.run(statement)
            self.run("INSERT INTO dispatch_lock VALUES(1,0) ON CONFLICT(id) DO NOTHING")
            self.lock()
            if self.one("SELECT id FROM visits LIMIT 1"):
                existing = self.one("SELECT day FROM visits WHERE id='V01'")["day"]
                if existing != day:
                    raise ValueError(
                        f"This dataset belongs to {existing}. Use --day {existing} or a fresh database."
                    )
                return
            names = (
                "Asha",
                "Ravi",
                "Meera",
                "Tara",
                "Kabir",
                "Isha",
                "Dev",
                "Nila",
                "Zoya",
                "Aman",
                "Ria",
                "Om",
                "Neha",
                "Arun",
            )
            for i, name in enumerate(names, 1):
                self.run(
                    "INSERT INTO customers(id,name) VALUES(?,?)", (f"C{i:02}", name)
                )
            for i, name in enumerate(("Anita", "Farhan", "Leela"), 1):
                self.run("INSERT INTO technicians VALUES(?,?)", (f"T{i}", name))
            for i in range(10):
                visit = f"V{i + 1:02}"
                self.run(
                    "INSERT INTO visits VALUES(?,?,?,?)",
                    (visit, f"C{i + 1:02}", day, "booked"),
                )
                self.run(
                    "INSERT INTO schedule VALUES(?,?,?,?)",
                    (day, SLOTS[i // 3], f"T{i % 3 + 1}", visit),
                )
            for i, slot in enumerate(("14:00", "11:00", "09:00", "16:00"), 11):
                self.run(
                    "INSERT INTO waiting_list VALUES(?,?,?,?,?)",
                    (i - 10, f"C{i:02}", day, slot, "waiting"),
                )

    def lock(self):
        self.run("UPDATE dispatch_lock SET version=version+1 WHERE id=1")

    def promote(self, old):
        row = self.one(
            """SELECT w.* FROM waiting_list w JOIN customers c ON c.id=w.customer_id
            WHERE w.status='waiting' AND c.opted_out=0 AND w.day=? AND w.preferred_slot=? ORDER BY rank LIMIT 1""",
            (old["day"], old["slot"]),
        )
        if not row:
            return None
        visit = f"W{row['rank']:02}"
        self.run(
            "INSERT INTO visits VALUES(?,?,?,?)",
            (visit, row["customer_id"], old["day"], "waitlist_booked"),
        )
        self.run(
            "INSERT INTO schedule VALUES(?,?,?,?)",
            (old["day"], old["slot"], old["tech_id"], visit),
        )
        self.run(
            "UPDATE waiting_list SET status='promoted' WHERE rank=?", (row["rank"],)
        )
        return {
            "visit": visit,
            "technician": old["tech_id"],
            "slot": old["slot"],
            "reason": "Earliest waiting customer who pre-accepted this day and time.",
        }

    def schedule(self, day):
        return self.rows((ROOT / "data/schedule.sql").read_text(), (day,))

    def audits(self):
        return [
            json.loads(r["payload"])
            for r in self.rows("SELECT payload FROM audit_outbox ORDER BY event_id")
        ]

    def sync(self, uri):
        from pymongo import MongoClient

        with MongoClient(uri, serverSelectionTimeoutMS=3500) as client:
            collection = client[os.getenv("MONGO_DATABASE", "visitdesk")]["call_audits"]
            for row in self.rows(
                "SELECT * FROM audit_outbox WHERE delivered=0 ORDER BY event_id"
            ):
                doc = json.loads(row["payload"])
                collection.replace_one({"_id": row["event_id"]}, doc, upsert=True)
                self.run(
                    "UPDATE audit_outbox SET delivered=1 WHERE event_id=?",
                    (row["event_id"],),
                )
                if not self.pg:
                    self.db.commit()
            return collection.count_documents({"decision.handoff": True})

    def close(self):
        self.db.close()
