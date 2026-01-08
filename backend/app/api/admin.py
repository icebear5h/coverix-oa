"""Admin API routes for managing field definitions and viewing sessions."""

from fastapi import APIRouter, HTTPException
from typing import Optional
from pydantic import BaseModel

from app.models.schemas import (
    FieldDefinitionCreate,
    FieldDefinitionUpdate,
    FieldDefinitionResponse,
    FieldProgressResponse,
    SessionDetailResponse,
    Message,
)
from app.services.database import get_db

router = APIRouter(prefix="/admin", tags=["admin"])


# ==================== Field Definitions ====================

@router.get("/fields", response_model=list[FieldDefinitionResponse])
async def list_fields(active_only: bool = False):
    """List all field definitions."""
    db = get_db()
    fields = await db.get_field_definitions(active_only=active_only)

    return [
        FieldDefinitionResponse(
            id=f["id"],
            key=f["key"],
            label=f["label"],
            prompt=f["prompt"],
            validation=f.get("validation"),
            field_type=f.get("field_type", "string"),
            parent_key=f.get("parent_key"),
            sequence=f["sequence"],
            required=f.get("required", True),
            is_active=f.get("is_active", True),
            condition=f.get("condition"),
            group_key=f.get("group_key"),
            agent_hint=f.get("agent_hint"),
        )
        for f in fields
    ]


@router.post("/fields", response_model=FieldDefinitionResponse)
async def create_field(field: FieldDefinitionCreate):
    """Create a new field definition."""
    db = get_db()

    # Check if key already exists
    existing = await db.get_field_definition_by_key(field.key)
    if existing:
        raise HTTPException(status_code=400, detail=f"Field with key '{field.key}' already exists")

    field_id = await db.create_field_definition(
        key=field.key,
        label=field.label,
        prompt=field.prompt,
        sequence=field.sequence,
        validation=field.validation,
        field_type=field.field_type,
        parent_key=field.parent_key,
        required=field.required,
        is_active=field.is_active,
        condition=field.condition,
        group_key=field.group_key,
        agent_hint=field.agent_hint,
    )

    created = await db.get_field_definition(field_id)
    return FieldDefinitionResponse(
        id=created["id"],
        key=created["key"],
        label=created["label"],
        prompt=created["prompt"],
        validation=created.get("validation"),
        field_type=created.get("field_type", "string"),
        parent_key=created.get("parent_key"),
        sequence=created["sequence"],
        required=created.get("required", True),
        is_active=created.get("is_active", True),
        condition=created.get("condition"),
        group_key=created.get("group_key"),
        agent_hint=created.get("agent_hint"),
    )


@router.get("/fields/{field_id}", response_model=FieldDefinitionResponse)
async def get_field(field_id: str):
    """Get a field definition by ID."""
    db = get_db()
    field = await db.get_field_definition(field_id)

    if not field:
        raise HTTPException(status_code=404, detail="Field not found")

    return FieldDefinitionResponse(
        id=field["id"],
        key=field["key"],
        label=field["label"],
        prompt=field["prompt"],
        validation=field.get("validation"),
        field_type=field.get("field_type", "string"),
        parent_key=field.get("parent_key"),
        sequence=field["sequence"],
        required=field.get("required", True),
        is_active=field.get("is_active", True),
        condition=field.get("condition"),
        group_key=field.get("group_key"),
        agent_hint=field.get("agent_hint"),
    )


@router.patch("/fields/{field_id}", response_model=FieldDefinitionResponse)
async def update_field(field_id: str, updates: FieldDefinitionUpdate):
    """Update a field definition."""
    import logging
    logger = logging.getLogger(__name__)

    db = get_db()

    existing = await db.get_field_definition(field_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Field not found")

    # Filter out None values
    raw_data = updates.model_dump()
    update_data = {k: v for k, v in raw_data.items() if v is not None}

    logger.info(f"Update field {field_id}: raw={raw_data}, filtered={update_data}")
    print(f"[DEBUG] Update field {field_id}: raw={raw_data}")
    print(f"[DEBUG] Update field {field_id}: filtered={update_data}")

    if update_data:
        await db.update_field_definition(field_id, **update_data)

    updated = await db.get_field_definition(field_id)
    return FieldDefinitionResponse(
        id=updated["id"],
        key=updated["key"],
        label=updated["label"],
        prompt=updated["prompt"],
        validation=updated.get("validation"),
        field_type=updated.get("field_type", "string"),
        parent_key=updated.get("parent_key"),
        sequence=updated["sequence"],
        required=updated.get("required", True),
        is_active=updated.get("is_active", True),
        condition=updated.get("condition"),
        group_key=updated.get("group_key"),
        agent_hint=updated.get("agent_hint"),
    )


@router.delete("/fields/{field_id}")
async def delete_field(field_id: str):
    """Delete a field definition."""
    db = get_db()

    existing = await db.get_field_definition(field_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Field not found")

    await db.delete_field_definition(field_id)
    return {"status": "deleted", "id": field_id}


class FieldReorderItem(BaseModel):
    id: str
    sequence: int

class FieldReorderRequest(BaseModel):
    fields: list[FieldReorderItem]

@router.post("/fields/reorder")
async def reorder_fields(request: FieldReorderRequest):
    """Reorder field definitions by updating sequences."""
    db = get_db()
    for item in request.fields:
        await db.update_field_definition(item.id, sequence=item.sequence)
    return {"status": "reordered", "count": len(request.fields)}


# ==================== Sessions (Read-only admin view) ====================

@router.get("/sessions")
async def list_sessions(limit: int = 50, offset: int = 0):
    """List all chat sessions with user info."""
    db = get_db()
    sessions = await db.get_all_sessions(limit=limit, offset=offset)

    return [
        {
            "id": s["id"],
            "user_id": s["user_id"],
            "user_name": s.get("user_name"),
            "user_email": s.get("user_email"),
            "state": s["state"],
            "current_field": s.get("current_field"),
            "created_at": s["created_at"],
            "updated_at": s["updated_at"],
        }
        for s in sessions
    ]


@router.get("/sessions/{session_id}")
async def get_session_detail(session_id: str):
    """Get detailed session info including conversations, messages, and field progress."""
    db = get_db()
    detail = await db.get_session_detail(session_id)

    if not detail:
        raise HTTPException(status_code=404, detail="Session not found")

    conversations = [
        {
            "id": c["id"],
            "title": c.get("title"),
            "is_active": c.get("is_active", False),
            "created_at": c["created_at"],
            "message_count": 0,  # Could be computed if needed
        }
        for c in detail.get("conversations", [])
    ]

    messages = [
        {
            "role": m.role,
            "content": m.content,
            "timestamp": m.timestamp.isoformat() if m.timestamp else None,
        }
        for m in detail.get("messages", [])
    ]

    field_progress = [
        {
            "id": fp["id"],
            "field_key": fp["key"],
            "field_label": fp["label"],
            "value": fp.get("value"),
            "status": fp["status"],
            "attempts": fp["attempts"],
            "group_index": fp["group_index"],
        }
        for fp in detail.get("field_progress", [])
    ]

    return {
        "session_id": detail["id"],
        "user_id": detail["user_id"],
        "state": detail["state"],
        "current_field": detail.get("current_field"),
        "conversations": conversations,
        "messages": messages,
        "field_progress": field_progress,
        "created_at": detail["created_at"],
        "updated_at": detail["updated_at"],
    }
