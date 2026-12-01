# Database Update Date Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Show in the app header when the database was last updated, with a dropdown listing every dataset and its own update date.

**Architecture:** A new `GET /api/status` endpoint aggregates `import_tasks` rows to derive each dataset's update time as `import_start_time + duration` for `status = 'completed'` (no schema change, no Alembic migration). A new `DatasetStatus` React component in the header fetches that endpoint on mount and after every finished ingest, and renders a button plus a dropdown panel.

**Tech Stack:** Python 3.13, FastAPI, SQLModel/SQLAlchemy 2.0 async, PostgreSQL 17, pytest; React 19 + TypeScript + Vite + Tailwind CSS v4.

**Spec:** `docs/superpowers/specs/2026-12-01-db-update-date-design.md`

## Global Constraints

- The update timestamp of a dataset is `import_start_time + duration` taken from rows with `status = 'completed'`; `import_start_time` is timezone-aware UTC.
- No Alembic migration and no new database column.
- `GET /api/status` is served by a new router in `backend/app/api/status.py` and is registered in `backend/app/main.py` with the same `Depends(verify_bearer_token)` dependency as the other API routers.
- Response models live in `backend/app/schemas.py` (Pydantic v2, `BaseModel`).
- Timestamps are compared as `datetime` objects, never as strings: `datetime.isoformat()` omits microseconds when they are zero, so lexicographic comparison of ISO strings is not chronological.
- The frontend adds no dependency; only React + existing Tailwind utilities.
- Backend code style: black with `--line-length=120`, isort with `--profile black -l 120`, flake8 `--max-complexity=12 --max-line-length=120 --extend-ignore=E203,W503`.
- Frontend code style: prettier defaults, eslint with the repo's `frontend/eslint.config.js`.
- The frontend shows dates in the browser's local timezone and keeps the raw UTC ISO value available as a tooltip.
- The frontend has no test runner (`frontend/package.json` has no test script), so frontend behaviour is verified by `typecheck`, `lint`, `build` and a manual check of the running app.

## Review Focus

- A dataset whose newest run failed: the failed run must not become the update date, the last successful run must stay.
- A dataset that was never imported at all: it must appear in the list with a `null` update date, not be omitted.
- A client that sends no bearer token while `API_TOKEN` is configured: `/api/status` must answer `401`, not leak update times.
- The header line must show the newest dataset update, not the oldest, so one stale dataset does not make the whole database look fresh.
- Two updates a fraction of a second apart, one with microseconds and one without: the newer one must win regardless of the ISO string format.

---

### Task 1: Backend status aggregation and endpoint

**Files:**
- Create: `backend/app/api/status.py`
- Modify: `backend/app/schemas.py` (add `StatusResponse`, `DatasetStatus`)
- Modify: `backend/app/main.py` (register the new router)
- Test: `backend/tests/test_core.py` (unit test of the pure helper)
- Test: `backend/tests/test_api_integration.py` (endpoint tests)

**Interfaces:**
- Consumes: `models.ImportTask` (fields `filename`, `import_start_time`, `duration`, `status`), `src.import_handler.SUPPORTED_DATASET_NAMES`, `dependencies.get_session`.
- Produces:
  - `backend/app/api/status.py`: `def build_status_payload(rows: list[tuple[str, datetime, float]]) -> dict[str, Any]` - pure helper, no DB access. Takes `(filename, import_start_time, duration)` tuples of completed imports and returns `{"last_updated_at": str | None, "datasets": [{"dataset_name": str, "last_updated_at": str | None}, ...]}`: one entry per dataset in `SUPPORTED_DATASET_NAMES` order, `last_updated_at` being the UTC ISO-8601 string of the newest completion time (`import_start_time + timedelta(seconds=duration)`) for that dataset or `None` when it was never imported; the top-level `last_updated_at` is the newest completion time across all datasets, or `None` when nothing was ever imported.
  - `backend/app/api/status.py`: `router = APIRouter(prefix="/api", tags=["status"])` with `GET /status` returning `StatusResponse`.
  - `backend/app/schemas.py`: `class DatasetStatus(BaseModel)` with `dataset_name: str` and `last_updated_at: str | None`; `class StatusResponse(BaseModel)` with `last_updated_at: str | None` and `datasets: list[DatasetStatus]`.

- [ ] **Step 1: Write the failing unit test**

Add to `backend/tests/test_core.py` (the file already imports `SUPPORTED_DATASET_NAMES` from `src.import_handler`):

