# Module checklist

Each module requires local verification and user acceptance before work on the next module begins.

## 01 · Repository and dependency management

- [x] Initialize a local Git repository and exclude environments, private files and tooling.
- [x] Confirm Python compatibility for the foundation, lock dependencies and verify a fresh install.
- [x] Build a local FastAPI factory with settings, logging and a liveness endpoint.
- [x] Verify the health response, OpenAPI, documentation visibility and configuration handling.
- [x] Run linting, formatting checks, tests and a loopback HTTP smoke test.
- [x] Document setup, limitations and a backend CI workflow.
- [x] Receive approval to proceed to Module 2.

## 02 · Real Supabase development database connection

- [x] Install and lock SQLAlchemy and Psycopg.
- [x] Validate endpoint, credential group and certificate path.
- [x] Implement bounded connections, CLI check, readiness and cleanup.
- [x] Add Windows setup and an opt-in live integration test.
- [x] Verify local failure behavior and secret redaction.
- [x] Configure a dedicated development project and verify TLS, SELECT 1 and HTTP readiness.
- [x] Receive user confirmation before starting Module 3.

## 03 · Database schema, pgvector and migrations

- [x] Inspect development database capabilities in a read-only transaction.
- [x] Define 26 SQLAlchemy models, relationships, checks and indexes.
- [x] Render Alembic SQL offline and obtain approval for the development migration.
- [x] Apply revision 0001_scholar in a single transaction and validate pgvector.
- [x] Verify ORM CRUD, constraint failures and test data rollback.
- [x] Verify the committed schema, RLS flags, restricted grants, vector storage and FastAPI readiness.
- [x] Document ER diagrams, access boundaries and proposed recovery procedures.
- [x] Receive user confirmation before starting Module 4.

## 04 · Supabase authentication and authorization

- [x] Implement registration, confirmation, login, refresh, logout and recovery routes.
- [x] Verify ES256 JWT claims and active session ownership.
- [x] Apply approved 0002_auth migration with a dedicated API login and six RLS policies.
- [x] Verify cross-account isolation, denied role escalation and revoked sessions using rollback-only fixtures.
- [x] Verify the real project's publishable key, email provider and public signing keys.
- [x] Verify the live signup, confirmed email, password login, refresh and student profile.
- [x] Verify admin denial and token rejection after logout using the confirmed test account.
- [x] Verify email recovery through the local Supabase browser callback, login with the new test password and final sign-out.
- [x] Receive user acceptance before Module 5.

## 05 · Academic catalog management

- [x] Confirm AIML, semester 5, AL-502 Database Management Systems with Unit II focus and AL-501 Operating Systems.
- [x] Cross-check codes and source page references against the official RGPV syllabus and scheme.
- [x] Apply approved development revision 0003_catalog and verify private table access boundaries.
- [x] Import and independently verify two private metadata drafts with audit references.
- [x] Test draft edits, source visibility, version selection, unit ordering and withdrawal using rollback-only fixtures.
- [x] Add six authenticated read routes, API documentation, operator instructions and tests.
- [x] Receive user acceptance before Module 6.

Before student publication, record permission evidence, confirm the applicable cohort and reviewer, process authorized sources, and complete review. The current pilot contains metadata only.

## 06 · Admin dashboard APIs

- [x] Add database-backed admin authorization and eight restricted read projections.
- [x] Add create and revision-checked update operations for six catalog resources.
- [x] Restrict source linkage and preserve published records and stable parent relationships.
- [x] Record actor, action, target and submitted fields in the write transaction.
- [x] Apply approved development migration 0004_admin and verify synthetic operations with rollback.
- [x] Confirm the two real metadata drafts remain private and update the documentation.
- [x] Receive user acceptance before Module 7.

## 07 · Private Supabase Storage

- [x] Configure a server-only key and verify the private PDF-only bucket and 6 MiB cap.
- [x] Apply approved 0005_storage migration and check restricted read and write access.
- [x] Implement upload validation, duplicate detection, resumable reservations and draft revision registration.
- [x] Verify the private download, authorization, extraction job queue and audit using a temporary synthetic PDF.
- [x] Confirm object removal and database rollback. Preserve the two private pilot drafts.
- [x] Document setup, recovery, current limitations and manual checks.
- [x] Receive user acceptance before Module 8.

## 08 · PDF extraction and OCR

- [x] Install and verify pinned English and Hindi OCR data.
- [x] Apply approved development migration `0006_extraction` and verify the restricted worker login.
- [x] Preserve raw and cleaned text, one-based page references and OCR flags in a single save.
- [x] Handle expired leases, delayed retries, failure limits and admin retries.
- [x] Expose three admin operations for jobs, pages and retry. Keep results private.
- [x] Verify the temporary mixed PDF against Supabase and confirm cleanup.
- [x] Verify current and isolated installations and document limitations.
- [x] Receive user acceptance before Module 9.

## 09 · Academic verification and publication

