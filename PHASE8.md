# Phase 8 · Document classification and entities

> Historical milestone. For the latest Windows setup, model coverage and measurements see [the local runbook](LOCAL_RELEASE.md) and [verification](VERIFICATION.md).

## What the app does

Revision 0005 adds classification_confidence, model_version and category_override to documents. The model decision remains in category. A correction applies to one owner's document and can be cleared. A ready extraction enqueues a separate understand job in the same transaction. A PostgreSQL advisory lock lets one consumer run each stage and recover interrupted jobs. Analysis writes all results together. Failure keeps the original and page text. Resolve the underlying model or resource error and select Retry analysis.

The API under /api/v1/documents/{document_id} exposes these owner-only operations.

| Method | Suffix | Behavior |
| --- | --- | --- |
| GET | /understanding | Job status, category, score, version, override, permitted labels and source spans |
| PATCH | /category | JSON with category set to an allowed label or null to clear |
| POST | /understanding/retry | JSON {}. Returns 202 for a failed job |

Send the same session cookie, trusted Origin and X-DocuMind-CSRF header as for document uploads. Document status ready still means text extraction succeeded. The independent understanding status progresses from pending to running and then completed or failed.

## Run locally

Use the configured PostgreSQL and backend virtual environment from [README](README.md). From backend on Windows run the following for a new installation. The current development machine already has the model.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.lock
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.ml.corpus
.\.venv\Scripts\python.exe -m app.ml.train .cache/phase8/pilot.jsonl
.\.venv\Scripts\python.exe -m app.ml.evaluate_ner tests/data/ner.jsonl
.\.venv\Scripts\python.exe -m app
```

Use npm run dev in frontend. Upload a document, open it, wait for Document insights, then click a term to see the extracted page. Change the category and reload to verify persistence. Selecting Use model decision clears the override. To repeat automated checks, run the README backend and browser suites after preparing the corpus. The corpus-dependent tests skip when the local corpus is absent.

The locked dependencies install scikit-learn 1.8.0, spaCy 3.8.21 and the [English spaCy pipeline 3.8.0](https://github.com/explosion/spacy-models/releases/tag/en_core_web_sm-3.8.0) under its MIT license. CPU inference uses local files. No uploaded document goes to a model provider. The default artifact is %LOCALAPPDATA%\DocuMind-AI\models\classifier.json. DOCUMIND_CLASSIFIER_PATH selects a different file. Keep the artifact private since its feature vocabulary can retain words from training data.

## Provide labeled examples

Create a UTF-8 JSONL file outside source control. Each line must contain a unique string id, a label from the table below and text extracted from one real document. Use at least three independent documents for every class. Prefer many issuers and layouts. Keep all pages in one record, remove duplicate and near-duplicate forms, exclude sensitive data and confirm training rights. Every source should have its own provenance and usage terms. No account data or corrections are collected by the training command.

Run `python -m app.ml.train C:/private/documents.jsonl --output C:/private/new-model.json` with the virtual environment active. Inspect the printed report before switching DOCUMIND_CLASSIFIER_PATH. Restart the API and upload a new file. Existing predictions retain their recorded version. No automatic retraining occurs.

The trainer rejects missing categories, duplicate IDs, empty or duplicate text. It splits each category with seed 42 and a 25% holdout rounded up per category. The TF-IDF vocabulary, document frequencies and class-balanced logistic regression are fitted only on training rows. The JSON artifact stores the vocabulary, IDF, classes, coefficients and intercepts. The trainer reloads it and checks probability parity before replacing the target. A hash of the artifact identifies the version. Input is capped at 60,000 characters for classification. The top probability is uncalibrated. Below DOCUMIND_CLASSIFICATION_THRESHOLD (default 0.45), the decision is Needs Review. Missing model or no vocabulary overlap gives Needs Review without a score.

## Pilot data and license notes

The [source manifest](backend/app/ml/sources.json) identifies the 51 PDF URLs, IDs and SHA-256 digests. The [builder](backend/app/ml/corpus.py) reads up to four pages per PDF with PyMuPDF. It removes initial lines and some contact patterns from resumes. This filtering does not guarantee anonymity. PDFs and JSONL stay in the ignored backend/.cache/phase8 directory. A changed digest stops the build for review. The pilot is for local evaluation. No unified redistribution license covers these sources.

| Label | Total | Held out | Origin and terms |
| --- | ---: | ---: | --- |
| Research Paper | 10 | 3 | PLOS ONE research articles, [CC BY](https://journals.plos.org/plosone/s/licenses-and-copyright). Manifest links identify original authors and articles. |
| Invoice | 4 | 1 | Official blank customs or payment forms from [Canada](https://www.cbsa-asfc.gc.ca/publications/forms-formulaires/ci1.pdf), Connecticut, Minnesota and Montana. Government of Canada and individual state terms apply. No open redistribution license verified. |
| Certificate | 8 | 2 | IRS W-4 and W-8 withholding or status certificate forms |
| Legal Document | 8 | 2 | U.S. public laws from GovInfo, 117th Congress |
| Resume | 7 | 2 | Public resume repositories identified as MIT on GitHub. Authors or handles are harshibar, ashish1294, dickwyn, edunham, TomerAberbach, jishanshaikh4 and sb2nov. Manifest links pin the commits. Check original notices and third-party template terms before reuse. |
| Report | 6 | 2 | IRS data books, progress report and projections |
| Other | 8 | 2 | IRS taxpayer guidance publications |

See [U.S. federal government copyright guidance](https://www.usa.gov/government-copyright/) for the federal sources and exceptions. Do not assume all government-hosted material is free to republish. Use your own cleared corpus for deployment.

## Pilot results and limitations

See [evaluation JSON](backend/phase8-evaluation.json) for the exact split, confusion matrix (true rows, predicted columns), scores and model version. The 37 training documents and 14 holdout documents yielded 14 correct top labels, with accuracy and macro precision, recall and F1 of 1.00 before abstention. At the configured cutoff the system accepted 13 and referred the sole test invoice to review. The test examines known document families. Different years of IRS publications and similar forms appear on both sides. Shared publishers and boilerplate can dominate predictions. These results cannot establish accuracy on new issuers, degree certificates, commercial invoices, out-of-domain text or OCR noise. Broader independent, issuer-separated evaluation is needed.

The four end-to-end tests upload original held-out PDFs through FastAPI. Runtime extraction uses the uploaded pages rather than the preprocessing used for the pilot excerpts. The measured results were Research Paper 54.96%, Invoice referred to review 33.94%, Certificate 63.86%, Resume 48.44%.

## Named entities and keywords

English spaCy identifies people, organizations, locations, dates and money. Rules prioritize explicit email, phone, numeric date and currency spans. No per-entity score is supplied by these paths, so confidence stays null. Deduplication keeps the first normalized mention per label per page. Entities reference document_pages, which link to the owner-scoped document. Offsets are zero-based Unicode code point positions with an exclusive end. Keywords use up to three adjacent adjectives or nouns, frequency, phrase length and stop-word filtering. The highest-ranked fifteen terms link to their first occurrence. English POS tagging and recognition may miss specialized or multilingual terminology. Long pages are split into blocks and cross-block names may be missed.

The [public NER fixture](backend/tests/data/ner.jsonl) contains seven synthetic texts with 17 annotated mentions. The names, places and organizations are fictional. The email uses example.org and the phone number is fictional. Each UTF-8 line is an object with a string source ID, text and an entities array. Each annotation has a label, inclusive start and exclusive end in Unicode code points. The evaluator checks exact labels and boundaries, excluding keywords. Run `python -m app.ml.evaluate_ner tests/data/ner.jsonl` from the backend directory.

The synthetic fixture produced 14 true positives, 3 false positives and 3 false negatives. Precision, recall and F1 were each 82.35%. This is a regression check with a small fixed input. It does not measure generalization to real documents.

The historical result on seven document excerpts was 14 true positives, 1 false positive and 3 false negatives (93.33% precision, 82.35% recall and 87.50% F1). Those excerpts contain contact information and are excluded from publication. The public fixture cannot reproduce that historical result.
