# Verification on the local Windows installation

The measurements below describe earlier release runs. See [the working-tree audit](AUDIT.md) for the revised search controls, updated dependency checks and current test results.

The original plan and per-phase gates are in [CHECKLIST.md](CHECKLIST.md). These checks used the existing project, CPU inference, PostgreSQL 18 with pgvector, an Intel i7-12700H and 16 GB RAM. The API ran locally. Disposable users, generated PDF, image and Word uploads, and the attributed public corpus were used in isolated clusters. No live account was promoted or suspended.

## Phase 15 final Windows acceptance

**Complete for this PC.** No UI source, runtime backend, schema or user records were changed during this verification. The original separate clean-machine portability gate remains unverified. The temporary directory and profile tests reused existing system dependencies. [Repeat the checks](PHASE15.md).

| Check | Measured outcome |
| --- | --- |
| Full backend suite | 122 passed in 587.15 seconds |
| Edge on the production frontend and isolated API | 57 passed in 3.9 minutes, desktop, tablet and mobile |
| Live signed-out session | Vite login 200 with no console errors. Health, database and session 200. Analytics, documents and graph 401. Local model healthy. |
| Database | PostgreSQL 18.1, vector 1.0.0, Alembic 0010 head. No pending operations. Temporary upgrade, downgrade, upgrade and schema check passed. |
| Original storage | Read-only SHA-256 check matched all three live originals. No names or contents recorded. |
| Recovery | The strengthened test passed separately in 18.85 seconds and again from the ZIP. A real stop of only the test database returned readiness 503 and liveness 200. Restart restored readiness 200 and the same signed-in client downloaded identical bytes. Restoration into a second cluster retained the original, excluded sessions and refused a repeated restore. |
| Tooling | Ruff, pip check, ESLint and Vite production build passed. Model loaders emitted position ID buffer warnings. Inference and citation assertions passed. |
| Isolated package | Offline npm clean install, lint and build passed. 34 backend checks passed in 94.66 seconds. 12 Edge checks passed with generation disabled and three passed with local Qwen enabled. The latter verified the uploaded PDF citation on page two and conversation persistence at all three widths. |

The package results overlap the full suites. The API restart test used real server processes, an uploaded image, OCR, indexing and subsequent retrieval. Separate tests exercised missing credentials, safe error logs, malformed uploads, duplicate retry rejection and processing recovery. Earlier model evaluations below were retained as historical measurements and were not rescored in this run.

## Earlier acceptance

The final uninterrupted backend run passed 122 tests in 360.76 seconds. A previous run interrupted by Windows sleep exceeded the login lifetime during a JPEG check. The retry passed without extending session lifetime. Four additional evaluation cases passed in 65.51 seconds. The full browser suite with local generation passed 57 cases in 2.4 minutes.

The local ZIP passed integrity checks. In an empty temporary directory, an offline npm clean install, ESLint and Vite production build succeeded. The extracted backend passed 12 recovery, chat and API tests in 43 seconds. With generation disabled, 12 Edge checks passed in 60 seconds across desktop, tablet and mobile. They included exact PDF navigation, graph evidence, the adjusted graph layout, version and collection history, operator controls, the disabled send button and the keyword fallback. These are overlapping checks, not additional unique suite totals. The rehearsal reused the installed Python environment, model cache, Edge and PostgreSQL executables. It cannot verify a new Windows machine.

After restarting the idle API, database and local model health returned ok, the proxied OpenAPI version was 0.15.0 and analytics returned HTTP 401 without a session.

## Test coverage

- Pre-change regression passed 118 backend cases plus six light and dark route checks. The initial full browser run exposed an ambiguous password field selector and an unintended logo size. The selector now distinguishes the exact field from the visibility button. Screenshots were reviewed for the login page, dashboard, graph and analytics at multiple widths.
- The browser run passed 57 checks across Edge desktop, tablet and phone viewports. It exercised real registration, login, rotation, logout, guest access, keyboard shortcuts, forms, uploads, document viewing, extraction, retry, page filtering, model-backed answers, report history, collection summaries, comparison, graph source navigation, account management, exports and refresh. The new editorial workflow fails on page errors, browser console errors, broken images or horizontal overflow. Expected rejection tests deliberately produce non-success HTTP statuses. This is targeted accessibility testing, not a WCAG certification.
- The analytics integration test reconciles two stored documents, status, bytes, extraction timing and successful search counts. Twelve concurrent owner-scoped reads returned matching data. Other-account checks cover statistics, exports, revision history and upload targeting. This small burst does not establish production throughput.
- Database migration tests upgrade, downgrade, re-upgrade and compare the resulting schema with SQLAlchemy on temporary clusters. The live database was checked at revision 0010. No new DDL was required. A real original PDF and account were backed up from one test cluster and restored to a second fresh one. Byte-for-byte download and login succeeded, old sessions were excluded and a second restore was refused.
- ESLint, Vite, Ruff, npm dependency tree and Python dependency consistency were checked locally. This is a dependency compatibility check. No external vulnerability scanner or external penetration test was used.