```python
def test_build_status_payload_reports_newest_completion_per_dataset():
    from api.status import build_status_payload

    start = datetime(2026, 11, 19, 12, 0, tzinfo=timezone.utc)
    rows = [
        ("title.basics.tsv", start, 60.0),
        ("title.basics.tsv", start + timedelta(hours=1), 30.0),
        ("title.ratings.tsv", start, 10.0),
    ]

    payload = build_status_payload(rows)
    by_name = {entry["dataset_name"]: entry["last_updated_at"] for entry in payload["datasets"]}

    assert by_name["title.basics.tsv"] == "2026-11-19T13:00:30+00:00"
    assert by_name["title.ratings.tsv"] == "2026-11-19T12:00:10+00:00"
    # never imported -> present with no date
    assert by_name["title.akas.tsv"] is None
    assert len(payload["datasets"]) == len(SUPPORTED_DATASET_NAMES)
    # the newest update across all datasets, not the oldest
    assert payload["last_updated_at"] == "2026-11-19T13:00:30+00:00"


def test_build_status_payload_compares_datetimes_not_iso_strings():
    from api.status import build_status_payload

    start = datetime(2026, 11, 19, 12, 0, tzinfo=timezone.utc)
    rows = [
        ("title.basics.tsv", start, 0.5),
        ("title.ratings.tsv", start, 0.0),
    ]

    payload = build_status_payload(rows)
    by_name = {entry["dataset_name"]: entry["last_updated_at"] for entry in payload["datasets"]}

    # ".5" sorts after "+" lexicographically, but 12:00:00.5 is the newer update
    assert by_name["title.ratings.tsv"] == "2026-11-19T12:00:00+00:00"
    assert payload["last_updated_at"] == "2026-11-19T12:00:00.500000+00:00"


def test_build_status_payload_without_imports():
    from api.status import build_status_payload

    payload = build_status_payload([])

    assert payload["last_updated_at"] is None
    assert all(entry["last_updated_at"] is None for entry in payload["datasets"])
```

Add `from datetime import datetime, timedelta, timezone` to the imports at the top of `backend/tests/test_core.py`.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `.venv\Scripts\python.exe -m pytest backend/tests/test_core.py -q -k build_status_payload`
Expected: FAIL with `ModuleNotFoundError: No module named 'api.status'`

- [ ] **Step 3: Implement the pure helper and the endpoint**

Create `backend/app/api/status.py`:

```python
"""database update status endpoint"""

from datetime import datetime, timedelta
from typing import Any

from dependencies import get_session
from fastapi import APIRouter, Depends
from models import ImportTask
from schemas import StatusResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from src.import_handler import SUPPORTED_DATASET_NAMES

router = APIRouter(prefix="/api", tags=["status"])


def build_status_payload(rows: list[tuple[str, datetime, float]]) -> dict[str, Any]:
    """newest completion time per dataset and across all datasets"""
    latest: dict[str, datetime] = {}
    for filename, import_start_time, duration in rows:
        completed_at = import_start_time + timedelta(seconds=duration)
        current = latest.get(filename)
        if current is None or completed_at > current:
            latest[filename] = completed_at

    datasets = [
        {
            "dataset_name": dataset_name,
            "last_updated_at": latest[dataset_name].isoformat() if dataset_name in latest else None,
        }
        for dataset_name in SUPPORTED_DATASET_NAMES
    ]
    newest = max(latest.values()) if latest else None
    return {"last_updated_at": newest.isoformat() if newest else None, "datasets": datasets}


@router.get("/status", response_model=StatusResponse)
async def get_database_status(session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    """last successful import per dataset"""
    result = await session.execute(
        select(ImportTask.filename, ImportTask.import_start_time, ImportTask.duration).where(
            ImportTask.status == "completed"
        )
    )
    return build_status_payload([(row.filename, row.import_start_time, row.duration) for row in result.all()])
```

Add to `backend/app/schemas.py`:

```python
class DatasetStatus(BaseModel):
    """update time of one dataset"""

    dataset_name: str
    last_updated_at: str | None


class StatusResponse(BaseModel):
    """database update status"""

    last_updated_at: str | None
    datasets: list[DatasetStatus]
```

Register the router in `backend/app/main.py`: add `from api.status import router as status_router` next to the other router imports, and add `app.include_router(status_router, dependencies=[Depends(verify_bearer_token)])` after `app.include_router(ingest_router, ...)`.

- [ ] **Step 4: Run the unit tests to verify they pass**

Run: `.venv\Scripts\python.exe -m pytest backend/tests/test_core.py -q`
Expected: PASS

- [ ] **Step 5: Write the failing integration tests**

In `backend/tests/test_api_integration.py`, extend the existing helper so a test can insert a completed import with a known timestamp:

```python
def _add_import_task(filename: str, status: str, import_start_time: datetime | None = None, duration: float = 0.0) -> None:
    """insert an import task row through the sync engine"""
    ...
    import_start_time=import_start_time or datetime.now(timezone.utc),
    duration=duration,
    ...
```

(the existing body stays, only the signature and the two arguments change).

Then add:

