"""Pydantic models for MetricForge Console."""
from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field


class DatasetCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    rows: list[dict[str, Any]] | None = None
    schema_def: dict[str, Any] | None = None
