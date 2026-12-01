# Force Re-import UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the user force a full re-import of all IMDb datasets from the UI — a `force` checkbox in the Trigger Ingest form and a `REIMPORT ALL` button in the header.

**Architecture:** Frontend only. `POST /api/ingest` already accepts `{"force": true}`; the UI could not send it, so a browser-triggered refresh was a silent no-op (`IngestDataset.run()` skips any dataset that already has a completed row unless `force=true`, `backend/app/src/import_base.py:148`). Task 1 teaches the generic endpoint-form machinery a boolean field type so the Trigger Ingest form can send `force`. Task 2 adds a self-contained header component that posts `{"force": true}` directly.

**Tech Stack:** React 19, TypeScript 5.9, Tailwind CSS 4, Vite 7.

**Spec:** docs/superpowers/specs/2026-12-02-force-reimport-ui-design.md

## Global Constraints

- Frontend only: no backend, schema, or API change. `POST /api/ingest` already accepts `force`.
- No new npm dependencies. The repo has no frontend test runner and none is added — verification is `typecheck` + `lint` + `build` plus the explicit browser checks in each task.
- Styling uses only the existing zinc/amber palette already used in `frontend/src/components/`.
- Prettier and eslint run with the repo configs (`npm run --prefix frontend format:check`, `npm run --prefix frontend lint`).
- One commit per task, conventional-commit message.
- The app is an API console: every control maps to an existing documented endpoint. Do not invent endpoints.

## Review Focus

1. `API_TOKEN` is set → the header button's POST must carry `Authorization: Bearer <token>`; without it the request fails with 401 and the user gets a bare failure message.
2. An import is already running → the API answers 409 → the button must say "An import is already running", not "Reimport started".
3. The user dismisses the confirmation dialog → no request may be sent (a full re-import downloads ~30 GB).
4. Checkbox unchecked → the Trigger Ingest request must not force a re-import; the previous skip behaviour stays intact.
5. The user clicks the button twice → the second click must not start a second import (API answers 409) and the button must not stay stuck in "Starting...".

---

### Task 1: `force` checkbox in the Trigger Ingest form

**Files:**
- Modify: `frontend/src/types/api.ts` (`FieldType`, `FieldValue`)
- Modify: `frontend/src/config/endpoints.ts` (fields of the `ingest` endpoint)
- Modify: `frontend/src/lib/request-builder.ts` (`normalizeFieldValue`)
- Modify: `frontend/src/components/InputArea.tsx` (render a checkbox for boolean fields)

**Interfaces:**
- Consumes: `EndpointField`, `FieldType`, `FieldValue`, `EndpointFormValues`, `normalizeFieldValue(field, rawValue)`.
- Produces:
  - `FieldType` gains the member `"boolean"`.
  - `FieldValue` gains the member `boolean` (form values stay strings; the parsed body value is a real boolean).
  - A boolean endpoint field renders as a checkbox and is sent as a JSON boolean in the request body.

- [ ] **Step 1: Extend the field types**

In `frontend/src/types/api.ts`:

```ts
export type FieldType = "text" | "number" | "list" | "boolean";
export type FieldValue = string | number | string[] | boolean | undefined;
```

- [ ] **Step 2: Declare the `force` field on the ingest endpoint**

In `frontend/src/config/endpoints.ts`, append to the `fields` array of the endpoint with `id: "ingest"`:

```ts
      {
        key: "force",
        label: "Force re-import (re-download and re-merge)",
        in: "body",
        type: "boolean",
        defaultValue: "false",
      },
```

- [ ] **Step 3: Map the boolean field to a real boolean**

In `frontend/src/lib/request-builder.ts`, inside `normalizeFieldValue`, add this branch before the generic empty-string fallback:

```ts
  if (field.type === "boolean") {
    return value === "true";
  }
```

A boolean field always holds `"true"` or `"false"` (the checkbox writes `String(checked)`), so the body carries `force: true|false` instead of a string. Unchecked therefore sends `"force": false`, which the API treats exactly like the default.

- [ ] **Step 4: Render boolean fields as a checkbox**

In `frontend/src/components/InputArea.tsx`, inside the `config.fields.map(...)` callback, branch on `field.type === "boolean"` and render this instead of the text input:

