# Phase 10 · Search and source pages

> Historical milestone. For the latest Windows setup, model coverage and measurements see [the local runbook](LOCAL_RELEASE.md) and [verification](VERIFICATION.md).

## Run on Windows

Start with the PostgreSQL, auth, extraction and model setup in [README](README.md), [Phase 8](PHASE8.md) and [Phase 9](PHASE9.md). For a Phase 9 upgrade, stop the previous API before migrating. The migration holds a table lock while backfilling, so schedule downtime for large libraries. From the project root in PowerShell run the following.

```powershell
cd backend
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -r requirements-dev.lock
& $py -m alembic upgrade head
& $py -m alembic check
& $py -m app.ml.encoder
& $py -m app.ml.reranker
& $py -m app
```

The reranker command is optional. Both model installers verify pinned files and reuse cached downloads. The extra model needs about 500 MB of disk plus runtime memory. Both run locally on CPU, load on first use and are cached per process. A cold request can take longer. No external inference key is needed. In a second terminal run `cd frontend` and `npm.cmd run dev`.

1. Sign in, upload a PDF with a distinctive phrase on page 2 and wait for Vector index to show Ready.
2. Open [Search](http://127.0.0.1:5173/search) or press Ctrl+K. Choose Keyword and surround the phrase with double quotes. Check the highlighted words and follow the page link.
3. Try an English paraphrase or Hindi translation in Semantic, then Hybrid. Select a specific file to limit the search. Turn on Rerank results and submit again to see the pair score.
4. Check that an absent quoted phrase yields an empty state. Switching accounts should remove access to the source. Word files have one logical section.

## API

Send JSON to `POST /api/v1/search` with the signed-in HttpOnly session cookie, an allowed Origin and `X-DocuMind-CSRF: 1`. The React client sets the header. The server obtains ownership from the session. All options except query are optional.

```json
{
  "query": "vendor invoice",
  "document_id": null,
  "page_number": null,
  "file_type": "pdf",
  "offset": 0,
  "mode": "hybrid",
  "top_k": 8,
  "min_similarity": 0.72,
  "rerank": false
}
```

Use 1–32 words within 500 characters. Supply a document UUID to restrict the library. Modes are semantic, keyword and hybrid. The similarity cutoff applies only to dense candidates. A lexical match can still rank in hybrid. Enclose the entire query in straight double quotes to require a normalized phrase in any mode. Matching is within a chunk, permits ordinary spacing and commas, and preserves sentence boundaries.

The optional file_type accepts pdf, docx, jpg, jpeg or png. Filtering by owner, file, format and source page occurs before ranking. An inaccessible document returns 404. An authorized file of a different format returns no hits. Page numbers start at one and refer to the source, independent of result pagination.

Use top_k (1–20) for the response size and offset (0–199) for the number of ranked hits to skip. Start at zero, then increment by the number of returned hits while has_more is true. React requests five at a time. Ranking draws from at most DOCUMIND_SEARCH_CANDIDATES per method (40 by default, maximum 100). It is a bounded retrieval window, not an exhaustive count. The leading reranking window is scored before slicing overlapping pages. Later results retain the retrieval order. Requests recompute the ranking, so indexing or model changes between requests can shift results.

Expand **Why this result?** to inspect matching tokens, normalized phrase evidence, contributor ranks and reranking participation. The explanation describes the retrieval process and makes no claim about factual correctness.

Responses include offset, has_more, requested mode, effective_mode, reranked, warnings, pending document count, highlight terms and results. Each hit has document_id, filename, page_number, chunk_id, chunk_text, heading, position, offsets, citation, method and final rank. Nullable fields expose cosine, bm25, semantic_rank, keyword_rank, rrf and rerank_score. The method describes which lists contributed to each hit. Scores are ranking signals, never confidence percentages. Link to `/documents/{document_id}?page={page_number}`.

No matches returns 200 with an empty list. Authentication failure returns 401, invalid origin or CSRF 403, missing or unowned document 404, invalid inputs 422 and rate or concurrency limits 429. Semantic-only requests return 503 if E5 is unavailable. Hybrid then falls back to keyword with a warning. A missing reranker preserves the original ranking and returns a warning. Search runs over stored chunks, so a new file that failed indexing may need reprocessing before either mode can find it.

## Index and ranking

- Migration 0007 adds term_counts (JSONB with a GIN index), token_count and lexemes to document_chunks. It backfills in batches of 256. ORM inserts and updates use the same Unicode tokenizer. Replacing or deleting chunks also replaces or deletes their postings. Downgrade removes just these additions. No vector regeneration is needed.
- Keyword retrieval uses SQL BM25 with positive Robertson IDF, k1 = 1.2 and b = 0.75. Each chunk counts as one item. Frequency and length statistics use only the authorized ready corpus, narrowed by document when requested. The JSONB keys support indexed term membership. Normalization uses NFC, case folding and Unicode marks including Devanagari. Common words are omitted from ordinary mixed queries. Quoted and all-stop-word queries retain them. A contiguous phrase multiplies the sorting score by 1.5. The API returns raw BM25.
- [Multilingual E5-small](https://huggingface.co/intfloat/multilingual-e5-small) uses the Phase 9 pinned revision and normalized 384-dimensional vectors. Query encoding uses the query prefix. PostgreSQL computes exact cosine distance over compatible owner-scoped rows to avoid approximate-index filtering losses.
- Hybrid merges by chunk ID and sums 1 / (60 + one-based rank) for each contributing list. Unique hits remain eligible. The optional [mMARCO MiniLM Cross-Encoder](https://huggingface.co/cross-encoder/mmarco-mMiniLMv2-L12-H384-v1) at revision 1427fd652930e4ba29e8149678df786c240d8825 scores query and passage together. Only the leading window is reordered. Longer pairs may be truncated by the model.
- The API admits three simultaneous searches per process alongside existing request limits. Search logs omit queries and passages. Exact dense ranking and BM25 corpus aggregates scale with authorized corpus size. Benchmark larger libraries and configure shared rate limits before multi-worker deployment.

| Environment setting | Default | Range |
| --- | ---: | --- |
| DOCUMIND_SEARCH_TOP_K | 8 | 1–20 |
| DOCUMIND_SEARCH_MIN_SIMILARITY | 0.72 | −1 to 1 |
| DOCUMIND_SEARCH_CANDIDATES | 40 per list | 20–100 |
| DOCUMIND_SEARCH_RRF_K | 60 | 1–1000 |
| DOCUMIND_SEARCH_RERANK_COUNT | 12 | 1–32 |

Set DOCUMIND_RERANKER_DIR to change the private cache root. Restart the server after configuration changes.

## Reproduce the evaluation

From backend with the development dependencies, earlier pipeline models, E5, reranker and PostgreSQL 18 with pgvector installed, run the following with the default search settings.

```powershell
& $py -m app.ml.corpus
& $py -m pytest tests/evaluate_search.py -qs
```

The first command verifies the [source manifest](backend/app/ml/sources.json) and needs network access for uncached sources. See [dataset notes](PHASE8.md) for usage restrictions. The second uses an isolated PostgreSQL cluster, uploads the first one or two pages of six English PDFs, processes them and executes the API for [six English and six Hindi queries](backend/tests/data/search.json). It writes [per-query rankings](backend/phase10-evaluation.json). To expand the set, list cached PDF stems under documents and supply query and relevant stem lists under queries. The evaluator refuses degraded runs.

Deduplicate the top 20 chunks by document in first-hit order. Average binary relevance metrics over queries. Reciprocal rank is zero if the relevant document is absent from that window. Precision uses a fixed denominator of three even for fewer results.

| Mode | Precision@3 | Recall@3 | MRR | NDCG@3 |
| --- | ---: | ---: | ---: | ---: |
| Semantic | 0.333 | 1.000 | 0.958 | 0.969 |
| Keyword | 0.167 | 0.500 | 0.500 | 0.500 |
| Hybrid | 0.333 | 1.000 | 0.958 | 0.969 |
| Hybrid with reranking | 0.333 | 1.000 | 1.000 | 1.000 |

These are diagnostic results with one manually assigned positive per query, so maximum Precision@3 is 0.333. The Hindi queries test cross-language retrieval over English text. The corpus is small, relevance is incomplete and no independent reviewers assessed the labels. Use a broader independently judged set before tuning thresholds or generalizing these numbers.
