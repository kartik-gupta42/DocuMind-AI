# DocuMind AI

**Ask a question in English or Hindi. Open the page behind the answer.**

DocuMind AI is a B.Tech major project for searching and comparing PDFs, Word documents and scans on a local Windows machine.
It extracts text, indexes passages and uses retrieval-augmented generation (RAG) to answer questions from the selected documents.
Each supported answer links back to the source passage so the reader can check the evidence.

## Features

- Upload PDFs, DOCX files, PNGs and JPEGs to an account-specific library. Preview pages, track revisions and retry failed jobs.
- Extract digital text and tables, run OCR on scans, review predicted categories and inspect entities or redacted text exports.
- Search by keyword, meaning or both. Filter by document, file type or page and optionally rerank results.
- Ask follow-up questions across documents, revisit saved conversations and open page-level citations.
- Summarize documents, compare proposals side by side and export reports as PDFs.
- Explore entity relationships and their sources, monitor processing activity and manage local accounts.

## Technology

| Layer | Implementation |
| --- | --- |
| Interface | React.js, JavaScript, Vite, Tailwind CSS, Recharts, Cytoscape.js |
| API and storage | Python, FastAPI, SQLAlchemy, Alembic, PostgreSQL with pgvector, private local files |
| Extraction and NLP | PyMuPDF, python-docx, OpenCV, PaddleOCR, spaCy, scikit-learn |
| Retrieval | Sentence Transformers, multilingual E5-small embeddings, BM25, reciprocal rank fusion and optional mMARCO MiniLM cross-encoder |
| Generation | Qwen2.5-1.5B-Instruct through a local llama.cpp server |

## Application screenshots

In a synthetic field study, a reader asks how many water samples the team collected. The assistant finds **240 samples** and links to page 2, where the reader can check the count.

![DocuMind AI answering a question with the supporting passage from page 2](docs/screenshots/ai-assistant.png)

<details>
<summary><strong>From upload to evidence</strong></summary>

| Dashboard | Document library |
|:---:|:---:|
| ![Library activity and processing status](docs/screenshots/dashboard.png) | ![Four processed documents](docs/screenshots/documents.png) |

| Upload | Document preview |
|:---:|:---:|
| ![File upload and recent documents](docs/screenshots/upload.png) | ![Page two of the field study](docs/screenshots/document-details.png) |

| Page extraction | Semantic search |
|:---:|:---:|
| ![Digital PDF text with page provenance](docs/screenshots/extraction.png) | ![Water sample question scoped to the field study](docs/screenshots/semantic-search.png) |

| Summarization | Comparison |
|:---:|:---:|
| ![Cited summary of the original proposal](docs/screenshots/summaries.png) | ![Storage changes from 12 GB to 16 GB](docs/screenshots/document-comparison.png) |

| Knowledge graph | Analytics |
|:---:|:---:|
| ![Employment relationship with document evidence](docs/screenshots/knowledge-graph.png) | ![Usage, storage and processing outcomes](docs/screenshots/analytics.png) |

</details>

<details>
<summary><strong>Access, preferences and administration</strong></summary>

| Welcome | Guest workspace |
|:---:|:---:|
| ![Product introduction](docs/screenshots/welcome.png) | ![Signed-out workspace](docs/screenshots/guest.png) |

| Login | Registration |
|:---:|:---:|
| ![Sign in to the workspace](docs/screenshots/login.png) | ![Create a local account](docs/screenshots/registration.png) |

| Profile | Settings |
|:---:|:---:|
| ![Profile controls with contact details masked](docs/screenshots/profile.png) | ![Appearance and service preferences](docs/screenshots/settings.png) |

| Text inspector | Administration |
|:---:|:---:|
| ![English and Hindi text statistics](docs/screenshots/text-inspector.png) | ![Account access controls with email addresses masked](docs/screenshots/admin.png) |

</details>

All captures use the running application with disposable accounts and synthetic documents. Contact fields are masked. Open an image to view it at full size.

## How it works