```tsx
<label key={field.key} className="flex items-center gap-2 text-sm text-zinc-300">
  <input
    type="checkbox"
    checked={values[field.key] === "true"}
    onChange={(event) =>
      onFieldChange(field.key, String(event.target.checked))
    }
    className="h-4 w-4 accent-amber-500"
  />
  <span>{field.label}</span>
</label>
```

- [ ] **Step 5: Verify the build**

Run: `npm run --prefix frontend typecheck && npm run --prefix frontend lint && npm run --prefix frontend build`

Expected: typecheck silent, eslint silent, vite build succeeds.

- [ ] **Step 6: Verify against the live API**

The API echoes the request body, so the echo proves the boolean reached the server.

```bash
# terminal 1
cd backend/app; ../../.venv/Scripts/python.exe -m uvicorn main:app --port 8000 --host 127.0.0.1
# terminal 2
npm run --prefix frontend build
```

Open `http://127.0.0.1:8000/#ingest` and:

1. Leave "Force re-import" unchecked → Send Request → the response JSON shows `"force": false` and no import starts.
2. Check "Force re-import", set Datasets to `title.ratings.tsv` → Send Request → the response JSON shows `"force": true`; the IngestProgress panel shows `title.ratings.tsv` running; after it finishes, the dropdown in the header shows today's date for `title.ratings.tsv`.

Expected: the checkbox visibly changes the request, and the forced run produces a fresh completed import (a new row in `import_tasks`).

- [ ] **Step 7: Commit**

```bash
git add frontend/src/types/api.ts frontend/src/config/endpoints.ts frontend/src/lib/request-builder.ts frontend/src/components/InputArea.tsx
git commit -m "feat: send the force flag from the trigger ingest form"
```

---

### Task 2: "REIMPORT ALL" button in the header

**Files:**
- Create: `frontend/src/components/ReimportButton.tsx`
- Modify: `frontend/src/components/AppHeader.tsx` (render the button next to `DatasetStatus`)
- Modify: `README.md` (one line in the "Ingest data" section)

**Interfaces:**
- Consumes: the `token` prop that `AppHeader` already receives.
- Produces: `export function ReimportButton({ token }: { token: string })` — renders a button; on confirm it POSTs `{"force": true}` to `/api/ingest` with the bearer token and shows the outcome as short text next to the button.

- [ ] **Step 1: Create the button component**

Create `frontend/src/components/ReimportButton.tsx` with this export:

```tsx
export function ReimportButton({ token }: { token: string })
```

(No explicit return type — the other components in this folder do not annotate it either.)

Behaviour it must implement (the exact strings below are pinned — the verification step in Step 4 reads them off the screen):

- State: `busy` (boolean) and `message` (string, empty when there is nothing to show).
- Label: `Reimport All` while idle, `Starting...` while `busy`; the button is `disabled` while `busy`.
- Click handler:
  1. Ask for confirmation with `window.confirm` using the text: `Re-import all datasets? IMDb publishes full dumps, so this re-downloads every dataset (~30 GB) and takes hours.` If the user dismisses the dialog, return immediately — no request is sent.
  2. Set `busy` to true and clear `message`.
  3. `POST /api/ingest` with the body `{"force": true}`, header `Content-Type: application/json`, and — only when `token` is non-empty — `Authorization: Bearer ${token}`.
  4. Map the outcome to `message`:
     - status 409 → `An import is already running`
     - any other non-2xx status → `Failed to start import (${status})`
     - 2xx → `Reimport started`
     - network error (the request throws) → `Failed to start import`
  5. Set `busy` back to false in a `finally` block, so the button never stays stuck in `Starting...`.
- The `message` is rendered as short text next to the button; an empty message renders nothing.
- Styling: zinc/amber classes consistent with the rest of the header (the button is an amber-outlined action, the message is muted text).

- [ ] **Step 2: Render it in the header**

In `frontend/src/components/AppHeader.tsx`, import it and render it directly after the `DatasetStatus` element inside the header's `flex flex-wrap items-center gap-2 text-xs` container:

```tsx
import { ReimportButton } from "./ReimportButton";
```

```tsx
<DatasetStatus token={token} refreshKey={statusRefreshKey} />
<ReimportButton token={token} />
```

