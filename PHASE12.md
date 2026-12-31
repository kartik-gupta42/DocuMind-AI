# Phase 12 · Saved summaries and comparison reports

> Historical milestone. For the latest Windows setup, model coverage and measurements see [the local runbook](LOCAL_RELEASE.md) and [verification](VERIFICATION.md).

## Try it

Use the [Phase 11 setup](PHASE11.md). Upgrade the database before starting FastAPI with the following command from backend.

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
```

For local AI synthesis run `.\local-chat.ps1 model` and `.\local-chat.ps1 api` in separate backend terminals. For extracts without an LLM run `.\.venv\Scripts\python.exe -m app`. From frontend run `npm.cmd run dev`.

1. Sign in, upload a PDF, DOCX or scan and wait for successful text extraction. For hybrid focus and generated synthesis wait for the vector index to become ready.
2. Open the document and choose Analyze. Select Short, Detailed, Executive, By section, By page or Key points. An optional focus increases the ranking of passages retrieved through the Phase 10 search service. Check Add AI synthesis to send selected passages to the configured backend provider. With a hosted model, confirm permission to share those passages first.
3. Choose Generate summary. Follow a filename and page link, expand the supporting passage for a generated claim and inspect the original. Word documents have one logical page. Blank pages and uncertain OCR are flagged.
4. Refresh the page, choose a saved report from Report history and select Export PDF. Delete removes only the saved report. Removing a document also removes reports containing it.
5. In Compare, select Original and Revision. Expand Additional documents to include up to four more sources. Use Research papers for the research matrix. Generate comparison and scroll the table horizontally on smaller screens. The original two-file word diff remains below the report.
6. Retry a failed job or a report with unavailable synthesis. Unfinished jobs become eligible for retry after 35 minutes. If a document has no extracted text, resolve extraction first.

## Design

- Extraction is reused. Ordered chunks and their headings are preferred. When indexing is incomplete, the service works directly from extracted pages and leaves chunk IDs empty. A page lacking headings is a fallback section. Exact extracts are whitespace-normalized, bounded and linked to their source. The report excludes suspected embedded instructions using the Phase 11 detector.
- A local ranking step scores sentences by term frequency, informative language, figures, recognized entities and optional focus rank. It penalizes repeated terms and suppresses near-identical statements with matching numbers. Section highlights are reduced in groups of 24 until a final selection fits. The resulting overview restores reading order. Short targets three highlights, detailed up to twelve, executive five weighted toward decision-relevant signals and key points eight. Page and section modes retain individual groups. Facets show up to thirty distinct matches per category.
- AI synthesis is optional. Selected indexed statements go through the existing prompt budget, provider and quotation checks. AI is called at the final reduction stage, once per document. The original extracts remain available even if generation fails. Dates, amounts, people, organizations and terminology come from existing analysis and pattern matching. Missing indexing or analysis can reduce coverage.
- Comparison aligns evidence by topic and signal words. Research mode adds problem, objectives, methods, algorithms, datasets, results, limitations, future work and possible gaps. A gap requires an explicit matching passage and is labeled as an interpretation. Missing matches never establish absence. Common language is lexical overlap. Distinct wording is selected using vocabulary unique to one side. The discrepancy detector checks comparable quantities against matching statement context and units or explicit opposite predicates. Review surrounding dates, units and scope. It does not resolve conflicts or infer which document is correct.
- Caching uses an owner-specific SHA-256 fingerprint covering source versions, chunk and entity identities, options, selected generation settings and availability. It excludes credentials. Selecting the same settings returns the existing report. A retry uses an attempt UUID to keep older jobs from overwriting newer results. Writes use the authenticated user lock. API responses poll PostgreSQL, and FastAPI runs the work after the response. This in-process queue needs explicit retry after an interrupted process. It is intended for the single-server setup.
- Migration 0009 creates reports with an owner foreign key, document UUID array, request settings, fingerprint, attempt ID, status, result JSON and timestamps. The migration grants the application role CRUD on this table. Downgrading drops saved reports. History is a snapshot and can coexist with later regenerated versions.
- Export uses escaped HTML and PyMuPDF Story for paginated A4 output with source labels and quotations. Interactive links are in the application. Long reports use a sequential layout in PDF. Page references are printed in the export.

## Authenticated API

All paths start with `/api/v1/reports`. Use the existing cookie, allowed Origin and X-DocuMind-CSRF header with value 1 for writes.

| Method | Path | Behavior |
| --- | --- | --- |
| POST | collection | 202 with report ID, status, settings and reuse flag |
| GET | collection | History, 50 per page using offset |
| GET | /{id} | Poll status and read saved result |
| GET | /{id}/pdf | Download the private PDF |
| DELETE | /{id} | Delete saved report |

For example, POST the following JSON with a real owned UUID.

```json
{
  "document_ids": ["<document UUID>"],
  "mode": "executive",
  "focus": "operating costs",
  "enhance": true,
  "retry": false
}
```

Modes short, detailed, executive, sections, pages and points take exactly one ID. Modes comparison and research take two to six distinct IDs. Focus accepts up to 32 words and 300 characters. The backend returns 404 for missing or unowned resources, 409 for unavailable source text or a pending export, 422 for malformed requests and 429 for rate limits. A ready report can include degraded=true with a clear synthesis warning.

## Repeat the evaluation

Run these from backend against the existing local test setup. The tests use disposable PostgreSQL clusters. The live test sends only controlled fixture passages to the selected provider. It requires explicit opt-in.

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_reports.py tests/evaluate_reports.py -q
$env:DOCUMIND_LLM_LOCAL = 'true'
$env:DOCUMIND_LLM_BASE_URL = 'http://127.0.0.1:18411/v1'
$env:DOCUMIND_LLM_MODEL = 'Qwen2.5-1.5B-Instruct'
$env:DOCUMIND_LLM_TEMPERATURE = '0'
$env:DOCUMIND_TEST_LLM = '1'
.\.venv\Scripts\python.exe -m pytest tests/test_reports.py -qs
```