```python
def test_status_reports_dataset_update_times(client):
    started = datetime(2026, 11, 19, 12, 0, tzinfo=timezone.utc)
    _add_import_task("title.ratings.tsv", "completed", import_start_time=started, duration=12.5)

    resp = client.get("/api/status")
    assert resp.status_code == 200
    payload = resp.json()
    datasets = {entry["dataset_name"]: entry["last_updated_at"] for entry in payload["datasets"]}

    assert datasets["title.ratings.tsv"] == "2026-11-19T12:00:12.500000+00:00"
    # the fixture's title.episode.tsv task is not completed -> no update date
    assert datasets["title.episode.tsv"] is None
    # the newest completed update wins, not the oldest
    assert payload["last_updated_at"] == "2026-11-19T12:00:12.500000+00:00"
    assert len(payload["datasets"]) == 6


def test_status_requires_bearer_token_when_configured(client, monkeypatch):
    monkeypatch.setattr("config.API_TOKEN", "secret")

    assert client.get("/api/status").status_code == 401
    ok = client.get("/api/status", headers={"Authorization": "Bearer secret"})
    assert ok.status_code == 200
```

- [ ] **Step 6: Run the integration tests**

Run: `.venv\Scripts\python.exe -m pytest backend/tests/test_api_integration.py -q`
Expected: PASS (SKIPPED when `TEST_DATABASE_URL` is unset - the integration suite is opt-in)

- [ ] **Step 7: Run the whole backend suite and the linters**

Run: `.venv\Scripts\python.exe -m pytest backend/tests -q`
Expected: PASS

Run: `.venv\Scripts\python.exe -m black --line-length=120 --check backend/app backend/tests`
Expected: `All done!` with no files to reformat

Run: `.venv\Scripts\python.exe -m isort --profile black -l 120 --check-only backend/app backend/tests`
Expected: no output

Run: `.venv\Scripts\python.exe -m flake8 --max-complexity=12 --max-line-length=120 --extend-ignore=E203,W503 backend/app backend/tests`
Expected: no output

- [ ] **Step 8: Commit**

```bash
git add backend/app/api/status.py backend/app/schemas.py backend/app/main.py backend/tests/test_core.py backend/tests/test_api_integration.py
git commit -m "feat: add /api/status endpoint with dataset update dates"
```

---

### Task 2: Frontend header status widget

**Files:**
- Create: `frontend/src/components/DatasetStatus.tsx`
- Modify: `frontend/src/types/api.ts` (add `StatusResponse`, `DatasetStatus` types)
- Modify: `frontend/src/components/AppHeader.tsx` (render the widget, accept `statusRefreshKey` prop)
- Modify: `frontend/src/App.tsx` (own the refresh key, bump it when an ingest finishes)

**Interfaces:**
- Consumes: `GET /api/status` returning `StatusResponse` from Task 1 (JSON field names `last_updated_at`, `datasets[].dataset_name`, `datasets[].last_updated_at`).
- Produces:
  - `frontend/src/types/api.ts`: `export interface DatasetStatus { dataset_name: string; last_updated_at: string | null; }` and `export interface StatusResponse { last_updated_at: string | null; datasets: DatasetStatus[]; }`
  - `frontend/src/components/DatasetStatus.tsx`: `export function DatasetStatus({ token, refreshKey }: { token: string; refreshKey: number })` - renders a button with the newest update date and a dropdown listing every dataset with its date; renders nothing when the request fails.
  - `frontend/src/components/AppHeader.tsx`: new prop `statusRefreshKey: number`.
  - `frontend/src/App.tsx`: new state `const [statusRefreshKey, setStatusRefreshKey] = useState<number>(0);` bumped via `setStatusRefreshKey((key) => key + 1)` inside the existing `onIngestCompleted` callback passed to `IngestProgress`.

- [ ] **Step 1: Add the types**

Add to `frontend/src/types/api.ts`:

```ts
export interface DatasetStatus {
  dataset_name: string;
  last_updated_at: string | null;
}

export interface StatusResponse {
  last_updated_at: string | null;
  datasets: DatasetStatus[];
}
```

- [ ] **Step 2: Create the component**

Create `frontend/src/components/DatasetStatus.tsx`:

