# Document chunking and embeddings · Module 10

## Objective and limits

Prepare reviewed passages for future retrieval without losing their source, syllabus, unit or topic. A chunk is a small part of a reviewed page. An embedding is a numerical representation of the passage. The indexing worker writes both to PostgreSQL. Students cannot query the index in this module.

The AIML drafts have no approved pages. The demonstration uses synthetic text. Never substitute a generated passage for an official record.

## Design

```mermaid
flowchart LR
    A[Reviewed effective text] --> B[Admin selects ranges and scope]
    B --> C[Validate source and queue plan]
    C --> D[Worker claims lease]
    D --> E[Split each selection]
    E --> F[Local multilingual E5]
    F --> G[Recheck scope and source]
    G --> H[Commit chunks, vectors and usage together]
```

**Selection.** An admin reads the reviewed page's `effective_text` and the syllabus publication preview. The admin supplies the revision, preview token and ordered page ranges. An entire PDF may include multiple subjects. The worker only sees selected text. Each section has a mandatory unit and optional topic. PostgreSQL checks the unit's syllabus, the topic's parent and bounds. A human checks whether the wording belongs to the selected topic.

**Eligibility.** The document must have an approved decision, evidence reference and an approver who still holds a staff role. A syllabus can be indexed while its linked, structurally complete outline is in draft. Notes and exams need the approved, effective published syllabus scope recorded at review. Each exam selection must match an approved question and its unit mapping. Indexing never publishes content.

**Splitting.** [The splitter](../backend/app/indexing/chunks.py) measures the actual passage tokenizer output including the prefix and special tokens. It targets 384 tokens per chunk with an absolute ceiling of 512 tokens and 3,000 characters. A chunk stays inside a single selection on one page. The splitter prefers paragraph boundaries, then sentence endings including Hindi punctuation, then whitespace. Long uninterrupted text uses a character boundary. Neighboring chunks can repeat up to about 40 tokens of whole words for context. The splitter makes progress on every iteration and rejects unsafe inputs instead of silently truncating them. It does not interpret formulas or diagrams.

**Citations.** Addresses use document revision, syllabus version, page, unit and optional topic. Page numbers begin at 1. Section numbers, chunk ordinals and Unicode code-point offsets begin at 0. The end offset is exclusive. For each saved row, `effective_text[start_char:end_char]` must equal the stored body. PostgreSQL reconstructs the body from the reviewed page and checks that the returned spans cover every selection in order without gaps. Overlap is allowed only inside the same selection.

## Model choice

