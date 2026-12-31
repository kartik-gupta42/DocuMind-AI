# DocuMind AI

DocuMind AI is an Intelligent Document Processing and Knowledge Assistant project for English and Hindi documents. The goal is to let a reader search a private collection, ask a question and open the exact page supporting an answer.

**Windows local release 0.15.0**. Start the model, API and Vite using [the local runbook](LOCAL_RELEASE.md). Review the [architecture](ARCHITECTURE.md), [phase-by-phase checklist](CHECKLIST.md), [test report](VERIFICATION.md) and [original plan](PROJECT_PLAN.md).

## Local audit and current changes

See the [functional audit](AUDIT.md) for the feature matrix, dependency review, limitations and tests. Search now supports file format, ranked pagination and explanations. See [the search API](PHASE10.md#api). On an existing installation, stop the app before updating dependencies. From the project root use the Windows environment below.

```powershell
.\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.lock
.\backend\.venv\Scripts\python.exe -m pip check
npm.cmd ci --prefix frontend
```

The earlier local release ZIP predates this working tree. The audit does not change the database schema or require reprovisioning.

## Phase 15 local package and recovery

**Local acceptance passed.** The current Windows PC passed the full backend and browser suites plus an isolated release rehearsal. The independent clean-machine portability gate remains untested. See [the current report](VERIFICATION.md) for scope and limitations.

For the [live demonstration checklist and troubleshooting guide](PHASE15.md), start with the read-only checks. The guide includes the versioned API inventory and a reproducible package test with temporary data. Do not provision an existing installation again.

Use the local-only packaging script after building the frontend. The offline backup tool verifies originals against stored digests and restores to an empty matching database with fresh storage. See the runbook for requirements, secrets, backups, recovery and local transport.

## Phase 14 analytics and hardening

The dashboard and analytics use PostgreSQL counts, category overrides, processing times, file sizes, storage quotas and account audit events. Document tools support revision uploads, personal data inspection, masked text exports, complete structured JSON and page-filtered retrieval. Collection reports contain cited summaries for up to six documents. An optional administrator can suspend or reactivate accounts without access to their document libraries.

## Phase 13 knowledge graph

Open the [graph guide](PHASE13.md) for revision 0010, indexing existing documents, supported English and Hindi relationship patterns, source verification and limitations.

## Phase 12 summaries and comparisons

See the [report guide](PHASE12.md) for migration 0009, saved reports, private PDF downloads, comparison methods and evaluation limits.

## Phase 11 document assistant

See the [assistant setup and evaluation guide](PHASE11.md) for migration 0008, local Qwen, external provider settings, and streaming chat.

## Phase 10 search

Open [Search](http://127.0.0.1:5173/search) after signing in. The [retrieval guide](PHASE10.md) covers revision 0007, optional reranker setup, API parameters, reproducible evaluation and limitations.

## Phase 9 vector indexing

The [indexing guide](PHASE9.md) covers hardware, model installation, revision 0006, evaluation, retry and reprocessing. From backend, after installing the updated lock file and before starting the API, run `python -m app.ml.encoder` with the project virtual environment and upgrade Alembic to head. The model is a separate 493 MB download. The worker starts after analysis succeeds. Open Document Details to inspect the Vector index panel.

## Phase 8 document understanding

Open a ready document to view Document insights. The app runs a separate analysis job after extraction. Select a term to open its source page. Use Correct category and Save category to override the prediction or select Use model decision to reset. Overrides are private and never added to training data automatically.

See [the Phase 8 model card and setup guide](PHASE8.md) for local model installation, data sources, evaluation and limitations. New installations need to train or install a classifier. Missing model files produce Needs Review. Revision 0005 queues previously extracted documents without re-running OCR. Both local workers follow DOCUMIND_EXTRACTION_WORKER.

## Explore the workspace

The [dashboard](http://127.0.0.1:5173/) opens by default. The brand links to the [landing page](http://127.0.0.1:5173/welcome). Use the menu on smaller screens. Ctrl+K or Cmd+K opens search. The theme button and Settings share a browser preference.

| Screen | Route | Current behavior |
| --- | --- | --- |
| Landing | /welcome | Enter the guest workspace and explore tools |
| Login and registration | /login and /register | Sign in or create an account |
| Dashboard | / and /dashboard | Public workspace and protected account dashboard |
| Account administration | /admin | Operator-only account suspension and reactivation |
| Profile | /profile | Edit account details, change password and sign out |
| My documents | /documents | Filter by name or format |
| Upload | /upload | Browse or drop a batch and track progress and validation for each file |
| Document details | /documents/:id | View a PDF page, Word body text or image, inspect metadata and remove the file |
| AI assistant | /chat | Persistent document chat, comparisons, summaries, evidence links and keyword search fallback. |
| Semantic search | /search | Owner-scoped hybrid, keyword or semantic ranking with optional reranking and page links |
| Document analysis | /analysis | Cited summaries, section and page reports, extracted facts, saved PDFs and text statistics |
| Comparison | /compare | Two to six documents, research matrix, discrepancy checks, PDF export and two-file word diff |
| Knowledge graph | /graph | Explore typed entities, relationships and cited pages from your library. |
| Analytics | /analytics | Account storage, processing stages, timings, category and activity charts |
| Settings | /settings | Theme and API status |
| Text inspector | /inspector | Bilingual text counts from FastAPI |

## Private document library

On an existing Phase 5 installation, install the updated dependencies and run `.\.venv\Scripts\python.exe -m alembic upgrade head` from backend before restarting the API. Revision 0003 adds a required 64-character lowercase SHA-256 digest and a unique constraint on (owner_id, sha256). The previous app had no server uploads. If manually created document rows exist, backfill real hashes from originals before enforcing the constraints. Old browser-only files must be uploaded again.

1. Sign in and open [Upload](http://127.0.0.1:5173/upload). Browse or drop up to 20 files. Stay on the page until validation finishes. Each file is an independent request. A failed file leaves other successful uploads intact.
2. Open [My documents](http://127.0.0.1:5173/documents), search by filename, open a PDF, step through its pages and download the original. Reload to verify persistence.
3. Upload an identical file under another name to verify duplicate rejection. To delete a document, open it, select Remove file, then confirm Remove document.

All routes below require the existing session cookie. Writes also require an approved Origin and `X-DocuMind-CSRF: 1`. Other users' document IDs return 404. The API never serves the storage directory.

| Method | Path | Purpose |
| --- | --- | --- |
| POST | /api/v1/documents/upload | One multipart field named file. Returns 201, or 409 for identical bytes in this account |
| GET | /api/v1/documents | Page and aggregate counts for the matching documents |
| GET | /api/v1/documents/{document_id} | Metadata including SHA-256 and status |
| GET | /api/v1/documents/{document_id}/download | Original attachment, also used for authenticated previews |
| DELETE | /api/v1/documents/{document_id} | Remove the original and its record. Returns 204 |

List parameters include page (starts at 1), page_size (1 to 100), search (literal filename substring), file_type (pdf, docx, png, jpg, jpeg), status (ready, failed, pending, processing), sort (created_at, size_bytes, filename) and order (asc, desc). Ready means page extraction completed. Rejected uploads have no document row.

Set DOCUMIND_STORAGE_DIR to an absolute private directory outside the web root. The Windows default is `%LOCALAPPDATA%\DocuMind-AI\documents`. Restrict directory permissions to the API service account and back it up with PostgreSQL. When changing directories, move the existing files with the API stopped. Normal transaction rollbacks clean up uploads and undo staged deletions. After a crash, reconcile orphan files and .deleting files against the database before removing them. The parser subprocess has a timeout and limited concurrency. Use OS-level isolation and malware scanning before accepting public uploads.

DOCUMIND_MAX_UPLOAD_BYTES defaults to 10485760 (10 MiB) and allows up to 50 MiB. DOCUMIND_UPLOAD_TIMEOUT_SECONDS defaults to 90. Multipart requests have an additional 64 KiB overhead allowance. PDFs must be unencrypted and at most 100 pages. Single-frame PNG and JPEG images are limited to 16 megapixels. DOCX previews read the main XML body and may differ from Word.

## Phase 7 extraction and OCR

The API starts one extraction consumer by default. An upload commits the original metadata and an extract job together. The worker claims pending or interrupted jobs under a PostgreSQL advisory lock and runs a short-lived parser process. A successful transaction saves ordered document_pages and document metadata, completes the job and marks the document ready. Failed jobs retain the original. The retry action queues the same job and the next claim increments attempts. The parser timeout is ten minutes per document and the output limit is four million characters. A failed page fails the job, so partial results never appear as complete.

Revision 0004 adds method and confidence columns to document_pages. It queues existing ready originals without pages or extraction jobs. Back up the database and originals together before upgrading. DOCUMIND_EXTRACTION_WORKER=false disables automatic consumption for maintenance. At least one API process with a configured signing key and worker enabled must be running. This local sequential queue prioritizes bounded CPU use over throughput. The child process isolates parser failures. OS sandboxing remains a deployment responsibility.

### Windows CPU setup

Use 64-bit Python 3.12 and the configured PostgreSQL 18 installation with pgvector. The tested backend uses PaddlePaddle 3.3.1 CPU, PaddleOCR 3.4.1, OpenCV contrib 4.10.0.84, PyMuPDF and python-docx 1.2.0. Windows needs a compatible CPU and the Microsoft Visual C++ x64 runtime. No GPU or external OCR API key is needed. Run these commands from backend in PowerShell on a new installation after the database and authentication setup below.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.lock
.\.venv\Scripts\python.exe -m app.extraction.models
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app
```

The model installer downloads PP-OCRv5_mobile_det, en_PP-OCRv5_mobile_rec and devanagari_PP-OCRv5_mobile_rec from the official Paddle model host. It checks SHA-256 digests before writing the inference files to %LOCALAPPDATA%\DocuMind-AI\models. Run it under the account that runs FastAPI. Inference runs locally. The English recognizer is intended for printed English. Digital Unicode text, including Hindi, can be retained without OCR. Hindi scan recognition was checked on one clean image-only PDF. See the limitations in the runbook.

### Processing and manual verification

- Sign in and upload a digital PDF, an image-only scan or a clear English PNG or JPEG. Check pending, processing and ready in My Documents. Short jobs may finish between refreshes.
- Open the file. PDF controls change both the original page and its extracted text. Compare the digits against the original, inspect the extraction method, then reload. An OCR score is the mean of the retained Paddle recognition line scores, displayed as a percentage. It is not a calibrated probability of page accuracy.
- Try a blank white PNG to exercise failure and Retry extraction. The original remains downloadable. A retry of the same blank image should fail again. Upload a legible replacement to obtain text.
- GET /api/v1/documents/{document_id}/extraction returns owner-only status, attempt count, safe error code, metadata and ordered pages. POST /api/v1/documents/{document_id}/retry requires a failed job, the same trusted Origin and CSRF header as upload, and JSON {}. It returns 202.
- Digital PDFs use sorted PyMuPDF text. Short titles are retained. Pages with little text and a large image, missing text or a damaged text layer are rendered for OCR. Uniform blank PDF pages keep their page number. OpenCV filters noise and enhances contrast. EXIF rotation is applied for images and uncertain OCR tries quarter-turns. Layout order and rotation are best effort, especially in columns.
- Word headings, paragraphs and tab-separated table cells are returned in body order as a single logical section. Physical Word pagination depends on the renderer. Image-only DOCX bodies are not OCR'd. Existing keyword tools use the saved pages and refresh pending results. Large libraries may reach request limits. Chat requires a configured provider.

Run the focused regression suite with Python from the backend environment using `python -m pytest -qs tests/test_extraction.py tests/test_document_restart.py`. It creates real PDFs, images (Windows Arial font) and DOCX files against an isolated PostgreSQL cluster. The browser suite also exercises OCR and retry. See the testing instructions below.

## Run on Windows

For the core app use two PowerShell terminals opened at the project root. For local generation use the three-terminal instructions in LOCAL_RELEASE.md. The tested environment used Python 3.12.5, Node 26.13.1, npm 11.20.0, Microsoft Edge, PostgreSQL 18.1 and pgvector 1.0.0. The basic interface needs no external API key. Install the local models in the runbook for the complete workflow.

For a fresh checkout, install once from the root.

```powershell
py -3.12 -m venv backend\.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.lock
npm.cmd ci --prefix frontend
```

For an entirely new Windows installation, first install PostgreSQL 18 and the [pgvector Windows extension](https://github.com/pgvector/pgvector#windows). With the server running on 127.0.0.1 port 5432, use the following **once per new local database**. Skip provisioning on the configured development machine. The setup prompts privately for the postgres administrator password and refuses to overwrite an existing project database, roles or credential file.

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m app.db.provision
Pop-Location
```

For a **new development machine** generate a signing key once from backend using `.\.venv\Scripts\python.exe -m app.core.init_auth`. This creates a private environment file under `%LOCALAPPDATA%\DocuMind-AI\auth.env` and refuses to overwrite it. This step has already been completed on the configured development machine. Keep the file private.

In terminal 1, apply pending migrations and start FastAPI.

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app
```

In terminal 2, start Vite.

```powershell
Set-Location frontend
npm.cmd run dev
```

Open [the inspector](http://127.0.0.1:5173/inspector). Check **API connected** in the desktop header or Settings, paste the following and choose **Inspect text**.

```text
Hello world

नमस्ते दुनिया
```

Expect four words and two paragraphs. Editing the text clears old results. Stop each process with Ctrl+C. If the indicator stays offline, open [health](http://127.0.0.1:8000/api/v1/health) directly. Check port 8000 and the backend terminal first. Vite expects port 5173 to be free and forwards /api to port 8000.

## API and data handling

| Method | Path | Contract |
| --- | --- | --- |
| GET | /api/v1/health | Returns `{"status":"ok"}` when the API is reachable, independently of database readiness. |
| GET | /api/v1/health/database | Returns HTTP 200 when the schema, current revision and pgvector check pass. Returns 503 when unavailable. |
| POST | /api/v1/text/stats | Send `{"text":"Hello world"}` to receive `{"words":2,"characters":11,"paragraphs":1}`. |

The request must contain only a text string with some non-whitespace content and at most 20,000 Unicode code points. Invalid input returns HTTP 422. Words are whitespace-separated tokens. Characters include spaces, punctuation and line breaks. Combining marks count separately. Blank lines separate paragraphs. These rules do not detect language or infer meaning.

The text inspector sends text on submission. The service processes it in memory without saving it or sending it to a model. Only the theme preference goes into local storage. Use non-sensitive input while developing. Keep both development servers on loopback.

### Authentication

Open [registration](http://127.0.0.1:5173/register), enter your name and a valid email, and confirm a 12–128 character password. Registration signs you in. Reload the account dashboard and open the profile icon. Try changing your name with your current password. Change the password, sign out and confirm that /profile requires login and only the new password works.

| Method | Path | JSON fields |
| --- | --- | --- |
| POST | /api/v1/auth/register | name, email, password, confirm_password |
| POST | /api/v1/auth/login | email, password |
| GET | /api/v1/auth/me | Current profile and session expiration |
| PATCH | /api/v1/auth/me | name, email, current_password |
| POST | /api/v1/auth/password | current_password, password, confirm_password |
| POST | /api/v1/auth/logout | Empty JSON object |

The API accepts credentialed authentication requests from exact allowed origins. Auth writes require an allowed Origin, application/json and the custom header `X-DocuMind-CSRF: 1`. This is a browser preflight defense. The React client supplies the header automatically. Use a single site for the app and API. Session cookies are HttpOnly and SameSite=Strict. Production uses Secure cookies with a __Host- prefix. Deploy behind HTTPS and configure explicit HTTPS origins. Local development uses HTTP loopback.

Each signed JWT has a separate revocable PostgreSQL session. The API checks signature, issuer, audience, expiry, session membership and account status. Logout invalidates that session. A new email or password invalidates all previous sessions and issues a new cookie to the current browser. Expired rows are pruned on new session issuance. Account changes reset the in-memory workspace when the user ID changes. No token is returned to React or written to browser storage by JavaScript.

Passwords use Argon2id. Email addresses are normalized to lowercase and checked for syntax and uniqueness. Email ownership is unverified. Password recovery is restricted to the local operator via app.core.recover. The API accepts no target user ID for profile operations. Future data routes must derive ownership from the current authenticated user.

### PostgreSQL configuration and schema

The default database is documind_ai on 127.0.0.1 port 5432. Provisioning runs CREATE EXTENSION vector in public. The application tables and Alembic version table live in the documind schema. The local setup stores randomly generated SCRAM login credentials in the Windows profile at `%LOCALAPPDATA%\DocuMind-AI\pgpass.conf`. This file contains plaintext secrets. Keep it private and outside version control. The administrator password is never saved. For deployment, isolate runtime and migration secrets in separate processes.

Connection settings use DOCUMIND_DB_HOST, DOCUMIND_DB_PORT, DOCUMIND_DB_NAME and DOCUMIND_DB_USER. DOCUMIND_DB_PASSFILE can override the local password file. Alternatively inject DOCUMIND_DB_PASSWORD for the API and DOCUMIND_DB_MIGRATION_PASSWORD for Alembic. Never put secrets in the frontend or alembic.ini. The default local passfile matches the exact host, port, database and role.

- documind_user can connect, use the schema and access application rows. It can read and insert audit records, and read the revision. It cannot change the schema.
- documind_migrator owns the documind schema and handles migrations. Neither project role is a superuser. PostgreSQL administration and extension installation remain separate.
- FastAPI creates connections lazily. The session dependency uses a transaction per operation with rollback on exception. Use function-scoped dependencies so changes commit before a successful response. The API returns sanitized 409 responses for integrity conflicts and 503 for database failures.

| Tables | Purpose |
| --- | --- |
| users | Normalized unique email, profile and password hash |
| auth_sessions | Session UUID, owner, expiration, timestamps and cascading deletion on user removal. No raw JWT. |
| documents, document_pages, document_chunks | Ownership, file metadata, one-based source pages and ordered text spans |
| embeddings | One 384-dimensional vector per chunk, model and revision with a cosine HNSW index |
| conversations, messages | Per-user threads and ordered messages |
| processing_jobs | Document tasks, attempts, states and timings |
| extracted_entities | Page-linked mentions with offsets, label and optional confidence |
| reports | Cached summaries, collection reports, comparisons and generation status |
| graph_entities, graph_mentions, graph_relationships | Owner-scoped nodes, original mentions and page-supported edges |
| audit_logs | Action, outcome, actor and target IDs. Actor references become null when the account is deleted. |

Embedding dimensions must match the selected model. Changing dimensions requires a migration and reindexing. No model weights or generated embeddings are bundled. The nearest-neighbor repository filters by owner, optional document ID, model and revision.

Run `python -m alembic current` and `python -m alembic check` using the backend virtual environment from backend. The readiness check expects revision 0010. Update it when the migration head changes. Never downgrade a populated database for testing. The PostgreSQL test fixture creates a temporary local cluster on a separate port, runs upgrade, downgrade and re-upgrade there, and removes it afterward. It expects Windows PostgreSQL 18 binaries in the standard installation directory or PG18_BIN, with pgvector already installed. Use `python -m pytest -m "not postgres"` for a limited run without those dependencies.

### API configuration

The default settings work locally. To customize them, copy [backend/.env.example](backend/.env.example) to backend/.env, edit the values and restart the server. Process environment variables take precedence. Keep .env out of version control. Invalid settings stop startup. The launcher binds 127.0.0.1 on port 8000 and disables proxy header trust and Uvicorn access logs.

| Variable | Behavior |
| --- | --- |
| DOCUMIND_ENVIRONMENT | development, test or production. Production disables Swagger and OpenAPI endpoints and requires HTTPS origins or an empty list. |
| DOCUMIND_ALLOWED_HOSTS | JSON list of exact lowercase DNS names or IPv4 addresses without ports. Includes localhost and 127.0.0.1 by default. |
| DOCUMIND_ALLOWED_ORIGINS | JSON list of exact browser origins without trailing slashes. Defaults cover localhost and 127.0.0.1 on ports 5173 and 8000. Authentication writes require an approved origin. |
| DOCUMIND_JWT_SECRET | Inject a dedicated random signing key of at least 43 characters in production. Rotating the key invalidates existing tokens. |
| DOCUMIND_ACCESS_MINUTES | Access lifetime in minutes, default 30, allowed range 1–60. Expired sessions require a new login. |
| DOCUMIND_AUTH_PER_MINUTE | Default 12 credential operations per peer per minute. Login also has a six-token budget per normalized email. Logout uses the general request budget. |
| DOCUMIND_MAX_BODY_BYTES | 262144 bytes by default, including JSON overhead. The API checks declared and streamed sizes. |
| DOCUMIND_BODY_TIMEOUT_SECONDS | 10 seconds to read a request body. |
| DOCUMIND_REQUESTS_PER_MINUTE | 60 tokens by default for API calls including failed requests and preflight checks. |
| DOCUMIND_HEALTH_PER_MINUTE | Separate 180-token budget shared by liveness and session reads. |
| DOCUMIND_MAX_CLIENTS | Up to 4096 peer addresses per bucket table. Inactive entries expire after 60 seconds. |
| DOCUMIND_LOG_LEVEL | INFO, WARNING or ERROR for structured request events. |

The token buckets start full and replenish continuously at their configured per-minute rates. Each peer address has a separate budget per process. Restarting resets counters. Vite proxies share a peer address. Before deploying multiple workers, introduce a shared limiter and explicitly configure the trusted proxy boundary. TLS termination, public deployment and user quotas remain future work.

### API contract

Send uncompressed application/json to the text endpoint. The body must contain only the text field. Null bytes and unpaired Unicode surrogates are rejected. Multipart upload limits are documented above.

Application errors return a machine-readable code, a safe detail message and a request_id matching X-Request-ID. An invalid body returns 400 for malformed JSON or 422 for schema errors. Other responses include 403 for disallowed origins, 408 for a body timeout, 413 for oversized requests, 415 for unsupported media, 429 for throttling and 500 for unexpected failures. Check Retry-After in seconds before retrying a 429. X-RateLimit-Limit and X-RateLimit-Remaining expose the current budget.

The request logger records the generated ID, method, registered route template, status, duration and exception class when relevant. It omits raw URLs, query values, request bodies, credentials and exception messages. Protocol errors rejected before FastAPI may use the HTTP server's own response format.

Explore the [interactive API docs](http://127.0.0.1:8000/api/docs) or [OpenAPI schema](http://127.0.0.1:8000/api/openapi.json). Swagger UI may need internet access for its browser assets.

## Checks

From the root, run the following for the base checks. The last command expects Vite and the API running. Use [the full audit procedure](AUDIT.md) for the isolated browser and local model tests.

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check app tests
.\.venv\Scripts\ruff.exe format --check app tests
Pop-Location
Push-Location frontend
npm.cmd run lint
npm.cmd run build
.\node_modules\.bin\playwright.cmd test
Pop-Location
```

For the account-writing browser suite including generation, build the frontend, start the local Qwen model in a separate terminal and run `.\local-chat.ps1 browser` from backend. This serves the compiled client and a temporary API with an isolated PostgreSQL cluster. The ordinary Playwright command skips account creation on the developer database. The suite uses installed Microsoft Edge at desktop, tablet and phone viewport sizes. A deployed build will need a reverse proxy for /api and a fallback to index.html for browser routes.

## Architecture

The application uses a modular FastAPI backend and separately built React JavaScript client. The optional frontend/starter archive is excluded from version control. See [client instructions](frontend/README.md).

| Location | Responsibility |
| --- | --- |
| frontend/src | React Router entry, pages, shared components, features, Axios client and Tailwind theme |
| frontend/tests | Playwright browser flows |
| backend/app/main.py, api, schemas | Application setup, versioned routes and Pydantic contracts |
| backend/app/services | Authentication, search, RAG, graph queries, summaries, comparisons, export and audit logging |
| backend/app/core | Configuration, request middleware, rate limiting and safe errors |
| backend/app/db, models, repositories | PostgreSQL setup, transactions, ORM models and owner-scoped vector queries |
| backend/migrations | Alembic environment and versioned DDL |
| backend/app/storage, workers, extraction, ml | Private file storage and validation, extraction worker, page readers and local OCR |
| backend/tests | API behavior and validation |

### Document workflow

1. Register or sign in, then upload PDF, DOCX, PNG or JPEG files. Keep originals private and track processing jobs. Allow preview, filtering and deletion.
2. Extract page text, available tables and metadata. Use PyMuPDF for digital PDFs, OpenCV and PaddleOCR for scans, and python-docx for Word files. Preserve source locations throughout processing.
3. Classify documents, extract entities, detect language, chunk within page boundaries and index multilingual embeddings alongside lexical search data.
4. Combine BM25 and pgvector results within the signed-in user's selected documents. Rerank candidates and supply evidence to a configured language model. Validate citation identifiers against retrieved sources before showing clickable links.
5. Reuse evidence for summaries, comparison and an explorable entity graph. Compute dashboard charts from real document, job and usage records.

### Model boundaries

The local launcher uses Qwen for generation. Without a configured provider the application reports the missing configuration and leaves document processing and search available. Larger datasets, independent review and testing on further machines are still needed. Keep provider keys and signing secrets outside frontend variables.
