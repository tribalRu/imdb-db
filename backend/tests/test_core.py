"""unit tests for the pure parts of the codebase"""

import gzip
from datetime import datetime, timedelta, timezone

import pytest
from api.cache import TTLCache, etag_matches, make_etag
from api.params import validate_cursor
from api.search import _like_pattern, _normalized_query
from fastapi import HTTPException
from src.datasets import DATASET_TABLE_MAP
from src.import_handler import (
    INGEST_BY_DATASET_NAME,
    SUPPORTED_DATASET_NAMES,
    clean_cache_dir,
    is_import_running,
    resolve_datasets,
)
from src.import_title_basic import IngestTitleBasics


def test_dataset_table_map_covers_all_supported_datasets():
    assert set(DATASET_TABLE_MAP) == set(SUPPORTED_DATASET_NAMES)
    assert set(DATASET_TABLE_MAP) == set(INGEST_BY_DATASET_NAME)
    assert len(set(DATASET_TABLE_MAP.values())) == len(DATASET_TABLE_MAP)


def test_resolve_datasets_default_selects_everything():
    classes, names = resolve_datasets(None)
    assert names == list(SUPPORTED_DATASET_NAMES)
    assert len(classes) == len(names)


def test_resolve_datasets_selected_subset():
    classes, names = resolve_datasets(["title.basics.tsv"])
    assert names == ["title.basics.tsv"]
    assert classes[0].DATASET_NAME == "title.basics.tsv"


def test_resolve_datasets_rejects_unknown_dataset():
    with pytest.raises(ValueError, match="Unsupported dataset_name"):
        resolve_datasets(["unknown.tsv"])


def test_resolve_datasets_rejects_empty_selection():
    with pytest.raises(ValueError, match="at least one dataset"):
        resolve_datasets([])


def test_rebuild_index_statements_match_index_names():
    for ingest_class in INGEST_BY_DATASET_NAME.values():
        for index_name, ddl in ingest_class.REBUILD_INDEXES:
            assert f"CREATE INDEX IF NOT EXISTS {index_name}" in ddl
            assert index_name in ddl


def test_import_lock_is_released_by_default():
    assert is_import_running() is False


def test_import_progress_lifecycle():
    from src.import_progress import ImportProgress

    tracker = ImportProgress()
    assert tracker.to_dict()["is_running"] is False

    tracker.start(["title.basics.tsv", "title.ratings.tsv"])
    state = tracker.to_dict()
    assert state["is_running"] is True
    assert state["total_count"] == 2
    assert state["completed_count"] == 0
    assert state["percent"] == 0

    tracker.set_stage("title.basics.tsv", "copying")
    assert "title.basics.tsv" in tracker.active_datasets

    tracker.update_active_detail(
        "title.basics.tsv",
        stage="merging",
        substage="updating",
        percent=65,
        rows_inserted=4200,
        rows_updated=150,
        detail="Phase 2/2: Updating modified records (+4,200 inserted)...",
    )
    detail_state = tracker.to_dict()["current_detail"]
    assert detail_state is not None
    assert detail_state["rows_inserted"] == 4200
    assert detail_state["rows_updated"] == 150
    assert detail_state["percent"] == 65

    tracker.update_active_detail(
        "title.basics.tsv",
        stage="indexing",
        percent=50,
        index_total=4,
        index_completed=2,
        index_items=[
            {"name": "ix_1", "status": "completed", "duration": 1.1},
            {"name": "ix_2", "status": "running"},
        ],
        detail="Rebuilt 2/4 indexes",
    )
    detail_state = tracker.to_dict()["current_detail"]
    assert detail_state["index_total"] == 4
    assert detail_state["index_completed"] == 2
    assert len(detail_state["index_items"]) == 2

    tracker.complete_dataset("title.basics.tsv", duration=12.5)
    state = tracker.to_dict()
    assert state["completed_count"] == 1
    assert state["percent"] == 50
    assert state["items"][0]["status"] == "completed"
    assert state["items"][0]["duration"] == 12.5

    tracker.finish()
    state = tracker.to_dict()
    assert state["is_running"] is False


def test_normalized_query_strips_whitespace():
    class _Params:
        q = "  matrix  "

    assert _normalized_query(_Params()) == "matrix"


def test_normalized_query_rejects_blank():
    class _Params:
        q = "   "

    with pytest.raises(HTTPException) as exc_info:
        _normalized_query(_Params())
    assert exc_info.value.status_code == 422


def test_like_pattern_matches_plain_text():
    assert _like_pattern("matrix") == "%matrix%"


def test_like_pattern_escapes_wildcards():
    assert _like_pattern("100%") == "%100\\%%"
    assert _like_pattern("a_b") == "%a\\_b%"
    assert _like_pattern("c\\d") == "%c\\\\d%"


def test_validate_cursor_allows_first_page():
    validate_cursor(1, "tt0000001", "after_tconst")
    validate_cursor(1, None, "after_tconst")


def test_validate_cursor_rejects_offset_page():
    with pytest.raises(HTTPException) as exc_info:
        validate_cursor(2, "tt0000001", "after_tconst")
    assert exc_info.value.status_code == 400
    assert "after_tconst" in exc_info.value.detail


