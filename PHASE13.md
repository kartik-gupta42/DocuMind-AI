# Phase 13 · Knowledge graph and multilingual retrieval

> Historical milestone. For the latest Windows setup, model coverage and measurements see [the local runbook](LOCAL_RELEASE.md) and [verification](VERIFICATION.md).

## Run locally

Use the existing Phase 12 environment, PostgreSQL, embeddings, and local model setup. The only new frontend dependency is Cytoscape.js. From the project root, install dependencies in frontend with `npm ci` on a new checkout. Stop the API before the first migration.

```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic check
.\.venv\Scripts\python.exe -m app.services.graph_index
```

The last command rebuilds each ready document from its stored pages and extracted entities in a separate transaction. It does not upload content, regenerate embeddings or call a provider. Output includes aggregate counts only. New documents are indexed after analysis automatically. Rebuild after improving the vocabulary or after a logged indexing failure. A savepoint isolates indexing errors from successful text extraction and analysis.

Start `.\local-chat.ps1 model` and `.\local-chat.ps1 api` in separate backend terminals. Run `npm run dev -- --host 127.0.0.1` in frontend. Open [Knowledge graph](http://127.0.0.1:5173/graph) after signing in. Graph browsing works independently of the model. The chat endpoint retains its Phase 11 provider configuration requirement.

## Evidence and storage

Migration 0010 adds three PostgreSQL tables in the existing documind schema.

| Table | Data and constraints |
|---|---|
| graph_entities | Owner, kind, display name and normalized name. Unique per owner, kind and normalized name. |
| graph_mentions | Original text and half-open Unicode character offsets on a document page. Composite owner and entity key. |
| graph_relationships | Typed directed edge, owner, subject, object, page and evidence offsets. An empty subject means the source document itself. Incoming and outgoing indexes support traversal. |

Pages supply the document ID and page number. The API joins the current owner’s ready documents and entities and reads the original page substring. Removing a document cascades through page records. Unreferenced entities are pruned. A per-owner transaction lock serializes index builds. Rebuilding can change occurrence IDs.

The analyzer uses existing NER spans, explicit typed fields and a controlled bilingual vocabulary. It keeps dates, people, organizations, places, research topics, algorithms, technologies, datasets, projects, products and other extracted terms. It skips email and phone labels. NFC normalization, whitespace folding, case folding and typed aliases resolve variants such as AI and Artificial Intelligence, or NLP and प्राकृतिक भाषा प्रसंस्करण. Original page text stays intact. Similar spellings alone never trigger a fuzzy merge. Homonyms within one type and ambiguous abbreviations can still be confused.

MENTIONS indicates a text occurrence. WORKS_FOR, LOCATED_IN, USES and RELATED_TO require specific affirmative sentence patterns. Co-occurrence alone cannot establish these relationships. Narrow patterns miss paraphrases and complex sentences. Review the quote before relying on any claim. Graph edges describe what the document says and do not independently verify it.

## Explore and verify

1. Upload a PDF or DOCX with explicit relationships and wait for analysis. Search for an entity or select a type. Click a node or use the selection list. Drag to pan, zoom and fit the graph. Rectangles represent documents. Teal edges mark explicit relationships.
2. Choose **Expand related entities** to focus on a node. Select a neighbor in the evidence panel. Open a filename and page link and compare the quotation with the extracted text. DOCX uses logical pages from extraction.
3. Change graph controls to हिन्दी. Entity names, type codes and quotations preserve their source or canonical form. Chat has its own response language setting. Test “Which documents mention AI?” or “समान एल्गोरिदम का उपयोग कौन करता है?” against suitable documents.
4. For shared algorithms, use two papers categorized as Research Paper with explicit use statements. Ask “Which research papers use the same algorithm?” Scope the question to one paper and check for insufficient evidence.

Authenticated `GET /api/v1/graph` accepts q (120 characters), kind, document_id, entity_id and offset. Entity focus overrides text and type filters. A page contains up to 60 seed entities plus linked neighbors and up to 300 evidence records. The response includes nodes, edges, grouped evidence, kinds, pending jobs, more and truncated. Reduce the scope when truncated. Unowned document and entity lookups return 404.

Chat uses the existing conversation messages endpoint. Recognized graph questions retrieve owner-filtered facts with quotes contained in indexed document chunks. Direct answers use bilingual templates, limited to 24 cited links from up to 1,000 candidate records. Explanation requests pass graph evidence to the existing RAG prompt and citation checks. Other questions use the existing multilingual E5 search and reranking. Model output and mixed-language intent recognition can vary. Hindi digital text and English OCR are separate capabilities. Hindi scanned OCR remains unverified.

## Reproduce checks

Run from backend with the local model running and frontend built via `npm run build`.

```powershell
$env:DOCUMIND_LLM_LOCAL='true'
$env:DOCUMIND_LLM_BASE_URL='http://127.0.0.1:18411/v1'
$env:DOCUMIND_LLM_MODEL='Qwen2.5-1.5B-Instruct'
$env:DOCUMIND_LLM_TEMPERATURE='0'
$env:DOCUMIND_TEST_LLM='1'
.\.venv\Scripts\python.exe -m pytest -q tests/test_graph.py tests/test_postgres.py
$env:DOCUMIND_BROWSER_FILTER='graph'
.\local-chat.ps1 browser
```

Tests use temporary PostgreSQL databases and real uploads of controlled PDF and DOCX fixtures. The two-page PDF has six manually specified positive links, all on page 2. Eight separate negative examples exercise conditional, negated, interrogative and co-occurrence cases. The bilingual test sets the paper category explicitly to isolate retrieval from classifier accuracy. This diagnostic cannot establish general precision, recall or Hindi OCR accuracy.

## Local verification record

The PDF graph matched all six expected explicit links and page numbers exactly. No relationship was emitted for the eight negative inputs. The bilingual DOCX and PDF produced a shared algorithm answer with both document citations. Qwen2.5-1.5B-Instruct returned a cited explanation for the employment relationship on page 2.

The full backend run had 116 passes, one graph test exceeding the configured chat budget and one registration HTTP 503 during JPG test setup. The two independent graph scenarios now run under separate accounts. A subsequent run of test_documents.py, test_graph.py and test_postgres.py passed all 18 cases including both affected tests. The registration issue did not recur and its cause remains undetermined. The full browser run passed 51 checks. After adjusting test server shutdown, the six graph browser checks passed again across desktop, tablet and mobile. No production rate limits were changed.
