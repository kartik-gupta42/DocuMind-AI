# Phase 15 · Windows release acceptance

This release runs exclusively on the local PC. The [installation instructions](README.md#run-on-windows) cover prerequisites, roles and migrations. Use the [runbook](LOCAL_RELEASE.md) for model setup, three-terminal startup, offline backup and alternate-instance recovery. The [checklist](CHECKLIST.md) retains the original clean-machine gate. The [test report](VERIFICATION.md) distinguishes a clean application directory on this computer from an independent OS installation.

## Before the demonstration

1. Start PostgreSQL 18, the local model, API and Vite. Keep the computer awake and plug it into power. Use the same host spelling throughout, preferably 127.0.0.1.
2. Run these read-only checks in another PowerShell at the root.

```powershell
Get-Service -Name postgresql*
Invoke-RestMethod http://127.0.0.1:18411/health
Invoke-RestMethod http://127.0.0.1:5173/api/v1/health
Invoke-RestMethod http://127.0.0.1:5173/api/v1/health/database
(Invoke-RestMethod http://127.0.0.1:5173/api/openapi.json).info.version
Push-Location backend
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic check
Pop-Location
```

3. Expect database readiness, revision 0010 at head and no pending schema operations. For a **new** target, run `.\.venv\Scripts\python.exe -m alembic upgrade head` from backend after provisioning. On an existing installation first confirm the target, back it up and inspect pending revisions. Never reprovision or downgrade the live database to diagnose a failure.
4. Sign in shortly before the demonstration. Use a private demonstration account and non-sensitive files. Open a PDF, DOCX and scanned image. Check extracted text, category, entities and completed vectors. Compare an exact keyword with a paraphrase in hybrid search. Open a citation, confirm its original page and ask a question absent from the source. Check comparison, saved summary, graph evidence and analytics. Refresh and reopen history. Do not project private account data.
5. Allow work to finish before stopping the API. Stop Vite, API and model with Ctrl+C in their terminals. PostgreSQL may remain running.

## Configuration and troubleshooting

Use [backend/.env.example](backend/.env.example) for variable names. Process overrides take priority over backend/.env and the Windows profile auth.env. Restart FastAPI after changing configuration. Keep credentials in the private profile. Never paste credentials into bug reports.

| Symptom | Check and safe action |
| --- | --- |
| Vite cannot bind or proxy | The browser uses 5173, FastAPI uses 8000, Qwen uses 18411. Check `Get-NetTCPConnection -State Listen -LocalPort 5173,8000,18411`. Reuse a healthy process. Stop only your own stale instance from its terminal. |
| Database readiness returns 503 | Check the service, DOCUMIND_DB_HOST, DB port, passfile match, migration head and extension on the correct instance. Check `SELECT extversion FROM pg_extension WHERE extname='vector';` in documind_ai. A fresh connection is checked on checkout. Retry reads after recovery. Check operation state before repeating writes. |
| Sign-in unavailable | Verify the Windows account and existence of %LOCALAPPDATA%\DocuMind-AI\auth.env. Restore the existing key from trusted storage. Only run app.core.init_auth for a new installation. Missing signing configuration disables authentication and workers. Production settings reject a missing key. |
| 401, 403 or 429 | Sign in again after the default 30-minute lifetime. Use the same browser origin. Check the CSRF header on writes. Respect Retry-After. |
| Upload rejected | Check content, extension, duplicate digest, free space, quota and DOCUMIND_MAX_UPLOAD_BYTES (default 10 MiB). Keep originals under DOCUMIND_STORAGE_DIR outside the frontend. Do not rename or move stored files. |
| Pending or failed processing | Confirm DOCUMIND_EXTRACTION_WORKER and signing are enabled. Consumers run inside FastAPI. Check local OCR, classifier and encoder assets. Restart the API after restoring prerequisites. Use the failed stage's retry control. Reprocess embeddings only when needed. Preserve extracted pages and the original. |
| Missing original or digest mismatch | Pause writes, check the configured storage root and keep the current data intact. Restore a trusted matching snapshot to an empty alternate instance as described in the runbook. Verify hashes and authentication before switching. |
| Chat disabled or slow | Check model health, DOCUMIND_LLM_LOCAL, DOCUMIND_LLM_BASE_URL and DOCUMIND_LLM_MODEL. Start the model before chat. Allow for CPU warmup. Search and extractive reports remain available without generation. |
| Unexpected error | Record time, status and X-Request-ID. Correlate the request ID with the API terminal. Exclude document contents, cookies and credentials. Do not repeatedly retry non-idempotent writes. |

## API quick reference

The [OpenAPI contract](http://127.0.0.1:5173/api/openapi.json) contains the request schemas. Paths below are relative to /api/v1. Send the authenticated HttpOnly cookie, an allowed origin and X-DocuMind-CSRF set to 1 for browser writes. Private identifiers are scoped to their owner. Use the existing UI to perform writes.

| Operations | Purpose |
| --- | --- |
| GET /health, /health/database · POST /text/stats | Liveness, readiness and text statistics |
| POST /auth/register, /auth/login, /auth/password, /auth/logout · GET /auth/session · GET/PATCH /auth/me | Session and profile |
| POST /documents/upload · GET /documents · GET/DELETE /documents/{id} | Multipart upload, listing and document management |
| GET /documents/{id}/download, /extraction, /understanding, /embeddings, /versions, /information, /export | Each suffix follows the same document ID. Export masks text by default. |
| POST /documents/{id}/retry, /understanding/retry, /embeddings/reprocess · PATCH /documents/{id}/category | Stage recovery and classification correction |
| POST /search | query, mode, document_id, page_number, file_type, offset, top_k, min_similarity and rerank |
| GET/POST /conversations · GET /conversations/suggestions · PATCH/DELETE /conversations/{id} | History and conversation management |
| GET/POST/DELETE /conversations/{id}/messages · GET /conversations/{id}/messages/{mid}/citations | Send question with optional document_ids, task, style and language. Inspect the returned evidence. |
| GET/POST /reports · GET/DELETE /reports/{id} · GET /reports/{id}/pdf | Supply document_ids and mode to generate a report. Reopen or export saved results. |
| GET /graph, /analytics · GET /admin/users · PATCH /admin/users/{uid} | Owner analytics, graph and restricted operator actions |

## Repeatable release rehearsal

After the runbook build, keep the local model running. From the trusted project root run the following with a populated offline npm cache and installed model assets.

```powershell
$py = '.\backend\.venv\Scripts\python.exe'
& $py package_local.py
if ($LASTEXITCODE -ne 0) { throw 'Packaging failed' }
$zip = Get-ChildItem "$env:LOCALAPPDATA\DocuMind-AI\releases\DocuMind-*.zip" | Sort-Object LastWriteTime -Descending | Select-Object -First 1
& $py verify_local.py $zip.FullName
if ($LASTEXITCODE -ne 0) { throw 'Verification failed' }
```

The verifier requires the bundle to match the current trusted files byte for byte. Rebuild the archive after changes. It installs frontend dependencies offline in a temporary folder, builds the client, copies only the needed model files into a temporary local application profile and uses disposable PostgreSQL databases. It exercises recovery, generation disabled and loopback Qwen enabled. It reuses the Windows installation, Python environment, npm cache, Edge, PostgreSQL binaries and local Qwen process. It does not install an operating system or validate a separate computer.
