CREATE TABLE IF NOT EXISTS dispatch_lock (id INTEGER PRIMARY KEY, version INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS customers (id TEXT PRIMARY KEY, name TEXT NOT NULL, opted_out INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS technicians (id TEXT PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS visits (id TEXT PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(id), day TEXT NOT NULL, status TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS schedule (
  day TEXT NOT NULL, slot TEXT NOT NULL, tech_id TEXT NOT NULL REFERENCES technicians(id),
  visit_id TEXT NOT NULL UNIQUE REFERENCES visits(id), PRIMARY KEY(day, slot, tech_id)
);
CREATE TABLE IF NOT EXISTS waiting_list (
  rank INTEGER PRIMARY KEY, customer_id TEXT UNIQUE NOT NULL REFERENCES customers(id),
  day TEXT NOT NULL, preferred_slot TEXT NOT NULL, status TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS call_responses (
  event_id TEXT PRIMARY KEY, visit_id TEXT NOT NULL REFERENCES visits(id), key_pressed TEXT NOT NULL,
  outcome TEXT NOT NULL, reason TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS handoffs (event_id TEXT PRIMARY KEY REFERENCES call_responses(event_id), visit_id TEXT NOT NULL REFERENCES visits(id), priority TEXT NOT NULL, reason TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit_outbox (event_id TEXT PRIMARY KEY REFERENCES call_responses(event_id), payload TEXT NOT NULL, delivered INTEGER NOT NULL DEFAULT 0);
