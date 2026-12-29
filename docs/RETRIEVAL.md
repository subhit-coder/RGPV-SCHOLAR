# Student search · Module 11

## Problem and scope

A student can search one published syllabus and narrow the results to a unit, topic or type of source. A matching word in a different syllabus, a private draft or an obsolete index could otherwise lead to a convincing but incorrect reference. Each result includes the reviewed text and enough information to locate it on the page. The service returns candidate passages. [Module 12](ANSWERS.md) uses these passages for cited answers. Structured historical search remains separate.

The AIML semester 5 pilot still has two private references. No authorized, reviewed course text is available for a real student trial. All results below use [synthetic examples](../backend/evaluation/retrieval.json).

## How one search works

```mermaid
flowchart TD
    A[Question and selected catalog IDs] --> B[Bearer token and per-user quota]
    B --> C[Live session and published outline]
    C -->|Unavailable| D[401 or 404]
    C -->|Visible| E[Release connection and encode locally]
    E --> F[New session check and SQL search]
    F --> G[Scope, publication, approval and current model]
    G --> H[Validate reviewed page spans and rank eligible vectors]
    H --> I[Return passages or insufficient_evidence and record usage]
```

1. [The endpoint](../backend/app/api/retrieval.py) authenticates the user. [Request validation](../backend/app/retrieval/schemas.py) normalizes Unicode and whitespace, rejects unknown fields and requires a unit when a topic is supplied. Choose catalog IDs from the same published version. An omitted unit searches the entire selected version.
2. [`search`](../backend/app/retrieval/service.py) checks the live session and catalog selection first. It releases the connection during inference. This matters with a two-connection pool. The second transaction checks the session again. A withdrawal or revocation between the two checks can prevent a result.
3. [`QueryEncoder`](../backend/app/retrieval/queries.py) loads the same checksum-verified [E5 adapter](INDEXING.md) used at indexing time. The tokenizer includes the `query: ` prefix and special tokens. The 512-token cap prevents silent truncation. One thread encodes at a time per process with space for one waiting request. A timeout stops waiting after 15 seconds. Running native inference can finish later and holds its slot until then.
4. [`scholar.retrieve_chunks`](../backend/alembic/versions/0009_retrieval.sql) receives bound parameters and a normalized 384-dimensional vector. It checks the active parent syllabus, source approval and publication events, model identity and completed generation. `index_signature` rechecks the approval, selections, unit and topic metadata, reviewed content and exam mappings. Each candidate must still equal its referenced slice of reviewed text.
5. The database computes cosine similarity as `1 - cosine distance` over the eligible rows using [pgvector exact search](https://github.com/pgvector/pgvector#querying). For this small pilot, scanning every eligible candidate makes filtering and ranking straightforward to verify. The policy keeps scores of at least 0.80 within 0.025 of the highest score. Identical passage bodies collapse to a single citation. Ties use document version, ordinal and chunk ID. The service returns at most `top_k` rows. It never broadens scope to fill empty slots.
6. A completed search writes usage metadata in the same transaction. The request UUID, user ID, status, input token count, model name, approximate elapsed milliseconds and zero external model charge are retained. Elapsed time includes preflight, encoding and database computation through the insert. It excludes the final network return. There is no hosted model request. Hardware, database and network resources still have a cost.

### Why an empty result matters

A visible selection with no eligible match returns `insufficient_evidence`. A hidden selection returns 404. A model outage returns 503. These cases need different actions. A future answer generator should ask for clarification or acknowledge missing evidence when the retrieved text cannot support the question. A high cosine score alone cannot establish that a passage answers a question.

## Evaluation and limits

The corpus has ten synthetic English database passages, each assigned its own page and topic in one of two units. Six calibration questions were kept separate from twelve evaluation questions. All use the same corpus. The evaluation has three answerable questions and one out-of-scope question in each language. The labels identify exactly one relevant page per answerable question.

During calibration the largest negative score was 0.7886. A relevant Hindi case scored only 0.7733. I chose a conservative 0.80 cutoff and a 0.025 window to reduce weak secondary hits. The threshold can suppress useful cross-language results. [The E5 model card](https://huggingface.co/intfloat/multilingual-e5-small#faq) explains why scores can cluster closely. These parameters need independent validation on the intended corpus.

| Evaluated questions | Correct first passage | Relevant passages returned / all returned | Correct empty result on unsupported query |
| --- | --- | --- | --- |
| English | 3/3 | 3/6 | 0/1 |
| Hindi | 3/3 | 3/3 | 1/1 |
| Hinglish | 3/3 | 3/8 | 0/1 |
| Total | 9/9 | 9/17 | 1/3 |

The local reference and development API with PostgreSQL produced the same counts. For the nine answerable questions, mean precision@5 was 0.20, recall@5 was 1.00 and mean reciprocal rank@5 was 1.00. Precision@5 divides each count of relevant hits by five even if fewer are returned. With a single labeled passage per question its maximum here is 0.20. Across all twelve searches, 9 of 17 returned passages were relevant (52.9%). The CPU scheduling and Python list questions produced false matches. The photosynthesis question correctly produced no results.

The development rerun measured 4,636 ms for the first request including model loading and a median of 1,652.5 ms across the twelve searches. Measurements include TestClient and database savepoints. The verifier injects the test identity and skips the real browser and JWT verification. See the [development log](DEVELOPMENT_LOG.md).

These checks establish behavior on the fixture. Real RGPV relevance, answer correctness, faithfulness, historical question accuracy and production latency remain unmeasured. Before a student trial, have reviewers label permitted material and new student questions, including misleading questions from neighboring units, different schemes and subjects. Keep tuning and final evaluation examples separate. Compare candidate precision, missed evidence and rejection of unsupported questions by language. Keep this initial evaluation as a regression record.

## Reproduce and inspect

Use the [Windows setup](../README.md#run-locally-on-windows) from the repository root. The same locked dependencies and model assets serve Modules 10 and 11. The install command downloads missing public assets. Omit it when the model is already installed. Optional process variables `SCHOLAR_EMBEDDING_DIR` and `SCHOLAR_EMBEDDING_MODEL` use the [indexing configuration](INDEXING.md#installation-and-manual-checks). A different model requires compatible indexing, query encoding and a new database revision.

```powershell
Push-Location backend
..\.tools\bin\uv.exe sync --locked --no-build --link-mode copy
.\.venv\Scripts\python.exe -m app.indexing.assets --install
.\.venv\Scripts\python.exe -m app.retrieval.evaluate
.\.venv\Scripts\python.exe -m pytest -q tests/test_retrieval.py tests/test_schema.py
.\.venv\Scripts\python.exe -m alembic upgrade 0008_indexing:0009_retrieval --sql
Pop-Location
```

[The offline evaluator](../backend/app/retrieval/evaluate.py) runs the pinned tokenizer and model and ranks the synthetic vectors with NumPy. It has no database dependency. [The automated tests](../backend/tests/test_retrieval.py) check authentication, typed scope, privacy, per-user quotas, session rechecks, timeout behavior and metric denominators.

On the approved development database, run the following checks separately.

```powershell
.\scripts\supabase-dev.ps1 -Action VerifyRetrieval
.\scripts\supabase-dev.ps1 -Action Serve
```

[The live verifier](../backend/app/db/verify_retrieval.py) supplies synthetic identities in FastAPI and uses real database sessions, restricted roles, the local model, indexing worker and pgvector inside a savepoint. It exercises drafts, scoped searches, duplicate passages, modified chunks, stale generations, queued jobs, publication and withdrawal. It rolls back synthetic rows and checks cleanup. It makes no Storage or email requests. Identity injection bypasses JWT verification in this fixture. Use the actual login flow for a separate manual browser check.

1. Open [Swagger UI](http://127.0.0.1:8000/docs). Follow the [search contract](API_DOCUMENTATION.md#academic-retrieval) and send a valid body without a bearer token. Expect 401.
2. With a locally authenticated test session, use the catalog to select the available version. On the current metadata-only pilot expect no published version. A private draft or unrelated ID returns 404.
3. For an approved published test course, run a question with a known page. Compare the body with `effective_text[start_char:end_char]` on that page. Change the selected topic to one from another unit and expect 404. Search a valid selection without matching indexed content and expect an empty list. Never paste credentials or protected source material into logs.

## Debugging and alternatives

| Observation | What to check |
| --- | --- |
| 401 or 404 | Verify login, published catalog IDs, topic parent, effective date, reviewer authority and publication. |
| Empty results | Check job state and current generation, source signature, exact model revision and threshold using synthetic examples. Avoid loosening access rules. |
| 422 | Check extra fields, question length, control characters, token count, semester, unit and topic. |
| 429 or 503 | Respect the retry interval. Inspect service readiness, pinned assets, CPU load, database pool and the five-second search statement timeout. |
| Good ranking but weak evidence | Check the full cited passage and labels. A superficially similar passage can be unrelated. |

For larger collections, benchmark the cost of recomputing signatures and exact scans before considering approximate vector indexes. Compare recall after metadata filtering. A hybrid lexical ranker might improve subject codes or abbreviations. Test it on new labeled questions. The existing exact search provides the initial comparison. Returning the nearest global passages and filtering them afterwards can discard the relevant in-scope evidence.

## Interview practice

1. Why can two 384-dimensional embedding models produce incompatible search results?
2. If a syllabus is withdrawn while the query is being encoded, which check stops its passages from being returned?
3. How can recall@5 reach 1.00 while only 9 of 17 returned passages are relevant?

**Exercise** — Make a separate synthetic practice set with two near-identical topics in different units. Write an English question, a Hindi paraphrase and a Hinglish question outside both units. Predict which page should be returned or when the result should be empty. Compare the measured ranking with your labels and explain any false match. Keep the recorded evaluation split unchanged.
