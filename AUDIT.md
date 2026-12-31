# Functional audit of the Windows application

Scope covers the existing React JavaScript and FastAPI application, the local CPU models and PostgreSQL 18.1 with pgvector 1.0.0. The original 15 development phases are in [CHECKLIST.md](CHECKLIST.md). Sections A–K below follow the subsequent audit request. The original staged snapshot and earlier release ZIP predate these working-tree changes.

## 1. Architecture and inspection

Reviewed the project plan, architecture, verification history, installation and recovery guides and phase notes. Traced the routed pages from frontend/src/App.jsx through Axios to backend/app/api, the session dependency and SQLAlchemy models. Reviewed migrations, the extraction, understanding and embedding queues, storage validation, search repositories, model loaders, report generation, graph indexing, chat provider, source validation, analytics and tests. The [architecture](ARCHITECTURE.md) describes these boundaries. The [README](README.md) covers the stack, 64-bit Python, Node, database provisioning, environment variables and migrations. The [runbook](LOCAL_RELEASE.md) covers models, startup, tests and recovery. The [API guide](PHASE15.md) and local /api/openapi.json describe the endpoints.

## 2. Feature matrix

**Tested** means fully implemented and tested for the specified local workflow. **Partial** means the stated quality goal is only partly verifiable or supported. **Missing**, **Broken** (implemented but not working correctly) and **Blocked** (external dependency) describe unresolved or initial gaps where indicated. These checks cannot certify arbitrary documents or prove complete security.

| Area | Requirement | Status | Evidence and limits |
|---|---|---|---|
| A | PDF, DOCX, PNG and JPEG uploads and metadata | Tested | test_documents and test_extraction use real bytes. DOCX uses logical sections. |
| A | Scans, mixed pages, rotation, blank pages and OCR | Tested | test_extraction and test_devanagari verify text and provenance. A clean Hindi scan is limited evidence. |
| A | Validation, duplicates and size limits | Tested | Invalid format, spoof, 409 duplicate and 413 size tests. Limits include 100 PDF pages and 16 million pixels per uploaded image. |
| A | Listing, name search, filters, paging and deletion | Tested | test_filters, persistence and rollback tests, browser library and removal. |
| A | Ownership, progress, failure and retry | Tested | Owner checks on reads and writes, missing-resource retry, duplicate retry rejection and OCR refresh. |
| B | Classification, review threshold and override | Tested | test_understanding, four held-out PDF uploads, saved category correction. Small pilot corpus. |
| B | Names, important fields, structure and keywords | Tested | Synthetic span fixture, DOCX heading/table ordering, page-linked entities and privacy export. Extraction accuracy varies. |
| B | Page chunks, embedding generation, persistence and semantic retrieval | Tested | test_embeddings and test_document_restart verify offsets, unit vectors, source pages, model revision and recovery. |
| C | Keyword, semantic, hybrid, quoted phrase, ranks and reranking | Tested | test_search exercises real BM25, pgvector cosine, reciprocal ranks, pair scoring and unavailable-model fallback. |
| C | Metadata filters | Tested | Document and page filters retained. Added format to both retrieval paths and pending counts. |
| C | Ranked pagination | Tested | Previously missing. Three modes checked against unsliced rankings. Edge verifies ranks across a six-page PDF. The candidate set is bounded. |
| C | Result explanations | Tested | Previously partial. Expand Why this result? for actual term matches, contributing ranks and reranking. No generated relevance claims. |
| D | Document questions, retrieval, answer generation, citations and page opening | Tested | Local Qwen, retrieved chunk membership, exact quotations, persisted answers, page navigation and authorized sources. |
| D | History, follow-ups, regeneration and user isolation | Tested | test_chat, evaluate_chat and Edge check stored conversations and scoped turns. |
| D | Abstention and avoidance of unsupported statements | Partial | Unsupported cases abstained. Citation binding checks source numbers, quotes and numbers in claims. A verified quotation does not prove every inference follows. |
| E | Short, structured, detailed and long summaries with evidence | Tested | test_reports checks five modes on 60 pages, blank rejection, stored history, PDF export and recovery. |
| E | Preservation of every important fact | Partial | Hierarchical extractive selection has length budgets. Short results may omit facts. Check source pages. |
| F | Two or more files, common and changed content, visual differences | Tested | PDF report tests and browser DOCX insert/delete highlights, saved reports and export. |
| F | Contradiction assessment | Partial | Context, period and units are tested. Flags require human review. |
| G | Entity and relation extraction, graph API, interactive traversal and source links | Tested | test_graph verifies explicit links, negatives, bilingual queries and isolation. Edge expands related nodes and opens a source. |
| H | Totals, categories, status, timings, search and assistant usage, charts | Tested | Owner-scoped aggregates and audit events, real dashboard and analytics checks at zero and two saved files. Search counts successful requests including refreshes and paging. |
| I | Registration, Argon2id, JWT, revocation, account isolation, CSRF | Tested | test_auth covers expiry, invalid credentials, profile changes, cookie controls and concurrent registration. |
| I | Request validation, throttling, uploads, safe errors and audit events | Tested | test_boundary, test_workspace and test_documents. Successful activity events and redacted request logs serve different purposes. Limits are process-local. |
| J | Existing theme, routes, responsive controls, navigation, forms, loading, empty and error states | Tested | Edge auth, inspector and workspace flows in three viewports, light/dark route checks and failure recovery. Targeted console and overflow checks, no full accessibility certification. |
| J | Viewer, search, chat, analysis, comparison, analytics and graph screens | Tested | Production client against real isolated FastAPI sessions. PDF renderer and downloaded bytes checked. |
| K | FastAPI, PostgreSQL, pgvector, migrations, embedding storage and workers | Tested | test_postgres, cluster fixture, worker and restart tests. Live schema checked read-only. |
| K | Installation, configuration, backup and recovery | Tested | test_config, test_recovery and the earlier local rehearsal. A separate fresh Windows host remains untested. |

