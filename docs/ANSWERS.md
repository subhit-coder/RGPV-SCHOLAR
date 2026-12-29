# Cited academic answers · Module 12

## What the student gets

A student submits a question and a published catalog selection. The service finds relevant passages, runs a local language model and returns a short answer quoted from one reviewed page. It can accept English, Hindi and Hinglish questions. A quotation stays in the language of its source. An unsupported request receives an empty answer. This first version does not translate, combine sources, generate original examples or produce historical exam counts.

For example, suppose a reviewed teaching passage describes a foreign key. A question about a missing parent row may be answered by quoting the relevant sentence. Asking who invented the concept requires different evidence. Even a high retrieval score cannot establish that a passage contains a person's name.

## Design and rationale

```mermaid
flowchart TD
    A[Question and syllabus selection] --> B[Authenticate and check quota]
    B --> C[Published pgvector search]
    C --> D[Filter passages and count prompt tokens]
    D -->|Eligible context| E[LangChain prompt and local Qwen3]
    E --> F[Parse JSON and match exact source text]
    F --> G[Verify session, search owner and all source versions]
    D -->|Missing evidence| G
    G --> H[Record usage and return a cited answer or an empty response]
    G -->|Changed evidence| I[Suppress response and return 409]
```

1. [The API](../backend/app/api/answers.py) accepts the same typed selection as [student search](RETRIEVAL.md), with a maximum of five candidates. A user can make six answer requests per minute per process. Each request also consumes one search slot.
2. [The service](../backend/app/rag/service.py) calls the existing pgvector search with the authenticated identity. The client cannot supply passages, a target user, model settings or a system prompt. Session validation and catalog checks apply even for staff using this route.
3. [The chain](../backend/app/rag/chain.py) screens obvious instruction patterns. Latin-script questions need a content word or approximate word stem shared with the passage. This filter can miss synonyms. Devanagari questions rely on multilingual ranking and model selection because source pages may be in English. Recognized page-number requests require explicit page-number evidence in the text. A PDF citation alone cannot establish another book's pagination. These are limited heuristics.
4. Context contains only numbered passage text and the question. Whole passages are added in rank order while the prompt fits. A [LangChain chat prompt](https://reference.langchain.com/python/langchain-core/prompts/chat/ChatPromptTemplate) and two functions form a [RunnableSequence](https://reference.langchain.com/python/langchain-core/runnables/base/RunnableSequence). One function runs inference. The second strictly decodes the JSON and validates [the output schema](../backend/app/rag/schemas.py). [Tracing is disabled for the chain](https://docs.langchain.com/langsmith/trace-without-env-vars).
5. The model must produce an answer string and a numbered source. Source zero with an empty string means no evidence. If the only field is an integer source from 1 to 5, a single fresh attempt may use a different format instruction within the same aggregate token limits. The retry never includes prior model output. Duplicate keys, unsupported fields, invented text and partial output are rejected. A single digit supplied as a JSON string is normalized to the matching passage number.
6. `locate` requires a contiguous exact match with a sentence boundary check. The citation uses the server's document revision, page, syllabus, unit and topic. The start offset is the chunk start plus the quotation's location. The end is exclusive. Both count Unicode code points. The service can verify that the cited text exists. A genuine quotation can still fail to answer the question.
7. `finish` obtains a fresh connection after generation. [The restricted SQL function](../backend/alembic/versions/0010_answers.sql) checks the search owner, live session, published scope, current generation, approved source, model, title and body for every supplied context passage. It returns a boolean and records usage. A failed recheck blocks the answer even if the model has finished. See [the migration](../backend/alembic/versions/0010_answers.py) and [HTTP contract](API_DOCUMENTATION.md#academic-answers).

## Model, limits and costs

The [model adapter](../backend/app/rag/model.py) runs [Qwen3 0.6B](https://huggingface.co/Qwen/Qwen3-0.6B) through a [pinned Q4 ONNX conversion](https://huggingface.co/onnx-community/Qwen3-0.6B-ONNX-OPT/tree/4799e655597b49210adb5c1ebe5b9d3bd04005a0). It uses the non-thinking message format, greedy decoding and a request-local attention cache. [ONNX Runtime](https://onnxruntime.ai/docs/api/python/api_summary.html) and the tokenizer are already used for indexing. The generation weights and tokenizer are separate from multilingual E5. The model loader verifies the three artifacts before creating a session.

[The provider](../backend/app/rag/provider.py) lazily loads one local generator per process with a single execution slot. Each attempt checks a 40-second decoding deadline between steps. The caller waits up to 65 seconds overall for the provider. A running native call can finish later and retains its slot until completion. The total generation budget per request is 2,048 input and 192 output tokens across attempts. The retrieval embedding uses its own tokenizer and 512-token bound. The service makes no hosted inference requests. Successful calls record token counts, status, elapsed time and zero external model cost. Database, network and device resources still have costs. Busy requests can stop before a generation usage entry. Dependency failures may report zero tokens.

A larger local model may improve instruction following, with higher RAM and latency requirements. A hosted provider would need separate cost, source-rights, privacy and retention review. A future provider must implement the model interface, enforce budgets, update model registration through a reviewed migration and pass fresh evaluation. Do not enable a remote fallback automatically. Review the model and conversion distribution terms before redistributing artifacts.

## Reproduce on Windows

Start at the repository root after the [Python and uv setup](../README.md#run-locally-on-windows). The current checkout already has the assets. The first install uses the network for missing public files. Normal requests never download weights. Use `SCHOLAR_RAG_DIR` as a process variable to override the default ignored `.tools/rag/<commit>` folder. `SCHOLAR_RAG_MODEL` accepts the registered `Qwen3-0.6B-ONNX-OPT-q4` name. No hosted model key is needed.

```powershell
Push-Location backend
..\.tools\bin\uv.exe sync --locked --no-build --link-mode copy
.\.venv\Scripts\python.exe -m app.indexing.assets --install
.\.venv\Scripts\python.exe -m app.rag.assets --install
.\.venv\Scripts\python.exe -m app.rag.assets
.\.venv\Scripts\python.exe -m pytest -q tests/test_answers.py tests/test_schema.py
.\.venv\Scripts\python.exe -m alembic upgrade 0009_retrieval:0010_answers --sql
Pop-Location
```

[The installer](../backend/app/rag/assets.py) checks sizes and SHA-256 digests. [Offline tests](../backend/tests/test_answers.py) cover the chain, real local generation when assets are present, privacy, deadlines, input bounds, citations and error handling. CI installs the assets before tests. CI execution on GitHub has not been verified.

On an approved development project with `0010_answers`, run the following separately. The first command creates synthetic records inside a rollback-only database fixture. It does not send mail, upload PDFs or publish a real draft. The second starts the API.

```powershell
.\scripts\supabase-dev.ps1 -Action VerifyAnswers
.\scripts\supabase-dev.ps1 -Action Serve
```

1. Open [Swagger UI](http://127.0.0.1:8000/docs). Submit the [retrieval request example](API_DOCUMENTATION.md#academic-retrieval) to POST `/v1/answers` without a token. Expect 401.
2. Sign in locally and use IDs from the published catalog. A private draft returns 404. The actual AIML pilot still has no published text. Use `VerifyAnswers` for a positive example with synthetic data.
3. With authorized published material, compare the returned quotation to `effective_text[start_char:end_char]` on the cited page. Ask an unrelated question and check for an empty answer. Never put tokens, private source text or student questions in log files.

## Debugging

| Symptom | Check |
| --- | --- |
| 401 or 404 | Verify session status and select a current published catalog version. |
| Empty response | Inspect search eligibility, filtering, tokenizer budget, returned schema and exact quotation alignment using synthetic fixtures. A missing match must stay empty. |
| 409 | Reopen the updated catalog and rerun the search. A source changed during generation. |
| 422 | Check selection, question size, Unicode controls and context length. |
| 429 or 503 | Respect retry headers. Check pinned assets, model name, available RAM, local load and TLS readiness. Never print the prompt or raw provider exception. |

## Evaluation method

The [live verifier](../backend/app/db/verify_answers.py) reuses the [retrieval fixture](../backend/app/db/verify_retrieval.py) with temporary student identities, real database permissions and Supabase pgvector. JWT verification is bypassed for those fixture identities. The model runs on the laptop. The [original twelve questions](../backend/evaluation/retrieval.json) are supplemented with [three questions about missing details](../backend/evaluation/answers.json). The ten synthetic source pages are in English.

An answerable case counts as supported if the expected page, a labeled concept and the exact page slice all match. Unsupported cases require a null answer and no citation. This is a regression test with known examples. The team still needs independent questions, real authorized course materials and faculty judgments of correctness and helpfulness. See the [measured development results](DEVELOPMENT_LOG.md).

## Interview practice

1. Why can a high cosine score and an exact quotation still produce a wrong answer?
2. How does releasing the database connection during inference help a two-connection pool, and why is a second authorization check needed?
3. How do prompt and output token budgets apply when a malformed response needs a retry?

**Exercise** — Write three new synthetic questions about the same topic. Include one directly supported fact, one unsupported date and one unrelated question sharing vocabulary with the source. Label the expected page or empty response before testing. Report citation accuracy and the number of unsupported questions correctly rejected. Keep the original set unchanged.