See [evaluation code](backend/tests/evaluate_reports.py), [measurements](backend/phase12-evaluation.json) and [integration tests](backend/tests/test_reports.py). The development fixtures are generated from controlled text, including one deliberately repeated finding. Metrics count exact overview citations, exact duplicates and six hand-selected facts. Coverage measures the overview only, excluding supplementary sections. Comparison measures six document pairs from four controlled statements with one matching-context value change. Timings are individual in-process test observations including report creation and retrieval. These checks cannot establish overall factual consistency, reasoning, readability or research validity. Independent human review across unfamiliar real-world papers remains necessary. Hindi OCR is unverified.

### Observed development results

Across six overview modes, all 34 extractive items matched their labelled source pages. No overview contained a repeated exact sentence. The short overview included three of six hand-selected facts, executive five, detailed six, key points six and page and section overviews five each. The comparison check matched six of six pair labels, including one contextual discrepancy. These small controlled cases are diagnostics only.

An additional test reuses the cached [PLOS ONE paper](https://doi.org/10.1371/journal.pone.0300010) in the [Phase 8 manifest](backend/app/ml/sources.json). Run the Phase 8 corpus installer first to include it. All 18 pages contributed usable extraction and each of the 12 detailed overview extracts matched the indicated page after whitespace normalization. The extractive report took 0.145 seconds after extraction, excluding export. Reviewing the rendered PDF showed that references to prior work and awkward line-break hyphenation can still appear in the overview.

A separate indexed, focused invoice question took 4.10 seconds with local Qwen and returned the expected amount with an exact quote from page two. One correct answer does not measure general LLM quality. The 60-page fixture also exercised hierarchical reduction and multi-page export.