def test_ttl_cache_evicts_least_recently_used():
    cache = TTLCache(max_entries=2, ttl_seconds=60, clock=lambda: 0.0)
    cache.set("a", 1)
    cache.set("b", 2)
    assert cache.get("a") == 1  # "a" becomes the most recently used entry

    cache.set("c", 3)
    assert cache.get("b") is None
    assert cache.get("a") == 1
    assert cache.get("c") == 3
    assert len(cache) == 2


def test_ttl_cache_expires_entries():
    now = [0.0]
    cache = TTLCache(max_entries=10, ttl_seconds=5, clock=lambda: now[0])
    cache.set("a", 1)

    now[0] = 4.9
    assert cache.get("a") == 1

    now[0] = 5.0
    assert cache.get("a") is None
    assert len(cache) == 0


def test_ttl_cache_is_disabled_with_zero_entries():
    cache = TTLCache(max_entries=0, ttl_seconds=60)
    cache.set("a", 1)
    assert cache.get("a") is None


def test_etag_is_stable_and_content_dependent():
    first = make_etag({"a": 1, "b": [1, 2]})
    assert first == make_etag({"b": [1, 2], "a": 1})
    assert first.startswith('W/"')
    assert make_etag({"a": 2}) != first


def test_etag_matches_handles_weak_and_lists():
    etag = 'W/"abc"'
    assert etag_matches(etag, etag)
    assert etag_matches('"abc"', etag)
    assert etag_matches('W/"zzz", W/"abc"', etag)
    assert etag_matches("*", etag)
    assert not etag_matches(None, etag)
    assert not etag_matches('W/"zzz"', etag)


def test_clean_cache_dir_keeps_recent_archives(tmp_path, monkeypatch):
    monkeypatch.setattr("src.import_handler.CACHE_DIR", tmp_path)
    monkeypatch.setattr("src.import_handler.DATASET_TO_KEEP", "1")

    old = tmp_path / "title.basics.tsv_2026-11-01"
    new = tmp_path / "title.basics.tsv_2026-11-02"
    other = tmp_path / "title.ratings.tsv_2026-10-30"
    for path in (old, new, other):
        path.write_text("x", encoding="utf-8")

    clean_cache_dir()

    assert not old.exists()
    assert new.exists()
    assert other.exists()


def test_clean_cache_dir_rejects_invalid_value(tmp_path, monkeypatch):
    monkeypatch.setattr("src.import_handler.CACHE_DIR", tmp_path)
    monkeypatch.setattr("src.import_handler.DATASET_TO_KEEP", "abc")

    with pytest.raises(ValueError, match="DATASET_TO_KEEP"):
        clean_cache_dir()


def test_extract_writes_tsv_atomically(tmp_path, monkeypatch):
    monkeypatch.setattr(IngestTitleBasics, "CACHE_DIR", tmp_path)
    ingest = IngestTitleBasics(pool=None)

    with gzip.open(ingest.gz_path, "wb") as gz:
        gz.write(b"tconst\tprimary_title\ntt0000001\tCarmencita\n")

    ingest._extract_if_needed()

    assert ingest.tsv_path.read_bytes() == b"tconst\tprimary_title\ntt0000001\tCarmencita\n"
    assert list(tmp_path.glob("*.part")) == []


def test_extract_failure_leaves_no_partial_file(tmp_path, monkeypatch):
    monkeypatch.setattr(IngestTitleBasics, "CACHE_DIR", tmp_path)
    ingest = IngestTitleBasics(pool=None)
    ingest.gz_path.write_bytes(b"not a gzip archive")

    with pytest.raises(Exception):
        ingest._extract_if_needed()

    assert not ingest.tsv_path.exists()
    assert list(tmp_path.glob("*.part")) == []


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
    assert payload["last_updated_at"] == "2026-11-19T12:00:00.500+00:00"


def test_build_status_payload_without_imports():
    from api.status import build_status_payload

    payload = build_status_payload([])

    assert payload["last_updated_at"] is None
    assert all(entry["last_updated_at"] is None for entry in payload["datasets"])


def test_build_status_payload_ignores_unknown_datasets():
    from api.status import build_status_payload

    start = datetime(2026, 11, 19, 12, 0, tzinfo=timezone.utc)
    rows = [("retired.dataset.tsv", start, 60.0)]

    payload = build_status_payload(rows)
    by_name = {entry["dataset_name"]: entry["last_updated_at"] for entry in payload["datasets"]}

    # the dataset is not listed, so it must not drive the header date either
    assert payload["last_updated_at"] is None
    assert all(value is None for value in by_name.values())


def test_build_status_payload_emits_millisecond_precision():
    # the ECMAScript date-time format allows exactly three fraction digits
    from api.status import build_status_payload

    start = datetime(2026, 11, 19, 12, 0, tzinfo=timezone.utc)
    rows = [("title.basics.tsv", start, 0.5)]

    payload = build_status_payload(rows)

    assert payload["last_updated_at"] == "2026-11-19T12:00:00.500+00:00"