## Model diagnostics

### Extraction and classification

The test suite covers generated digital, blank, rotated, scanned and mixed PDF/image pages, DOCX body order and tables, damaged content, ownership and restart. In the Hindi scan case the PDF contained only a raster image. The recognizer returned the exact target sentence भारत की राजधानी दिल्ली है on page one. One high-contrast example does not establish real-world Hindi scan quality.

[Classifier results](backend/family-evaluation.json) include label order, per-class metrics, confusion matrices and split IDs. The source is the 51-document Phase 8 pilot. The split uses seed 42, keeps W-4, W-8 and P55B template variants in their respective groups and treats other source IDs as distinct. The 35 training and 16 test examples are shared across classifiers. This grouping cannot exclude all publisher or template leakage.

| Classifier | Macro F1 |
|---|---:|
| TF-IDF with logistic regression | 0.6145 |
| Frozen multilingual E5-small features with logistic regression | 1.0000 |

The transformer baseline uses the first 300 characters and the sparse baseline uses up to 60,000. Different input windows and tiny classes preclude a general superiority claim. The runtime classifier was not replaced. The historical seven-excerpt NER test used a private fixture and found 14 exact spans, one false positive and three misses, for 0.875 F1. The public synthetic replacement has 17 annotations. On this fixture, 14 exact matches, three false positives and three misses yielded 82.35% precision, recall and F1. These are separate diagnostics. Licenses, restrictions and attribution are recorded in [PHASE8.md](PHASE8.md).

### Search

[Holdout details](backend/holdout.json) and [the six document texts and labels](backend/tests/evaluate_holdout.py) reproduce the test. Each input was uploaded as a DOCX file. There were three same-language English, three same-language Hindi and six cross-language queries with one relevant document each. The cases were written for this project, separate from the original search tuning set. The values below are Recall@3, MRR and mean request milliseconds. Initial model load is included.

| Mode | English | Hindi | Cross-language |
|---|---|---|---|
| BM25 | 1 / 1 / 13.8 | 1 / 1 / 10.1 | 0 / 0 / 10.0 |
| E5-small | 1 / 1 / 28.2 | 1 / 1 / 22.8 | 1 / 1 / 25.8 |
| Hybrid | 1 / 1 / 25.7 | 1 / 1 / 24.5 | 1 / 1 / 23.9 |
| Hybrid with mMARCO reranking | 1 / 1 / 932.0 | 1 / 1 / 56.9 | 1 / 1 / 66.7 |

Precision@3 and NDCG@3 are in the data file. The first reranked batch includes a cold start. Cross-language keyword retrieval failed on disjoint vocabulary. No threshold was tuned to these new cases.

### Answers, reports and graph

- [Qwen2.5-1.5B-Instruct evaluation](backend/phase11-evaluation.json) passed nine controlled prompts, including two abstentions. Each of the eight reported page references matched its label and the stored quotation appeared in its original chunk. Mean request time was about 2.42 seconds. The tests check expected fragments, page labels and citation provenance. They cannot establish full factual entailment or broad answer quality.
- [Report evaluation](backend/phase12-evaluation.json) matched all 34 overview citations across six modes with zero exact repeats. Detailed mode covered six of six marked facts. Short mode covered three. The comparison matched all six labelled pairs and flagged the one labelled potential conflict. Human review remains essential when periods, semantics or units differ.
- Graph extraction matched six explicit page-two links and rejected eight negative examples in the controlled fixture. Typed aliases were tested in English, Hindi and mixed queries, along with insufficient evidence, owner isolation and source removal. A mention alone is never proof of employment or a shared research method.

## Scope

No external deployment, payment, repository push or publication took place. Reproducing this environment on a separate clean Windows installation, production-scale load, independent document-family labels, handwriting and mixed-script scans remain unverified.
