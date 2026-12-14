"""Upload, column inspection, sample dataset loader, and data health endpoints."""

from __future__ import annotations

import json
from typing import Any, Dict, Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.data_paths import resolve_data_file
from app.core.ingestion import get_quality_report, ingest_files, inspect_csv_payload
from app.db.database import db_session
from app.schemas.api_schemas import InspectUploadResponse, QualityReportResponse

router = APIRouter(tags=["Upload & Quality"])


@router.post("/upload/inspect", response_model=InspectUploadResponse)
async def inspect_upload(
    sales: Optional[UploadFile] = File(default=None),
    inventory: Optional[UploadFile] = File(default=None),
    products: Optional[UploadFile] = File(default=None),
) -> InspectUploadResponse:
    """Inspect CSV headers and return suggested canonical column mappings."""
    files_map: Dict[str, tuple[str, bytes]] = {}
    if sales is not None:
        files_map["sales"] = (sales.filename or "sales.csv", await sales.read())
    if inventory is not None:
        files_map["inventory"] = (inventory.filename or "inventory.csv", await inventory.read())
    if products is not None:
        files_map["products"] = (products.filename or "products.csv", await products.read())

    if not files_map:
        raise HTTPException(status_code=400, detail="Attach at least one CSV file to inspect.")

    results = inspect_csv_payload(files_map)
    return InspectUploadResponse(files=results)


@router.post("/upload", response_model=QualityReportResponse)
async def upload_csvs(
    sales: Optional[UploadFile] = File(default=None),
    inventory: Optional[UploadFile] = File(default=None),
    products: Optional[UploadFile] = File(default=None),
    column_mappings: Optional[str] = Form(default=None),
    dataset_name: Optional[str] = Form(default=None),
) -> QualityReportResponse:
    """Validate and ingest uploaded CSV files into SQLite and compute baseline forecasts."""
    files_map: Dict[str, tuple[str, bytes]] = {}
    if sales is not None:
        files_map["sales"] = (sales.filename or "sales.csv", await sales.read())
    if inventory is not None:
        files_map["inventory"] = (inventory.filename or "inventory.csv", await inventory.read())
    if products is not None:
        files_map["products"] = (products.filename or "products.csv", await products.read())

    if not files_map:
        raise HTTPException(status_code=400, detail="No CSV files uploaded.")

    parsed_mappings: Dict[str, Any] = {}
    if column_mappings:
        try:
            parsed_mappings = json.loads(column_mappings)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail=f"Invalid column_mappings JSON: {exc}") from exc

    with db_session() as conn:
        report = ingest_files(
            conn,
            files_map,
            column_mappings=parsed_mappings,
            dataset_name=dataset_name,
        )
    return QualityReportResponse(**report)


@router.post("/upload/sample", response_model=QualityReportResponse)
def load_sample_dataset() -> QualityReportResponse:
    """Ingest the Phase 1 seeded 50-SKU synthetic dataset through the real validation pipeline."""
    sales_path = resolve_data_file("synthetic", "sales.csv")
    inv_path = resolve_data_file("synthetic", "inventory.csv")
    prod_path = resolve_data_file("synthetic", "products.csv")

    if not (sales_path.exists() and inv_path.exists() and prod_path.exists()):
        raise HTTPException(
            status_code=404,
            detail="Synthetic dataset files not found. Run backend/scripts/generate_data.py first.",
        )

    files_map = {
        "sales": ("sales.csv", sales_path.read_bytes()),
        "inventory": ("inventory.csv", inv_path.read_bytes()),
        "products": ("products.csv", prod_path.read_bytes()),
    }
    with db_session() as conn:
        report = ingest_files(conn, files_map, dataset_name="Sample Grocery Store (50 SKUs)")
    return QualityReportResponse(**report)


@router.get("/quality", response_model=QualityReportResponse)
def get_quality() -> QualityReportResponse:
    """Return data health score, file counts, and row-level flagged/rejected issues."""
    with db_session() as conn:
        report = get_quality_report(conn)
    return QualityReportResponse(**report)
