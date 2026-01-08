"""
Seed script for FieldDefinitions.
Run with: python -m scripts.seed_fields

Field flow:
1. ZIP Code
2. Full Name
3. Email
4. Vehicle loop:
   - VIN or Year/Make/Body Type
   - Vehicle Use (commuting, commercial, farming, business)
   - Blind spot warning (Yes/No)
   - If commuting: days per week, one-way miles
   - If commercial/farming/business: annual mileage
   - Add another vehicle?
5. US License Type (Foreign, Personal, Commercial)
6. If Personal or Commercial: License Status (valid/suspended)
"""

import asyncio
import sys
import os
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy import text
from datetime import datetime
import uuid

from app.config import get_settings


def generate_cuid() -> str:
    return str(uuid.uuid4()).replace("-", "")[:25]


# Field definitions with conditions and groups
FIELD_DEFINITIONS = [
    # === Basic Info ===
    {
        "key": "zip_code",
        "label": "ZIP Code",
        "prompt": "Ask for the user's 5-digit ZIP code to determine their location.",
        "validation": r"^\d{5}$",
        "field_type": "string",
        "sequence": 10,
        "required": True,
    },
    {
        "key": "full_name",
        "label": "Full Name",
        "prompt": "Ask for the user's full legal name as it appears on their driver's license.",
        "field_type": "string",
        "sequence": 20,
        "required": True,
    },
    {
        "key": "email",
        "label": "Email Address",
        "prompt": "Ask for the user's email address for sending the quote.",
        "validation": r"^[\w\.-]+@[\w\.-]+\.\w+$",
        "field_type": "string",
        "sequence": 30,
        "required": True,
    },

    # === Vehicle Group (repeatable) ===
    {
        "key": "vehicle_info",
        "label": "Vehicle Information",
        "prompt": "Ask for the vehicle's VIN (17 characters) OR year, make, and body type (e.g., '2020 Toyota Camry Sedan').",
        "field_type": "string",
        "sequence": 100,
        "required": True,
        "group_key": "vehicle",
    },
    {
        "key": "vehicle_use",
        "label": "Vehicle Use",
        "prompt": "Ask how they primarily use this vehicle. Options: commuting (to work/school), commercial, farming, or business.",
        "field_type": "string",
        "sequence": 110,
        "required": True,
        "group_key": "vehicle",
    },
    {
        "key": "blind_spot_warning",
        "label": "Blind Spot Warning",
        "prompt": "Ask if this vehicle has blind spot warning/monitoring technology. Yes or No.",
        "field_type": "boolean",
        "sequence": 120,
        "required": True,
        "group_key": "vehicle",
    },
    # Conditional: commuting -> days per week
    {
        "key": "commute_days_per_week",
        "label": "Commute Days Per Week",
        "prompt": "Ask how many days per week they commute with this vehicle (1-7).",
        "field_type": "int",
        "sequence": 130,
        "required": True,
        "group_key": "vehicle",
        "condition": json.dumps({"field": "vehicle_use", "contains": "commut"}),
    },
    # Conditional: commuting -> one way miles
    {
        "key": "commute_one_way_miles",
        "label": "One-Way Commute Miles",
        "prompt": "Ask how many miles their one-way commute to work or school is.",
        "field_type": "int",
        "sequence": 140,
        "required": True,
        "group_key": "vehicle",
        "condition": json.dumps({"field": "vehicle_use", "contains": "commut"}),
    },
    # Conditional: commercial/farming/business -> annual mileage
    {
        "key": "annual_mileage",
        "label": "Annual Mileage",
        "prompt": "Ask approximately how many miles they drive this vehicle per year.",
        "field_type": "int",
        "sequence": 150,
        "required": True,
        "group_key": "vehicle",
        "condition": json.dumps({"field": "vehicle_use", "not_contains": "commut"}),
    },
    # Add another vehicle?
    {
        "key": "add_another_vehicle",
        "label": "Add Another Vehicle",
        "prompt": "Ask if they would like to add another vehicle to their policy. Yes or No.",
        "field_type": "boolean",
        "sequence": 160,
        "required": True,
        "group_key": "vehicle",
    },

    # === License Info ===
    {
        "key": "license_type",
        "label": "US License Type",
        "prompt": "Ask what type of US driver's license they have: Foreign, Personal (standard), or Commercial (CDL).",
        "field_type": "string",
        "sequence": 200,
        "required": True,
    },
    # Conditional: personal or commercial -> license status
    {
        "key": "license_status",
        "label": "License Status",
        "prompt": "Ask if their driver's license is currently valid or suspended/revoked.",
        "field_type": "string",
        "sequence": 210,
        "required": True,
        "condition": json.dumps({"field": "license_type", "not_contains": "foreign"}),
    },
]


async def seed_fields():
    settings = get_settings()

    db_url = settings.database_url
    if db_url.startswith("postgres://"):
        db_url = db_url.replace("postgres://", "postgresql+asyncpg://", 1)
    elif db_url.startswith("postgresql://") and "+asyncpg" not in db_url:
        db_url = db_url.replace("postgresql://", "postgresql+asyncpg://", 1)

    engine = create_async_engine(db_url, echo=False)
    async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as session:
        # Clear existing
        await session.execute(text("DELETE FROM field_progress"))
        await session.execute(text("DELETE FROM field_definitions"))
        await session.commit()
        print("Cleared existing field definitions")

        # Insert new
        for field in FIELD_DEFINITIONS:
            field_id = generate_cuid()
            await session.execute(
                text("""
                    INSERT INTO field_definitions (
                        id, key, label, prompt, validation, field_type,
                        parent_key, sequence, required, is_active, condition, group_key
                    ) VALUES (
                        :id, :key, :label, :prompt, :validation, :field_type,
                        :parent_key, :sequence, :required, :is_active, :condition, :group_key
                    )
                """),
                {
                    "id": field_id,
                    "key": field["key"],
                    "label": field["label"],
                    "prompt": field["prompt"],
                    "validation": field.get("validation"),
                    "field_type": field.get("field_type", "string"),
                    "parent_key": field.get("parent_key"),
                    "sequence": field["sequence"],
                    "required": field.get("required", True),
                    "is_active": True,
                    "condition": field.get("condition"),
                    "group_key": field.get("group_key"),
                }
            )
            cond = f" (condition: {field.get('condition')})" if field.get("condition") else ""
            group = f" [group: {field.get('group_key')}]" if field.get("group_key") else ""
            print(f"  {field['sequence']:>3}: {field['key']}{group}{cond}")

        await session.commit()
        print(f"\nSeeded {len(FIELD_DEFINITIONS)} field definitions")


if __name__ == "__main__":
    asyncio.run(seed_fields())
