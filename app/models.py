from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional

class DatasetCreate(BaseModel):
    name: str
    schema_json: Optional[List[Dict[str, Any]]] = Field(default_factory=list)
    rows_json: Optional[List[Dict[str, Any]]] = Field(default_factory=list)

class DatasetResponse(BaseModel):
    id: int
    name: str
    schema_json: List[Dict[str, Any]]
    rows_json: List[Dict[str, Any]]
    created_at: str
    updated_at: str
    summary_stats: Optional[Dict[str, Any]] = None