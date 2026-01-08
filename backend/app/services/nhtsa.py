"""
NHTSA Vehicle API Service
https://vpic.nhtsa.dot.gov/api/
"""

import httpx
from typing import Optional
from functools import lru_cache

NHTSA_BASE_URL = "https://vpic.nhtsa.dot.gov/api/vehicles"


class NHTSAService:
    """Service for interacting with NHTSA Vehicle API."""

    def __init__(self):
        self.base_url = NHTSA_BASE_URL
        self.timeout = 10.0

    async def _get(self, endpoint: str, params: dict = None) -> dict:
        """Make a GET request to NHTSA API."""
        url = f"{self.base_url}/{endpoint}"
        if params is None:
            params = {}
        params["format"] = "json"

        async with httpx.AsyncClient() as client:
            response = await client.get(url, params=params, timeout=self.timeout)
            response.raise_for_status()
            return response.json()

    # ==================== VIN Decoding ====================

    async def decode_vin(self, vin: str, model_year: Optional[int] = None) -> dict:
        """
        Decode a VIN and return vehicle information.
        Returns: {valid, make, model, year, body_type, error?}
        """
        endpoint = f"DecodeVinValues/{vin}"
        params = {}
        if model_year:
            params["modelyear"] = model_year

        try:
            data = await self._get(endpoint, params)
            results = data.get("Results", [{}])[0]

            error_code = results.get("ErrorCode", "")
            # Error codes: 0 = OK, 1 = VIN decoded with possible errors, etc.
            if error_code and error_code not in ["0", "1"]:
                return {"valid": False, "error": results.get("ErrorText", "Invalid VIN")}

            make = results.get("Make")
            model = results.get("Model")
            year = results.get("ModelYear")
            body_class = results.get("BodyClass")
            vehicle_type = results.get("VehicleType")
            fuel_type = results.get("FuelTypePrimary")
            drive_type = results.get("DriveType")
            doors = results.get("Doors")
            engine_cylinders = results.get("EngineCylinders")
            displacement = results.get("DisplacementL")

            if not make or not year:
                return {"valid": False, "error": "Could not decode VIN - missing make or year"}

            return {
                "valid": True,
                "vin": vin,
                "make": make,
                "model": model,
                "year": int(year) if year and str(year).isdigit() else None,
                "body_type": body_class,
                "vehicle_type": vehicle_type,
                "fuel_type": fuel_type,
                "drive_type": drive_type,
                "doors": int(doors) if doors and str(doors).isdigit() else None,
                "engine_cylinders": int(engine_cylinders) if engine_cylinders and str(engine_cylinders).isdigit() else None,
                "displacement_liters": float(displacement) if displacement else None,
            }
        except httpx.HTTPStatusError as e:
            return {"valid": False, "error": f"API error: {e.response.status_code}"}
        except Exception as e:
            return {"valid": False, "error": str(e)}

    async def decode_vin_batch(self, vins: list[str]) -> list[dict]:
        """
        Decode multiple VINs in a batch (max 50).
        Input: List of VINs or "VIN,year" pairs
        """
        if len(vins) > 50:
            vins = vins[:50]

        vin_string = ";".join(vins)

        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.base_url}/DecodeVINValuesBatch/",
                    data={"DATA": vin_string, "format": "json"},
                    timeout=self.timeout
                )
                data = response.json()
                return data.get("Results", [])
        except Exception as e:
            return [{"error": str(e)}]

    # ==================== Makes & Models ====================

    async def get_all_makes(self) -> list[dict]:
        """Get all vehicle makes."""
        try:
            data = await self._get("GetAllMakes")
            return [
                {"make_id": r.get("Make_ID"), "make_name": r.get("Make_Name")}
                for r in data.get("Results", [])
            ]
        except Exception:
            return []

    async def get_makes_for_vehicle_type(self, vehicle_type: str) -> list[dict]:
        """Get makes for a specific vehicle type (car, truck, motorcycle, etc.)."""
        try:
            data = await self._get(f"GetMakesForVehicleType/{vehicle_type}")
            return [
                {"make_id": r.get("MakeId"), "make_name": r.get("MakeName")}
                for r in data.get("Results", [])
            ]
        except Exception:
            return []

    async def get_models_for_make(self, make: str) -> list[dict]:
        """Get all models for a make (all years)."""
        try:
            data = await self._get(f"GetModelsForMake/{make}")
            return [
                {"make_id": r.get("Make_ID"), "make_name": r.get("Make_Name"),
                 "model_id": r.get("Model_ID"), "model_name": r.get("Model_Name")}
                for r in data.get("Results", [])
            ]
        except Exception:
            return []

    async def get_models_for_make_year(
        self,
        make: str,
        year: int,
        vehicle_type: Optional[str] = None
    ) -> list[dict]:
        """Get models for a make and year, optionally filtered by vehicle type."""
        try:
            endpoint = f"GetModelsForMakeYear/make/{make}/modelyear/{year}"
            if vehicle_type:
                endpoint += f"/vehicletype/{vehicle_type}"

            data = await self._get(endpoint)
            return [
                {"make_id": r.get("Make_ID"), "make_name": r.get("Make_Name"),
                 "model_id": r.get("Model_ID"), "model_name": r.get("Model_Name")}
                for r in data.get("Results", [])
            ]
        except Exception:
            return []

    async def validate_year_make_model(
        self,
        year: int,
        make: str,
        model: Optional[str] = None
    ) -> dict:
        """Validate a year/make/model combination."""
        models = await self.get_models_for_make_year(make, year)

        if not models:
            return {"valid": False, "error": f"No vehicles found for {year} {make}"}

        if model:
            matching = [
                m for m in models
                if m.get("model_name", "").lower() == model.lower()
            ]
            if not matching:
                available = [m.get("model_name") for m in models[:10]]
                return {
                    "valid": False,
                    "error": f"Model '{model}' not found for {year} {make}",
                    "available_models": available
                }
            return {
                "valid": True,
                "make": matching[0].get("make_name", make),
                "model": matching[0].get("model_name", model),
                "year": year
            }

        return {
            "valid": True,
            "make": models[0].get("make_name", make) if models else make,
            "year": year,
            "available_models": [m.get("model_name") for m in models]
        }

    # ==================== Vehicle Types ====================

    async def get_vehicle_types_for_make(self, make: str) -> list[dict]:
        """Get vehicle types available for a make."""
        try:
            data = await self._get(f"GetVehicleTypesForMake/{make}")
            return [
                {"vehicle_type_id": r.get("VehicleTypeId"), "vehicle_type_name": r.get("VehicleTypeName")}
                for r in data.get("Results", [])
            ]
        except Exception:
            return []

    # ==================== Manufacturers ====================

    async def get_all_manufacturers(self, page: int = 1, manufacturer_type: Optional[str] = None) -> list[dict]:
        """Get all manufacturers (paginated)."""
        try:
            params = {"page": page}
            if manufacturer_type:
                params["ManufacturerType"] = manufacturer_type

            data = await self._get("GetAllManufacturers", params)
            return [
                {
                    "manufacturer_id": r.get("Mfr_ID"),
                    "manufacturer_name": r.get("Mfr_Name"),
                    "country": r.get("Country")
                }
                for r in data.get("Results", [])
            ]
        except Exception:
            return []

    async def get_manufacturer_details(self, manufacturer: str) -> dict:
        """Get details for a specific manufacturer (name or ID)."""
        try:
            data = await self._get(f"GetManufacturerDetails/{manufacturer}")
            results = data.get("Results", [])
            if results:
                r = results[0]
                return {
                    "manufacturer_id": r.get("Mfr_ID"),
                    "manufacturer_name": r.get("Mfr_Name"),
                    "common_name": r.get("Mfr_CommonName"),
                    "country": r.get("Country"),
                    "vehicle_types": r.get("VehicleTypes", [])
                }
            return {}
        except Exception:
            return {}

    # ==================== WMI (World Manufacturer Identifier) ====================

    async def decode_wmi(self, wmi: str) -> dict:
        """Decode a World Manufacturer Identifier (first 3 chars of VIN)."""
        try:
            data = await self._get(f"DecodeWMI/{wmi}")
            results = data.get("Results", [{}])[0]
            return {
                "common_name": results.get("CommonName"),
                "manufacturer_name": results.get("ManufacturerName"),
                "make": results.get("Make"),
                "vehicle_type": results.get("VehicleType"),
                "country": results.get("Country")
            }
        except Exception:
            return {}


# Singleton instance
_nhtsa_service: Optional[NHTSAService] = None


def get_nhtsa() -> NHTSAService:
    global _nhtsa_service
    if _nhtsa_service is None:
        _nhtsa_service = NHTSAService()
    return _nhtsa_service


# ==================== Convenience Functions ====================

async def validate_vin(vin: str) -> dict:
    """Validate a VIN against NHTSA API and return vehicle info."""
    return await get_nhtsa().decode_vin(vin)


async def validate_year_make(year: int, make: str, model: Optional[str] = None) -> dict:
    """Validate year/make/model against NHTSA API."""
    return await get_nhtsa().validate_year_make_model(year, make, model)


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
    return "Take a deep breath. We're here to help you."
