from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy import text
from datetime import datetime
from typing import Optional
import uuid

from app.config import get_settings
from app.models.schemas import ConversationState, Message, Vehicle


def generate_cuid() -> str:
    """Generate a cuid-like ID."""
    return str(uuid.uuid4()).replace("-", "")[:25]


class DatabaseService:
    def __init__(self):
        settings = get_settings()
        # Convert postgres:// to postgresql+asyncpg://
        db_url = settings.database_url
        if db_url.startswith("postgres://"):
            db_url = db_url.replace("postgres://", "postgresql+asyncpg://", 1)
        elif db_url.startswith("postgresql://") and "+asyncpg" not in db_url:
            db_url = db_url.replace("postgresql://", "postgresql+asyncpg://", 1)

        self.engine = create_async_engine(db_url, echo=False)
        self.async_session = async_sessionmaker(
            self.engine, class_=AsyncSession, expire_on_commit=False
        )

    async def create_session(self, user_id: str) -> str:
        """Create a new conversation session with an initial conversation."""
        session_id = generate_cuid()
        conversation_id = generate_cuid()

        async with self.async_session() as session:
            await session.execute(
                text("""
                    INSERT INTO chat_sessions (id, user_id, state, created_at, updated_at)
                    VALUES (:id, :user_id, :state, :created_at, :updated_at)
                """),
                {
                    "id": session_id,
                    "user_id": user_id,
                    "state": "collecting",
                    "created_at": datetime.utcnow(),
                    "updated_at": datetime.utcnow()
                }
            )

            # Create initial conversation for this session
            await session.execute(
                text("""
                    INSERT INTO conversations (id, session_id, is_active, created_at, updated_at)
                    VALUES (:id, :session_id, :is_active, :created_at, :updated_at)
                """),
                {
                    "id": conversation_id,
                    "session_id": session_id,
                    "is_active": True,
                    "created_at": datetime.utcnow(),
                    "updated_at": datetime.utcnow()
                }
            )

            user_data_id = generate_cuid()
            await session.execute(
                text("""
                    INSERT INTO user_data (id, session_id, created_at)
                    VALUES (:id, :session_id, :created_at)
                """),
                {
                    "id": user_data_id,
                    "session_id": session_id,
                    "created_at": datetime.utcnow()
                }
            )

            await session.commit()

        # Initialize field progress for this session
        await self.init_field_progress(session_id)

        return session_id

    async def get_session(self, session_id: str) -> Optional[dict]:
        """Get session by ID."""
        async with self.async_session() as session:
            result = await session.execute(
                text("SELECT * FROM chat_sessions WHERE id = :id"),
                {"id": session_id}
            )
            row = result.mappings().first()
            return dict(row) if row else None

    async def update_session_state(self, session_id: str, state: str):
        """Update session state."""
        async with self.async_session() as session:
            await session.execute(
                text("""
                    UPDATE chat_sessions
                    SET state = :state, updated_at = :updated_at
                    WHERE id = :id
                """),
                {
                    "id": session_id,
                    "state": state,
                    "updated_at": datetime.utcnow()
                }
            )
            await session.commit()

    async def get_user_data(self, session_id: str) -> Optional[dict]:
        """Get user data for a session."""
        async with self.async_session() as session:
            result = await session.execute(
                text("SELECT * FROM user_data WHERE session_id = :session_id"),
                {"session_id": session_id}
            )
            row = result.mappings().first()
            return dict(row) if row else None

    async def update_user_data(self, session_id: str, **kwargs):
        """Update user data fields."""
        if not kwargs:
            return

        set_clauses = []
        params = {"session_id": session_id}

        for field in ["zip_code", "full_name", "email", "license_type", "license_status"]:
            if field in kwargs and kwargs[field] is not None:
                set_clauses.append(f"{field} = :{field}")
                params[field] = kwargs[field]

        if not set_clauses:
            return

        query = f"UPDATE user_data SET {', '.join(set_clauses)} WHERE session_id = :session_id"

        async with self.async_session() as session:
            await session.execute(text(query), params)
            await session.commit()

    async def add_vehicle(self, session_id: str, vehicle: Vehicle) -> str:
        """Add a vehicle to the session."""
        user_data = await self.get_user_data(session_id)
        if not user_data:
            raise ValueError(f"No user data found for session {session_id}")

        vehicle_id = generate_cuid()

        async with self.async_session() as session:
            await session.execute(
                text("""
                    INSERT INTO vehicles (
                        id, user_data_id, vin, year, make, model, body_type,
                        vehicle_use, blind_spot_warning, commute_days_per_week,
                        commute_one_way_miles, annual_mileage, created_at
                    ) VALUES (
                        :id, :user_data_id, :vin, :year, :make, :model, :body_type,
                        :vehicle_use, :blind_spot_warning, :commute_days_per_week,
                        :commute_one_way_miles, :annual_mileage, :created_at
                    )
                """),
                {
                    "id": vehicle_id,
                    "user_data_id": user_data["id"],
                    "vin": vehicle.vin,
                    "year": vehicle.year,
                    "make": vehicle.make,
                    "model": vehicle.model,
                    "body_type": vehicle.body_type,
                    "vehicle_use": vehicle.vehicle_use.value if vehicle.vehicle_use else None,
                    "blind_spot_warning": vehicle.blind_spot_warning,
                    "commute_days_per_week": vehicle.commute_days_per_week,
                    "commute_one_way_miles": vehicle.commute_one_way_miles,
                    "annual_mileage": vehicle.annual_mileage,
                    "created_at": datetime.utcnow()
                }
            )
            await session.commit()

        return vehicle_id

    async def update_vehicle(self, vehicle_id: str, **kwargs):
        """Update vehicle fields."""
        if not kwargs:
            return

        set_clauses = []
        params = {"id": vehicle_id}

        for field in ["vehicle_use", "blind_spot_warning", "commute_days_per_week",
                      "commute_one_way_miles", "annual_mileage"]:
            if field in kwargs:
                set_clauses.append(f"{field} = :{field}")
                params[field] = kwargs[field]

        if not set_clauses:
            return

        query = f"UPDATE vehicles SET {', '.join(set_clauses)} WHERE id = :id"

        async with self.async_session() as session:
            await session.execute(text(query), params)
            await session.commit()

    async def get_vehicles(self, session_id: str) -> list[dict]:
        """Get all vehicles for a session."""
        user_data = await self.get_user_data(session_id)
        if not user_data:
            return []

        async with self.async_session() as session:
            result = await session.execute(
                text("""
                    SELECT * FROM vehicles
                    WHERE user_data_id = :user_data_id
                    ORDER BY created_at
                """),
                {"user_data_id": user_data["id"]}
            )
            return [dict(row) for row in result.mappings().all()]

    async def get_latest_vehicle(self, session_id: str) -> Optional[dict]:
        """Get the most recently added vehicle."""
        vehicles = await self.get_vehicles(session_id)
        return vehicles[-1] if vehicles else None

    # ==================== Conversation Methods ====================

    async def get_active_conversation(self, session_id: str) -> Optional[dict]:
        """Get the active conversation for a session."""
        async with self.async_session() as session:
            result = await session.execute(
                text("""
                    SELECT * FROM conversations
                    WHERE session_id = :session_id AND is_active = true
                    ORDER BY created_at DESC
                    LIMIT 1
                """),
                {"session_id": session_id}
            )
            row = result.mappings().first()
            return dict(row) if row else None

    async def create_conversation(self, session_id: str, title: Optional[str] = None) -> str:
        """Create a new conversation for a session and mark it as active."""
        conversation_id = generate_cuid()

        async with self.async_session() as session:
            # Deactivate any existing active conversations
            await session.execute(
                text("""
                    UPDATE conversations SET is_active = false, updated_at = :now
                    WHERE session_id = :session_id AND is_active = true
                """),
                {"session_id": session_id, "now": datetime.utcnow()}
            )

            # Create the new conversation
            await session.execute(
                text("""
                    INSERT INTO conversations (id, session_id, title, is_active, created_at, updated_at)
                    VALUES (:id, :session_id, :title, true, :now, :now)
                """),
                {
                    "id": conversation_id,
                    "session_id": session_id,
                    "title": title,
                    "now": datetime.utcnow()
                }
            )
            await session.commit()

        return conversation_id

    async def get_conversations(self, session_id: str) -> list[dict]:
        """Get all conversations for a session."""
        async with self.async_session() as session:
            result = await session.execute(
                text("""
                    SELECT * FROM conversations
                    WHERE session_id = :session_id
                    ORDER BY created_at DESC
                """),
                {"session_id": session_id}
            )
            return [dict(row) for row in result.mappings().all()]

    async def get_conversation(self, conversation_id: str) -> Optional[dict]:
        """Get a conversation by ID."""
        async with self.async_session() as session:
            result = await session.execute(
                text("SELECT * FROM conversations WHERE id = :id"),
                {"id": conversation_id}
            )
            row = result.mappings().first()
            return dict(row) if row else None

    # ==================== Message Methods ====================

    async def add_message(self, session_id: str, role: str, content: str, conversation_id: Optional[str] = None):
        """Add a message to a conversation. If no conversation_id, uses active conversation."""
        if not conversation_id:
            conversation = await self.get_active_conversation(session_id)
            if not conversation:
                # Create a conversation if none exists
                conversation_id = await self.create_conversation(session_id)
            else:
                conversation_id = conversation["id"]

        message_id = generate_cuid()

        async with self.async_session() as session:
            await session.execute(
                text("""
                    INSERT INTO messages (id, conversation_id, role, content, created_at)
                    VALUES (:id, :conversation_id, :role, :content, :created_at)
                """),
                {
                    "id": message_id,
                    "conversation_id": conversation_id,
                    "role": role,
                    "content": content,
                    "created_at": datetime.utcnow()
                }
            )
            await session.commit()

        return message_id

    async def get_messages(self, session_id: str, conversation_id: Optional[str] = None) -> list[Message]:
        """Get messages for a session. If conversation_id provided, gets that conversation's messages."""
        async with self.async_session() as session:
            if conversation_id:
                # Get messages for a specific conversation
                result = await session.execute(
                    text("""
                        SELECT * FROM messages
                        WHERE conversation_id = :conversation_id
                        ORDER BY created_at
                    """),
                    {"conversation_id": conversation_id}
                )
            else:
                # Get messages from the active conversation
                result = await session.execute(
                    text("""
                        SELECT m.* FROM messages m
                        JOIN conversations c ON m.conversation_id = c.id
                        WHERE c.session_id = :session_id AND c.is_active = true
                        ORDER BY m.created_at
                    """),
                    {"session_id": session_id}
                )
            return [
                Message(
                    role=row["role"],
                    content=row["content"],
                    timestamp=row["created_at"]
                )
                for row in result.mappings().all()
            ]

    async def get_all_session_messages(self, session_id: str) -> list[Message]:
        """Get all messages across all conversations for a session."""
        async with self.async_session() as session:
            result = await session.execute(
                text("""
                    SELECT m.* FROM messages m
                    JOIN conversations c ON m.conversation_id = c.id
                    WHERE c.session_id = :session_id
                    ORDER BY m.created_at
                """),
                {"session_id": session_id}
            )
            return [
                Message(
                    role=row["role"],
                    content=row["content"],
                    timestamp=row["created_at"]
                )
                for row in result.mappings().all()
            ]

    async def get_user_by_email(self, email: str) -> Optional[dict]:
        """Get user by email."""
        async with self.async_session() as session:
            result = await session.execute(
                text("SELECT * FROM users WHERE email = :email"),
                {"email": email}
            )
            row = result.mappings().first()
            return dict(row) if row else None

    async def get_sessions_for_user(self, user_id: str) -> list[dict]:
        """Get all sessions for a user."""
        async with self.async_session() as session:
            result = await session.execute(
                text("""
                    SELECT * FROM chat_sessions
                    WHERE user_id = :user_id
                    ORDER BY created_at DESC
                """),
                {"user_id": user_id}
            )
            return [dict(row) for row in result.mappings().all()]


    # ==================== Field Protocol Methods ====================

    async def get_field_definitions(self, active_only: bool = True) -> list[dict]:
        """Get all field definitions ordered by sequence."""
        async with self.async_session() as session:
            query = """
                SELECT * FROM field_definitions
                WHERE (:active_only = false OR is_active = true)
                ORDER BY sequence
            """
            result = await session.execute(
                text(query),
                {"active_only": active_only}
            )
            return [dict(row) for row in result.mappings().all()]

    async def init_field_progress(self, session_id: str):
        """Initialize field progress for a new session based on active field definitions."""
        fields = await self.get_field_definitions(active_only=True)

        async with self.async_session() as session:
            for field in fields:
                progress_id = generate_cuid()
                await session.execute(
                    text("""
                        INSERT INTO field_progress (id, session_id, field_id, status, attempts, group_index, created_at, updated_at)
                        VALUES (:id, :session_id, :field_id, 'pending', 0, 0, :now, :now)
                        ON CONFLICT (session_id, field_id, group_index) DO NOTHING
                    """),
                    {
                        "id": progress_id,
                        "session_id": session_id,
                        "field_id": field["id"],
                        "now": datetime.utcnow()
                    }
                )
            await session.commit()

    async def get_field_progress(self, session_id: str) -> list[dict]:
        """Get all field progress for a session, joined with field definitions."""
        async with self.async_session() as session:
            result = await session.execute(
                text("""
                    SELECT
                        fp.id, fp.session_id, fp.field_id, fp.value, fp.status, fp.attempts,
                        fp.group_index,
                        fd.key, fd.label, fd.prompt, fd.validation, fd.field_type,
                        fd.parent_key, fd.sequence, fd.required, fd.condition, fd.group_key
                    FROM field_progress fp
                    JOIN field_definitions fd ON fp.field_id = fd.id
                    WHERE fp.session_id = :session_id AND fd.is_active = true
                    ORDER BY fp.group_index, fd.sequence
                """),
                {"session_id": session_id}
            )
            return [dict(row) for row in result.mappings().all()]

    async def get_next_field(self, session_id: str) -> Optional[dict]:
        """Get the next pending field to collect."""
        async with self.async_session() as session:
            result = await session.execute(
                text("""
                    SELECT
                        fp.id, fp.session_id, fp.field_id, fp.value, fp.status, fp.attempts,
                        fp.group_index,
                        fd.key, fd.label, fd.prompt, fd.validation, fd.field_type,
                        fd.parent_key, fd.sequence, fd.required, fd.condition, fd.group_key,
                        fd.agent_hint
                    FROM field_progress fp
                    JOIN field_definitions fd ON fp.field_id = fd.id
                    WHERE fp.session_id = :session_id
                        AND fp.status != 'completed'
                        AND fp.status != 'skipped'
                        AND fd.is_active = true
                    ORDER BY fp.group_index, fd.sequence
                    LIMIT 1
                """),
                {"session_id": session_id}
            )
            row = result.mappings().first()
            return dict(row) if row else None

    async def update_field_progress(
        self,
        session_id: str,
        field_key: str,
        value: Optional[str] = None,
        status: Optional[str] = None,
        increment_attempts: bool = False,
        group_index: int = 0
    ):
        """Update field progress by field key and group index."""
        set_clauses = ["updated_at = :now"]
        params = {
            "session_id": session_id,
            "field_key": field_key,
            "group_index": group_index,
            "now": datetime.utcnow()
        }

        if value is not None:
            set_clauses.append("value = :value")
            params["value"] = value
        if status is not None:
            set_clauses.append("status = :status")
            params["status"] = status
        if increment_attempts:
            set_clauses.append("attempts = attempts + 1")

        query = f"""
            UPDATE field_progress
            SET {', '.join(set_clauses)}
            WHERE session_id = :session_id
                AND field_id = (SELECT id FROM field_definitions WHERE key = :field_key)
                AND group_index = :group_index
        """

        async with self.async_session() as session:
            await session.execute(text(query), params)
            await session.commit()

    async def mark_field_complete(self, session_id: str, field_key: str, value: str, group_index: int = 0):
        """Mark a field as completed with its value."""
        await self.update_field_progress(session_id, field_key, value=value, status="completed", group_index=group_index)

    async def skip_field(self, session_id: str, field_key: str, group_index: int = 0):
        """Mark a field as skipped (condition not met)."""
        await self.update_field_progress(session_id, field_key, status="skipped", group_index=group_index)

    async def add_vehicle_group(self, session_id: str) -> int:
        """Add a new vehicle group and return the new group index."""
        # Get current max group index for vehicle fields
        async with self.async_session() as session:
            result = await session.execute(
                text("""
                    SELECT COALESCE(MAX(fp.group_index), -1) as max_index
                    FROM field_progress fp
                    JOIN field_definitions fd ON fp.field_id = fd.id
                    WHERE fp.session_id = :session_id AND fd.group_key = 'vehicle'
                """),
                {"session_id": session_id}
            )
            row = result.mappings().first()
            new_index = (row["max_index"] if row else -1) + 1

            # Get vehicle field definitions
            fields_result = await session.execute(
                text("""
                    SELECT id FROM field_definitions
                    WHERE group_key = 'vehicle' AND is_active = true
                """)
            )
            vehicle_fields = [r["id"] for r in fields_result.mappings().all()]

            # Create progress entries for new vehicle
            for field_id in vehicle_fields:
                progress_id = generate_cuid()
                await session.execute(
                    text("""
                        INSERT INTO field_progress (id, session_id, field_id, status, attempts, group_index, created_at, updated_at)
                        VALUES (:id, :session_id, :field_id, 'pending', 0, :group_index, :now, :now)
                    """),
                    {
                        "id": progress_id,
                        "session_id": session_id,
                        "field_id": field_id,
                        "group_index": new_index,
                        "now": datetime.utcnow()
                    }
                )
            await session.commit()

        return new_index

    async def get_group_data(self, session_id: str, group_key: str, group_index: int) -> dict:
        """Get collected field values for a specific group instance."""
        async with self.async_session() as session:
            result = await session.execute(
                text("""
                    SELECT fd.key, fp.value
                    FROM field_progress fp
                    JOIN field_definitions fd ON fp.field_id = fd.id
                    WHERE fp.session_id = :session_id
                        AND fd.group_key = :group_key
                        AND fp.group_index = :group_index
                        AND fp.status = 'completed'
                """),
                {"session_id": session_id, "group_key": group_key, "group_index": group_index}
            )
            return {row["key"]: row["value"] for row in result.mappings().all()}

    async def is_collection_complete(self, session_id: str) -> bool:
        """Check if all required fields are completed."""
        async with self.async_session() as session:
            result = await session.execute(
                text("""
                    SELECT COUNT(*) as pending_count
                    FROM field_progress fp
                    JOIN field_definitions fd ON fp.field_id = fd.id
                    WHERE fp.session_id = :session_id
                        AND fd.required = true
                        AND fd.is_active = true
                        AND fp.status != 'completed'
                """),
                {"session_id": session_id}
            )
            row = result.mappings().first()
            return row["pending_count"] == 0 if row else False

    async def get_collected_data(self, session_id: str) -> dict:
        """Get all collected field values as a dict."""
        progress = await self.get_field_progress(session_id)
        return {
            p["key"]: p["value"]
            for p in progress
            if p["status"] == "completed" and p["value"]
        }

    async def update_session_current_field(self, session_id: str, field_key: Optional[str]):
        """Update the current field being collected."""
        async with self.async_session() as session:
            await session.execute(
                text("""
                    UPDATE chat_sessions
                    SET current_field = :field_key, updated_at = :now
                    WHERE id = :session_id
                """),
                {"session_id": session_id, "field_key": field_key, "now": datetime.utcnow()}
            )
            await session.commit()


    # ==================== Field Definition CRUD ====================

    async def create_field_definition(
        self,
        key: str,
        label: str,
        prompt: str,
        sequence: int,
        validation: Optional[str] = None,
        field_type: str = "string",
        parent_key: Optional[str] = None,
        required: bool = True,
        is_active: bool = True,
        condition: Optional[str] = None,
        group_key: Optional[str] = None,
        agent_hint: Optional[str] = None
    ) -> str:
        """Create a new field definition."""
        field_id = generate_cuid()

        async with self.async_session() as session:
            await session.execute(
                text("""
                    INSERT INTO field_definitions (
                        id, key, label, prompt, validation, field_type,
                        parent_key, sequence, required, is_active, condition, group_key, agent_hint
                    ) VALUES (
                        :id, :key, :label, :prompt, :validation, :field_type,
                        :parent_key, :sequence, :required, :is_active, :condition, :group_key, :agent_hint
                    )
                """),
                {
                    "id": field_id,
                    "key": key,
                    "label": label,
                    "prompt": prompt,
                    "validation": validation,
                    "field_type": field_type,
                    "parent_key": parent_key,
                    "sequence": sequence,
                    "required": required,
                    "is_active": is_active,
                    "condition": condition,
                    "group_key": group_key,
                    "agent_hint": agent_hint
                }
            )
            await session.commit()

        return field_id

    async def get_field_definition(self, field_id: str) -> Optional[dict]:
        """Get a field definition by ID."""
        async with self.async_session() as session:
            result = await session.execute(
                text("SELECT * FROM field_definitions WHERE id = :id"),
                {"id": field_id}
            )
            row = result.mappings().first()
            return dict(row) if row else None

    async def get_field_definition_by_key(self, key: str) -> Optional[dict]:
        """Get a field definition by key."""
        async with self.async_session() as session:
            result = await session.execute(
                text("SELECT * FROM field_definitions WHERE key = :key"),
                {"key": key}
            )
            row = result.mappings().first()
            return dict(row) if row else None

    async def update_field_definition(self, field_id: str, **kwargs) -> bool:
        """Update a field definition."""
        if not kwargs:
            return False

        set_clauses = []
        params = {"id": field_id}

        allowed_fields = [
            "key", "label", "prompt", "validation", "field_type",
            "parent_key", "sequence", "required", "is_active", "condition", "group_key", "agent_hint"
        ]

        for field in allowed_fields:
            if field in kwargs and kwargs[field] is not None:
                set_clauses.append(f"{field} = :{field}")
                params[field] = kwargs[field]

        if not set_clauses:
            return False

        query = f"UPDATE field_definitions SET {', '.join(set_clauses)} WHERE id = :id"
        print(f"[DEBUG DB] Query: {query}")
        print(f"[DEBUG DB] Params: {params}")

        async with self.async_session() as session:
            result = await session.execute(text(query), params)
            await session.commit()
            return result.rowcount > 0

    async def delete_field_definition(self, field_id: str) -> bool:
        """Delete a field definition."""
        async with self.async_session() as session:
            result = await session.execute(
                text("DELETE FROM field_definitions WHERE id = :id"),
                {"id": field_id}
            )
            await session.commit()
            return result.rowcount > 0

    async def reorder_fields(self, field_orders: list[dict]) -> bool:
        """Reorder field definitions. field_orders is [{id: str, sequence: int}, ...]"""
        async with self.async_session() as session:
            for item in field_orders:
                await session.execute(
                    text("UPDATE field_definitions SET sequence = :sequence WHERE id = :id"),
                    {"id": item["id"], "sequence": item["sequence"]}
                )
            await session.commit()
        return True

    # ==================== Session Admin Methods ====================

    async def get_all_sessions(self, limit: int = 50, offset: int = 0) -> list[dict]:
        """Get all sessions with pagination."""
        async with self.async_session() as session:
            result = await session.execute(
                text("""
                    SELECT cs.*, u.name as user_name, u.email as user_email
                    FROM chat_sessions cs
                    LEFT JOIN users u ON cs.user_id = u.id
                    ORDER BY cs.created_at DESC
                    LIMIT :limit OFFSET :offset
                """),
                {"limit": limit, "offset": offset}
            )
            return [dict(row) for row in result.mappings().all()]

    async def get_session_detail(self, session_id: str) -> Optional[dict]:
        """Get detailed session info including conversations, messages, and field progress."""
        session_info = await self.get_session(session_id)
        if not session_info:
            return None

        conversations = await self.get_conversations(session_id)
        messages = await self.get_all_session_messages(session_id)
        field_progress = await self.get_field_progress(session_id)

        return {
            **session_info,
            "conversations": conversations,
            "messages": messages,
            "field_progress": field_progress
        }


_db_service: Optional[DatabaseService] = None


def get_db() -> DatabaseService:
    global _db_service
    if _db_service is None:
        _db_service = DatabaseService()
    return _db_service
