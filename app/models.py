from pydantic import BaseModel
from typing import Optional, Any

class DatasetCreate(BaseModel):
    name: str
    schema_json: Optional[Any] = None
    rows_json: Optional[Any] = None
    csv_data: Optional[str] = None