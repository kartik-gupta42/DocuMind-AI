# Phase 9 · Page-aware vector indexing

> Historical milestone. For the latest Windows setup, model coverage and measurements see [the local runbook](LOCAL_RELEASE.md) and [verification](VERIFICATION.md).

## What runs

The application generates local vectors after OCR or digital extraction, classification and entity extraction. Each document has one reusable embed job. Its state is independent of extraction and analysis. The Search page still uses keyword matching. Semantic search, answer generation and RAG are out of scope.

The model is [intfloat/multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small/tree/614241f622f53c4eeff9890bdc4f31cfecc418b3), MIT, pinned to 614241f622f53c4eeff9890bdc4f31cfecc418b3. This release fits the existing 384-dimensional pgvector column and handles English and Hindi in the same vector space. The small CPU model has a compact storage footprint and a 512-token input limit. Larger models may improve retrieval but would use more memory and can require a dimension change. Compare them on a larger labeled collection before switching.

## Setup

This Windows installation already has the CPU runtime and model. For a new machine, complete the database, JWT, OCR and classifier installation in README and PHASE8. From backend in PowerShell run the following.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.lock
.\.venv\Scripts\python.exe -m app.ml.encoder
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic check
.\.venv\Scripts\python.exe -m app
```

The installer downloads approximately 493 MB from Hugging Face into %LOCALAPPDATA%\DocuMind-AI\models\multilingual-e5-small under the pinned revision. Each file is verified against SHA-256 before replacement. Rerun the installer to restore missing or invalid files. The server only loads verified files locally and never sends document text to a model service. The original milestone used Torch 2.10.0 and Transformers 5.5.4. The updated environment uses Torch 2.16.0, Sentence Transformers 5.7.0 and Transformers 5.27.1 with 64-bit Python 3.12. The checkpoint includes a legacy position_ids buffer that Transformers reports as unexpected. The model loads and produces verified 384-element outputs.

A GPU and an external API key are unnecessary. Tested on a Windows machine with 16 GB RAM. Allow several GB of free disk for PyTorch, the model, package downloads, originals and PostgreSQL. Each vector alone uses about 1.5 KiB before row and HNSW overhead. CPU load and memory use grow with batch size, text length and simultaneous OCR or NLP work. Reduce batch size for constrained machines. The first document incurs model startup time.

| Setting | Default | Scope |
| --- | --- | --- |
| DOCUMIND_CHUNK_SIZE | 320 | Target token ceiling, 32–480 |
| DOCUMIND_CHUNK_OVERLAP | 48 | Token overlap from zero to half the chunk size |
| DOCUMIND_EMBEDDING_BATCH_SIZE | 8 | CPU batch size, 1–32 |
| DOCUMIND_EMBEDDING_DIR | Local model directory above | Parent of the revision folder |
| DOCUMIND_EXTRACTION_WORKER | true | Enables all three consumers with a configured signing key |

Restart FastAPI after changing configuration. Batch size does not invalidate the index.

## Source preservation and recovery

Document ID and owner come through the page relationship. Page numbers are one-based. Sort chunks by page number then zero-based position. Offsets are Python Unicode character positions into immutable page text with an exclusive end. DOCX uses the Phase 7 logical body. The chunker uses tokenizer offsets and prefers section starts, sentence punctuation including Hindi danda, and newlines near the token limit. It falls back to token boundaries for long sentences. DOCX heading metadata and simple title patterns supply section context. A recognized boundary may suppress overlap. PDF heading inference and OCR reading order are best effort.

Blank pages generate no chunks. Identical slices on a page are stored once. Matching content on separate pages preserves both page references and shares encoding work within the document. The encoder uses passage: for source content and query: for diagnostic queries, L2 normalization and dimension checks. It rejects overlong passages before truncation.

Migration 0006 adds document_chunks.heading, embeddings.dimensions with a pgvector consistency check, processing_jobs.index_profile and a unique partial index on embed jobs. It limits the HNSW cosine index to the pinned model name and revision. The migration queues previously analyzed documents. Downgrade removes the job markers and added columns and restores the original index. Back up before migration and avoid downgrading a populated system with incompatible revisions.

GET /api/v1/documents/{document_id}/embeddings reports pages, chunks, matching vectors, model, revision, dimensions, attempts, status and safe errors. POST /api/v1/documents/{document_id}/embeddings/reprocess accepts JSON {} with the trusted Origin, session cookie and CSRF header. Both routes enforce owner access. Reprocessing checks the stored profile and vector counts. A current index returns 200 without new inference. Queued or running jobs return 202 without duplication. A failed or outdated index returns 202 after requeue. A document awaiting analysis returns 409.

The worker uses a transaction-scoped advisory lock, resumes interrupted jobs, reuses vectors for unchanged text under the same revision, and commits replacements atomically. Failure retains extracted pages and the previous index. The profile covers model identity, dimensions, chunk policy, heading metadata, page IDs, numbers and update timestamps. Use the ORM when changing pages so updated_at advances. Future model changes require new pinned file digests, a migration for a distinct revision-specific index, and reprocessing. A dimension change requires a compatible column migration.

The cosine repository filters owner, optional document ID, model and revision. Exact order is the default to avoid approximate post-filter losses. The approximate option provides HNSW-compatible ordering. PostgreSQL chooses the plan. There is no public similarity endpoint in Phase 9.

## Manual checks

1. Sign in, upload a multi-page PDF and open the details view. Wait for Document insights and the Vector index panel to finish.
2. Check the page count, number of chunks, active vector count, 384 dimensions and model revision. Blank pages should have no vector. Word files use a single logical section.
3. Reload and select Reprocess index. If the profile is current, counts and the job attempt number remain unchanged.
4. To exercise invalidation on a development database, change the chunk size to 256 in backend/.env, restart, open the document, and select Reprocess index on the outdated panel. Restore the setting and repeat to return to 320.
5. If the model is unavailable, restore it with the installer above and choose Retry embeddings. If analysis failed, retry that stage first.

Run `python -m pytest -qs tests/test_embeddings.py tests/test_document_restart.py` from backend using its virtual environment. The real PDF test needs the Phase 8 corpus. The three files are listed by ID and URL in [sources.json](backend/app/ml/sources.json). The tests use temporary PostgreSQL clusters, real Sentence Transformers inference and generated or public document files. The test queries are hand-written diagnostic probes, not an independent retrieval benchmark.


## Verified results

| Public source | Pages | Chunks | Normalized vectors |
| --- | ---: | ---: | ---: |
| Certificate1, pension withholding certificate | 4 | 25 | 25 |
| Legal2, public law | 1 | 2 | 2 |
| Invoice2c, vendor invoice form | 1 | 3 | 3 |

With three English queries and three Hindi queries, the closest chunk belonged to the expected PDF in 6 of 6 cases. Three separate English queries ranked their corresponding Hindi sentences first in 3 of 3 cases. Matched cosine scores were 0.9155, 0.9352 and 0.9342. The probes cover three topics with distinct vocabulary. No claim about general retrieval accuracy follows from these small checks.

The full run passed 101 backend and 42 desktop, tablet and mobile browser checks. A focused rerun passed all four embedding tests, including the index-compatible query option. The integration checks cover rollback on model failure, cross-user and document filtering, restart persistence, stale revision recovery, overlap, source offsets and repeated job requests. The live bilingual DOCX smoke check generated one vector and a second request preserved its attempt count.
