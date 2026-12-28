"""Shared nodes for the LangGraph workflow and the dependency-free text replay."""

import json
from typing import TypedDict
from .language import extract, faq_answer, classify
from .store import SLOTS

MENU = "Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule."
ASK = "What is the appliance problem, nearby landmark and preferred time? Hindi or English is fine."
KEYS = {
    "1": "Thank you for confirming.",
    "2": "Understood. I will cancel this visit.",
    "3": "Let's look for a new time.",
}


class State(TypedDict, total=False):
    event_id: str
    visit_id: str
    key: str
    reply: str
    faq_reply: str
    transcript: list
    details: dict
    faq: dict
    outcome: str
    reason: str
    priority: str
    path: list
    promoted: dict
    cached: dict
    messages: list


def build(store, engine="graph", model=None, callbacks=None):
    def calling(s):
        store.lock()
        prior = store.one(
            "SELECT payload FROM audit_outbox WHERE event_id=?", (s["event_id"],)
        )
        if prior:
            doc = json.loads(prior["payload"])
            if doc["request"] != request(s):
                raise ValueError("Event ID was already used for different input.")
            return {"cached": doc}
        cust = store.one(
            """SELECT c.opted_out, v.status FROM visits v JOIN customers c ON v.customer_id=c.id
            WHERE v.id=?""",
            (s["visit_id"],),
        )
        if not cust:
            raise ValueError("Unknown visit ID")
        if cust["opted_out"] or cust["status"] == "cancelled":
            return {
                "path": ["calling"],
                "transcript": [],
                "outcome": "suppressed",
                "reason": "Contact is opted out or visit was cancelled.",
            }
        key = s["key"]
        transcript = [{"agent": MENU}, {"customer_key": key or "(no answer)"}]
        if key:
            transcript.append(
                {"agent": KEYS.get(key, "That key is invalid. Please use 1, 2 or 3.")}
            )
        if key in ("1", "3"):
            transcript.append({"agent": ASK})
        if s.get("reply"):
            transcript.append({"customer": s["reply"]})
        return {"path": ["calling"], "transcript": transcript}

    def detail(s):
        parts = extract(s["reply"], model)
        transcript = list(s["transcript"])
        updates = {}
        if parts["intent"] == "question":
            answer = faq_answer(s["reply"], model)
            updates["faq"] = answer or {
                "source": None,
                "answer": "I do not have a verified answer. A person will follow up.",
            }
            transcript.append({"agent": updates["faq"]["answer"]})
            if answer:
                transcript.append({"agent": ASK})
                if s.get("faq_reply"):
                    transcript.append({"customer": s["faq_reply"]})
                    parts = extract(s["faq_reply"], model)
                else:
                    parts = {
                        "intent": "details",
                        "problem": None,
                        "landmark": None,
                        "slot": None,
                    }
        return {
            **updates,
            "details": parts,
            "transcript": transcript,
            "path": s["path"] + ["detail"],
        }

    def decide(s):
        outcome, reason, priority, promoted = choose(store, s)
        return {
            "outcome": outcome,
            "reason": reason,
            "priority": priority,
            "promoted": promoted,
            "path": s["path"] + ["decision"],
        }

    def human(s):
        return {"path": s["path"] + ["human_handoff"]}

    def finish(s):
        handoff = s["outcome"] == "human_review"
        decision = {
            "outcome": s["outcome"],
            "reason": s["reason"],
            "handoff": handoff,
            "priority": s.get("priority", "normal"),
            "promoted": s.get("promoted"),
        }
        transcript = list(s["transcript"])
        if s["key"] and s["outcome"] != "suppressed":
            transcript.append({"agent": s["reason"]})
        doc = {
            "_id": s["event_id"],
            "visit_id": s["visit_id"],
            "request": request(s),
            "transcript": transcript,
            "extracted": s.get("details"),
            "faq": s.get("faq"),
            "decision": decision,
            "path": s["path"] + ["save"],
        }
        store.run(
            "INSERT INTO call_responses VALUES(?,?,?,?,?)",
            (s["event_id"], s["visit_id"], s["key"], s["outcome"], s["reason"]),
        )
        if handoff:
            store.run(
                "INSERT INTO handoffs VALUES(?,?,?,?)",
                (s["event_id"], s["visit_id"], s["priority"], s["reason"]),
            )
        store.run(
            "INSERT INTO audit_outbox(event_id,payload) VALUES(?,?)",
            (s["event_id"], json.dumps(doc, ensure_ascii=False)),
        )
        return {"cached": doc}

    def route(s):
        if s.get("cached"):
            return "end"
        return (
            "detail"
            if s.get("outcome") != "suppressed" and s["key"] in ("1", "3")
            else "decision"
        )

    if engine == "graph":
        from langgraph.graph import StateGraph, START, END

        graph = StateGraph(State)
        for name, fn in [
            ("calling", calling),
            ("detail", detail),
            ("decision", decide),
            ("human_handoff", human),
            ("save", finish),
        ]:
            graph.add_node(name, fn)
        graph.add_edge(START, "calling")
        graph.add_conditional_edges(
            "calling", route, {"end": END, "detail": "detail", "decision": "decision"}
        )
        graph.add_edge("detail", "decision")
        graph.add_conditional_edges(
            "decision",
            lambda s: "human_handoff" if s["outcome"] == "human_review" else "save",
            {"human_handoff": "human_handoff", "save": "save"},
        )
        graph.add_edge("human_handoff", "save")
        graph.add_edge("save", END)
        compiled = graph.compile()

        def invoke(s):
            config = {
                "run_name": "VisitDesk repair call",
                "metadata": {"event_id": s["event_id"]},
            }
            if callbacks:
                config["callbacks"] = callbacks
            return compiled.invoke(s, config=config)["cached"]
    else:

        def invoke(s):
            s.update(calling(s))
            step = route(s)
            if step == "end":
                return s["cached"]
            if step == "detail":
                s.update(detail(s))
            s.update(decide(s))
            if s["outcome"] == "human_review":
                s.update(human(s))
            return finish(s)["cached"]

    def dispatch(event):
        data = request(event) | {"event_id": event["event_id"]}
        with store.transaction():
            return invoke(data)

    return dispatch


