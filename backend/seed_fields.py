"""Seed script to initialize default field definitions."""

import asyncio
from app.services.database import get_db

DEFAULT_FIELDS = [
    {
        "key": "zip_code",
        "label": "ZIP Code",
        "prompt": "Ask for the user's 5-digit US ZIP code. This helps us determine available coverage in their area.",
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
        "prompt": "Ask for a valid email address where we can send their quote.",
        "field_type": "email",
        "sequence": 30,
        "required": True,
    },
    {
        "key": "vehicle_info",
        "label": "Vehicle Information",
        "prompt": "Ask for their vehicle. They can provide either a VIN (17 characters) OR year/make/model. We'll validate it against NHTSA.",
        "field_type": "string",
        "sequence": 40,
        "required": True,
        "group_key": "vehicle",
    },
    {
        "key": "vehicle_use",
        "label": "Vehicle Use",
        "prompt": "Ask how they primarily use this vehicle. Options: commuting, commercial, farming, or business.",
        "field_type": "string",
        "sequence": 50,
        "required": True,
        "group_key": "vehicle",
    },
    {
        "key": "commute_days_per_week",
        "label": "Commute Days Per Week",
        "prompt": "Ask how many days per week they commute to work with this vehicle.",
        "field_type": "int",
        "sequence": 60,
        "required": True,
        "group_key": "vehicle",
        "condition": '{"field": "vehicle_use", "equals": "commuting"}',
    },
    {
        "key": "commute_one_way_miles",
        "label": "One-Way Commute Miles",
        "prompt": "Ask approximately how many miles their one-way commute is.",
        "field_type": "int",
        "sequence": 70,
        "required": True,
        "group_key": "vehicle",
        "condition": '{"field": "vehicle_use", "equals": "commuting"}',
    },
    {
        "key": "annual_mileage",
        "label": "Annual Mileage",
        "prompt": "Ask approximately how many miles they drive this vehicle per year.",
        "field_type": "int",
        "sequence": 80,
        "required": True,
        "group_key": "vehicle",
    },
    {
        "key": "blind_spot_warning",
        "label": "Blind Spot Warning",
        "prompt": "Ask if this vehicle has a blind spot warning system. Yes or no.",
        "field_type": "boolean",
        "sequence": 90,
        "required": True,
        "group_key": "vehicle",
    },
    {
        "key": "add_another_vehicle",
        "label": "Add Another Vehicle",
        "prompt": "Ask if they have another vehicle to add to the policy. Yes or no.",
        "field_type": "boolean",
        "sequence": 100,
        "required": True,
        "group_key": "vehicle",
    },
    {
        "key": "license_type",
        "label": "License Type",
        "prompt": "Ask what type of driver's license they have: personal, commercial, or foreign.",
        "field_type": "string",
        "sequence": 110,
        "required": True,
    },
    {
        "key": "license_status",
        "label": "License Status",
        "prompt": "Ask if their license is currently valid or suspended.",
        "field_type": "string",
        "sequence": 120,
        "required": True,
    },
]


async def seed_fields():
    """Insert default field definitions if they don't exist."""
    db = get_db()

    for field_data in DEFAULT_FIELDS:
        existing = await db.get_field_definition_by_key(field_data["key"])
        if existing:
            print(f"Field '{field_data['key']}' already exists, skipping...")
            continue

        await db.create_field_definition(**field_data)
        print(f"Created field: {field_data['key']}")

    print("\nDone! Field definitions seeded.")


if __name__ == "__main__":
    asyncio.run(seed_fields())
