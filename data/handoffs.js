// mongosh: use visitdesk
db.call_audits.find(
  { "decision.handoff": true },
  { _id: 1, visit_id: 1, "decision.priority": 1, "decision.reason": 1 }
).sort({ _id: 1 })
