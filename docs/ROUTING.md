# Intelligent query routing · Module 14

## Objective and trade-offs

Students can ask for an explanation, past questions or both in one text box. The router separates a claim about an exam from an explanation of a concept. Only a reviewed exam record establishes the question, wording, marks and page. An explanation requires a separate reviewed passage and citation.

The first version uses deterministic rules and Pydantic validation. Clear PYQ requests cost no classifier tokens. A learned classifier might recognize more paraphrases, but would require independent multilingual evaluation and the same authoritative catalog checks. The current rules cover a limited vocabulary and can miss unfamiliar phrasing or spelling. Explicit filters are preferable for precise searches.

## Flow

```mermaid
flowchart TD
    A[Bearer identity and typed request] --> B[Classify and verify active session]
    B --> C[Clarify ambiguous or conflicting fields]
    B --> D[Image handoff or unsupported prediction]
    B --> E[Resolve published scope and unit]
    E --> F[Exact exam lookup]
    E --> G[Concept search and cited answer]
    F --> H[Return records or missing evidence]
    F --> I[Select one verified question or separate concept]
    I --> J[Ask for a choice if multiple questions match]
    I --> K[Run one cited answer request]
    K --> L[Recheck historical results]
    L --> M[Return separate evidence or reject a stale result]
```

| Student text with a valid selection | Decision |
| --- | --- |
| “Normalization samjhao” | Ask the existing [answer service](ANSWERS.md) for a supported quotation. |
| “Unit II ke 7 marks wale PYQ dikhao” | Resolve Unit II within the selected version and query [verified records](PYQ.md). |
| “पिछली परीक्षा में क्या पूछा गया था?” | Report the latest available matching records and preserve the unknown actual university exam date. |
| “Sabse zyada repeated questions batao” | Rank confirmed groups by distinct matching sessions. |
| “Explain normalization and show PYQs” | Read exam records first and send the separate concept clause to RAG. |
| “Solve the 2001 PYQ” | Use a matching question's approved text. When several match, request a choice from the page. |
| “Isko samjhao” | Ask for the missing topic on this single-turn route. Use [private chat](CONVERSATIONS.md) for follow-ups. |
| “Solve this image” | Request an [image upload and confirmation](VISION.md) or a typed question. This JSON route never receives image bytes. |

The examples are invented requests. They do not establish the presence of any paper in the pilot.

## Implementation and boundaries