```tsx
import { useEffect, useState } from "react";
import type { StatusResponse } from "../types/api";

interface DatasetStatusProps {
  token: string;
  refreshKey: number;
}

function formatDate(iso: string): string {
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) {
    return iso;
  }
  return parsed.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function DatasetStatus({ token, refreshKey }: DatasetStatusProps) {
  const [status, setStatus] = useState<StatusResponse | null>(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      try {
        const headers: HeadersInit = { Accept: "application/json" };
        if (token) {
          headers.Authorization = `Bearer ${token}`;
        }
        const response = await fetch("/api/status", { headers });
        if (!response.ok) {
          return;
        }
        const payload = (await response.json()) as StatusResponse;
        if (!cancelled) {
          setStatus(payload);
        }
      } catch {
        // keep the last known status
      }
    }

    void load();
    return () => {
      cancelled = true;
    };
  }, [token, refreshKey]);

  if (!status) {
    return null;
  }

  const latest = status.last_updated_at;

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        className="border border-zinc-700 px-3 py-1 text-xs uppercase tracking-wide text-zinc-200 transition hover:border-amber-500 hover:text-amber-300"
      >
        Data updated: {latest ? formatDate(latest) : "never"}
      </button>
      {open ? (
        <div className="absolute right-0 z-30 mt-1 w-72 border border-zinc-700 bg-zinc-950 p-3 text-xs shadow-flat">
          <p className="mb-2 uppercase tracking-wide text-zinc-500">Datasets</p>
          <ul className="flex flex-col gap-1">
            {status.datasets.map((dataset) => (
              <li
                key={dataset.dataset_name}
                className="flex items-baseline justify-between gap-3"
                title={dataset.last_updated_at ?? "never imported"}
              >
                <span className="truncate font-mono text-zinc-300">
                  {dataset.dataset_name}
                </span>
                <span className="shrink-0 text-zinc-400">
                  {dataset.last_updated_at
                    ? formatDate(dataset.last_updated_at)
                    : "never"}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}
```

- [ ] **Step 3: Render it in the header**

In `frontend/src/components/AppHeader.tsx`: import `DatasetStatus`, add `statusRefreshKey: number;` to `AppHeaderProps`, destructure it, and render `<DatasetStatus token={token} refreshKey={statusRefreshKey} />` inside the `<div className="flex flex-wrap items-center gap-2 text-xs">` block that contains the `Auth required` span, as its first child.

- [ ] **Step 4: Wire the refresh key in the app**

In `frontend/src/App.tsx`:

- add `const [statusRefreshKey, setStatusRefreshKey] = useState<number>(0);` next to the other `useState` calls,
- inside the `onIngestCompleted` callback passed to `IngestProgress`, call `setStatusRefreshKey((key) => key + 1);` before the existing `if (activeConfig.id === "stats" || ...)` block,
- pass `statusRefreshKey={statusRefreshKey}` to `<AppHeader ... />`.

- [ ] **Step 5: Typecheck, lint and build the frontend**

Run: `npm run --prefix frontend typecheck`
Expected: no output, exit code 0

Run: `npm run --prefix frontend lint`
Expected: no output, exit code 0

Run: `npm run --prefix frontend build`
Expected: build succeeds, `frontend/dist/index.html` written

- [ ] **Step 6: Check the widget in the running app**

Start the API (`cd backend/app; .venv\Scripts\python.exe -m uvicorn main:app --port 8000`) and the frontend dev server (`npm run --prefix frontend dev`), open the app and confirm: the header shows `Data updated: <date>` (or `never` on an empty database), the dropdown lists all six datasets, and a dataset that was never imported shows `never`.

- [ ] **Step 7: Commit**

```bash
git add frontend/src/components/DatasetStatus.tsx frontend/src/components/AppHeader.tsx frontend/src/App.tsx frontend/src/types/api.ts
git commit -m "feat: show database update date in the header"
```

---

### Task 3: Surface the endpoint in the API explorer and the docs

**Files:**
- Modify: `frontend/src/config/endpoints.ts` (add a `status` entry)
- Modify: `README.md` (endpoint list)

**Interfaces:**
- Consumes: the `GET /api/status` endpoint from Task 1.
- Produces: an `EndpointConfig` entry with `id: "status"`, `title: "Status"`, `method: "GET"`, `path: "/api/status"`, `description: "Get the last update time of every dataset."`, `fields: []`.

- [ ] **Step 1: Add the explorer entry**

In `frontend/src/config/endpoints.ts`, insert this entry into the `endpointConfigs` array right after the `stats` entry:

```ts
  {
    id: "status",
    title: "Status",
    method: "GET",
    path: "/api/status",
    description: "Get the last update time of every dataset.",
    fields: [],
  },
```

- [ ] **Step 2: Update the README endpoint list**

In `README.md`, add `- \`GET /api/status\`` to the list of available endpoints, directly after `- \`GET /api/stats\``.

- [ ] **Step 3: Typecheck, lint and build the frontend again**

Run: `npm run --prefix frontend typecheck && npm run --prefix frontend lint && npm run --prefix frontend build`
Expected: all three succeed

- [ ] **Step 4: Run the backend suite once more**

Run: `.venv\Scripts\python.exe -m pytest backend/tests -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add frontend/src/config/endpoints.ts README.md
git commit -m "docs: expose /api/status in the API explorer and README"
```
