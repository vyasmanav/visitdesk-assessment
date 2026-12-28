# VisitDesk

A Hindi/English text simulation for a repair dispatch team. Ten booked visits, three technicians and four waiting customers form one mock service day. A call can confirm, cancel or move a visit, answer a service question, block future contact or create a human review item.

**Start with the [three-minute narrated demo](demo.mp4) or open the [interactive dispatch replay](evidence/dispatch.html) locally in a browser.** Select V10 to inspect a Hindi confirmation, V06 for an urgent handoff and V09 to see the released slot go to W01. The replay renders saved call records and the actual final schedule.

## Run in under a minute

**Final submission step.** After installing the dependencies below, run `.\.venv\Scripts\python scripts/finalize_submission.py` from this folder. It prompts privately for your LangSmith API key if needed, publishes the two mock runs and verifies their success/failure states. It writes both review links into a new `VisitDesk-Final-Submission.zip` beside this folder. For a regional or multi-workspace account, configure the endpoint and workspace first as described under tracing. The current ZIP includes local run evidence. Public trace URLs are pending until this command completes with your account.

From this directory with Python 3.11+:

```console
python -m visitdesk demo --engine text
python -m unittest discover -s tests -v
```

Open `.runtime/report/dispatch.html`. This mode uses only the Python standard library, SQLite, the bilingual rule extractor and the same decision functions as the graph. It is a portable practice mode. The assessed stack below uses LangGraph, PostgreSQL and MongoDB.

To play the customer, start a fresh local dataset:

```console
python -m visitdesk call --engine text --visit V05 --db .runtime/practice.sqlite
```

Press 3 and enter `The fridge leaks; near Lotus Gate; 16:00`. The late window has space on a fresh dataset. Try 09:00 on a fresh dataset to exercise a full window. Press Enter at the keypad prompt to simulate no answer.

## Run the assessed stack

