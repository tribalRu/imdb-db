# Design: force re-import from the UI

Date: 2026-12-02
Status: draft, waiting for approval

## Intent

The database stopped updating: the last completed import in `import_tasks` is from
2026-11-19, and `IngestDataset.run()` skips every dataset that already has a
completed row unless `force=true` (`backend/app/src/import_base.py:148`). The API
already supports `force`, but the UI cannot send it, so a refresh from the browser
is a silent no-op.

This change makes a real re-import possible from the UI: a `force` checkbox in the
Trigger Ingest form, and a one-click "reimport all" button next to the update date.

## Goals

- The user can trigger a forced re-import of all datasets from the header, without
  typing a request body.
- The Trigger Ingest endpoint form can send `"force": true/false` explicitly.
- No backend change: `POST /api/ingest` already accepts `{"force": true}`.

## Non-goals

- No scheduler inside the app (the daily job stays a server-side cron).
- No per-dataset re-import button (option C below was not chosen).
- No new modal/dialog component: the confirmation uses `window.confirm`.
- No changes to the API, the import pipeline, or the schema.

## Constraints

- Frontend has no test runner: verification is `typecheck` + `lint` + `build` plus a
  manual browser check.
- The header button must not be able to start a second import while one is running:
  the API answers `409` in that case, and the button shows that message.

## Approaches considered

1. **Header button "REIMPORT ALL" + checkbox in the form** (chosen). The header
   button is visible from every endpoint, next to the date that looks stale; the
   form checkbox gives granular control over the dataset list.
2. Second button inside the Trigger Ingest panel only. Rejected: the user has to
   navigate to that endpoint, and the date widget (where the problem is noticed)
   stays passive.
3. A "↻" button per dataset in the date dropdown. Rejected for now: N buttons and
   per-dataset request handling for a case the header button already covers.

## The design

### Checkbox `force` in the Trigger Ingest form

- `frontend/src/types/api.ts`: add `"boolean"` to `FieldType`.
- `frontend/src/config/endpoints.ts`: add a field to the `ingest` endpoint:
  `key: "force"`, `label: "Force re-import (re-download and re-merge)"`,
  `in: "body"`, `type: "boolean"`, `defaultValue: "false"`.
- `frontend/src/components/InputArea.tsx`: render `type === "boolean"` fields as a
  checkbox (`checked={values[key] === "true"}`), same zinc/amber styling as the
  other inputs; `onFieldChange` receives `"true"`/`"false"`.
- `frontend/src/lib/request-builder.ts`: `normalizeFieldValue` maps a boolean field
  to `true`/`false`; the value goes into the JSON body as a real boolean.
- Unchecked sends `"force": false`, which the API treats exactly like the default.

### "REIMPORT ALL" button in the header

- New component `frontend/src/components/ReimportButton.tsx` (self-contained, same
  pattern as `DatasetStatus.tsx`: it owns its fetch and its own auth header).
  Props: `token: string`.
- Click → `window.confirm("Re-import all datasets? ...")` → `POST /api/ingest` with
  body `{"force": true}` and the bearer token.
- Result handling: `200` → "Reimport started"; `409` → "An import is already
  running"; anything else → the error text from the response. The message is shown
  as small text next to the button.
- `frontend/src/components/AppHeader.tsx`: render `<ReimportButton token={token} />`
  next to `<DatasetStatus token={token} refreshKey={statusRefreshKey} />`.
- The existing `IngestProgress` panel picks the running import up on its next poll
  (1s while running, 8s while idle) and `onIngestCompleted` already refreshes the
  update date, so no extra wiring is needed.

### Flow

```
click REIMPORT ALL → confirm → POST /api/ingest {"force": true}
   → 200  "Reimport started" → IngestProgress shows progress → date widget updates
   → 409  "An import is already running"
```

## Left to the builder

- Exact styling details of the checkbox and the header button (match the existing
  zinc/amber palette).
- Exact wording of the confirmation and of the status message.
