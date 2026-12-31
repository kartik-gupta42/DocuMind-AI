# DocuMind AI development plan

The original fifteen phases and their gates are retained below. See [the verification checklist](CHECKLIST.md) and [local runbook](LOCAL_RELEASE.md) for the current status. The notes following the tables describe the implementation at each milestone.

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

## Milestone history

Phase 4 uses PostgreSQL 18, pgvector and Alembic revision 0001. The database contains ten application tables. Upgrade, downgrade and re-upgrade run on an isolated cluster. Live verification uses a rollback-only transaction. The vector column currently uses 384 dimensions and cosine distance. Review the model choice before indexing.

Phase 5 adds revision 0002 for revocable sessions, Argon2id passwords, HttpOnly JWT cookies, account settings and protected profile and dashboard routes. Account tests run against isolated PostgreSQL. Phase 6 adds revision 0003, bounded multipart uploads, per-owner SHA-256 uniqueness and authenticated file access. Phase 7 adds revision 0004 with page methods and OCR scores. The PostgreSQL queue runs PyMuPDF, python-docx and English PaddleOCR locally. Ready now requires completed extraction. Word content is a logical section. Devanagari recognition was subsequently verified on one clear scanned fixture. Phase 8 adds migration 0005, independent analysis jobs, TF-IDF and logistic regression, spaCy, rules and page-linked keyword phrases. See [pilot limitations](PHASE8.md). The pilot split is stratified by label. The later family-grouped pilot and transformer comparison are in VERIFICATION.md. Independent evaluation remains open. Plan shared rate limits before multi-worker deployment.

Phase 9 adds migration 0006, pinned multilingual E5-small, durable indexing jobs and per-document status and reprocessing. See [indexing and evaluation](PHASE9.md). Language detection remains part of multilingual support.

Phase 10 adds revision 0007, BM25, semantic and hybrid retrieval with optional multilingual reranking. See [search evaluation](PHASE10.md) for the small bilingual diagnostic. Independent relevance judgments and load benchmarks remain open. Phase 11 adds persistent conversations and validated source citations in revision 0008. See [assistant guide](PHASE11.md).

Phase 12 adds migration 0009 and owner-scoped report generation. See the [report guide](PHASE12.md) for multilingual extraction, optional AI synthesis, comparison criteria and evaluation.

Phase 13 adds revision 0010, an owner-scoped PostgreSQL graph, Cytoscape explorer and bilingual evidence retrieval. See the [graph guide](PHASE13.md) for verification and remaining limitations.


Phase 14 adds per-account storage, category, processing and audit metrics, local administration, quotas, version grouping and privacy exports. The frontend now uses an original editorial design, responsive navigation and two themes.

Phase 15 adds source and compiled-client packaging, an offline backup and restoration tool and local verification. New evaluation work covers Hindi OCR, a family-separated classification split, frozen E5 comparisons and held-out retrieval timings. The [Windows acceptance procedure](PHASE15.md) tests a separate application profile, real temporary database outage and restore, and both generation modes. Phase 15 is complete for the requested local scope. All three checks passed in the [acceptance run](VERIFICATION.md). An independent clean Windows host is a distinct portability check and remains unverified. No deployment is part of this release.
