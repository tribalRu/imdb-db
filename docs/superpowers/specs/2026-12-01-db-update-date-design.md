# Display database update date

## Intent

It is currently impossible to tell when the data in the local database was last
updated. `/api/stats` exposes `last_import_time`, which is the **start** of the
last import run, and it is only visible as raw JSON after manually running the
Stats endpoint. For a dataset like `title.principals` (imports take ~1h) the
reported time can be an hour away from the moment the data actually landed.

Goal: always show, in the app header, when the database was last updated, and
make the per-dataset dates reachable in one click.

## What counts as "updated"

`import_tasks` stores `import_start_time` (UTC, timezone-aware), `duration`
(seconds, measured from just after the start timestamp until the import
finished) and `status`.

The update time of a dataset is therefore:

    last_updated_at = import_start_time + duration   (for status = 'completed')

That is the moment the import finished and the rows are in place. No schema
change is needed: the value is already derivable from existing columns, so no
Alembic migration and no new column.

IMDb does not expose a publication date per dataset file, and the cached file
names (`title.basics.tsv_2026-11-12`) only record the download date, so the
import completion time is the only trustworthy "data is current as of" marker
this project has.

## Approaches considered

1. **Derive the timestamp from `import_start_time + duration`** (chosen). No
   migration, works for every already-imported dataset, and the value is
   exact to the second.
2. **Add an `import_end_time` column + Alembic migration.** More explicit, but
   writes the same value, needs a migration for existing rows, and gives no
   extra information.
3. **Show only the download date of the cached TSV file.** Cheaper, but it
   describes the file in the cache directory, not the rows in PostgreSQL, and
   the file is deleted after a successful import.

## Design

### Backend

New endpoint `GET /api/status` in `backend/app/api/ingest.py` (the existing
ingest router already hosts `/api/stats` and `/api/import-tasks`).

    {
      "last_updated_at": "2026-11-19T14:32:10+00:00",   // newest dataset update, null if never imported
      "datasets": [
        {"dataset_name": "title.basics.tsv", "last_updated_at": "2026-11-19T14:32:10+00:00"},
        ...
      ]
    }

- Query: one grouped scan of `import_tasks` rows with `status = 'completed'`,
  reduced in Python to the newest completion time per filename.
- Datasets that were never imported are listed with `last_updated_at = null`.
- No cache: the query is cheap and the value must be correct right after an
  import.
- Response models `StatusResponse` / `DatasetStatus` in `backend/app/schemas.py`.

### Frontend

New component `frontend/src/components/DatasetStatus.tsx`, rendered in the
`AppHeader` row that currently shows `Auth required`:

- a button reading `Data updated: 19 Nov 2026, 14:32` (the newest dataset
  update, local time; UTC ISO string as tooltip),
- a dropdown panel listing every dataset with its own update date, and
  `never` for datasets that were never imported.

Data is fetched from `GET /api/status` with the bearer token when one is
configured. The app already re-runs endpoints after an ingest finishes
(`IngestProgress` → `onIngestCompleted`), so the same callback bumps a
`refreshKey` that makes the component reload the status.

The endpoint is also added to the API explorer navigation (`endpoints.ts`) and
to the endpoint list in `README.md`.

## Tests

- `backend/tests/test_core.py`: unit test of the pure aggregation helper
  (newest completion per dataset, `null` for datasets without a completed
  import).
- `backend/tests/test_api_integration.py`: `GET /api/status` returns the
  fixture's `import_start_time + duration` for `title.basics.tsv` and `null`
  for a dataset that was never imported.

## Non-goals

- No relative "3 months ago" labels - the exact timestamp is enough.
- No background polling of the status; it reloads on mount and after an import.
- No change to the cached TSV files or to the import pipeline.