- [Request and result contracts](../backend/app/routing/schemas.py) validate allowed fields and enums. [Shared normalization](../backend/app/retrieval/schemas.py) applies the 1,500-character input bound. See the [HTTP contract](API_DOCUMENTATION.md#academic-routing).
- [`classify`](../backend/app/routing/classify.py) normalizes a working copy, including Devanagari digits. It recognizes common historical, repeat and explanation phrases. It merges text hints with typed exam filters. Recognized conflicts, multiple units, relative years without a verified year and missing session labels prompt clarification. An unfamiliar expression can still take a wrong route. Review `applied_filters`.
- [`resolve` and `execute`](../backend/app/routing/service.py) check the selected version, subject, branch, semester and optional topic or unit against the session-filtered catalog. Pilot subject aliases include DBMS and OS. A code in the question cannot change the selected subject. Unit numbers may be decimal or Roman I–X. A topic ID is restricted to a concept request. The router does not guess a topic-to-PYQ mapping.
- [PYQ lookup](../backend/app/pyq/service.py) and [bound filtering](../backend/app/pyq/repository.py) serve both HTTP paths. For “PYQs on normalization”, `contains` checks a literal substring. It can miss paraphrases. Use an explicit wording filter when the phrase is complex. Reviewed family membership remains the basis for repeat counts.
- [The route](../backend/app/api/query.py) shares [answer and search limits](../backend/app/api/answers.py) with direct calls. An empty historical result stops the mixed workflow. Selecting an ID only works within the current filtered page. For repeats, only the displayed examples can be selected. A complete choice may require narrowing the filters. If exactly one unit is mapped and no unit was requested, that unit scopes the explanation.
- A mixed answer checks historical results again after the model returns. If the question or group has changed, the client must refresh. The ordinary answer pipeline checks citations separately. These sequential checks do not provide a single snapshot across the entire inference interval. The service never holds a pool connection during inference.
- Inference stays local. There are no new dependencies, environment variables, database migrations, paid services or external classifiers. The router writes no messages or uploaded files. Existing search and answer usage counters still apply. A route trace contains the request ID, route, status and elapsed time without the question text.

## Reproduction on Windows

Run in the project root after [installing the backend](../README.md#run-locally-on-windows). The live workflow uses the existing [embedding assets](INDEXING.md) and [local answer model](ANSWERS.md), development credentials and revision `0011_pyq`.

```powershell
Push-Location backend
..\.tools\bin\uv.exe sync --locked --no-build --link-mode copy
.\.venv\Scripts\python.exe -m pytest -q tests/test_routing.py tests/test_pyq.py
Pop-Location
.\scripts\supabase-dev.ps1 -Action VerifyRouting
.\scripts\supabase-dev.ps1 -Action Serve
```

1. Open [Swagger](http://127.0.0.1:8000/docs). Send `{"question":"Normalization samjhao"}` to POST `/v1/query` without a token. Expect 401. Sign in locally and authorize Swagger with a test access token.
2. Repeat without scope IDs. Expect a request for the missing catalog selection. Send `{"input_kind":"image"}` and check the upload instructions. An unsupported field such as `sql` should cause a generic 422.
3. Use catalog IDs from one published version and a unit. Compare `PYQs on normalization` with GET `/v1/pyq/questions` using `contains=normalization`. Try conflicting years in the text and `exam.year`. Expect a clarification.
4. Ask for a solution and copy one listed ID into `exam.question_id` with the same scope and filters. Compare the original question page and the cited explanation separately. A missing answer should preserve the exam page with `partial` status.
5. The current pilot has no published syllabus or papers. For positive results use the rollback verifier. Publishing a real source requires separate authorization and review.

## Verification and debugging

[Development results](DEVELOPMENT_LOG.md#2026-12-28--module-14) cover [labeled routing examples](../backend/evaluation/routing.json), [offline API and decision tests](../backend/tests/test_routing.py) and the [Supabase routing verifier](../backend/app/db/verify_routing.py) within the [retrieval fixture](../backend/app/db/verify_retrieval.py). The verifier injects synthetic identities in FastAPI. The database still enforces the active session and role. The exercise uses synthetic papers and pages. Real-world language coverage, independent academic accuracy, browser authentication for this flow and production latency remain unmeasured.

| Symptom | What to inspect |
| --- | --- |
| Clarification despite a selected subject | Check explicit code, unit, semester, year, session and conflicting filters. Resend complete scope on each turn. |
| Missing paper | Compare the returned filters with the original exam label and page. Check publication and current reviewer access. |
| Paper found, explanation absent | Check the approved, indexed material and the citation rules. Do not convert a plausible model answer into exam history. |
| 409 or 503 | Refresh changed evidence for 409. For 503, check database readiness and local model availability before retrying. A timeout cannot establish that the exam is missing. |
| 429 | Check routing, answer and search limits. Respect `Retry-After`. |

## Interview practice

1. Why does an exact exam-history request use parameterized SQL while a concept answer uses a vector search?
2. What can change during model inference, and how does rechecking the exam page reduce the risk?
3. Why should a routing test record both the chosen workflow and the final evidence status?

**Exercise** — Trace “Solve Unit II PYQs from 2001” when zero, one and two questions match. Predict the response and number of RAG calls for each. Then write a case where one of two questions is selected by ID and the paper is withdrawn during inference.