## 3. Seven integrated journeys

Tests create temporary users and upload actual generated files or cached public PDFs. The application database is never used as a test target.

1. Registration, PDF upload, extraction, embeddings and search use test_search, test_embeddings and the PDF viewer and ranked paging browser flows.
2. The assistant browser test uploads a PDF, asks a question, checks the page-two citation and reloads history. evaluate_chat checks real generated answers, follow-ups and retrieval provenance.
3. The DOCX workflow checks inserts and deletions. test_comparison checks shared evidence, differences and potential conflicts for multiple files.
4. test_long compares quoted summary text with the exact original page. The public-paper evaluation checks evidence coverage and export.
5. test_graph verifies expected relationships from uploaded documents and rejects insufficient evidence. Browser actions traverse links and reopen the source.
6. The login flow verifies an empty dashboard and analytics. The revision flow checks two documents, processing outcomes and chart rendering.
7. Independent accounts attempt private reads, downloads, retries, search, chat, report and graph access. Tests expect authentication failure, not-found responses or empty owner-scoped results.

## 4. Changes and rationale

- Search previously truncated the ranked list and displayed only technical scores. The schema, service and both repositories now carry a format filter and a zero-based offset. Stable tie ordering and slicing after the leading rerank window avoid reordering each result page independently. Only the requested rows and any necessary reranking prefix are hydrated. Search.jsx retains the original theme. The [search contract](PHASE10.md#api) documents bounds and defaults.
- Added ranking and metadata regression assertions to test_search.py, page and dashboard checks to workspace.spec.js, and signed-in empty account checks to auth.spec.js.
- Updated the dependency locks and tested ML compatibility in a separate directory first. Existing model identity, database schema and migrations remain unchanged. Corrected obsolete milestone text and trailing spaces in the working project plan.
- A repeat run exposed a tablet timeout while the second DOCX finished extraction. DocumentTools previously downloaded every ready document serially. It now fetches list metadata. Tools.jsx uses the cancellable extraction hook only for selected ready files, with waiting, retry and failure states. The regression test checks no extraction requests before selection, exactly two distinct sources after selection, and the actual removed and added words.

## 5. Security and operational limits

- npm audit initially reported one moderate minimatch issue (GHSA-p9q2-3w37-w9wr). The lockfile now resolves 11.0.31. A fresh npm audit reported zero advisories.
- The OSV batch check covered all 129 prior locked Python requirements. It identified advisories for Pillow, Torch and Transformers. PyTorch 2.16.0 and Transformers 5.27.1 plus their updated dependencies passed a temporary compatibility install and nine embedding and search tests. The new lockfile contains 131 entries. The repeat check flagged only Pillow 13.0.0, [GHSA-rr9w-vmjp-9cg9](https://osv.dev/vulnerability/GHSA-rr9w-vmjp-9cg9). At audit time no patched version was listed. The reported operation involves ImageMath division or modulo. No direct application use of ImageMath was found. Upload validation restricts image types and pixels and runs in a separate process. This does not establish absence of indirect exposure. Track upstream and rerun tests after patching.
- The application loads hash-checked local encoders with remote code disabled. The test model used loopback Qwen. External generation was not tested. Keep desktop services on loopback and use only trusted model files.
- The signed cookie is checked against a revocable session. Owner scope applies to file access, graph, search, reports and conversations. Separate API and browser tests cover rejected access and safe errors. The security review is a dependency and defensive code audit, not an independent penetration test.
- Exact vector ranking and BM25 corpus statistics scale with the eligible library. Ranking is recomputed on each navigation request. A document or model change can reorder later pages. A 12-request analytics concurrency test exercises isolation but does not establish throughput or latency percentiles.
- The previous staged snapshot lacks these fixes. Its two trailing-space diagnostics in PROJECT_PLAN.md were corrected in the working copy only. The earlier pre-Git backup and earlier ZIP remain private and should never be added to the repository.

## 6. Reproduction and next steps

Run from the repository root on the configured Windows computer. Start the model in its own PowerShell with the runbook command. The backend tests use disposable PostgreSQL clusters. Public PDF evaluation and classification checks require the [Phase 8 cache](PHASE8.md). The full browser suite uses the built frontend, Edge and local models.

```powershell
cd frontend
npm.cmd run lint
npm.cmd run build
npm.cmd audit
cd ..\backend
$py = '.\.venv\Scripts\python.exe'
& $py -m pip check
& $py -m alembic current
& $py -m alembic check
.\.venv\Scripts\ruff.exe check app tests migrations
$env:DOCUMIND_LLM_LOCAL = 'true'
$env:DOCUMIND_LLM_BASE_URL = 'http://127.0.0.1:18411/v1'
$env:DOCUMIND_LLM_MODEL = 'Qwen2.5-1.5B-Instruct'
$env:DOCUMIND_LLM_TEMPERATURE = '0'
$env:DOCUMIND_TEST_LLM = '1'
& $py -m pytest -q
.\local-chat.ps1 browser
```

For the separate evaluations, use a disposable backend copy with its own .cache/phase8/Research9.pdf and run the installed environment's Python with `-m pytest -q tests/evaluate_chat.py tests/evaluate_reports.py tests/evaluate_holdout.py`. These scripts write JSON to their current directory. The audit used a temporary copy to preserve historical measurements. OSV was queried with public package names and versions only. A fresh check may differ as new advisories appear.

Future priorities are a patched Pillow release, independent Hindi and mixed-scan benchmarks, larger independently labelled search and classification corpora, stronger answer entailment checks, and clean-machine recovery testing. No deployment, schema change or Git history operation was performed.

## 7. Validation results

- Full backend suite with the updated dependencies and the local model enabled: 122 passed in 227.91 seconds, no skips. Isolated PostgreSQL upgrade, downgrade and re-upgrade, rollback, 384-dimensional vector queries, restart, outage recovery, two-cluster restore and user isolation ran inside the suite. Live read-only inspection found PostgreSQL 18.1, vector 1.0.0 and revision 0010 at head. Alembic check reported no new operations.
- Four separately collected AI tests passed in 69.09 seconds. The one-off metrics reader requested a top-level averages key after pytest had finished. The JSON actually nests averages by retrieval method. A separate rerun with the corrected reader passed in 41.15 seconds. This is a repeat measurement, not an extra distinct test.
- Qwen2.5-1.5B-Instruct passed 9/9 controlled prompts including a follow-up, English, Hindi and mixed-language cases, a conflict, unrelated content and a document instruction. Mean request latency was 2.30 seconds. Page references were checked against the labelled PDF pages and quotations against retrieved evidence. This checks known targets and provenance, not open-ended factual entailment.
- Six summary modes matched all 34 overview citations with zero exact repeats. Detailed covered six of six labelled facts versus three of six in short mode. The comparison matched all six labelled pairs and flagged the one expected possible conflict. The separate public paper test validated source pages and export.
- ESLint, Vite production build, Ruff and pip check passed. The browser suite uses the actual built frontend with disposable FastAPI and PostgreSQL, including live model generation. The inspector tests additionally simulate a 429 response and offline connection to verify failure handling. No synthetic AI responses are used. The editorial workflow asserts no page or console errors, overflow or missing image assets. Expected rejection paths and every possible screen state are outside that console assertion.

### Retrieval sample

The test uploads six DOCX files. The 12 questions comprise three English, three Hindi and six cross-language cases. Each cell gives Recall@3, mean reciprocal rank and mean milliseconds. Model startup and concurrent browser work can affect time. The first reranked group includes cold loading. This sample is too small to infer production performance.

| Mode | English | Hindi | Cross-language |
| --- | --- | --- | --- |
| Keyword | 1 / 1 / 37.4 | 1 / 1 / 23.0 | 0 / 0 / 17.5 |
| Semantic | 1 / 1 / 58.8 | 1 / 1 / 44.8 | 1 / 1 / 54.2 |
| Hybrid | 1 / 1 / 40.7 | 1 / 1 / 32.4 | 1 / 1 / 36.2 |
| Hybrid plus reranker | 1 / 1 / 1644.8 | 1 / 1 / 84.8 | 1 / 1 / 96.5 |

Use hybrid for a bilingual demonstration. Warm the reranker with a non-sensitive query before demonstrating it. The local model is not an authority on document interpretation. Verify critical claims on the original page.

### Browser verification and handoff

The first 60 browser checks passed. A repeat after the ML upgrades exposed a comparison timeout at tablet width (59 passed). After the loading fix, a new exact-label selector failed in all three viewports (57 passed). The accessibility snapshot showed the Original combobox. The final role-based test kept the content checks and verifies zero extraction requests before selection and two distinct sources afterwards. The complete final run passed **60/60 in 2.4 minutes** across Edge desktop, tablet and mobile with generation enabled. All seven journeys above passed across the final suites. The final lint and production build succeeded.

The local project is suitable for a supervised demonstration with installed models and non-sensitive sample files. The old Git index is not the audited working tree. Review the unstaged changes and this report together before preparing a refreshed first commit. Keep the private pre-Git ZIP, credentials, uploads, model directories and ignored test logs off GitHub. No files were staged by this audit.
