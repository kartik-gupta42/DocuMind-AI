# Local Windows runbook

See [Phase 15 acceptance](PHASE15.md) for troubleshooting, API operations, live demonstration checks and the isolated release command. The machine-level prerequisite and existing-account setup below are separate from disposable recovery tests.

## Installation and startup

Keep this application on loopback. For a fresh installation follow the [Windows steps](README.md#run-on-windows), including 64-bit Python 3.12, Node and npm, Edge, PostgreSQL 18, the matching pgvector extension and the two local application roles. Never provision over an existing installation. Use the private Windows profile directory outside the source tree for storage, credentials and model weights. The existing machine is configured.

Each PowerShell block starts at the project root in a **separate terminal**.

```powershell
cd backend
.\local-chat.ps1 model
```

```powershell
cd backend
.\local-chat.ps1 api
```

```powershell
cd frontend
npm.cmd run dev -- --host 127.0.0.1 --strictPort
```

Open [DocuMind](http://127.0.0.1:5173/login). Check [database readiness](http://127.0.0.1:5173/api/v1/health/database) and [local model health](http://127.0.0.1:18411/health). Stop each process with Ctrl+C. For a configuration without generation, leave the LLM key unset, disable DOCUMIND_LLM_LOCAL and start the API with `.\.venv\Scripts\python.exe -m app` instead. Local extraction, indexing, search and extractive reports work without generation credentials.

## Model setup for a new installation

Use the following only for missing models from the backend directory. Install the locked Python environment first. Downloads require network access. User documents are not needed for these installers.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m app.extraction.models
& $py -m app.ml.encoder
& $py -m app.ml.reranker
```

- The detector, English and Devanagari PP-OCRv5 mobile weights are verified against the SHA-256 values in app/extraction/models.py. Removing the optional Devanagari folder from the model search path leaves English recognition. The first clean Hindi image-only PDF test matched “भारत की राजधानी दिल्ली है” and had a mean line score of 0.9761. This measures one fixture. Mixed alphabets within a scanned page, degraded scans and handwriting need separate testing.
- See [classification and dataset licenses](PHASE8.md) for installing spaCy and building the classifier from the approved local corpus. The local model stays unchanged by `python -m app.ml.family_eval`. See [embedding requirements](PHASE9.md), [reranking](PHASE10.md) and [the local Qwen setup](PHASE11.md). A compatible model runtime and weights must exist before starting the local model script.
- The verification host uses a Core i7-12700H, 16 GB RAM, Python 3.12.5 and CPU inference. The audit updated PyTorch from 2.10.0 to 2.16.0. Run model-heavy suites sequentially.

## Credentials, administrative access and transport

Copy only needed overrides from backend/.env.example into a private backend/.env. Never copy private values into JavaScript or a release. Use the existing pgpass.conf and auth.env under %LOCALAPPDATA%\DocuMind-AI. Fresh installations use the provisioning and signing-key commands in README.md. Restrict access to the Windows profile. No external API key is required for local Qwen.

DOCUMIND_ADMIN_ID is unset by default. A trusted local operator can set it to the chosen account UUID shown under Profile → Account ID. Restart the API to enable **Manage accounts** on that dashboard. No automatic first-user promotion occurs. DOCUMIND_STORAGE_QUOTA_BYTES defaults to 1073741824 per account and measures original bytes. It does not include indexes, metadata or backups. Existing files remain intact if a lower limit is configured.

For local password recovery the trusted operator runs `.\.venv\Scripts\python.exe -m app.core.recover` from backend. Enter the account email and the new password twice using the hidden prompts. This invalidates prior sessions. No email service or reset links are configured. Remember me retains the HttpOnly cookie only until the configured JWT expiration. Leaving it off requests a browser-session cookie with the same token deadline.

Keep HTTP limited to loopback. If local HTTPS is ever required, use a trusted local certificate and a same-origin reverse proxy for /api, configure exact allowed hosts and HTTPS origins, and use secure cookie settings. Keep the model and database private. TLS and public deployment were outside this local run.

## API additions

All paths below use /api/v1. Authenticated writes require the trusted browser Origin and X-DocuMind-CSRF header. The React client supplies these automatically.

| Method and path | Behavior |
|---|---|
| GET /auth/session | Guest-aware session probe. Returns null for signed-out users. GET /auth/me remains protected. |
| POST /auth/login | Existing fields plus optional boolean remember |
| GET /analytics | Owner totals, storage quota, categories, processing times, event counts and timeline |
| POST /documents/upload?version_of=UUID | Submit a new revision using the existing multipart file contract |
| GET /documents/{id}/versions | Versions belonging to the same owner, newest first |
| GET /documents/{id}/information | Script label and page-level personal data counts |
| GET /documents/{id}/export | Redacted JSON by default. redact=false includes original text, tables, metadata and entity spans |
| POST /search | Optional page_number from 1 through 100 applies to keyword and semantic retrieval |
| POST /reports | mode collection and two to six document_ids create a group of saved summaries |
| GET /admin/users?offset=0 | Restricted account listing, 50 visible entries plus a lookahead |
| PATCH /admin/users/{id} | Administrator only. Send active as a boolean. Self-suspension is rejected |

To verify manually, upload a PDF and a DOCX. Search a known phrase with a page number, follow its citation, ask the assistant and reopen the conversation. In the document view, open **Version history** and upload a changed file. Open **Privacy & exports**, compare the redacted JSON with the full extraction and inspect every masked passage before sharing. Redaction detects candidate names, email addresses, phone numbers and long identifier patterns. The original file is unchanged. In Document analysis choose Collection, expand Additional documents, select another ready document, generate and reload the saved report. Compare the files and verify differences against each source page. Check the graph, analytics and profile.

## Offline backups and recovery

Stop the API and wait for outstanding work to finish. Backups contain private documents, extracted text, authentication hashes and messages. Choose an encrypted, access-controlled directory outside the repository and sync folders. Use only trusted archives. The format stores PostgreSQL binary COPY files and originals with checksums. It excludes browser sessions, model weights, roles, secrets and the migration row. Match the PostgreSQL, pgvector and application schema versions. Protect model artifacts and configuration separately.

```powershell
cd backend
$py = '.\.venv\Scripts\python.exe'
& $py -m alembic current
& $py -m alembic check
$backup = Join-Path $env:LOCALAPPDATA ('DocuMind-AI\backups\'+(Get-Date -Format yyyyMMdd-HHmmss))
& $py -m app.db.archive backup $backup
```

Restore only to a **separate empty instance** provisioned with pgvector and matching roles. Configure the target port, database, passfile and a new non-existent DOCUMIND_STORAGE_DIR in a separate terminal. Apply the same Alembic revision, then run `& $py -m app.db.archive restore $backup` with the actual backup path. The command refuses populated tables and existing storage directories. Failed restores roll back database inserts. A partial new folder may remain and should be inspected before retrying with a fresh path. Verify document counts and a downloaded file hash before considering a switch. No live restore or reset was performed.

## Verification and packaging

With the local model running and the frontend built, use PowerShell from backend.

```powershell
$py = '.\.venv\Scripts\python.exe'
$env:DOCUMIND_LLM_LOCAL='true'
$env:DOCUMIND_LLM_BASE_URL='http://127.0.0.1:18411/v1'
$env:DOCUMIND_LLM_MODEL='Qwen2.5-1.5B-Instruct'
$env:DOCUMIND_LLM_TEMPERATURE='0'
$env:DOCUMIND_TEST_LLM='1'
& $py -m pytest -q
& $py -m pytest -q tests/evaluate_holdout.py tests/evaluate_chat.py tests/evaluate_reports.py
& $py -m app.ml.family_eval
& $py -m app.ml.evaluate_ner tests/data/ner.jsonl
& $py -m pip check
.\.venv\Scripts\ruff.exe check app tests migrations
cd ..\frontend
npm.cmd run lint
npm.cmd run build
cd ..\backend
.\local-chat.ps1 browser
cd ..
.\backend\.venv\Scripts\python.exe package_local.py
```

The packaging script builds a local ZIP under %LOCALAPPDATA%\DocuMind-AI\releases. It contains the source, Vite build, dependency manifests, migrations, workers, tests and instructions. It excludes the database contents, user uploads, secrets, installed dependencies and weights. No deployment is performed. A fresh machine must supply the prerequisites above.
