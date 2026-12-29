# Integrated evaluation and release evidence (Module 23)

Run from the reviewed candidate commit, using the same pinned artifacts and
configuration planned for staging. Run only with permission-cleared documents and
photos. Do not place originals, student details or access links in Git.

## 1. Repeatable synthetic checks

The generated/synthetic inputs in this repo test technical contracts, not official
RGPV exam coverage or end-user accuracy. Run from `backend/`:

```sh
uv sync --locked
uv run --no-sync python -m pytest -q -m "not cloud" tests/test_release_evaluation.py tests/test_answers.py tests/test_routing.py tests/test_pyq.py tests/test_chat.py tests/test_vision.py tests/test_vision_api.py tests/test_storage.py
```

Then run `npm ci`, `npx playwright install chromium`, and
`npm run test:e2e -- auth.spec.ts dashboard.spec.ts admin.spec.ts chat.spec.ts study.spec.ts`
from `frontend/`. Use the backend virtual environment created above. Browser
fixtures intercept their dependencies; a successful fixture test is not evidence of
a live Inbox, Supabase login, private upload or model response.

On a model-equipped isolated machine, additionally run
`uv run --no-sync python -m app.retrieval.evaluate` and
`uv run --no-sync python -m app.vision.evaluate` from `backend/`.
Keep skipped asset-dependent tests out of pass counts. Re-run these after model,
tokenizer, OCR packs, prompt or retrieval changes. See [retrieval](RETRIEVAL.md),
[answers](ANSWERS.md) and [vision](VISION.md) for limitations.

## 2. Human-reviewed staging evidence

Use your own approved student and staff logins in staging, never production.
Give a second reviewer the official source and expected result before showing them
the app's result. Select held-out questions, not calibration examples. Include an
adjacent syllabus/version and cases with similar terms but missing evidence.
Compare exact page, course code, scheme, exam session and revision against the
source; a plausible answer or correct domain alone is insufficient. Test English,
Hindi and Hinglish independently.

Use permitted photos from real phones with glare, rotation, handwriting and
multiple items where available. Remove visible personal details from the test image first. Check that the app
strips image metadata, asks for a clearer crop or clarification when needed, shows
the transcription before solving, and solves the **confirmed** text. Do not
claim all handwriting or diagrams are supported. For the authorized uploader,
test both permitted submissions and denial for the wrong account; confirm duplicate
handling and the original's preservation separately.

Record only opaque case and evidence IDs; keep reviewer notes, source links and
originals in a separate authorized workspace. Do not copy staging traces with
student text, tokens or URLs into this report. Each case has a unique case ID and
unique reference to an independent observation.

## 3. Gate command

`backend/evaluation/release_gate.py` defines the exact schema, category rubric and
minimum counts; every submitted check must be literally true. A failure in one
category or language cannot be averaged away. The minimum case counts are smoke
coverage, not a statistically significant quality claim.

```sh
uv run --project backend --locked python backend/evaluation/release_gate.py /path/to/private/review.json --candidate-commit "$(git rev-parse HEAD)"
```

Shape of the record (this single example does **not** qualify):

```json
{
  "schema": 1,
  "environment": "staging",
  "candidate_commit": "<full candidate commit>",
  "reviewer_id": "reviewer-01",
  "case_source": "authorized_real",
  "inputs_authorized": true,
  "held_out": true,
  "cases": [
    {
      "id": "case-001",
      "category": "grounded_answer",
      "language": "en",
      "checks": {"correct": true, "citation_exact": true, "scope_exact": true},
      "evidence_ref": "evidence-001"
    }
  ]
}
```

Exit 1 blocks release. Exit 0 means the supplied review record meets the schema,
coverage and pass rules, not that the script authenticated the reviewer, executed
staging, verified legal rights, or approved a release. The release approver must
independently verify those facts and sign off on release readiness. Current official
paper/approved syllabus accuracy and student acceptance remain unverified until
such a record exists.
