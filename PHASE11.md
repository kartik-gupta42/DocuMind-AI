# Phase 11 · Document assistant

> Historical milestone. For the latest Windows setup, model coverage and measurements see [the local runbook](LOCAL_RELEASE.md) and [verification](VERIFICATION.md).

## Running the assistant

Use the database, extraction, E5 and reranker setup from [Phase 10](PHASE10.md). Run the following in PowerShell from backend, with the API stopped for the migration.

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic check
```

Revision 0008 adds one nullable JSONB column, messages.details, for turn settings, warnings and citation snapshots. Existing conversations and messages remain intact. Downgrading removes the snapshots.

### Local setup on this machine

Run each command in a separate PowerShell terminal from backend.

```powershell
.\local-chat.ps1 model
.\local-chat.ps1 api
```

Start the UI from frontend with `npm.cmd run dev`. Sign in at [DocuMind](http://127.0.0.1:5173/chat). The model server uses CPU, one inference slot and an 8192-token context. Only bind this keyless development service to loopback. Other local processes can access it. Keep the model server running during chat.

For a fresh installation, the launcher expects [llama.cpp Windows CPU b8500](https://github.com/ggml-org/llama.cpp/releases/tag/b8500) extracted into %LOCALAPPDATA%\DocuMind-AI\models\llama-b8500. Verify the win-cpu-x64 ZIP digest a23f493d8dd06de7032af0630f609b0356e7505c6597aa0bcfa06a632f6c2777. Download [Qwen2.5-1.5B-Instruct Q4_K_M](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/91cad51170dc346986eccefdc2dd33a9da36ead9/qwen2.5-1.5b-instruct-q4_k_m.gguf) as qwen11.gguf in the parent models directory. The script checks its SHA-256 before starting. The weights alone are 1.12 GB. Expect CPU and memory contention when running OCR, embedding and generation together.

### Hosted provider

Using a remote provider sends the question, up to two earlier same-scope questions and retrieved text to that provider. Check the provider's retention terms and the documents' sharing permissions first. Use a separate terminal from the local launcher. In backend set the URL ending in the API version and a compatible model. The following PowerShell prompt hides the input and avoids saving it in command history.

```powershell
$env:DOCUMIND_LLM_BASE_URL = 'https://api.openai.com/v1'
$env:DOCUMIND_LLM_MODEL = 'gpt-4o-mini'
$env:DOCUMIND_LLM_LOCAL = 'false'
$env:DOCUMIND_LLM_API_KEY = [System.Net.NetworkCredential]::new('', (Read-Host 'Provider key' -AsSecureString)).Password
try { .\.venv\Scripts\python.exe -m app }
finally { Remove-Item Env:DOCUMIND_LLM_API_KEY }
```

Never put credentials in React, VITE variables, the example file or version control. Prefer an injected secret in deployment. The local launcher disables sending the hosted key. See [backend settings](backend/.env.example) for token limits, temperature, total request timeout, streaming and retrieval thresholds. Choose json_schema, json_object or text according to provider support. All modes still require parseable JSON matching the answer schema. The provider must support Chat Completions, temperature and max_tokens. Disable DOCUMIND_LLM_STREAM for providers without SSE. Missing credentials and failed requests never generate substitute answers.

## API

All paths below are relative to `/api/v1/conversations`. Use the existing signed-in session. Mutations require an allowed Origin and X-DocuMind-CSRF set to 1. POST and PATCH require JSON.

| Method | Path | Behavior |
|---|---|---|
| GET | collection | Recent conversations, offset pagination in batches of 50, model and configuration state |
| POST | collection | Create with a title of 1–150 characters |
| GET | /suggestions | Questions based on extracted topics, optional document_id |
| PATCH | /{id} | Rename with title |
| DELETE | /{id} | Delete chat and messages |
| GET | /{id}/messages | Ordered history |
| DELETE | /{id}/messages | Clear history |
| POST | /{id}/messages | Generate and persist a turn |
| GET | /{id}/messages/{message_id}/citations | Assistant evidence records |

```json
{"question":"When is payment due?","task":"ask","document_ids":[],"language":"auto","style":"concise"}
```

Use zero or one UUID for ask, one for summarize, two distinct UUIDs for compare. Select English, Hindi or auto and concise or detailed. Regenerate by replaying the last question and options with regenerate set to the last assistant UUID. Maximum 32 words, 500 characters and 50 turns per conversation. The per-account default is 10 sends per minute and the process accepts three concurrent requests. Standard request limits also apply.

Reads and mutations are owner-scoped. Missing or foreign IDs return 404. Other status codes include 401 for missing sessions, 403 for CSRF or origin failures, 409 for stale turns, 422 for validation, 429 for throttling and 503 for missing configuration. Read newline-delimited JSON events with event and data fields. Status and checked claim events precede a terminal done containing the saved pair or error containing a safe code. Discard previews on error. Abort the HTTP stream to stop generation. A completed turn may already have committed when a late cancellation arrives.

## Evidence and limitations

Hybrid retrieval uses the Phase 10 owner-scoped E5 and BM25 lists, RRF and optional mMARCO reranking. The assistant deduplicates passages, applies relevance gates and interleaves sources for comparison. It sends bounded context with separate system instructions and untrusted data. It ignores assistant history when building evidence. UTF-8 byte budgeting reserves output and template space. Set the context limit conservatively for your provider.

The model chooses numbered evidence and supplies a verbatim quote for each statement. The server checks the quote against that passage with whitespace normalized, rejects unknown identifiers and unsupported numbers, and supplies filenames, pages and chunk IDs itself. Each comparison requires both documents. Empty evidence yields an explicit insufficiency message. Prompt filtering and quote checks reduce risk but cannot prove entailment or detect every injection. Check important answers against the expandable quotes. Stored conversations retain their answers and quotations even after deleting an original. Clear the chat to remove that history. Reprocessing or deletion may invalidate old page links.

## Verification

From backend run `.\.venv\Scripts\python.exe -m pytest -q` for ordinary regressions. With the local model running, use `.\local-chat.ps1 evaluate` for the real [nine-case evaluation](backend/tests/evaluate_chat.py) and `.\local-chat.ps1 browser` after building frontend for live Playwright checks. These use independent PostgreSQL clusters. To opt into hosted generation tests, explicitly set DOCUMIND_TEST_LLM=1 and the provider variables in the test process, then run pytest tests/evaluate_chat.py and python -m tests.browser. Hosted usage may cost money.

Inspect [per-case measurements](backend/phase11-evaluation.json). The controlled fixtures are three generated, uploaded PDFs containing English text with manually specified expected facts and pages. Seven answerable questions measure unique page precision and recall over selected context. The other two check abstention for missing evidence and a hostile instruction. Pass criteria check answer fragments, expected source sets and abstention. Hindi examples also check Devanagari. The tests verify quoted text and chunk membership. Latency includes API retrieval and generation after a context measurement warms the models. No independent human faithfulness or fluency score is available. Hindi OCR has not been verified.

### Recorded local run

The nine controlled cases passed with Qwen2.5-1.5B-Instruct at temperature zero. Mean warm API time was 3.24 seconds across all nine, including the two abstentions. The seven answerable cases returned exactly the expected pages, giving mean selected-page precision and recall of 1.00. All seven included the expected answer fragments and source sets. The comparison cited both invoice totals separately. The summary was brief and omitted a payment date. Expected-fragment checks do not measure completeness.

This is a development set used to adjust retrieval and prompting. An earlier run returned the correct value for the mixed-language query in English. The final prompt normalizes a small bilingual vocabulary for generation, including treating vendor invoice as a bill. This can lose nuance. Retrieval still uses the original words. Hindi responses are checked for script and may carry a warning. Script detection cannot establish translation quality. Separate prompts for comparison collect the relevant facts from each document. This gives a side-by-side account and does not decide which source is authoritative.

### Manual check

1. Open the assistant after two PDFs finish indexing. Select one document, ask for a specific date or amount and expand the source card. Check that the page opens at the supporting passage.
2. Ask a short follow-up in the same chat. Switch the output language to Hindi. Verify the quote stays in its source language.
3. Use Compare documents and choose two different sources. Ask about a field present in both. Look for a separate reference for each file.
4. Try a question unrelated to the files. Verify that unsupported claims are withheld. Reload, reopen the chat and try rename, copy, regenerate, clear and delete.