- [ ] **Step 3: Verify the build**

Run: `npm run --prefix frontend typecheck && npm run --prefix frontend lint && npm run --prefix frontend build`

Expected: typecheck silent, eslint silent, vite build succeeds.

- [ ] **Step 4: Verify the button against a mock API**

Clicking the real button would start a ~30 GB import, so verify against a throwaway mock server that serves the built frontend and stubs the API. Write it to the temp directory (not into the repo):

`C:\Users\belet\AppData\Local\Temp\opencode\mock_api.py`

```python
import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DIST = Path(r"E:\Project\imdb-db\frontend\dist")
calls = {"ingest": 0}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(DIST), **kwargs)

    def _json(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api":
            return self._json(200, {"has_auth": True})
        if self.path == "/api/status":
            return self._json(
                200,
                {
                    "last_updated_at": "2026-12-01T10:00:00+00:00",
                    "datasets": [
                        {"dataset_name": "title.ratings.tsv", "last_updated_at": "2026-12-01T10:00:00+00:00"}
                    ],
                },
            )
        if self.path == "/api/ingest/progress":
            return self._json(
                200,
                {
                    "is_running": False,
                    "started_at": None,
                    "finished_at": None,
                    "elapsed_seconds": 0,
                    "total_count": 0,
                    "completed_count": 0,
                    "percent": 0,
                    "active_datasets": [],
                    "current_dataset": None,
                    "current_detail": None,
                    "stage_steps": [],
                    "items": [],
                },
            )
        return super().do_GET()

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length).decode()
        calls["ingest"] += 1
        print(f"POST /api/ingest auth={self.headers.get('Authorization')} body={raw}", flush=True)
        if calls["ingest"] > 1:
            return self._json(409, {"detail": "Another ingest is already running."})
        return self._json(200, {"message": "Ingest task scheduled", "data_set": ["all"], "force": True})


ThreadingHTTPServer(("127.0.0.1", 8001), Handler).serve_forever()
```

Run `python C:\Users\belet\AppData\Local\Temp\opencode\mock_api.py`, then in the browser open `http://127.0.0.1:8001/` and:

1. The app asks for a token (the mock reports `has_auth: true`) → enter `test-token` and submit → the header appears.
2. Click "Reimport All" → dismiss the confirmation dialog → the mock log shows **no** new POST line.
3. Click "Reimport All" → accept the confirmation → the message next to the button reads "Reimport started" and the mock log shows `POST /api/ingest auth=Bearer test-token body={"force": true}`.
4. Click "Reimport All" → accept → the message reads "An import is already running" (the mock answers 409 from the second POST on) and the button is not stuck in "Starting...".

Expected: steps 2–4 pin Review Focus items 3, 1, 2 and 5.

- [ ] **Step 5: Document the control**

In `README.md`, in the "Ingest data" section, extend the sentence about `"force": true` with: the UI exposes it as the "Force re-import" checkbox in the Trigger Ingest form and as the "REIMPORT ALL" button in the header.

- [ ] **Step 6: Commit**

```bash
git add frontend/src/components/ReimportButton.tsx frontend/src/components/AppHeader.tsx README.md
git commit -m "feat: add a reimport all button to the header"
```

---

### Task 3: Full verification and documentation of the change

**Files:**
- Modify: `docs/superpowers/specs/2026-12-02-force-reimport-ui-design.md` (status line only)

**Interfaces:**
- Consumes: everything from Tasks 1 and 2.
- Produces: a verified tree and a design doc marked as implemented.

- [ ] **Step 1: Run the whole verification set**

```bash
npm run --prefix frontend typecheck
npm run --prefix frontend lint
npm run --prefix frontend format:check
npm run --prefix frontend build
.venv\Scripts\python.exe -m pre_commit run --all-files
```

Expected: every command silent or successful; `pre_commit` reports every hook as Passed.

- [ ] **Step 2: Mark the design doc as implemented**

Change the status line in the design doc to `Status: implemented`.

- [ ] **Step 3: Commit**

```bash
git add docs/superpowers/specs/2026-12-02-force-reimport-ui-design.md
git commit -m "docs: mark the force re-import design as implemented"
```
