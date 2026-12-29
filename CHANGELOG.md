# Changelog

## Unreleased

### Fixed

- Registration now reports recognized email delivery restrictions, invalid addresses, password requirements, disabled signup and rate limits. The form stays open for corrections. Duplicate-account responses remain neutral.

### Added

- Module 20 adds the [chat interface and source viewer](docs/CHAT_UI.md) to frontend 0.20.0. It uses the existing API, owner-only conversation history and evidence checks. Added lazy Markdown and math rendering, a KaTeX dependency override and synthetic browser tests. No API or schema change was needed.

- Module 19 adds the protected [student dashboard](docs/DASHBOARD.md), dependent course selectors, unit navigation, topic search and source metadata. The frontend is at 0.19.0 and reuses the 0.18.0 API. The local [email templates](emails/README.md) remain optional and have not been installed on Supabase.

- Module 18 adds [student authentication](docs/STUDENT_AUTH.md) in English and Hindi, local parsing of original email links, one-time code support, cookie-based session restoration, a protected account view and sign-out across tabs. FastAPI exposes only the public verification endpoint at `GET /v1/auth/email-link`. The frontend and backend are version 0.18.0. No package or migration was added.

- Module 17 introduces [the web client](docs/FRONTEND.md) with an English and Hindi landing page, light and dark palettes, guided tool discovery, accessible dialogs, a local API status check and automated browser tests. It has a separate npm lockfile and requires no database change.

- Module 16 adds [temporary image uploads](docs/VISION.md), local English and Hindi OCR, session-bound confirmation, linear equation steps and simple directed paths. Confirmed academic questions use the existing cited answer and historical lookup services. Added Pillow 13.0.0 to the locked environment. No schema migration was needed.

- Module 15 adds [owner-only conversations](docs/CONVERSATIONS.md), atomic user and assistant turns, retry handling, revision checks, limited follow-up context and source revalidation. The existing single-turn API remains independent of stored history.

- Module 14 adds [authenticated query routing](docs/ROUTING.md) for English, Hindi and Hinglish requests. It resolves units inside the selected catalog, supports exact exam wording search and checks the historical records again after a mixed answer. No schema migration or new package is needed.

- Module 13 adds [verified previous-year questions](docs/PYQ.md), exact exam filters, verified year-only metadata, the latest available matching date or year, and audited human review of repeat groups. Original transcriptions retain their document and page references. Applied `0011_pyq` in development. The pilot still contains no real exam records.

- Module 12 adds [cited academic answers](docs/ANSWERS.md) with LangChain Core, a local Qwen3 model, strict quotation validation and end-of-request evidence checks. Applied `0010_answers` in development. Added synthetic evaluation, usage accounting and a fallback for unsupported questions.

- Module 11 adds authenticated pgvector passage search, academic filters, reviewed page references and query usage counters. Applied `0009_retrieval` to development. The [synthetic evaluation](docs/RETRIEVAL.md#evaluation-and-limits) returned the correct first passage for nine answerable questions and false matches for two of three unsupported questions.

- Module 10 adds admin-selected reviewed ranges, local multilingual E5 embeddings, page-level offsets and generation-controlled reindexing. Applied `0008_indexing` to development and verified real normalized vectors with synthetic sources. No student retrieval endpoint is included in this change.

- Module 9 adds nine staff review operations and three admin release operations. Applied `0007_review` to development. Page corrections retain original OCR, exam records keep page and unit provenance, and release requires the current syllabus preview. Added rollback-only publication and withdrawal checks.

- Module 8 adds a separate extraction worker, local English/Hindi OCR, page references, bounded retries and three admin operations. Applied `0006_extraction` to development. Verified a temporary mixed PDF, stale attempt rejection and cleanup. Review decisions and publication are pending.

- Module 7 adds four private document operations, PDF validation, upload tickets, verified downloads and queued ingestion jobs. Applied `0005_storage` to development. Verified a temporary synthetic PDF against Supabase Storage and confirmed cleanup.

- Module 6 adds 20 authenticated admin operations, revision checks, source restrictions and transactional audit events. Applied `0004_admin` to development and verified it with temporary identities. No permanent admin assignment was made.

- Module 5 adds authenticated branch, semester, subject, version, outline and unit selection. Development revision `0003_catalog` exposes two restricted views. The AIML semester 5 pilot has two private metadata drafts. Added an operator importer, draft editing functions, rollback checks and a catalog guide.

- Module 4 Supabase Auth routes, ES256 verification, restricted application login, session validation and owner-only RLS. Applied revision `0002_auth` on development. Added an opt-in email test and security guide.
- Local development recovery page with email requests, expired link handling and a sign-in check after the password changes. Verified live recovery through Supabase, login with the new password and final sign-out.

- Module 3 private schema, 26 SQLAlchemy models, Alembic migration, pgvector storage, rollback-only fixtures, live schema checks and recovery runbook. Applied revision `0001_scholar` to development only.

- Module 2 Supabase connection settings, verified TLS configuration, bounded SQLAlchemy pool, CLI probe and FastAPI readiness endpoint.
- Windows development credential helper and opt-in Supabase test. Verified the SQL probe and FastAPI readiness against the development project.

- Module 1 FastAPI application factory, validated environment selection and liveness contract.
- Python 3.14 dependency lock, backend tests, Ruff checks and a GitHub Actions workflow for local checks on pull requests and manual runs.
- Local setup, troubleshooting, architecture, API documentation and project checklist.