- [x] Apply approved `0007_review` and verify RLS, database privileges and schema compatibility.
- [x] Preserve original extraction and record reviewer decisions and corrections with page references.
- [x] Require complete page checks and a permission evidence reference at approval.
- [x] Verify exam question text, optional marks and unit assignments in one transaction.
- [x] Check publication preview, admin-only release and source withdrawal in the live student catalog using isolated fixtures.
- [x] Verify notes scope, reviewer denial, stale edits, audit and rollback.
- [x] Confirm both pilot entries remain private and no permanent staff roles were assigned.
- [x] Document the workflow, verification results, manual checks and limitations.
- [x] Receive user acceptance before Module 10.

## 10 · Document chunking and embeddings

- [x] Pin and verify a local multilingual model, tokenizer and Python dependencies.
- [x] Validate reviewed page selections against units, topics and source eligibility.
- [x] Preserve exact page offsets and limit passage length, overlap, batch size and job size.
- [x] Apply approved development revision `0008_indexing` and verify restricted permissions.
- [x] Add admin request, job listing and chunk inspection endpoints and a dedicated worker process.
- [x] Verify local multilingual inference and a real pgvector write with synthetic text.
- [x] Check stale attempts, failed and successful reindexing, token accounting and withdrawal.
- [x] Confirm fixture cleanup and both original private pilot references.
- [x] Document reproduction, model constraints and verification results.
- [x] Receive user acceptance before Module 11.

## 11 · Filtered pgvector retrieval

- [x] Implement authenticated search within one branch, semester, subject and published syllabus.
- [x] Support unit, topic and source filters and citations with exact reviewed page offsets.
- [x] Reuse the pinned local embedding model with token limits and bounded concurrency.
- [x] Apply approved development revision `0009_retrieval` and check restricted access.
- [x] Exercise stale generations, unpublished and withdrawn sources and synthetic usage rollback.
- [x] Measure English, Hindi and Hinglish retrieval on a labeled synthetic fixture.
- [x] Document observed false matches and the limits of the small evaluation.
- [x] Receive user acceptance before Module 12.

The pilot still needs permission evidence, approved sources and separate reviewer-labeled evaluation. Unsupported questions produced false matches in two of three synthetic cases.

## 12 · LangChain RAG pipeline

- [x] Connect authenticated scoped retrieval to a bounded LangChain prompt and local Qwen3 adapter.
- [x] Parse typed output, match exact source text and derive citation offsets from the reviewed page.
- [x] Reject missing evidence and unsupported claims. Recheck publication and session ownership.
- [x] Apply approved `0010_answers` and record answer attempt metadata without retaining the question or answer.
- [x] Exercise the local model, citation validation, invalid output, concurrency and privacy.
- [x] Measure the pipeline on synthetic English, Hindi and Hinglish questions.
- [x] Receive user acceptance before Module 13.

Before a student trial, independently assess real approved sources, citation relevance, language coverage and the cost and latency of longer contexts.

## 13 · Verified previous-year questions

- [x] Implement exact subject, version, branch, semester, unit, year, session, type and marks filters.
- [x] Return reviewed wording and document revision, page, session and mark references.
- [x] Support year-only records and distinguish missing data from the latest verified date.
- [x] Add audited family review, replacement and withdrawal with reviewer and admin checks.
- [x] Count distinct matching sessions and return two examples for each repeated group.
- [x] Verify the student and staff routes with isolated synthetic records on Supabase.
- [x] Verify the committed development revision and the final rollback inventory.
- [x] Receive user acceptance before Module 14.

The user will provide authorized real exam papers later. No real question, score or frequency has been established for the AIML pilot.

## 14 · Intelligent query routing

- [x] Add a typed single-turn API for concepts, verified exam history, mixed questions, clarification, missing evidence and image handoff.
- [x] Resolve the selected catalog and support year, marks, unit and literal wording filters.
- [x] Share the answer and search limits and recheck exam results after inference.
- [x] Verify the regression suite and the final database inventory.
- [x] Receive user acceptance before Module 15.

## 15 · Private conversation history

- [x] Add owner-only create, list, rename, history and delete operations.
- [x] Add paired turn writes, revision checks and idempotent replay.
- [x] Bound topic summaries and resolve follow-up selections without trusting prior answers.
- [x] Recheck saved quotes and exam references before returning a turn.
- [x] Confirm development migration, two-user isolation and rollback inventory.
- [x] Receive user acceptance before Module 16.

## 16 · Temporary image processing and Vision AI

- [x] Validate bounded single-frame JPEG, PNG and WebP uploads and strip metadata.
- [x] Run local OCR and prompt for confirmation, corrections, selection or a clearer crop.
- [x] Bind the ten-minute image receipt to the user and session.
- [x] Solve supported linear equations and follow simple horizontal directed chains.
- [x] Route confirmed academic text through verified PYQ lookup and cited retrieval.
- [x] Complete regression checks and verify rollback of synthetic development records.
- [x] Receive user acceptance before Module 17.

Before release, evaluate real phone photos, handwriting, mixed-language layout and diagram accuracy with permission-cleared examples.

## 17 · React application and design system

