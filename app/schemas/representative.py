"""Sales representative schemas and RBAC roles."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictRepModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


StaffRole = Literal["ADMIN", "SALES_MANAGER", "SALES_REP"]
AvailabilityStatus = Literal["AVAILABLE", "BUSY", "OFFLINE"]


class RepresentativeCreate(StrictRepModel):
    full_name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=120)
    role: StaffRole
    department: str = Field(min_length=1, max_length=80)
    expertise: str = Field(min_length=1, max_length=120)
    maximum_active_leads: int = Field(default=5, ge=1, le=50)


class AvailabilityUpdate(StrictRepModel):
    availability_status: AvailabilityStatus
    is_active: bool = True
