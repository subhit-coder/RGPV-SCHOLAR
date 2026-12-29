# Scholar AI release: staging, acceptance and pilot

A working demonstration is not a production release. The five-screen study-tools PDF records isolated UI fixtures. It is not a source-rights record, a real student-journey result, or proof of deployment.

## 24–25 · Security, performance and operational checks

- Run the reviewed build as a restricted process. Set one HTTPS origin, bind the API role (not the migration owner), and provide the server-only private Storage key. Hosted API startup now stops if the real DB/Auth/Storage configuration is incomplete. The public readiness probe checks the restricted DB connection and the catalog, PYQ and upload views that the API needs. An old schema or missing view grant returns HTTP 503 without exposing database details. The probe does **not** check the exact migration revision, published content, outside-team email, OCR/model readiness or worker heartbeats.
- Standard app logs include fixed route-family, status-class and latency buckets, aggregated every 60 seconds and on clean shutdown. There is no public metrics endpoint. Counters are per process. The buckets are disjoint: under 50 ms, 50–249 ms, 250–999 ms, 1–4.999 s, and 5 s or longer. They support trends, not precise latency percentiles. Restrict access to logs; disable or redact proxy/access logs separately. No application aggregate contains URLs, queries, user IDs, filenames, source text, emails or credentials.
- Use a single API process for a supervised initial staging pilot. Current inference concurrency, DB pool, IP rate limits and photo receipt key are process-local. Verify the trusted proxy setup, shared-network usability, cold/warm latency, 429/503 rates and queue age under approved representative load. Add shared quotas and receipt coordination before scaling replicas. Check Auth and workers separately and verify that overdue extraction/index jobs trigger alerts.
- No public upload until PDF/OCR parsing has verified process, network, disk, memory and CPU isolation, malware handling, orphan cleanup, and a clear retention and restore policy. A restricted upload identity reduces risk but is not a parser sandbox. Maintain separate reviewer and release authority; a single-person bypass is not acceptable for institutional use.

## 28 · Staging before production

1. Record exact source commit, image digests, lockfiles and CI run. Obtain the staging environment, staging-only Auth/DB/Storage, origin, email provider and a review owner. Do not copy live student records into staging.
2. Back up the staging database and private bucket. Rehearse restoration (including Auth associations) in an isolated environment and record timings. Start the compatible app and apply the reviewed migration to staging only under owner-approved procedure. Check schema revision, restricted roles, storage access and worker startup. Do not stage by repointing the current live website.
3. Configure monitored custom SMTP. Verify real signup, email verification and reset for a consenting non-team account. Check access as student, designated uploader, reviewer and release admin. A synthetic inbox test does not prove deliverability.
4. Use an authorized original syllabus and at least one authorized paper for the intended cohort. Record evidence references, course code and scheme. Upload only from the designated uploader. Confirm draft privacy, compare every page, verify a question and unit mapping, review permission and publish only the explicitly approved staging version. Check student visibility, citations and withdrawal.
5. If any gate fails, leave deployment private and report the failing step. Roll back to the recorded app artifact only if schema compatibility was verified; otherwise restore or use the reviewed forward fix. Never drop a live schema or blindly reset data to undo a frontend release.
6. Production deploy is a separate owner decision. Include verified evidence, privacy/security sign-off, monitoring owners and rollback route before requesting approval.

## 29 · Real acceptance checklist

Ask consenting testers to use their own devices and report expected vs. observed behavior privately. Never use live student documents as test fixtures.

| Journey | Pass |
|---|---|
| New student | Outside-team email arrives; link verifies; mobile and desktop dashboard open in English and Hindi. |
| Staff upload | Designated account can submit only a new permitted file; student, wrong email and unrelated admin cannot upload. |
| Academic review | Raw and effective text are distinguishable; stale revisions fail; student cannot inspect private pages; reviewer cannot publish. |
| Catalog/publication | Exact branch, scheme, semester and subject are confirmed; approved staging release appears; withdrawal makes it disappear. |
| PYQ and Tutor | User can verify page and revision. Out-of-scope questions abstain rather than claiming unsupported facts. |
| Photo Solver | Clear and unclear photos, edited numbers and mixed language require the correct confirmation or abstention. |
| Operational recovery | Safe errors are visible, retry recovers without duplication, staging restore recovers the agreed record set. |

Keep a case ID, commit version, locale, device category, expected and observed result, pass/fail, and severity. Do not collect screenshots containing identifiable course-account data without consent. Keep real evaluation inputs and evidence in authorized storage; the separate evaluation gate checks their presence.

## 30 · Supervised pilot and feedback

Start with one verified scheme, one subject and a small consented student group. Name a review owner and a rollback owner. Collect weekly feedback on missing material, incorrect citations, OCR edits and confusing flows through a private channel. Triage factual or privacy issues before adding features. Compare against the prior build on the same permission-cleared evaluation cases; do not treat generated answers as new official content. Expand to additional branches and programs only when their source and approval workflow is verified. Pause if a false citation or unauthorized disclosure cannot be contained promptly.

**Do not mark launch, acceptance or pilot complete without recorded evidence.** Draft release code and reproducible checks are deliverables, not production sign-off.


## Keeping stacked pull requests mergeable

- Keep an implementation PR pointed at its prerequisite branch while that prerequisite is still under review. Once it lands, check which commits and file changes already reached the default branch. Incorporate the current default branch into the remaining feature branch, retarget the PR, and rerun CI on the new candidate. Do not merge the child into an already-merged prerequisite.
- Before a merge, commit or otherwise preserve local changes, fetch the exact current target, then use a clean worktree or `git merge-tree --write-tree HEAD origin/main` to check the prospective merge without altering either branch. If both branches edit the same lines, resolve the specific changes together and review the resulting diff; never blindly prefer one entire side.
- Treat a file conflict and a failing check as separate blockers. Review only the remaining feature diff, and require the verification checks to pass on that exact head before merging. Feature-branch sync is not approval to merge or deploy.