Install dependencies in a virtual environment. The examples below use PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
docker compose up -d --wait
$env:DATABASE_URL = "postgresql://visitdesk:localdemo@127.0.0.1:55432/visitdesk"
$env:MONGODB_URI = "mongodb://127.0.0.1:57017"
.\.venv\Scripts\python scripts/verify_stack.py --out .runtime/verified
```

Alternatively, point the two environment variables at dedicated local PostgreSQL and MongoDB databases. Use an empty SQL database and a fresh Mongo database for the assessment fixture. Set `MONGO_DATABASE` to choose a Mongo database name (default `visitdesk`). SQL tables are created on first run. The verifier checks the expected call results, the final schedule, the saved Mongo document and the handoff query before it writes the report. The supplied evidence was generated against real local database servers.

The default service day is tomorrow on the host's local calendar. For archived evidence, use `--day 2026-12-29`. A populated database keeps its original service day. Supply that same day to reopen it or use a fresh database for a different day. The SQL seed and event IDs intentionally model one batch.

### Model-backed extraction and FAQ grounding

The submitted [ten-call run](evidence/database-proof.json) used LangGraph, LangChain, local Ollama `qwen2.5vl:7b`, PostgreSQL 17.5 and MongoDB 8.2.7. The [model evidence](evidence/model-run.json) includes a Hindi confirmation and a supported FAQ that resumes detail collection.

When `--model` is supplied, a LangChain chat prompt and Pydantic schema extract the problem, landmark and one allowed start time. The policy layer adds the routing intent. Explicit contact-preference and hazard phrases control sensitive branches. The bilingual phrase list is finite and should be evaluated on broader speech before field use. To reproduce the model-backed run locally, start Ollama with a structured-output-capable model already available and pass its name:

```powershell
.\.venv\Scripts\python -m visitdesk call --model ollama:qwen2.5vl:7b --visit V10
```

With a configured OpenAI account, use `--model openai:gpt-4o-mini` and set `OPENAI_API_KEY` locally. To run the entire ten-call verification with model-backed extraction, append `--model ollama:qwen2.5vl:7b` to the verifier command **on fresh databases**. An existing event ID replays its committed result. The default graph run uses deterministic extraction so the eight case inputs reproduce reliably.

The FAQ retriever matches curated Hindi/English price and service terms against [the short knowledge base](data/faq.json). A model-backed support check can reject a retrieved passage. When there is a supported source the agent returns the source text, saves its ID and resumes collecting details. The quoted inspection fee is INR 299. The FAQ contains no total repair quote.

### Trace the success and failure

```powershell
.\.venv\Scripts\python scripts/traces.py --out .runtime/traces
```

The local captures in [success.json](evidence/traces/success.json) and [failure.json](evidence/traces/failure.json) contain actual graph callback events. The failure deliberately supplies an unknown visit to exercise rollback. A normal human escalation is a successful execution of a business rule.

**Hosted LangSmith links require your account.** Set `LANGSMITH_API_KEY` in your environment using your normal secure workflow. For a regional or multi-workspace account also configure the appropriate `LANGSMITH_ENDPOINT` and `LANGSMITH_WORKSPACE_ID`. Then run:

```powershell
.\.venv\Scripts\python scripts/traces.py --hosted --share --out evidence/traces
```

The command uploads two synthetic runs to the **VisitDesk assessment** project, reads their terminal states back from LangSmith and writes both public review URLs to `evidence/traces/langsmith-links.json`. Without `--share` it writes workspace URLs. Include the generated file in your submission. Only the two synthetic calls are shared. The supplied package contains local captures.

## Booking policy and persistence

- A held reservation stays in place for silence, a wrong key, an unclear time, a full requested slot, or a change of mind that needs clarification. Opt-out permanently suppresses future simulated calls for the customer while preserving the existing booking.
- A cancellation or move can release a slot. The earliest waiting customer who has pre-accepted that day and time gets it. Ten visits initially occupy ten of twelve technician windows.
- PostgreSQL owns the relational records and capacity constraints. A transaction serializes these small-batch scheduling decisions. The unique key on day, slot and technician, plus a unique visit reference, prevents overlapping allocations. The human queue, SQL response and audit outbox commit with the schedule.
- MongoDB owns the variable-shaped transcript, extracted fields, FAQ evidence and decision path. A committed outbox entry is retried by event ID using a Mongo upsert. Run `python -m visitdesk sync` after restoring MongoDB. The prototype exposes the human-review queue for a dispatcher to take over.
- An event replay returns its original result. Reusing the ID with new content raises an error. Model/network or SQL exceptions abort the transaction. For a larger deployment, perform slow model calls before acquiring the final scheduling lock and recheck the booking version on commit.

## Inspect the evidence

| Deliverable | Location |
|---|---|
| Three-minute narrated walkthrough | [demo.mp4](demo.mp4) |
| Clickable call ledger and technician schedule | [dispatch.html](evidence/dispatch.html) |
| Eight required cases and two additional booking outcomes | [test-results.md](evidence/test-results.md) |
| SQL schedule, Mongo sample document and five queried handoffs | [database-proof.json](evidence/database-proof.json) |
| Database schema and runnable queries | [schema](data/schema.sql), [tomorrow by technician](data/tomorrow.postgres.sql), [Mongo handoffs](data/handoffs.js) |
| Agent flow diagram | [flow.pdf](docs/flow.pdf) |
| One-page booking platform design | [integration.pdf](docs/integration.pdf) |
| Ten annotated Hindi/English JSONL examples | [training.jsonl](data/training.jsonl) |
| Interview practice in Hinglish | [review-guide.md](docs/review-guide.md) |

The integration page describes the proposed HTTP/webhook contracts and retry policy. The executable project uses mock events; it makes no telephone calls. The graph and text modes share the same eight test methods, including concurrent capacity claims, missing data in the training examples, opt-out replay, idempotency and rollback.

```powershell
$env:VISITDESK_TEST_ENGINE = "graph"
.\.venv\Scripts\python -m unittest discover -s tests -v
```
