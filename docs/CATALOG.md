# Academic catalog · Module 5

## Scope and pilot inventory

A student selects a branch, semester number, subject and an explicit syllabus version. The version identifies the units and ordered topics. A new scheme for the same course must never change an older selection. The pilot covers B.Tech AIML in year 3, semester 5. AIML is the internal branch key selected for this pilot. It makes no claim about an official branch code.

| Subject | Official reference | Pilot scope | Development state |
| --- | --- | --- | --- |
| AL-502 Database Management Systems | [RGPV syllabus, page 3](https://www.rgpv.ac.in/UC/frm_download_file.aspx?Filepath=CDN%2FPubContent%2FScheme%2FB+Tech+V+sem+CSE+AIML+syllabus010223052406.pdf#page=3) | Unit II is the first review target | Private metadata draft |
| AL-501 Operating Systems | [RGPV syllabus, page 1](https://www.rgpv.ac.in/UC/frm_download_file.aspx?Filepath=CDN%2FPubContent%2FScheme%2FB+Tech+V+sem+CSE+AIML+syllabus010223052406.pdf#page=1) | Second selected subject | Private metadata draft |

The [examination scheme](https://www.rgpv.ac.in/UC/frm_download_file.aspx?Filepath=CDN%2FPubContent%2FScheme%2FB+Tech+V+sem+CSE-AIML+scheme020223050944.pdf#page=1) provides a second reference for the codes. The scheme label is AICTE Flexible Curricula. The effective date is unknown. Year 3 describes the student's progress and does not identify an admission cohort. Confirm the applicable scheme with the reviewer before publication.

The project owner reports permission. Evidence and a named reviewer remain pending. Check the [university terms, points 8 and 9](https://www.rgpv.ac.in/support/TermsandCondition.htm) and record the grant's scope before storing or presenting source material. No PDF, unit text, invented checksum or exam records were imported. The focus number is a review target in the audit metadata. Neither subject has a student-visible unit yet.

## Publication and withdrawal

After source approval, use [academic indexing](INDEXING.md) to associate each reviewed text selection with its actual syllabus version, unit and optional topic. A page reference alone is insufficient when one PDF covers several subjects. A completed indexing job never releases a draft.

Use the [Module 9 review guide](REVIEW.md) for authorized materials. A reviewer checks all pages and records a reference to the permission evidence. An admin then attaches an approved syllabus source, checks the subject, scheme, units and topics in the publication preview and releases that specific version. A review decision alone leaves the student selector unchanged. Recheck the full outline after any edit.

Each syllabus linked to a shared PDF requires its own publication decision. Withdrawing the source removes every published syllabus linked to that source revision from the student catalog. Historical review records remain private. The AL-502 Unit II target and AL-501 references above have never been published.

## How the selector works

```mermaid
flowchart LR
    JWT[Verified bearer token] --> S[Live session in one transaction]
    S --> V[Visible syllabus versions]
    V --> B[Branch]
    B --> M[Semester]
    M --> C[Subject]
    C --> K[Scheme and version ID]
    K --> U[Ordered units]
    U --> T[Ordered topics]
```

1. [Catalog routes](../backend/app/api/catalog.py) reuse the signed identity from Module 4. [request_connection](../backend/app/auth/repository.py) calls `scholar.start_request` on the same connection used for retrieval. A new pooled connection would lose the transaction-local session.
2. [Revision 0003](../backend/alembic/versions/0003_catalog.py) exposes two owner-rights views with PostgreSQL [security barriers](https://www.postgresql.org/docs/17/sql-createview.html). The owner can bypass base-table RLS, so the first view explicitly requires a live session with a role, a published and effective version, and a linked syllabus document revision with approval, reviewer and valid publication timestamps. The second view joins units and topics through that first view. The restricted API login has SELECT on these views and no direct grants on the eight underlying academic tables.
3. [Repository queries](../backend/app/catalog/repository.py) bind values through SQLAlchemy, group duplicate selectors with DISTINCT, order deterministically and fetch one extra row to calculate `has_more`. Filtering after pagination could hide a valid choice or disclose a private one. The API returns the document revision ID, title and revision number. Storage keys, source URLs and reviewer data stay private.
4. [The service](../backend/app/catalog/service.py) groups the ordered rows by unit ID. LEFT JOIN keeps a unit visible when it has no topics. One statement reads an outline, avoiding a separate round trip per unit. [Response models](../backend/app/catalog/schemas.py) constrain the JSON returned by FastAPI. See [HTTP contracts](API_DOCUMENTATION.md#academic-catalog).
5. A list can legitimately be empty. Unknown, unpublished and withdrawn selections share a 404 for detail requests. Clients should offer another selection and avoid falling back to any other scheme. Nothing assumes that the newest available document applies to the student.

## Private management

The [input manifest](../backend/pilots/aiml-sem5.json) is reviewed operator input. The API reads PostgreSQL exclusively. [The importer](../backend/app/catalog/drafts.py) validates the input, serializes concurrent batches using a transaction-scoped advisory lock, reuses matching labels and creates one draft per branch, semester, subject and scheme. References and review targets are recorded in `scholar.audit_logs` with action `catalog.draft_created`. The draft has no document revision until an authorized file is registered. A conflicting name, citation, attached source or changed version state stops the batch. Identical replays preserve IDs and create no duplicate audit records.

[edit_unit](../backend/app/catalog/editor.py) is an internal operator function. In a trusted transaction it checks that the selected source is an approved syllabus linked to the draft and takes row locks. Unit number and topic position are stable within the parent. Corrections retain IDs, omitted topics remain intact and each change records affected positions. Published versions are immutable through this operation. The private operator function is not exposed by a student route. Staff API authorization and actor attribution belong to Module 6. Never pass a migration-owner connection to the web application.

## Run and check

No new dependency, credential or environment variable is required. A new checkout uses the [locked installation](../README.md#run-locally-on-windows). The existing development project has already received the migration and both draft references. From the repository root in PowerShell, preview the input offline and run the catalog checks.

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m app.catalog.drafts
.\.venv\Scripts\python.exe -m pytest -q -m "not cloud" tests/test_catalog.py tests/test_schema.py
Pop-Location
.\scripts\supabase-dev.ps1 -Action VerifyCatalog
```

`VerifyCatalog` first checks both saved references in a read-only transaction. It expects this module's metadata-only state. Then [the development verifier](../backend/app/db/verify_catalog.py) uses a synthetic account, two versions and synthetic content in a rolled-back savepoint. The HTTP portion uses a restricted, session-bound connection override because the temporary account has no live bearer token. Anonymous rejection is checked before the override. To check real login manually, use the normal test account in the local development client. Keep tokens out of logs and screenshots.

For another approved development setup, run `.\scripts\supabase-dev.ps1 -Action Migrate` after reviewing the target and SQL. Review the manifest separately, then use `.\scripts\supabase-dev.ps1 -Action ImportCatalog` for the approved metadata only. The CLI refuses non-development settings.

Start `.\scripts\supabase-dev.ps1 -Action Serve`. Inspect the six GET operations at [local Swagger UI](http://127.0.0.1:8000/docs). Without a token expect 401. A signed-in student should see no pilot entries before publication. When authorized content is published, select the returned version ID and request `/v1/catalog/versions/{version_id}/units/2`. Test an absent unit as well.

## Debugging and practice

- For a 401, check the bearer token, current project and live session. For a 422, check UUIDs, semester range and required filters. For a 503, run `Check` and `VerifySchema` and check the migration revision.
- If a subject disappears, check the selected semester, scheme, approval and publication of the linked syllabus. Changing a status to bypass review would invalidate the test.
- Offset pagination is simple for two subjects. Consider cursor pagination when a larger catalog changes frequently. The current API returns the complete outline of one syllabus, so the data review stage should also check its size.

### Interview questions

1. Why can selecting by subject code and unit number alone return a different syllabus?
2. What would happen to a unit without topics if the outline used an inner join?
3. Why must a session check and the protected query share one transaction?

**Exercise** — Run the preview and `VerifyCatalog`. Trace the two drafts from their page references to the visibility conditions in `catalog_versions`. Explain why the student list is empty while a synthetic Unit II request succeeds. No publication is needed.
