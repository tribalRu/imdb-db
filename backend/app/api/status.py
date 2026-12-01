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
