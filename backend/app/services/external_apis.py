import httpx
from typing import Optional
import re


async def validate_vin(vin: str) -> dict:
    """Validate a VIN against NHTSA API and return vehicle info."""
    vin = vin.strip().upper()

    if len(vin) != 17:
        return {"valid": False, "error": f"VIN must be 17 characters, got {len(vin)}"}

    url = f"https://vpic.nhtsa.dot.gov/api/vehicles/decodevin/{vin}?format=json"

    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(url, timeout=10.0)
            data = response.json()

        results = {r["Variable"]: r["Value"] for r in data.get("Results", [])}

        error_code = results.get("Error Code", "")
        if error_code and error_code not in ["0", "6"]:  # 6 = incomplete but valid
            error_text = results.get("Error Text", "Invalid VIN")
            return {"valid": False, "error": error_text}

        make = results.get("Make")
        model = results.get("Model")
        year = results.get("Model Year")
        body_class = results.get("Body Class")

        if not make or not year:
            return {"valid": False, "error": "Could not decode VIN - missing make or year"}

        return {
            "valid": True,
            "vin": vin,
            "make": make,
            "model": model,
            "year": int(year) if year and year.isdigit() else None,
            "body_type": body_class
        }
    except httpx.TimeoutException:
        return {"valid": False, "error": "NHTSA API timeout - please try again"}
    except Exception as e:
        return {"valid": False, "error": f"Error validating VIN: {str(e)}"}


async def validate_year_make(year: int, make: str, model: Optional[str] = None) -> dict:
    """Validate year/make against NHTSA API."""
    make = make.strip().title()

    if year < 1900 or year > 2026:
        return {"valid": False, "error": f"Invalid year: {year}"}

    url = f"https://vpic.nhtsa.dot.gov/api/vehicles/getmodelsformakeyear/make/{make}/modelyear/{year}?format=json"

    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(url, timeout=10.0)
            data = response.json()

        results = data.get("Results", [])

        if not results:
            return {"valid": False, "error": f"No vehicles found for {year} {make}. Please check the make spelling."}

        if model:
            model_clean = model.strip().lower()
            matching = [r for r in results if r.get("Model_Name", "").lower() == model_clean]
            if not matching:
                available = sorted(set(r.get("Model_Name") for r in results if r.get("Model_Name")))[:10]
                return {
                    "valid": False,
                    "error": f"Model '{model}' not found for {year} {make}. Available models include: {', '.join(available)}"
                }
            return {"valid": True, "make": make, "year": year, "model": matching[0].get("Model_Name")}

        return {"valid": True, "make": make, "year": year}
    except httpx.TimeoutException:
        return {"valid": False, "error": "NHTSA API timeout - please try again"}
    except Exception as e:
        return {"valid": False, "error": f"Error validating vehicle: {str(e)}"}


async def get_zen_quote() -> str:
    """Get a calming quote for frustrated users."""
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get("https://zenquotes.io/api/quotes", timeout=5.0)
            data = response.json()
            if data and len(data) > 0:
                quote = data[0]
                return f'"{quote.get("q", "")}" - {quote.get("a", "Unknown")}'
    except Exception:
        pass
    return "Take a deep breath. I'm here to help you through this process."


def detect_frustration(message: str) -> bool:
    """Check if user message indicates frustration."""
    frustration_patterns = [
        r"\b(frustrated?|frustrating)\b",
        r"\b(annoying|annoyed)\b",
        r"\b(hate|hating)\b",
        r"\b(stupid|dumb|useless)\b",
        r"\b(human|real person|agent|representative)\b",
        r"\bhelp me\b",
        r"\bthis (sucks|is terrible|is awful)\b",
        r"\bspeak to (someone|a person)\b",
        r"\bwant to (quit|leave|stop)\b",
        r"\bforget it\b",
        r"\bugh+\b",
    ]

    message_lower = message.lower()
    for pattern in frustration_patterns:
        if re.search(pattern, message_lower):
            return True
    return False