The pilot uses the [multilingual E5 Small model](https://huggingface.co/intfloat/multilingual-e5-small) through a [pinned INT8 ONNX conversion](https://huggingface.co/Xenova/multilingual-e5-small/tree/761b726dd34fb83930e26aab4e9ac3899aa1fa78). The source model card lists the MIT license. Record attribution and review the exact model distribution and runtime licenses before redistribution.

| Choice | Reason for the pilot | Tradeoff |
| --- | --- | --- |
| Local INT8 multilingual E5 Small | CPU inference, multilingual tokenizer, approximately 135 MB for the two files and no hosted inference key | Quantization can affect results. Startup and encoding use local resources. |
| Full precision model | Useful comparison for a labeled evaluation later | Larger download and memory requirement |
| Hosted embedding service | Could reduce local compute requirements | Requires a separate decision on source permissions, pricing, retention and availability |

[The adapter](../backend/app/indexing/encoder.py) uses [ONNX Runtime](https://onnxruntime.ai/docs/api/python/api_summary.html) and the [Hugging Face tokenizer](https://huggingface.co/docs/tokenizers/). It prefixes passages with `passage: ` and queries with `query: `, pools only unpadded tokens, then L2-normalizes the result. Both paths return 384 values. Always match provider, model name, artifact revision, preprocessing and dimensions. Equal vector lengths alone do not imply compatibility.

The worker uses batches of up to four with two CPU threads for ONNX operators. A new interpreter loads the model for each job. It receives selected text through stdin. The approved files are verified before loading. No hosted model call is made during indexing. The installer contacts Hugging Face to download public files. The database stores the selected academic text and vectors in Supabase. The successful usage entry records input tokens, elapsed inference time and zero external model API charges. Compute, bandwidth and storage can still have costs. Failed or stale jobs have state and error codes rather than a successful usage entry.

## Installation and manual checks

Use the [locked Windows setup](../README.md#run-locally-on-windows) with Python 3.14. The current checkout has the model installed. To reproduce a fresh checkout, start at the project root in PowerShell.

```powershell
Push-Location backend
..\.tools\bin\uv.exe sync --locked --no-build --link-mode copy
.\.venv\Scripts\python.exe -m app.indexing.assets --install
.\.venv\Scripts\python.exe -m app.indexing.assets
.\.venv\Scripts\python.exe -m pytest -q tests/test_indexing.py tests/test_schema.py
.\.venv\Scripts\python.exe -m alembic upgrade 0007_review:0008_indexing --sql
Pop-Location
```

The [asset installer](../backend/app/indexing/assets.py) verifies both file sizes and SHA-256 digests. It stores the tokenizer and ONNX weights under the ignored `.tools/embeddings/<commit>` directory. Omit `--install` for an offline check. Offline tests that need real weights skip if the assets are missing. CI installs them first. The development migration verifier expects the model to be present before running its rollback checks.

Optional process variables are `SCHOLAR_EMBEDDING_DIR` for the model folder and `SCHOLAR_EMBEDDING_MODEL` for the registered name. The current adapter supports `Xenova/multilingual-e5-small`. An unknown name fails closed. A different model requires a reviewed adapter, matching database registration, new model revision and a deliberate reindex. No cloud embedding key or new database credential is needed.

| Action from the repository root | Effect |
| --- | --- |
| `.\scripts\supabase-dev.ps1 -Action IndexCheck` | Verify the existing worker login and run synthetic local inference without claiming any job. |
| `.\scripts\supabase-dev.ps1 -Action VerifyIndex` | Run the targeted development fixture against real PostgreSQL and pgvector. Roll back database records. No Storage call. |
| `.\scripts\supabase-dev.ps1 -Action IndexOnce` | Process one eligible queued job, or print `idle`. This can write persistent results. |
| `.\scripts\supabase-dev.ps1 -Action IndexWorker` | Run the polling process in its own terminal. Stop with Ctrl+C. |

For a manual access check run `.\scripts\supabase-dev.ps1 -Action Serve` and open [Swagger UI](http://127.0.0.1:8000/docs). GET `/v1/admin/index-jobs` requires authentication. Expect 401 without a session and 403 for a reviewer or student. Use the [API contract](API_DOCUMENTATION.md#academic-indexing) with an authorized admin and permitted source. Confirm exact offsets against the original reviewed page. The current pilot has no permanent admin or approved source. Use the rollback fixture to exercise the complete workflow without adding either.

## Reindexing and failures

- One ingestion job represents a document revision and syllabus pair. An identical request returns the existing job. The generation UUID identifies one attempt to build that selection. A failed or completed job can be replaced by supplying the current generation and all requested sections.
- A claim reserves the job for ten minutes. Input and model identity are checked before inference. The model subprocess has a five-minute timeout. Transient worker errors and timeouts retry after 30 and 60 seconds. A generation allows up to three attempts. Superseded attempts cannot save.
- A plan permits up to 500 selections, 300,000 selected characters, 512 chunks and 160,000 input tokens. These are pilot resource limits. For `input_limit`, reduce the complete requested scope or revisit the source organization. A replacement is a complete rebuild of the scope, so sending a subset can supersede other selections.
- For `source_changed`, compare review and publication state, reviewer authority, syllabus, topic and page text. For `model_mismatch`, check the exact registered model, generation and verified asset directory. For `invalid_output`, inspect the safe error code and rerun the synthetic check. Do not print source text or vectors.
- The save transaction replaces only the chunks belonging to the current job. A failed write rolls the replacement back. The admin chunk view shows only the current completed generation. Previous physical rows may remain until a successful rebuild. Withdrawal blocks new work and a pending save. [Student search](RETRIEVAL.md) checks visibility at read time and excludes stale generations.

## Implementation and verification

| File | Responsibility |
| --- | --- |
| [Admin API](../backend/app/api/indexing.py) | Validate ranges, enforce writer and role checks, list jobs and inspect source-aligned chunks. |
| [Worker](../backend/app/indexing/worker.py) | `process_one` claims work, releases the transaction, runs isolated inference and submits the result. |
| [Inference](../backend/app/indexing/inference.py) | `encode` connects the splitter to a model adapter, returning offsets, token counts and vectors. |
| [Models](../backend/app/models/documents.py) | Map index plans, chunk spans and existing document and vector tables. |
| [Migration](../backend/alembic/versions/0008_indexing.py) and [SQL](../backend/alembic/versions/0008_indexing.sql) | Enforce grants, exact ranges, source eligibility, lease ownership, coverage, dimensions, normalization and atomic replacement. |
| [Offline tests](../backend/tests/test_indexing.py) | Check multilingual input, boundaries, overlap, secrets, bad vectors, API validation and model compatibility. |
| [Live verifier](../backend/app/db/verify_index.py) | Create synthetic staff and source records, run the real model, compare stored spans to reviewed text, test reindexing and roll back. |

The live test supplies synthetic identities through the FastAPI dependency and exercises the real restricted roles inside a PostgreSQL transaction. IndexCheck separately uses the actual worker login. The tests establish functional compatibility. They do not measure retrieval precision, recall, answer accuracy or Hindi and Hinglish relevance. No real university documents were used.

## Interview practice

1. Why might a page-wide chunk attach text from another subject to a student's syllabus?
2. What happens to page citations when consecutive chunks overlap?
3. Why must a replacement verify the generation and source again after inference?

**Exercise** — Use a generated paragraph containing two topics on the same page. Select two adjacent ranges. Assert that every chunk matches its original slice and no chunk crosses the topic boundary. Change the first selection by one code point and explain how the resulting citation changes.
