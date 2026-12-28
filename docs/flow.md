# Call flow

```mermaid
flowchart TD
  A[Mock booking event] --> B[Calling agent: check consent and log keypad response]
  B -->|Confirm or reschedule| C[Detail agent: extract problem, landmark, time]
  B -->|Cancel, invalid, unanswered or suppressed| D[Decision agent]
  C -->|Customer question| R[Retrieve FAQ or price entry]
  R -->|Supported| S[Quote source and resume details]
  R -->|Missing| D
  S --> D
  C -->|Details or safety flag| D
  D -->|Unclear, urgent or full| H[Human review queue with priority and reason]
  D -->|Valid change| T[Reserve, cancel or move a slot]
  T -->|Released slot| W[Promote earliest matching waitlist entry]
  W --> P[Commit SQL decision and audit outbox]
  T --> P
  D -->|Keep reservation or suppress| P
  H --> P
  P --> M[Upsert transcript and audit in MongoDB]
  B -->|Previously committed event ID| E[Return original result]
```

The compiled graph has calling, detail, decision, human_handoff and save nodes. Retrieval and slot allocation run inside the respective nodes. Each invocation carries the visit ID, keypad response, extracted fields, transcript and decision. A human handoff creates a durable work item. The booking stays reserved while a reviewer clarifies it.
