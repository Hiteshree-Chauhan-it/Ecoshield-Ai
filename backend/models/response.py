from pydantic import BaseModel
from typing import Any, Optional

class HealthResponse(BaseModel):
    status: str
    version: str
    environment: str

class APIResponse(BaseModel):
    success: bool
    message: str
    data: Optional[Any] = None