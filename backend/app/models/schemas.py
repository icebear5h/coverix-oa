from pydantic import BaseModel
from typing import Optional, Literal
from enum import Enum
from datetime import datetime


class ConversationState(str, Enum):
    COLLECTING = "collecting"
    COMPLETE = "complete"
    AWAITING_HUMAN = "awaiting_human"  # Routed to human support


class VehicleUse(str, Enum):
    COMMUTING = "commuting"
    COMMERCIAL = "commercial"
    FARMING = "farming"
    BUSINESS = "business"


class LicenseType(str, Enum):
    FOREIGN = "foreign"
    PERSONAL = "personal"
    COMMERCIAL = "commercial"


class LicenseStatus(str, Enum):
    VALID = "valid"
    SUSPENDED = "suspended"


class Vehicle(BaseModel):
    vin: Optional[str] = None
    year: Optional[int] = None
    make: Optional[str] = None
    model: Optional[str] = None
    body_type: Optional[str] = None
    vehicle_use: Optional[VehicleUse] = None
    blind_spot_warning: Optional[bool] = None
    commute_days_per_week: Optional[int] = None
    commute_one_way_miles: Optional[float] = None
    annual_mileage: Optional[int] = None


class UserData(BaseModel):
    zip_code: Optional[str] = None
    full_name: Optional[str] = None
    email: Optional[str] = None
    vehicles: list[Vehicle] = []
    license_type: Optional[LicenseType] = None
    license_status: Optional[LicenseStatus] = None


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str
    timestamp: Optional[datetime] = None


class ChatRequest(BaseModel):
    session_id: Optional[str] = None
    message: str


class ChatResponse(BaseModel):
    session_id: str
    message: str
    state: ConversationState
    is_complete: bool = False
    current_field: Optional[str] = None
    routed_to_human: bool = False
    route_reason: Optional[str] = None
    validation_error: bool = False


class Conversation(BaseModel):
    id: str
    session_id: str
    title: Optional[str] = None
    is_active: bool = True
    created_at: datetime
    updated_at: datetime


class SessionResponse(BaseModel):
    session_id: str
    state: ConversationState
    user_data: UserData
    conversations: list[Conversation] = []
    messages: list[Message]
    created_at: datetime
    updated_at: datetime


# Field Protocol schemas for admin configuration
class FieldDefinitionCreate(BaseModel):
    key: str
    label: str
    prompt: str
    validation: Optional[str] = None
    field_type: str = "string"
    parent_key: Optional[str] = None
    sequence: int
    required: bool = True
    is_active: bool = True
    condition: Optional[str] = None  # JSON string for conditional logic
    group_key: Optional[str] = None  # For repeatable groups like "vehicle"
    agent_hint: Optional[str] = None  # Semantic hint for LLM behavior


class FieldDefinitionUpdate(BaseModel):
    key: Optional[str] = None
    label: Optional[str] = None
    prompt: Optional[str] = None
    validation: Optional[str] = None
    field_type: Optional[str] = None
    parent_key: Optional[str] = None
    sequence: Optional[int] = None
    required: Optional[bool] = None
    is_active: Optional[bool] = None
    condition: Optional[str] = None
    group_key: Optional[str] = None
    agent_hint: Optional[str] = None


class FieldDefinitionResponse(BaseModel):
    id: str
    key: str
    label: str
    prompt: str
    validation: Optional[str]
    field_type: str
    parent_key: Optional[str]
    sequence: int
    required: bool
    is_active: bool
    condition: Optional[str]
    group_key: Optional[str]
    agent_hint: Optional[str]


class FieldProgressResponse(BaseModel):
    id: str
    field_key: str
    field_label: str
    value: Optional[str]
    status: str
    attempts: int
    group_index: int


class ConversationSummary(BaseModel):
    id: str
    title: Optional[str]
    is_active: bool
    created_at: datetime
    message_count: int = 0


class SessionDetailResponse(BaseModel):
    session_id: str
    user_id: str
    state: str
    current_field: Optional[str]
    conversations: list[ConversationSummary] = []
    messages: list[Message]
    field_progress: list[FieldProgressResponse]
    created_at: datetime
    updated_at: datetime
