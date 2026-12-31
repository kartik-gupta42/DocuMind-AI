# Local verification checklist

Original phase numbers, deliverables and verification gates from PROJECT_PLAN.md. No further numbered subphases were defined.

| Phase | Deliverable | Verification gate |
| --- | --- | --- |
| 1 · Foundation | Inspect Vite, preserve starter, establish module boundaries, API client, health and bilingual text statistics | Run both servers, pytest, ESLint, production build and desktop/mobile browser checks |
| 2 · React UI | Landing, login, registration, dashboard, my documents, upload, details, chat, search, analysis, comparison, graph, analytics and settings. Add responsive navigation, themes, toasts and accessible forms. | Check routes, keyboard navigation, mobile overflow and loading, empty and error states. Expose only connected actions. Keep test fixtures out of runtime. |
| 3 · FastAPI | Expand versioned routers, settings, dependency injection, safe errors, structured logs, request limits, rate limits and explicit origin configuration | Verify OpenAPI contracts, rejected origins, malformed payloads, throttling and log redaction |
| 4 · Persistence | PostgreSQL, pgvector extension, SQLAlchemy sessions, relationships and Alembic migrations | Migrate an empty database up, down and up. Test constraints, rollback, cascades and vector queries. |
| 5 · Identity | Registration, password hashing with Argon2id, JWT validation, logout, profile and protected routes | Test duplicate accounts, wrong passwords, expired and altered tokens and access across two users |
| 6 - Documents | Private storage, content validation, batch uploads, progress, metadata, previews, download, search, filters and confirmed deletion | Test all supported formats, duplicates, oversized and spoofed files, cross-account access, rollback, restart persistence and browser integration |
| 7 · Extraction | PyMuPDF, PaddleOCR, OpenCV and python-docx with page provenance, tables and metadata | Compare digital, scanned, rotated, mixed and Hindi fixtures to manually verified text and page references |
| 8 · Classification and NER | TF-IDF and logistic regression for research papers, invoices, certificates, legal documents, reports, resumes and other. Extract people, organizations, locations, dates, money and keywords with NLP and rules. | Split by document family, report per-class precision, recall, macro F1, confusion matrix and entity span F1. Compare a transformer upgrade on the same split. |
| 9 · Indexing | Chunk with overlap and offsets, generate multilingual Sentence Transformer embeddings, persist versioned vectors | Check chunk boundaries, Hindi round trips, dimensions, repeat processing and index invalidation |
| 10 · Retrieval | Owner-filtered BM25 and pgvector search, rank fusion and Cross-Encoder reranking | Compare lexical, dense, hybrid and reranked Recall@k, MRR and latency on held-out English, Hindi and cross-language queries |
| 11 · Chat | Provider adapter, history, follow-up resolution, multi-document RAG, evidence validation, abstention and clickable source viewer | Test known answers, unsupported queries, malicious text, forged citations, deleted sources and absent API keys. Measure citation precision and page accuracy. |
| 12 · Analysis | Short and detailed summaries, points, findings, dates, entities and aligned document comparison | Check cited facts and compare identical, reordered, changed, added and missing sections |
| 13 · Graph and languages | Source-backed entity, event and concept relationships, graph exploration and language selection | Trace each edge to evidence, distinguish co-occurrence from explicit relationships and test bilingual queries and responses |
| 14 · Analytics and hardening | Recharts for counts, categories, job outcomes, timings and usage. Review access control, parser isolation, quotas and dependencies. | Reconcile charts with stored events per account. Run end-to-end, load, accessibility and privacy regression checks. |
| 15 · Release | Package frontend, API, workers and database. Document HTTPS, migrations, secret provisioning, model setup, backups, recovery and evaluation. | Reproduce on a clean machine, restore a backup and run acceptance flows with generation enabled and disabled |

## Persistence design

- Users own documents and conversations. Use unique normalized email addresses. Scope every repository operation to the authenticated user, including preview, graph and vector queries.
- Documents own pages, processing jobs and metadata. Uniquely identify pages by document and one-based page number. Index owner, status and creation time. Use opaque storage keys outside the public web root.
- Pages own chunks and entity mentions with source offsets. Link embeddings to chunks and model revisions. Select vector dimensions and similarity indexes with the embedding model. Keep keyword and vector indexes synchronized on reprocessing and deletion.
- Conversations own ordered messages. Store message evidence references to validated chunks with source version and locator. Recheck access on every citation open. Invalidate removed evidence.
- Persist graph edges with mention provenance. Audit logs record actor, action, target, time and outcome without raw document or chat content. Derive usage counts from scoped events.

## Correctness and security decisions

- Validate bytes, file type and size before storage. Bound decompression, page count, rendering memory and worker time. Retry jobs idempotently. Remove dependent files and indexes on deletion.
- Use PDF page numbers and identify a single image as page one. DOCX pagination depends on rendering. Cite sections or paragraphs unless a stable rendered preview establishes exact pages.
- Treat retrieved content as untrusted evidence. Separate it from instructions, restrict model capabilities, reject unknown citation IDs and abstain when support is insufficient. Never invent a document or page.
- Maintain a consented evaluation corpus with labeled pages, answerable and unanswerable questions, and English and Hindi coverage. Keep raw private documents outside source control. Record dataset splits, random seeds, model revisions, hardware, timings and failure examples for the final report.


## Work from inspection

- [x] Check extraction, classification by document family and page filtering.
- [x] Verify RAG and add collection summaries.
- [x] Verify graph traceability and language handling.
- [x] Replace session counters, add quotas, version history, privacy exports and administration.
- [x] Redesign all routes and test accessibility, isolation and load.
- [x] Package locally and exercise backup and restore without touching the live library.

## Local status by original phase

The gates above define the scope. See [verification](VERIFICATION.md) for the test environment, measurements and limits.

| Phase | Status | Evidence |
| --- | --- | --- |
| 1 | Complete locally | API and Vite startup, health and text analysis |
| 2 | Complete locally | Real routes in Edge at three widths and both themes |
| 3 | Complete locally | Contract, boundary, configuration and failure tests |
| 4 | Complete locally | Alembic round trip, transactions and vector queries |
| 5 | Complete locally | Account, session and ownership checks |
| 6 | Complete locally | Real uploads, previews, isolation and restart |
| 7 | Complete locally | Digital documents and scanned English and Hindi fixtures |
| 8 | Complete locally | Family split, transformer comparison and span evaluation |
| 9 | Complete locally | Multilingual index, invalidation and retry tests |
| 10 | Complete locally | Four retrieval modes and 12 labelled queries |
| 11 | Complete locally | Local Qwen answers, citation checks and abstention |
| 12 | Complete locally | Reports, comparison and collection history |
| 13 | Complete locally | Evidence navigation and bilingual graph tests |
| 14 | Complete locally | Analytics, isolation, privacy, concurrency and keyboard checks |
| 15 | Complete locally | Offline frontend install, temporary application profile, database outage and restoration, both generation modes. A separate clean Windows installation remains unverified. |
