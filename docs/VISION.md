# Image questions · Module 16

## Objective

A student photographs a printed question, checks the transcription and gets a solution within the selected syllabus. A single wrong digit or arrow can change the answer. Recognition and solving therefore use [two authenticated requests](API_DOCUMENTATION.md#question-images). Even a clearly printed question requires confirmation. The student can correct symbols or pick one question from a page.

## How it works

1. [FastAPI](../backend/app/main.py) creates a signing key, two recognition slots and a six-upload-per-minute quota per student. The shared write guard also limits requests by IP. [The upload route](../backend/app/api/vision.py) validates the session before parsing the form. `read_image` limits the stream even when the client omits its size. It caps file bytes at 8 MB, limits form overhead and headers, times out after 20 seconds and closes both complete and incomplete parts. The in-memory spool threshold exceeds the request limit.
2. [The worker](../backend/app/vision/worker.py) compares filename, declared media type and file signature. It verifies [the OCR packs](../backend/app/extraction/languages.py) and sends bytes through a pipe to a disposable Python process. Only selected operating system variables are forwarded. A 30-second timeout bounds that process. See the [OWASP file upload guidance](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html) for why several checks are needed.
3. [The decoder](../backend/app/vision/recognize.py) uses [Pillow's restricted image reader](https://pillow.readthedocs.io/en/stable/reference/Image.html#PIL.Image.open), checks for one frame and bounds both dimensions and total area before loading pixels. A compressed file can be small but expand to a huge bitmap. `sanitize` applies [EXIF orientation](https://pillow.readthedocs.io/en/stable/reference/ImageOps.html#PIL.ImageOps.exif_transpose), scales the longest edge to at most 2,200 pixels, flattens transparency onto white and clears metadata. `ocr` sends a clean grayscale rendering to [PyMuPDF's in-memory OCR](https://pymupdf.readthedocs.io/en/latest/pixmap.html#Pixmap.pdfocr_tobytes) with English and Hindi Tesseract data.
4. [The preview service](../backend/app/vision/confirmation.py) splits likely numbered questions or question marks into at most ten candidates. A blank image, unclear arrow or excessive text produces guidance without a receipt. Segmentation is heuristic. Check complete wording, especially when multiple lines contain instructions. [The schemas](../backend/app/vision/schemas.py) require a single confirmed question and constrain the selection.
5. `check` verifies a ten-minute receipt with a fixed algorithm and audience using [PyJWT](https://pyjwt.readthedocs.io/en/stable/api.html). It checks the current user and session, expiry, candidate count and kind. The signed payload is readable and contains identifiers. Keep it private. It omits text and pixels, so corrections are allowed. A valid receipt proves an upload occurred. It cannot prove the student read or accurately copied the original. Retries within its lifetime consume normal quotas. A restart invalidates outstanding receipts. Multiple server processes would need consistent key management and shared limits.
6. [The solver](../backend/app/vision/solve.py) validates academic scope for supported local answers. Other academic questions go through [the existing router](../backend/app/api/query.py). [Classification](../backend/app/routing/classify.py) and [routing](../backend/app/routing/service.py) direct image requests on the JSON endpoint to the separate upload flow.

## What can be solved

| Input | Result and boundary |
| --- | --- |
| `2x + 3 = 11` | `linear` rearranges terms, simplifies, divides and substitutes. It returns `x = 4`. Each side may contain one x term followed by a constant, or an integer alone. Signed integers have up to seven digits. Exact fractions preserve results such as 1/3. A zero coefficient leads to either no solution or all real numbers. No user expression runs as code. |
| `START -> READ -> END` | `flow` looks for two to four isolated horizontal boxes with continuous shafts and right-facing arrowheads. `path` follows up to eight distinct confirmed labels, counting transitions. It does not assign meaning to the labels. A branch, loop, complex network or unclear direction needs a description. |
| Printed academic question | Confirmed text uses published scope, [retrieval](RETRIEVAL.md) and [cited answers](ANSWERS.md). Steps preserve the supported sentences in order. A citation can support a definition without supporting a full derivation. Keep the nested evidence visible. |
| Exam history | The [PYQ service](PYQ.md) looks up verified records. Missing evidence can produce an empty list of steps. The model cannot invent a past paper. |

## Data handling and alternatives

The local OCR design reuses existing language packs and avoids per-image provider fees. The application does not put student images or previews into Supabase Storage, database tables or a chat. A separate chat submission can save the student's text under [chat retention rules](CONVERSATIONS.md). Supabase still checks accounts, sessions and published scope. Academic queries can send filters, a search vector and usage metadata to the database. E5 and Qwen3 run locally. The application schema stays at `0012_chat`.

This is application-level retention behavior. A browser, proxy, swap file, crash dump or third-party monitoring tool can retain copies independently. Disable body logging and disk buffering where appropriate, avoid logging filenames, receipt tokens and transcriptions, and restrict the decoder's OS resources and network access before deployment. Process isolation alone cannot enforce all of these controls. See [security notes](SECURITY.md).

A hosted multimodal provider could be evaluated for handwriting or harder diagrams. It would receive student content and may retain inputs or logs under its own terms. Review consent, region, model training use, retention periods, deletion, cost and measured accuracy before enabling it. There is no remote vision fallback in this module.

## Windows setup and testing

Start in the project root with the [local backend tools](../README.md#run-locally-on-windows). [The dependency file](../backend/pyproject.toml) and [lockfile](../backend/uv.lock) pin [Pillow 13.0.0](https://pypi.org/project/pillow/13.0.0/#files). No new credential is required. The language verifier uses `.tools\tessdata` by default. Set `SCHOLAR_TESSDATA` only for a custom directory containing both pinned files. Run the install command once if the packs are missing. It downloads missing language data and verifies checksums.

```powershell
Push-Location backend
..\.tools\bin\uv.exe sync --locked --no-build --link-mode copy
.\.venv\Scripts\python.exe -m app.extraction.languages --install
.\.venv\Scripts\python.exe -m app.extraction.languages
.\.venv\Scripts\python.exe -m app.vision.evaluate
.\.venv\Scripts\python.exe -m pytest -q tests/test_vision.py tests/test_vision_api.py tests/test_routing.py
.\.venv\Scripts\python.exe -m pytest -q -m "not cloud"
Pop-Location
```

[Generated fixtures](../backend/app/vision/evaluate.py) exercise real OCR without student files. [Recognition tests](../backend/tests/test_vision.py) cover formats, orientation, limits, token handling and solvers. The real OCR tests skip if packs are absent. [HTTP tests](../backend/tests/test_vision_api.py) check access, throttling, malformed forms, cleanup and dispatch. [Routing tests](../backend/tests/test_routing.py) cover the JSON handoff.

For the integrated exercise, the [development launcher](../scripts/supabase-dev.ps1) uses the existing protected Supabase credentials and [local model assets](ANSWERS.md). The [rollback fixture](../backend/app/db/verify_retrieval.py) supplies synthetic identities and reviewed sources to the [vision verifier](../backend/app/db/verify_vision.py). The API runs through FastAPI TestClient with injected identities. PostgreSQL uses real session and role checks. No real syllabus needs to be published.

```powershell
.\scripts\supabase-dev.ps1 -Action VerifyVision
```

### Manual checks

1. Start `.\scripts\supabase-dev.ps1 -Action Serve` and open [local Swagger UI](http://127.0.0.1:8000/docs). Authenticate locally as a development student. Set `X-Scholar-Client` to `web` on both operations. Keep tokens out of screenshots and chat.
2. Upload a clear synthetic JPEG of `2x + 3 = 11` in the `image` field. Inspect the 201 preview. Repeat with a plain white PNG. Expect `unreadable` and no receipt for the blank page.
3. With the first receipt and a published catalog selection, try `confirmed` set to false and expect 422. Then confirm the corrected text and check all four steps, including the substitution. The private AIML drafts cannot be selected. Use `VerifyVision` for the complete positive test while the catalog is private.
4. Upload a page with two numbered questions. Omit `question_number` and expect 422. Select the second candidate, correct its text, then submit it. Retry after ten minutes and expect 404.

### Troubleshooting

- **413 or 415** — Crop the image and export one genuine JPEG, PNG or WebP. Changing the extension alone leaves the original bytes unchanged.
- **422** — Check dimensions, multipart field name, candidate number, boolean confirmation and catalog selection. A client should let its multipart library set the boundary.
- **404** — Check for a restarted server, new login, expired receipt or withdrawn syllabus. Request a fresh preview if the receipt expired.
- **429 or 503** — Respect `Retry-After`. Verify the language files, retry a smaller crop and check local model readiness. Never print private requests while debugging.

## What was verified

Generated English text matched the DBMS question exactly. The Hindi sample `भारत परीक्षा विज्ञान 12345` lost its spaces. Check Hindi word boundaries manually. The JPEG equation yielded four steps. A WebP with two questions required a choice. The rightward chart yielded two transitions. Left-facing and missing arrows triggered clarification. Handwriting, real phone photos and general diagram accuracy remain unmeasured.

The [development run](DEVELOPMENT_LOG.md) matched the answer to the exact quotation on synthetic page 2, rejected the wrong student, mismatched subject and unconfirmed text, detected syllabus withdrawal and rolled back all fixture data. No browser UI was involved.

## Interview practice

1. Why do we check compressed bytes, decoded pixel count and frame count separately?
2. What does the signed receipt establish when the student can edit the question? What happens when the server restarts?
3. Why should an equation solver, a cited concept answer and an exam-history request follow different paths?

**Exercise** — Add a generated two-question image containing `3x + 1 = 2` and `x + 1 = x`. Test the missing selection first. Then confirm each choice, verify the fraction and the no-solution case, and explain what would happen if OCR dropped the plus sign.
