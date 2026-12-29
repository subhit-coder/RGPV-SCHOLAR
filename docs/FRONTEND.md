# React application and design system · Module 17

## What students can do now

Open the [local home page](http://127.0.0.1:5173/) in English or Hindi, change the theme, explore four study tools, take a three-step tour and read the FAQs. **Find a study tool** searches the tool descriptions on this page. For example, searching for `exam` brings up the PYQ Explorer guide. No search text leaves the browser. The guides describe workflows under development. They contain no simulated answers, student records or historical exam questions.

The [status page](http://127.0.0.1:5173/status) checks the real FastAPI process. **Get started** opens registration and **Sign in** opens the [student authentication screens](STUDENT_AUTH.md). Signed-in students can open the [academic dashboard](DASHBOARD.md) and [AI Tutor](CHAT_UI.md). The chat reader loads Markdown, fenced code and math support on demand. Photo input, the standalone exam explorer and admin screens remain future work.

## Run on Windows

The verified environment used Node.js 24.18.0, npm 11.16.0 and desktop Chrome. Install from the repository root. Keep the backend and frontend environments separate.

```powershell
node --version
npm.cmd --version
Set-Location frontend
npm.cmd ci --ignore-scripts
npm.cmd run dev
```

The development server binds to `127.0.0.1:5173`. The landing page works on its own. For the status check, open a second terminal in the repository root and run the [installed backend](../README.md#run-locally-on-windows).

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log
```

Use Ctrl+C to stop each server. The commands above cover the public overview and liveness check. For real authentication, start the [configured backend](STUDENT_AUTH.md#local-setup) instead. The only frontend setting is the optional public `VITE_API_ORIGIN` in [frontend/.env.example](../frontend/.env.example). To override it, set the variable in the frontend process or `frontend/.env.local` and restart Vite. Development defaults to `http://127.0.0.1:8000`. A production build defaults to the same origin. Set a separate HTTPS API origin before building for split hosting. Allow that precise client origin on the backend. Keep secrets outside [Vite's client environment](https://vite.dev/guide/env-and-mode.html).

## Architecture and dependency choices

The [manifest](../frontend/package.json) declares the frontend stack separately from Python. The [npm lockfile](../frontend/package-lock.json) pins the exact resolved versions. Check the Node engine and peer ranges before upgrading. Re-run the checks below after each lockfile change.

| Responsibility | Implementation and reason |
| --- | --- |
| Application shell | [React](https://react.dev/learn/build-a-react-app-from-scratch) 19.3.1 with [TypeScript](https://www.typescriptlang.org/download/) 7.1.2. [main.tsx](../frontend/src/main.tsx) mounts one React root and one query client. [tsconfig.json](../frontend/tsconfig.json) enables strict type checking and checks indexed access. |
| Bundling and styling | [Vite](https://vite.dev/guide/) 8.4.6 with [Tailwind CSS](https://tailwindcss.com/docs/installation/using-vite) 4.3.5 via [vite.config.ts](../frontend/vite.config.ts). Tailwind utilities handle layout. CSS variables keep component colors consistent across themes. The build runs the type checker before bundling. |
| Navigation | [React Router](https://reactrouter.com/start/declarative/installation) 8.5.5 maps `/` and `/status` in [App.tsx](../frontend/src/App.tsx). The catch-all route offers a link back home. Section links use hash fragments. A static host needs a fallback to `index.html` for UI paths while preserving API and asset routes. |
| Network state | [TanStack Query](https://tanstack.com/query/latest/docs/framework/react/installation) 5.109.0 manages a cancellable liveness request, loading, failure and explicit retry in [status.tsx](../frontend/src/status.tsx). The tool finder and tour use local React state because they need no server data. |
| Presentation | [Landing.tsx](../frontend/src/Landing.tsx) renders the hero, tools, tour, dialog and FAQ. [content.ts](../frontend/src/content.ts) constrains both languages to the same data shape. English and Hindi cover the interface. Hinglish is a question language for the academic service. |
| Assets | [Lucide](https://lucide.dev/guide/packages/lucide-react) supplies common icons. [Fontsource](https://fontsource.org/docs/getting-started/variable) supplies bundled Latin variable fonts. Devanagari uses the system fallback. The build includes [Inter](../frontend/public/licenses/inter.txt) and [Plus Jakarta Sans](../frontend/public/licenses/plus-jakarta-sans.txt) license notices. |

A statically built client keeps the existing FastAPI server independent. Server-side rendering would require an additional runtime and a separate deployment design. Browser history makes page links readable, with the hosting fallback described above. Local UI state keeps the search and tour responsive even when the backend is stopped.

## Design and interaction rules

- [styles.css](../frontend/src/styles.css) defines surface, text, accent, border and feedback colors. The light palette pairs dark navy text with violet actions. The dark palette uses lighter violet text on charcoal surfaces. Amber highlights the RGPV name. Use semantic tokens when adding screens.
- [landing.css](../frontend/src/landing.css) defines the hero, tool grid and FAQs. The landing page has a maximum content width of 1,200 px. The layout changes from four to two to one tool per row. The mobile menu supports keyboard focus and Escape. The skip link, visible focus rings and reduced-motion rules also apply to the status and missing-page screens.
- [index.html](../frontend/index.html) loads [appearance.js](../frontend/public/appearance.js) before the React entry point. A saved theme wins over the OS preference. The settings `scholar-theme` and `scholar-language` work for the current visit even if storage is blocked. A separate `scholar-session-active` flag tells the browser when to try restoring an account. It grants no access.
- [ui.tsx](../frontend/src/ui.tsx) contains `Button`, `Modal`, `SearchField`, `Notice` and `Skeleton`. Give icon-only controls accessible labels. Native dialogs handle keyboard focus and Escape. Show a clear action when filtering returns nothing. The status page uses a loading skeleton, plain-language errors and a manual retry.
- The [independent book and sparkle mark](../frontend/public/mark.svg) and [robot illustration](../frontend/public/scholar.png) are local assets. The illustration is decorative and has empty alternative text. The header and footer carry the product identity. The footer and FAQ explain that the project is independent.

## Data flow and safety

1. `App` reads language and appearance settings. Public page text renders through React. No model output or user HTML is injected.
2. `StudyDialog` matches local labels, descriptions and keywords. Leaving the dialog clears the query. A guide describes the tool and states the student access limitation.
3. Opening `/status` runs `checkHealth` using [GET /health/live](API_DOCUMENTATION.md#get-healthlive), with cookies omitted, redirects rejected and a five-second deadline. A 200 response with `status` equal to `ok` means FastAPI answered. Timeouts, invalid payloads and connection failures show a retry button. No error body is rendered.
4. A successful liveness check says nothing about Supabase connectivity, AI model readiness or published material. Use backend diagnostics separately. Keep credentials out of public environment variables, local storage and URL parameters. See [web client security](SECURITY.md#public-web-client).

## Verification and troubleshooting

Run from `frontend/` with both project environments installed. [Playwright](https://playwright.dev/docs/intro) uses local Chrome on Windows. [The runner](../frontend/playwright.config.ts) starts missing loopback servers for the tests and reuses existing ones. Use the default local API origin for this suite. The port 4173 bundle preview uses production defaults, so the separate development API is not assumed there.

```powershell
npm.cmd run check
npm.cmd run build
npm.cmd test
npm.cmd run test:e2e
npm.cmd run preview
```

- [Biome](https://biomejs.dev/guides/getting-started/) checks TypeScript and JSX using [biome.json](../frontend/biome.json). [Vitest](https://vitest.dev/guide/) and [Testing Library](https://testing-library.com/docs/react-testing-library/intro/) run [16 unit and component tests](../frontend/tests/app.test.tsx). jsdom simulates modal open and close methods for the component test.
- [Six browser tests](../frontend/tests/landing.spec.ts) cover real browser dialogs, links, keyboard interaction, tour navigation, narrow layouts, language and theme changes, and status recovery. An intentionally blocked request shows the offline state. After the block is removed, the real FastAPI response must be 200. [Automated accessibility checks](https://playwright.dev/docs/accessibility-testing) use axe on the English light and dark home page and the Hindi mobile dialog.
- The [development log](DEVELOPMENT_LOG.md) records the run. Browser resizing cannot establish physical device support, and automated rules cannot replace manual screen reader testing.

| Manual check | Expected result or diagnostic |
| --- | --- |
| Use Tab, Enter and Escape on a tool card. | The modal opens, announces its heading and returns focus to its trigger after dismissal. |
| Search for `exam`, then `zzqq`. | A matching guide appears first, then the empty state with a clear action. |
| Select Hindi, switch themes and reload. | Both settings survive reload when browser storage is available. Check the browser font fallback for missing Hindi glyphs. |
| Stop the local API, open `/status`, restart it and choose **Check again**. | The status changes from unavailable to responding. If it fails, compare the hostname, port and configured web origin. Keep `localhost` and `127.0.0.1` consistent. |
| Refresh a deep link on a deployed static host. | A hosting 404 indicates a missing history fallback. Check the routing rule before changing React components. |

## Interview practice

1. Why does the status check belong in TanStack Query while the tool search uses local component state?
2. Why can a 200 response from `/health/live` coexist with an unavailable database?
3. What can a native dialog test in Chrome reveal that a simulated jsdom test misses?

**Exercise** — Add another FAQ in both languages about what happens when no verified paper is available. Add a keyboard test that opens it, verifies the answer and closes it. Check the layout at 320 px with dark mode enabled.

## Illustration source

The built-in imagegen tool generated [frontend/public/scholar.png](../frontend/public/scholar.png) using this prompt.

> Create a single original premium 3D mascot illustration cut out on a truly transparent background for the right side of an Indian university study app homepage. Slightly landscape, composition about 1.25:1 width to height. A delightful small white satin ceramic study robot floats in mid-air, turned about 15 degrees toward viewer left, looking at us, wearing a dark indigo-violet graduation mortarboard with a golden tassel on viewer right. Its big soft rounded rectangular head has a recessed glossy near-black navy face screen, two luminous light lilac vertical oval eyes with catchlights and a tiny happy curved lilac smile. Purple round ear covers, subtle lilac edge details. Its small white articulated hands are holding open and reading a big real vivid violet hardcover textbook with thick curved cream paper pages, a gold bookmark, a simple small white four-point sparkle symbol on the cover and absolutely no writing. A small round white body and two small white rounded feet peeking out below the book in a playful floating pose. Main robot is big, stylized but extremely polished, sophisticated 3D product render, not flat vector. To the left near mid-height floats a small tilted 3D orange-yellow pencil, to the right near lower middle floats a small tilted stack of two chunky books in periwinkle and aqua with cream pages and bookmark. Add two small softly rounded 3D four-point sparkle stars in gold and lavender balanced around the head. Maintain air between objects. Express joy and curiosity through a slight head tilt and dynamic asymmetry. Soft diffused studio key light upper left, beautiful global illumination, gentle ambient occlusion and periwinkle bounce light, rich saturated iris-purple, luminous white, selective sunshine yellow accents. Entire silhouette fully visible with a small safe margin around edges. No ground, no floor shadow, no background, no environment, no text or letters, no watermark, no typography, no cards, no panels, no extra accessories. Deliver only the transparent 3D illustration.