def request(s):
    return {k: s.get(k, "") for k in ("visit_id", "key", "reply", "faq_reply")}


def choose(store, s):
    visit, key = s["visit_id"], s["key"]

    def result(outcome, reason, priority="normal", promoted=None):
        return outcome, reason, priority, promoted

    if s.get("outcome") == "suppressed":
        return result("suppressed", s["reason"])
    detail = s.get("details") or {}
    flag = detail.get("intent") or classify(s.get("reply", ""))
    if flag == "opt_out":
        store.run(
            "UPDATE customers SET opted_out=1 WHERE id=(SELECT customer_id FROM visits WHERE id=?)",
            (visit,),
        )
        return result(
            "opt_out", "Your contact preference is saved. Future calls are blocked."
        )
    if flag == "urgent":
        return result(
            "human_review",
            "An urgent appliance concern was reported. A human needs to review it.",
            "urgent",
        )
    if not key:
        return result(
            "no_answer", "No answer. Keep the reservation pending a follow-up."
        )
    if key not in ("1", "2", "3"):
        return result(
            "wrong_key", "No valid menu selection. Keep the original booking."
        )
    old = store.one("SELECT * FROM schedule WHERE visit_id=?", (visit,))
    if not old:
        return result(
            "human_review", "Booking could not be matched to a technician slot."
        )
    if key == "2":
        store.run("DELETE FROM schedule WHERE visit_id=?", (visit,))
        store.run("UPDATE visits SET status='cancelled' WHERE id=?", (visit,))
        return result(
            "cancelled",
            "Your visit is cancelled and the slot is available for reassignment.",
            promoted=store.promote(old),
        )
    if flag in ("unavailable", "vague", "question"):
        reasons = {
            "unavailable": "Availability changed. A person will clarify before releasing your booking.",
            "vague": "The time is uncertain. A person will confirm a specific slot.",
            "question": "The answer is missing from the service FAQ. A person will follow up.",
        }
        return result("human_review", reasons[flag])
    if not all(detail.get(k) for k in ("problem", "landmark", "slot")):
        return result(
            "human_review",
            "A required visit detail is missing. A person will clarify it.",
        )
    slot = detail["slot"]
    if slot not in SLOTS:
        return result(
            "human_review", "The requested time is outside the offered slots."
        )
    moved = slot != old["slot"]
    promoted = None
    if moved:
        free = store.one(
            """SELECT id FROM technicians t WHERE NOT EXISTS
            (SELECT 1 FROM schedule s WHERE s.tech_id=t.id AND s.day=? AND s.slot=?) ORDER BY id LIMIT 1""",
            (old["day"], slot),
        )
        if not free:
            return result(
                "human_review",
                "That time is full. The original booking is held while a person offers alternatives.",
            )
        store.run(
            "UPDATE schedule SET slot=?,tech_id=? WHERE visit_id=?",
            (slot, free["id"], visit),
        )
        promoted = store.promote(old)
    status = "rescheduled" if moved else "confirmed"
    store.run("UPDATE visits SET status=? WHERE id=?", (status, visit))
    return result(
        status, f"Your technician visit is {status} for {slot}.", promoted=promoted
    )