- [x] Lock compatible React, TypeScript, Vite, Tailwind CSS, Router and Query dependencies.
- [x] Build the independent study project overview and interactive tool guide in English and Hindi.
- [x] Add responsive navigation, theme selection, focus handling, loading, error and empty states.
- [x] Connect the service status page to the FastAPI liveness check.
- [x] Verify component behavior, layout, accessibility rules, keyboard interaction and retry in Chrome.
- [x] Receive user acceptance before Module 18.

## 18 · Student authentication UI

- [x] Connect registration, confirmation, login, password recovery and logout to FastAPI.
- [x] Match original links to the configured verification URL and accept numeric codes.
- [x] Keep credentials out of browser storage and show a protected account only after profile verification.
- [x] Test session refresh, cross-tab logout, access denial, responsive forms and error recovery.
- [x] Verify development Auth configuration and anonymous access without sending email.
- [x] User requested testing and progression to Module 19.
- [ ] Confirm custom SMTP and verify an actual new student signup through to the dashboard.

The live check found that the built-in sender cannot deliver to a student outside the organization team. Before release, configure an approved email service and verify inbox delivery, link handling and login through the React UI. See [email troubleshooting](docs/STUDENT_AUTH.md#if-signup-mail-does-not-arrive).

## 19 · Student dashboard and academic navigation

- [x] Protect the dashboard and link it from the account screen and site navigation.
- [x] Load published branches, semesters, subjects and syllabus versions from FastAPI.
- [x] Validate the selected scope, display ordered units and search original topic titles.
- [x] Show the source title, revision and effective date when available.
- [x] Cover empty, loading, access denial, withdrawal, stale responses and retry behavior.
- [x] Test English and Hindi layouts, session changes and an isolated signup-to-dashboard journey.
- [x] Recheck the private development pilot and run the rollback-only catalog verification.
- [x] Receive user acceptance before Module 20.

## 20 · AI Tutor and source viewer

- [x] Add authenticated chat entry points and a published syllabus handoff.
- [x] Bind questions to optional units and topics. Keep follow-up context on the server.
- [x] Load history in pages and support rename, confirmed deletion and retry using the original turn ID.
- [x] Display source-backed answers, historical records, missing evidence and clarification separately.
- [x] Recheck the turn before showing the original source text and page reference.
- [x] Test Markdown, code, restricted math, cross-user denial and source withdrawal.
- [ ] Check the real student journey once a syllabus and approved evidence are published.
- [ ] Receive user acceptance before Module 21.

## Planned modules

### User interface

- [ ] 21 · PYQ search and image upload
- [ ] 22 · Admin interface

### Release engineering

- [ ] 23 · Integrated tests and AI evaluation
- [ ] 24 · Security review and hardening
- [ ] 25 · Performance and monitoring
- [ ] 26 · Docker and Compose
- [ ] 27 · Full CI/CD and approval gates
- [ ] 28 · Staging and separately approved production deployment
- [ ] 29 · User acceptance testing
- [ ] 30 · Pilot feedback and improvements

## Draft release verification status

The checklist above tracks accepted milestones, not code presence. This draft makes the following distinction:

| Module | Draft implementation | Evidence still required |
| --- | --- | --- |
| 21 · Student study tools | PYQ and Photo Solver exist and are covered by isolated browser tests. | Official, permission-cleared content and real-device evaluation. |
| 22 · Staff interface | Separate single-account intake, staff queue, verified PDF download, page review, exam approval, limited outline preparation and explicit release controls. | Named staff, configured Storage, an authorized original and a staged upload-to-publication rehearsal. Advanced revision/grouping and catalog creation still use the documented APIs. |
| 23 · Integrated tests/evaluation | Reproducible offline contracts and a strict real evidence gate. | Consent-based real-phone and multilingual evidence against the exact staged candidate. |
| 24 · Security | Hosted configuration fails closed; private request data stays out of the new aggregate monitoring; security runbook records launch blockers. | Parser sandbox and malware pipeline evidence, retention/restore rehearsal, and separate staff sign-off. |
| 25 · Performance/monitoring | Per-process bounded, redacted HTTP aggregates. | Staging load profile, private alerts, worker checks and shared controls if scaling beyond one process. |
| 26 · Docker/Compose | Pinned build images and restricted local containers; private runtime config is opt-in. | A successful hosted CI build and runtime smoke check. |
| 27 · CI/CD | Locked test/build/compose smoke checks and a no-deploy manual evidence job. | Actual green checks and repository protection/reviewer configuration; no continuous deployment is enabled. |
| 28 · Staging/deployment | Staging and rollback sequence documented. | An approved staging target, migration/restore proof, outside-team email delivery, and recorded staging sign-off. Production deployment needs separate approval. |
| 29 · Acceptance | Real-user checklist and acceptance evidence contract included. | Consenting testers and recorded results, not fixture screenshots. |
| 30 · Pilot | Small pilot and feedback runbook included. | Permission-cleared course data, monitored real pilot usage, and follow-up fixes based on feedback. |