```mermaid
flowchart TD
    A[Private upload] --> B[Validate and store original]
    B --> C[Extract text or run OCR]
    C --> D[Pages and source offsets]
    D --> E[Classification and entities]
    E --> F[Knowledge graph]
    D --> G[Page-aware chunks]
    G --> H[BM25 and pgvector indexes]
    Q[User question] --> I[Owner-scoped retrieval]
    H --> I
    I --> J[Rank fusion and optional reranking]
    J --> K[Evidence selection]
    F --> K
    K --> L[Local Qwen and citation checks]
    L --> M[Answer with sources or insufficient evidence]
```

See the [architecture](ARCHITECTURE.md) for worker isolation, access controls and citation validation.

## Run on Windows

Use 64-bit Python 3.12, Node.js with npm, PostgreSQL 18 and the matching pgvector extension. Start PostgreSQL on loopback. The browser suite also needs Microsoft Edge.

### Install dependencies

Run these PowerShell commands from the repository root.

```powershell
py -3.12 -m venv backend\.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.lock
npm.cmd ci --prefix frontend
```

### Configure the database and environment

On a **new installation only**, run provisioning and key generation once. Provisioning prompts privately for the PostgreSQL administrator password. Skip provisioning and key generation if already configured. Apply pending migrations before starting the API.

```powershell
cd backend
.\.venv\Scripts\python.exe -m app.db.provision
.\.venv\Scripts\python.exe -m app.core.init_auth
.\.venv\Scripts\python.exe -m alembic upgrade head
```

The setup stores database credentials and the signing key in private Windows profile files. Copy **only needed overrides** from [backend/.env.example](backend/.env.example) into `backend/.env`. Keep secrets, uploaded files and model weights out of Git. The local Qwen launcher sets the model and endpoint without a hosted API key.

### Install local models

From `backend`, download the OCR, embedding and reranking models once.

```powershell
.\.venv\Scripts\python.exe -m app.extraction.models
.\.venv\Scripts\python.exe -m app.ml.encoder
.\.venv\Scripts\python.exe -m app.ml.reranker
```

Follow the [classifier training guide](PHASE8.md) for automatic categories and the [Qwen setup](PHASE11.md) for the required llama.cpp runtime and GGUF model. See the [Windows runbook](LOCAL_RELEASE.md) for storage, model locations and recovery.

### Start the application

Open three PowerShell terminals at the repository root.

| Terminal | Commands |
| --- | --- |
| Local model | `cd backend` then `.\local-chat.ps1 model` |
| FastAPI | `cd backend` then `.\local-chat.ps1 api` |
| React | `cd frontend` then `npm.cmd run dev` |

Open [DocuMind AI](http://127.0.0.1:5173/login), [API documentation](http://127.0.0.1:8000/api/docs) or [database readiness](http://127.0.0.1:8000/api/v1/health/database). For extraction and search without generation, leave provider credentials unset and run `.\.venv\Scripts\python.exe -m app` from `backend` instead of the two model-enabled commands.

## Testing

Run from the repository root with PostgreSQL tools available. Build the frontend before the isolated Playwright suite. Start the local model for live answer checks.

```powershell
npm.cmd run lint --prefix frontend
npm.cmd run build --prefix frontend
cd backend
.\.venv\Scripts\python.exe -m pytest -q
.\local-chat.ps1 browser
```

The [development plan](PROJECT_PLAN.md) and [phase checklist](CHECKLIST.md) track implementation. The [audit](AUDIT.md) covers model-dependent tests and public fixtures. The [verification record](VERIFICATION.md) and [release guide](PHASE15.md) describe the Windows acceptance checks.

## Known limitations

- This is a local application. Models require separate downloads and CPU inference can take time.
- Scan quality affects OCR, especially for mixed scripts. DOCX references follow logical content rather than printed pagination.
- Low-confidence classifications need review. Check generated claims and possible contradictions against the linked passages.

## Author

[@kartik-gupta42](https://github.com/kartik-gupta42) · [DocuMind AI repository](https://github.com/kartik-gupta42/DocuMind-AI)
