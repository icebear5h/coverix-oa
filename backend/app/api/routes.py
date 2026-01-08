from fastapi import APIRouter, HTTPException, Header
from typing import Optional
from pydantic import BaseModel

from app.models.schemas import ChatRequest, ChatResponse, ConversationState, Message
from app.services.database import get_db
from app.services.conversation import process_message

router = APIRouter()


class ConversationCreate(BaseModel):
    title: Optional[str] = None


def build_chat_response(result: dict) -> ChatResponse:
    """Build ChatResponse from process_message result."""
    return ChatResponse(
        session_id=result["session_id"],
        message=result["message"],
        state=ConversationState(result["state"]),
        is_complete=result.get("is_complete", False),
        current_field=result.get("current_field"),
        routed_to_human=result.get("routed_to_human", False),
        route_reason=result.get("route_reason"),
        validation_error=result.get("validation_error", False)
    )


@router.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    x_user_id: Optional[str] = Header(None)
):
    """Process a chat message and return the response."""
    db = get_db()

    user_id = x_user_id or "anonymous"

    if not request.session_id:
        session_id = await db.create_session(user_id)
        result = await process_message(session_id, user_id, "")
        return build_chat_response(result)

    session = await db.get_session(request.session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    result = await process_message(request.session_id, user_id, request.message)
    return build_chat_response(result)


# ==================== User Sessions ====================

@router.get("/sessions")
async def list_user_sessions(x_user_id: Optional[str] = Header(None)):
    """List all sessions for the current user."""
    if not x_user_id:
        raise HTTPException(status_code=401, detail="User ID required")

    db = get_db()
    sessions = await db.get_sessions_for_user(x_user_id)

    # Get conversation count and latest conversation for each session
    result = []
    for s in sessions:
        conversations = await db.get_conversations(s["id"])
        active_conv = next((c for c in conversations if c.get("is_active")), None)
        result.append({
            "id": s["id"],
            "state": s["state"],
            "current_field": s.get("current_field"),
            "conversation_count": len(conversations),
            "active_conversation_id": active_conv["id"] if active_conv else None,
            "created_at": s["created_at"],
            "updated_at": s["updated_at"],
        })

    return result


@router.get("/sessions/{session_id}")
async def get_user_session(
    session_id: str,
    x_user_id: Optional[str] = Header(None)
):
    """Get session details with conversations."""
    if not x_user_id:
        raise HTTPException(status_code=401, detail="User ID required")

    db = get_db()
    session = await db.get_session(session_id)

    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if session["user_id"] != x_user_id:
        raise HTTPException(status_code=403, detail="Access denied")

    conversations = await db.get_conversations(session_id)

    return {
        "id": session["id"],
        "state": session["state"],
        "current_field": session.get("current_field"),
        "conversations": [
            {
                "id": c["id"],
                "title": c.get("title"),
                "is_active": c.get("is_active", False),
                "created_at": c["created_at"],
                "updated_at": c["updated_at"],
            }
            for c in conversations
        ],
        "created_at": session["created_at"],
        "updated_at": session["updated_at"],
    }


@router.get("/sessions/{session_id}/conversations/{conversation_id}/messages")
async def get_conversation_messages(
    session_id: str,
    conversation_id: str,
    x_user_id: Optional[str] = Header(None)
):
    """Get messages for a specific conversation."""
    if not x_user_id:
        raise HTTPException(status_code=401, detail="User ID required")

    db = get_db()
    session = await db.get_session(session_id)

    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if session["user_id"] != x_user_id:
        raise HTTPException(status_code=403, detail="Access denied")

    conversation = await db.get_conversation(conversation_id)
    if not conversation or conversation["session_id"] != session_id:
        raise HTTPException(status_code=404, detail="Conversation not found")

    messages = await db.get_messages(session_id, conversation_id)

    return {
        "conversation_id": conversation_id,
        "messages": [
            {
                "role": m.role,
                "content": m.content,
                "timestamp": m.timestamp.isoformat() if m.timestamp else None,
            }
            for m in messages
        ]
    }


@router.post("/sessions/{session_id}/conversations")
async def create_new_conversation(
    session_id: str,
    request: ConversationCreate,
    x_user_id: Optional[str] = Header(None)
):
    """Create a new conversation in an existing session."""
    if not x_user_id:
        raise HTTPException(status_code=401, detail="User ID required")

    db = get_db()
    session = await db.get_session(session_id)

    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if session["user_id"] != x_user_id:
        raise HTTPException(status_code=403, detail="Access denied")

    conversation_id = await db.create_conversation(session_id, request.title)
    conversation = await db.get_conversation(conversation_id)

    # Get the initial message for this new conversation
    result = await process_message(session_id, x_user_id, "")

    return {
        "conversation": {
            "id": conversation["id"],
            "title": conversation.get("title"),
            "is_active": conversation.get("is_active", True),
            "created_at": conversation["created_at"],
            "updated_at": conversation["updated_at"],
        },
        "initial_message": result["message"],
    }
