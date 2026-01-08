"""
LangChain tools for the conversation agent.
"""

import json
import re
from typing import Optional
from langchain_core.tools import tool

from app.services.nhtsa import get_nhtsa


@tool
async def decode_vin(vin: str) -> str:
    """
    Decode a Vehicle Identification Number (VIN) and return vehicle details.
    Use this when the user provides a 17-character VIN.

    Args:
        vin: The 17-character VIN to decode

    Returns:
        JSON string with vehicle details (make, model, year, body_type) or error message
    """
    # Clean VIN
    vin = vin.strip().upper().replace(" ", "").replace("-", "")

    if len(vin) != 17:
        return json.dumps({"valid": False, "error": f"VIN must be 17 characters, got {len(vin)}"})

    nhtsa = get_nhtsa()
    result = await nhtsa.decode_vin(vin)
    return json.dumps(result)


@tool
async def validate_vehicle(year: int, make: str, model: Optional[str] = None) -> str:
    """
    Validate a vehicle by year, make, and optionally model.
    Use this when the user provides year/make/model instead of VIN.

    Args:
        year: The vehicle year (e.g., 2020)
        make: The vehicle make (e.g., Toyota, Honda, Ford)
        model: Optional model name (e.g., Camry, Civic, F-150)

    Returns:
        JSON string with validation result and available models if model not specified
    """
    if year < 1900 or year > 2030:
        return json.dumps({"valid": False, "error": f"Invalid year: {year}"})

    nhtsa = get_nhtsa()
    result = await nhtsa.validate_year_make_model(year, make, model)
    return json.dumps(result)


@tool
async def get_models_for_make_year(make: str, year: int) -> str:
    """
    Get all available models for a specific make and year.
    Use this to help the user find their specific model.

    Args:
        make: The vehicle make (e.g., Toyota, Honda)
        year: The vehicle year

    Returns:
        JSON string with list of available models
    """
    nhtsa = get_nhtsa()
    models = await nhtsa.get_models_for_make_year(make, year)

    if not models:
        return json.dumps({"error": f"No models found for {year} {make}"})

    model_names = [m.get("model_name") for m in models if m.get("model_name")]
    return json.dumps({"make": make, "year": year, "models": model_names})


@tool
async def lookup_wmi(wmi: str) -> str:
    """
    Look up a World Manufacturer Identifier (first 3 characters of VIN).
    Use this to identify the manufacturer from a partial VIN.

    Args:
        wmi: The first 3 characters of a VIN

    Returns:
        JSON string with manufacturer info
    """
    if len(wmi) < 3:
        return json.dumps({"error": "WMI must be at least 3 characters"})

    nhtsa = get_nhtsa()
    result = await nhtsa.decode_wmi(wmi[:3])
    return json.dumps(result) if result else json.dumps({"error": "WMI not found"})


def parse_vehicle_input(user_input: str) -> dict:
    """
    Helper to parse vehicle input from user message.
    Detects if input is VIN or year/make/model.

    Returns:
        {"type": "vin", "vin": "..."} or {"type": "ymm", "year": ..., "make": ..., "model": ...}
    """
    cleaned = user_input.strip().upper()

    # Check for VIN pattern (17 alphanumeric, no I, O, Q)
    vin_match = re.search(r'\b([A-HJ-NPR-Z0-9]{17})\b', cleaned)
    if vin_match:
        return {"type": "vin", "vin": vin_match.group(1)}

    # Try to extract year/make/model
    # Pattern: 4-digit year + words
    ymm_match = re.search(r'\b(19|20)\d{2}\b', user_input)
    if ymm_match:
        year = int(ymm_match.group())
        # Everything after the year is potentially make/model
        after_year = user_input[ymm_match.end():].strip()
        parts = after_year.split()

        if len(parts) >= 1:
            make = parts[0]
            model = " ".join(parts[1:]) if len(parts) > 1 else None
            return {"type": "ymm", "year": year, "make": make, "model": model}

    return {"type": "unknown"}


# List of all tools for the agent
VEHICLE_TOOLS = [
    decode_vin,
    validate_vehicle,
    get_models_for_make_year,
    lookup_wmi,
]
