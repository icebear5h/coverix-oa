"""
Unit tests for conversation service field validation nodes.
"""

import pytest
import json
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.conversation import (
    validate_zip_code,
    validate_email_emailable,
    validate_with_llm,
    extract_vehicle_info,
    extract_field_value,
    evaluate_condition,
    format_conversation,
    format_field_schema,
    route_user_response,
    generate_human_handoff_message,
    fetch_quotes,
    select_best_quote,
    RouteDecision,
    RouterResult,
)
from langchain_core.messages import HumanMessage, AIMessage


# ==================== ZIP Code Validation ====================

class TestValidateZipCode:
    @pytest.mark.asyncio
    async def test_valid_5_digit_zip(self):
        assert await validate_zip_code("95014") is True
        assert await validate_zip_code("10001") is True
        assert await validate_zip_code("00000") is True

    @pytest.mark.asyncio
    async def test_valid_zip_plus_4(self):
        assert await validate_zip_code("95014-1234") is True
        assert await validate_zip_code("10001-5678") is True

    @pytest.mark.asyncio
    async def test_invalid_zip_too_short(self):
        assert await validate_zip_code("9501") is False
        assert await validate_zip_code("123") is False

    @pytest.mark.asyncio
    async def test_invalid_zip_too_long(self):
        assert await validate_zip_code("950141") is False
        assert await validate_zip_code("95014-12345") is False

    @pytest.mark.asyncio
    async def test_invalid_zip_letters(self):
        assert await validate_zip_code("9501a") is False
        assert await validate_zip_code("abcde") is False

    @pytest.mark.asyncio
    async def test_zip_with_spaces(self):
        assert await validate_zip_code(" 95014 ") is True
        assert await validate_zip_code("95014 1234") is False


# ==================== Email Validation (Emailable API) ====================

class TestValidateEmailEmailable:
    @pytest.mark.asyncio
    async def test_skip_when_no_api_key(self):
        with patch("app.services.conversation.get_settings") as mock_settings:
            mock_settings.return_value.emailable_api_key = None
            is_valid, reason = await validate_email_emailable("test@example.com")
            assert is_valid is True
            assert reason is None

    @pytest.mark.asyncio
    async def test_deliverable_email(self):
        with patch("app.services.conversation.get_settings") as mock_settings:
            mock_settings.return_value.emailable_api_key = "test_key"
            with patch("httpx.AsyncClient.get") as mock_get:
                mock_response = MagicMock()
                mock_response.json.return_value = {
                    "state": "deliverable",
                    "disposable": False
                }
                mock_get.return_value = mock_response

                is_valid, reason = await validate_email_emailable("real@gmail.com")
                assert is_valid is True

    @pytest.mark.asyncio
    async def test_disposable_email_rejected(self):
        with patch("app.services.conversation.get_settings") as mock_settings:
            mock_settings.return_value.emailable_api_key = "test_key"
            with patch("httpx.AsyncClient.get") as mock_get:
                mock_response = MagicMock()
                mock_response.json.return_value = {
                    "state": "deliverable",
                    "disposable": True
                }
                mock_get.return_value = mock_response

                is_valid, reason = await validate_email_emailable("temp@tempmail.com")
                assert is_valid is False
                assert "disposable" in reason

    @pytest.mark.asyncio
    async def test_undeliverable_email_rejected(self):
        with patch("app.services.conversation.get_settings") as mock_settings:
            mock_settings.return_value.emailable_api_key = "test_key"
            with patch("httpx.AsyncClient.get") as mock_get:
                mock_response = MagicMock()
                mock_response.json.return_value = {
                    "state": "undeliverable",
                    "disposable": False,
                    "reason": "mailbox_not_found"
                }
                mock_get.return_value = mock_response

                is_valid, reason = await validate_email_emailable("fake@fake.com")
                assert is_valid is False

    @pytest.mark.asyncio
    async def test_api_failure_falls_back_to_accept(self):
        with patch("app.services.conversation.get_settings") as mock_settings:
            mock_settings.return_value.emailable_api_key = "test_key"
            with patch("httpx.AsyncClient.get", side_effect=Exception("API Error")):
                is_valid, reason = await validate_email_emailable("test@example.com")
                assert is_valid is True  # Graceful fallback


# ==================== LLM Validation ====================

class TestValidateWithLLM:
    @pytest.mark.asyncio
    async def test_valid_name(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value.content = "YES"

        result = await validate_with_llm(mock_llm, "John Smith", "person's full name", "for insurance")
        assert result is True

    @pytest.mark.asyncio
    async def test_invalid_name(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value.content = "NO"

        result = await validate_with_llm(mock_llm, "asdfasdf", "person's full name", "for insurance")
        assert result is False

    @pytest.mark.asyncio
    async def test_yes_with_explanation(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value.content = "YES, this looks valid"

        result = await validate_with_llm(mock_llm, "Jane Doe", "person's full name", "for insurance")
        assert result is True


# ==================== Vehicle Info Extraction (NHTSA) ====================

class TestExtractVehicleInfo:
    @pytest.mark.asyncio
    async def test_valid_vin(self):
        with patch("app.services.conversation.get_nhtsa") as mock_nhtsa:
            mock_service = MagicMock()
            mock_service.decode_vin = AsyncMock(return_value={
                "valid": True,
                "year": 2020,
                "make": "Toyota",
                "model": "Camry"
            })
            mock_nhtsa.return_value = mock_service

            value, is_valid, details = await extract_vehicle_info("1HGBH41JXMN109186")
            assert is_valid is True
            assert "Toyota" in value
            assert "2020" in value

    @pytest.mark.asyncio
    async def test_invalid_vin(self):
        with patch("app.services.conversation.get_nhtsa") as mock_nhtsa:
            mock_service = MagicMock()
            mock_service.decode_vin = AsyncMock(return_value={
                "valid": False,
                "error": "Invalid VIN"
            })
            mock_nhtsa.return_value = mock_service

            value, is_valid, details = await extract_vehicle_info("INVALIDVIN1234567")
            assert is_valid is False

    @pytest.mark.asyncio
    async def test_year_make_model(self):
        with patch("app.services.conversation.get_nhtsa") as mock_nhtsa:
            mock_service = MagicMock()
            mock_service.validate_year_make_model = AsyncMock(return_value={
                "valid": True,
                "make": "Honda",
                "model": "Civic",
                "year": 2019
            })
            mock_nhtsa.return_value = mock_service

            value, is_valid, details = await extract_vehicle_info("2019 Honda Civic")
            assert is_valid is True
            assert "Honda" in value
            assert "2019" in value

    @pytest.mark.asyncio
    async def test_invalid_year_make_model(self):
        with patch("app.services.conversation.get_nhtsa") as mock_nhtsa:
            mock_service = MagicMock()
            mock_service.validate_year_make_model = AsyncMock(return_value={
                "valid": False,
                "error": "Model not found",
                "available_models": ["Camry", "Corolla"]
            })
            mock_nhtsa.return_value = mock_service

            value, is_valid, details = await extract_vehicle_info("2020 Toyota Fake")
            assert is_valid is False

    @pytest.mark.asyncio
    async def test_unparseable_input(self):
        value, is_valid, details = await extract_vehicle_info("just some random text")
        assert is_valid is False
        assert "error" in details


# ==================== Condition Evaluation ====================

class TestEvaluateCondition:
    def test_no_condition(self):
        assert evaluate_condition(None, {}) is True
        assert evaluate_condition("", {}) is True

    def test_equals_condition_match(self):
        condition = json.dumps({"field": "vehicle_use", "equals": "commuting"})
        data = {"vehicle_use": "commuting"}
        assert evaluate_condition(condition, data) is True

    def test_equals_condition_no_match(self):
        condition = json.dumps({"field": "vehicle_use", "equals": "commuting"})
        data = {"vehicle_use": "business"}
        assert evaluate_condition(condition, data) is False

    def test_not_equals_condition(self):
        condition = json.dumps({"field": "license_type", "not_equals": "foreign"})
        data = {"license_type": "personal"}
        assert evaluate_condition(condition, data) is True

        data = {"license_type": "foreign"}
        assert evaluate_condition(condition, data) is False

    def test_contains_condition(self):
        condition = json.dumps({"field": "vehicle_use", "contains": "commut"})
        data = {"vehicle_use": "commuting"}
        assert evaluate_condition(condition, data) is True

        data = {"vehicle_use": "business"}
        assert evaluate_condition(condition, data) is False

    def test_not_contains_condition(self):
        condition = json.dumps({"field": "vehicle_use", "not_contains": "commut"})
        data = {"vehicle_use": "business"}
        assert evaluate_condition(condition, data) is True

        data = {"vehicle_use": "commuting"}
        assert evaluate_condition(condition, data) is False

    def test_case_insensitive(self):
        condition = json.dumps({"field": "vehicle_use", "equals": "COMMUTING"})
        data = {"vehicle_use": "commuting"}
        assert evaluate_condition(condition, data) is True

    def test_missing_field(self):
        condition = json.dumps({"field": "vehicle_use", "equals": "commuting"})
        data = {}  # field doesn't exist
        assert evaluate_condition(condition, data) is False

    def test_invalid_json(self):
        assert evaluate_condition("not valid json", {}) is True  # Falls back to True


# ==================== Field Value Extraction ====================

class TestExtractFieldValue:
    @pytest.mark.asyncio
    async def test_extract_zip_code_valid(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value.content = "95014"

        field = {"key": "zip_code", "label": "ZIP Code", "field_type": "string"}
        messages = [MagicMock(content="My zip is 95014")]

        value, is_valid = await extract_field_value(mock_llm, messages, field)
        assert value == "95014"
        assert is_valid is True

    @pytest.mark.asyncio
    async def test_extract_zip_code_invalid(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value.content = "invalid"

        field = {"key": "zip_code", "label": "ZIP Code", "field_type": "string"}
        messages = [MagicMock(content="My zip is invalid")]

        value, is_valid = await extract_field_value(mock_llm, messages, field)
        assert is_valid is False

    @pytest.mark.asyncio
    async def test_extract_full_name(self):
        mock_llm = AsyncMock()
        # First call: extraction, Second call: validation
        mock_llm.ainvoke.side_effect = [
            MagicMock(content="John Smith"),
            MagicMock(content="YES")
        ]

        field = {"key": "full_name", "label": "Full Name", "field_type": "string"}
        messages = [MagicMock(content="My name is John Smith")]

        value, is_valid = await extract_field_value(mock_llm, messages, field)
        assert value == "John Smith"
        assert is_valid is True

    @pytest.mark.asyncio
    async def test_extract_email_valid(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value.content = "test@gmail.com"

        with patch("app.services.conversation.validate_email_emailable") as mock_validate:
            mock_validate.return_value = (True, None)

            field = {"key": "email", "label": "Email", "field_type": "string"}
            messages = [MagicMock(content="My email is test@gmail.com")]

            value, is_valid = await extract_field_value(mock_llm, messages, field)
            assert value == "test@gmail.com"
            assert is_valid is True

    @pytest.mark.asyncio
    async def test_extract_email_invalid_format(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value.content = "notanemail"

        field = {"key": "email", "label": "Email", "field_type": "string"}
        messages = [MagicMock(content="My email is notanemail")]

        value, is_valid = await extract_field_value(mock_llm, messages, field)
        assert is_valid is False

    @pytest.mark.asyncio
    async def test_extract_integer(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value.content = "15000"

        field = {"key": "annual_mileage", "label": "Annual Mileage", "field_type": "int"}
        messages = [MagicMock(content="About 15000 miles")]

        value, is_valid = await extract_field_value(mock_llm, messages, field)
        assert value == "15000"
        assert is_valid is True

    @pytest.mark.asyncio
    async def test_extract_integer_with_commas(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value.content = "15,000"

        field = {"key": "annual_mileage", "label": "Annual Mileage", "field_type": "int"}
        messages = [MagicMock(content="About 15,000 miles")]

        value, is_valid = await extract_field_value(mock_llm, messages, field)
        assert value == "15000"
        assert is_valid is True

    @pytest.mark.asyncio
    async def test_extract_boolean_yes(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value.content = "yes"

        field = {"key": "blind_spot_warning", "label": "Blind Spot Warning", "field_type": "boolean"}
        messages = [MagicMock(content="Yes it does")]

        value, is_valid = await extract_field_value(mock_llm, messages, field)
        assert value == "true"
        assert is_valid is True

    @pytest.mark.asyncio
    async def test_extract_boolean_no(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value.content = "no"

        field = {"key": "blind_spot_warning", "label": "Blind Spot Warning", "field_type": "boolean"}
        messages = [MagicMock(content="No it doesn't")]

        value, is_valid = await extract_field_value(mock_llm, messages, field)
        assert value == "false"
        assert is_valid is True

    @pytest.mark.asyncio
    async def test_extract_none_response(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value.content = "NONE"

        field = {"key": "zip_code", "label": "ZIP Code", "field_type": "string"}
        messages = [MagicMock(content="I don't want to say")]

        value, is_valid = await extract_field_value(mock_llm, messages, field)
        assert value is None
        assert is_valid is False

    @pytest.mark.asyncio
    async def test_extract_strips_quotes(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value.content = '"95014"'

        field = {"key": "zip_code", "label": "ZIP Code", "field_type": "string"}
        messages = [MagicMock(content="95014")]

        value, is_valid = await extract_field_value(mock_llm, messages, field)
        assert value == "95014"
        assert is_valid is True

    @pytest.mark.asyncio
    async def test_extract_vehicle_info_field(self):
        with patch("app.services.conversation.extract_vehicle_info") as mock_extract:
            mock_extract.return_value = ("2020 Toyota Camry", True, {"year": 2020, "make": "Toyota"})

            mock_llm = AsyncMock()
            field = {"key": "vehicle_info", "label": "Vehicle Info", "field_type": "string"}
            messages = [MagicMock(content="2020 Toyota Camry")]

            value, is_valid = await extract_field_value(mock_llm, messages, field)
            assert is_valid is True
            assert "Toyota" in json.loads(value)["make"]


# ==================== Format Helpers ====================

class TestFormatConversation:
    def test_empty_messages(self):
        result = format_conversation([])
        assert "No conversation yet" in result
        assert "first message" in result

    def test_single_message(self):
        messages = [HumanMessage(content="Hello there")]
        result = format_conversation(messages)
        assert "User: Hello there" in result

    def test_multiple_messages(self):
        messages = [
            HumanMessage(content="Hi"),
            AIMessage(content="Hello! What's your ZIP code?"),
            HumanMessage(content="95014"),
        ]
        result = format_conversation(messages)
        assert "User: Hi" in result
        assert "Assistant: Hello! What's your ZIP code?" in result
        assert "User: 95014" in result

    def test_limits_to_recent(self):
        messages = [HumanMessage(content=f"Message {i}") for i in range(10)]
        result = format_conversation(messages, limit=3)
        # Should only have the last 3
        assert "Message 7" in result
        assert "Message 8" in result
        assert "Message 9" in result
        assert "Message 0" not in result

    def test_truncates_long_content(self):
        long_message = "x" * 500
        messages = [HumanMessage(content=long_message)]
        result = format_conversation(messages)
        assert "..." in result
        assert len(result) < 400


class TestFormatFieldSchema:
    def test_shows_completed_fields(self):
        field_progress = [
            {"key": "zip_code", "label": "ZIP Code", "status": "completed", "value": "95014"},
            {"key": "full_name", "label": "Full Name", "status": "pending"},
        ]
        result = format_field_schema(field_progress, "full_name")
        assert "[DONE] ZIP Code: 95014" in result
        assert "[NOW] Full Name" in result

    def test_shows_current_field(self):
        field_progress = [
            {"key": "zip_code", "label": "ZIP Code", "status": "pending"},
        ]
        result = format_field_schema(field_progress, "zip_code")
        assert "[NOW] ZIP Code" in result
        assert "asking about this" in result

    def test_shows_pending_fields(self):
        field_progress = [
            {"key": "zip_code", "label": "ZIP Code", "status": "completed", "value": "95014"},
            {"key": "full_name", "label": "Full Name", "status": "in_progress"},
            {"key": "email", "label": "Email", "status": "pending"},
        ]
        result = format_field_schema(field_progress, "full_name")
        assert "[ ] Email" in result


# ==================== Duplicate Vehicle Detection ====================

class TestDuplicateVehicleDetection:
    @pytest.mark.asyncio
    async def test_duplicate_vin_rejected(self):
        existing_vehicles = [
            {"vin": "1HGBH41JXMN109186", "year": 2020, "make": "Honda", "model": "Accord"}
        ]

        with patch("app.services.conversation.get_nhtsa") as mock_nhtsa:
            mock_service = MagicMock()
            mock_service.decode_vin = AsyncMock(return_value={
                "valid": True,
                "year": 2020,
                "make": "Honda",
                "model": "Accord"
            })
            mock_nhtsa.return_value = mock_service

            # Try to add the same VIN again
            value, is_valid, details = await extract_vehicle_info(
                "1HGBH41JXMN109186", existing_vehicles
            )
            assert is_valid is False
            assert "already been added" in details.get("error", "")

    @pytest.mark.asyncio
    async def test_duplicate_vin_case_insensitive(self):
        existing_vehicles = [
            {"vin": "1HGBH41JXMN109186", "year": 2020, "make": "Honda", "model": "Accord"}
        ]

        with patch("app.services.conversation.get_nhtsa"):
            # Try lowercase VIN
            value, is_valid, details = await extract_vehicle_info(
                "1hgbh41jxmn109186", existing_vehicles
            )
            assert is_valid is False
            assert "already been added" in details.get("error", "")

    @pytest.mark.asyncio
    async def test_duplicate_year_make_model_rejected(self):
        existing_vehicles = [
            {"year": 2020, "make": "Toyota", "model": "Camry"}
        ]

        with patch("app.services.conversation.get_nhtsa") as mock_nhtsa:
            mock_service = MagicMock()
            mock_service.validate_year_make_model = AsyncMock(return_value={
                "valid": True,
                "year": 2020,
                "make": "Toyota",
                "model": "Camry"
            })
            mock_nhtsa.return_value = mock_service

            # Try to add the same year/make/model
            value, is_valid, details = await extract_vehicle_info(
                "2020 Toyota Camry", existing_vehicles
            )
            assert is_valid is False
            assert "already been added" in details.get("error", "")

    @pytest.mark.asyncio
    async def test_different_vehicle_allowed(self):
        existing_vehicles = [
            {"vin": "1HGBH41JXMN109186", "year": 2020, "make": "Honda", "model": "Accord"}
        ]

        with patch("app.services.conversation.get_nhtsa") as mock_nhtsa:
            mock_service = MagicMock()
            mock_service.decode_vin = AsyncMock(return_value={
                "valid": True,
                "year": 2021,
                "make": "Toyota",
                "model": "Camry"
            })
            mock_nhtsa.return_value = mock_service

            # Different VIN should be allowed
            value, is_valid, details = await extract_vehicle_info(
                "JTDKN3DU5A0123456", existing_vehicles
            )
            assert is_valid is True

    @pytest.mark.asyncio
    async def test_no_existing_vehicles(self):
        with patch("app.services.conversation.get_nhtsa") as mock_nhtsa:
            mock_service = MagicMock()
            mock_service.decode_vin = AsyncMock(return_value={
                "valid": True,
                "year": 2020,
                "make": "Honda",
                "model": "Accord"
            })
            mock_nhtsa.return_value = mock_service

            # No existing vehicles, should pass
            value, is_valid, details = await extract_vehicle_info(
                "1HGBH41JXMN109186", []
            )
            assert is_valid is True

            # Also works with None
            value, is_valid, details = await extract_vehicle_info(
                "1HGBH41JXMN109186", None
            )
            assert is_valid is True


# ==================== LLM Router ====================

class TestRouteUserResponse:
    @pytest.mark.asyncio
    async def test_proceed_on_valid_answer(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value.content = '{"decision": "proceed", "reason": "Valid ZIP code provided", "confidence": 0.95}'

        field = {"key": "zip_code", "label": "ZIP Code", "field_type": "string", "prompt": "What is your ZIP code?"}
        messages = [HumanMessage(content="My zip is 95014")]

        result = await route_user_response(
            llm=mock_llm,
            user_message="My zip is 95014",
            field=field,
            messages=messages,
            extracted_value="95014",
            is_valid=True
        )

        assert result.decision == RouteDecision.PROCEED
        assert result.extracted_value == "95014"
        assert result.confidence > 0.9

    @pytest.mark.asyncio
    async def test_reask_on_invalid_answer(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value.content = '{"decision": "reask", "reason": "Invalid ZIP format", "confidence": 0.9}'

        field = {"key": "zip_code", "label": "ZIP Code", "field_type": "string", "prompt": "What is your ZIP code?"}
        messages = [HumanMessage(content="abc123")]

        result = await route_user_response(
            llm=mock_llm,
            user_message="abc123",
            field=field,
            messages=messages,
            extracted_value="abc123",
            is_valid=False
        )

        assert result.decision == RouteDecision.REASK
        assert result.extracted_value is None

    @pytest.mark.asyncio
    async def test_human_on_explicit_request(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value.content = '{"decision": "human", "reason": "User explicitly requested human support", "confidence": 0.99}'

        field = {"key": "zip_code", "label": "ZIP Code", "field_type": "string", "prompt": "What is your ZIP code?"}
        messages = [HumanMessage(content="I want to talk to a real person")]

        result = await route_user_response(
            llm=mock_llm,
            user_message="I want to talk to a real person",
            field=field,
            messages=messages,
            extracted_value=None,
            is_valid=False
        )

        assert result.decision == RouteDecision.HUMAN
        assert "human" in result.reason.lower() or "user" in result.reason.lower()

    @pytest.mark.asyncio
    async def test_human_on_frustration(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value.content = '{"decision": "human", "reason": "User is frustrated", "confidence": 0.95}'

        field = {"key": "zip_code", "label": "ZIP Code", "field_type": "string", "prompt": "What is your ZIP code?"}
        messages = [
            HumanMessage(content="abc"),
            AIMessage(content="Please provide a valid ZIP code"),
            HumanMessage(content="I give up, this is ridiculous!")
        ]

        result = await route_user_response(
            llm=mock_llm,
            user_message="I give up, this is ridiculous!",
            field=field,
            messages=messages,
            extracted_value=None,
            is_valid=False
        )

        assert result.decision == RouteDecision.HUMAN

    @pytest.mark.asyncio
    async def test_fallback_on_malformed_json(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value.content = "Not valid JSON response"

        field = {"key": "zip_code", "label": "ZIP Code", "field_type": "string", "prompt": "What is your ZIP code?"}
        messages = [HumanMessage(content="95014")]

        # With valid extraction, should fallback to PROCEED
        result = await route_user_response(
            llm=mock_llm,
            user_message="95014",
            field=field,
            messages=messages,
            extracted_value="95014",
            is_valid=True
        )

        assert result.decision == RouteDecision.PROCEED
        assert result.confidence < 1.0  # Lower confidence on fallback

    @pytest.mark.asyncio
    async def test_fallback_reask_on_invalid_extraction(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value.content = "Random nonsense"

        field = {"key": "zip_code", "label": "ZIP Code", "field_type": "string"}
        messages = [HumanMessage(content="blah")]

        # With invalid extraction, should fallback to REASK
        result = await route_user_response(
            llm=mock_llm,
            user_message="blah",
            field=field,
            messages=messages,
            extracted_value=None,
            is_valid=False
        )

        assert result.decision == RouteDecision.REASK

    @pytest.mark.asyncio
    async def test_uses_agent_hint(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value.content = '{"decision": "proceed", "reason": "Valid", "confidence": 0.9}'

        field = {
            "key": "zip_code",
            "label": "ZIP Code",
            "field_type": "string",
            "agent_hint": "Be extra patient with users who struggle with this"
        }
        messages = [HumanMessage(content="95014")]

        await route_user_response(
            llm=mock_llm,
            user_message="95014",
            field=field,
            messages=messages,
            extracted_value="95014",
            is_valid=True
        )

        # Verify the agent_hint was included in the prompt
        call_args = mock_llm.ainvoke.call_args[0][0][0].content
        assert "Be extra patient" in call_args

    @pytest.mark.asyncio
    async def test_handles_markdown_json_response(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value.content = '```json\n{"decision": "proceed", "reason": "Valid", "confidence": 0.9}\n```'

        field = {"key": "zip_code", "label": "ZIP Code", "field_type": "string"}
        messages = [HumanMessage(content="95014")]

        result = await route_user_response(
            llm=mock_llm,
            user_message="95014",
            field=field,
            messages=messages,
            extracted_value="95014",
            is_valid=True
        )

        assert result.decision == RouteDecision.PROCEED


# ==================== Zenquotes API ====================

class TestFetchQuotes:
    @pytest.mark.asyncio
    async def test_fetches_multiple_quotes(self):
        mock_quotes = [
            {"q": "Quote 1", "a": "Author 1"},
            {"q": "Quote 2", "a": "Author 2"},
            {"q": "Quote 3", "a": "Author 3"},
        ]

        with patch("app.services.conversation.httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = mock_quotes
            mock_client.return_value.__aenter__.return_value.get = AsyncMock(return_value=mock_response)

            quotes = await fetch_quotes()

            assert len(quotes) == 3
            assert quotes[0]["quote"] == "Quote 1"
            assert quotes[0]["author"] == "Author 1"

    @pytest.mark.asyncio
    async def test_limits_to_10_quotes(self):
        mock_quotes = [{"q": f"Quote {i}", "a": f"Author {i}"} for i in range(15)]

        with patch("app.services.conversation.httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = mock_quotes
            mock_client.return_value.__aenter__.return_value.get = AsyncMock(return_value=mock_response)

            quotes = await fetch_quotes()

            assert len(quotes) == 10

    @pytest.mark.asyncio
    async def test_handles_api_failure(self):
        with patch("app.services.conversation.httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.get = AsyncMock(side_effect=Exception("Network error"))

            quotes = await fetch_quotes()

            assert quotes == []

    @pytest.mark.asyncio
    async def test_handles_non_200_status(self):
        with patch("app.services.conversation.httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 500
            mock_client.return_value.__aenter__.return_value.get = AsyncMock(return_value=mock_response)

            quotes = await fetch_quotes()

            assert quotes == []

    @pytest.mark.asyncio
    async def test_filters_empty_quotes(self):
        mock_quotes = [
            {"q": "Valid quote", "a": "Author"},
            {"q": "", "a": "Empty"},
            {"q": "Another valid", "a": "Author 2"},
        ]

        with patch("app.services.conversation.httpx.AsyncClient") as mock_client:
            mock_response = MagicMock()
            mock_response.status_code = 200
            mock_response.json.return_value = mock_quotes
            mock_client.return_value.__aenter__.return_value.get = AsyncMock(return_value=mock_response)

            quotes = await fetch_quotes()

            assert len(quotes) == 2
            assert all(q["quote"] for q in quotes)


# ==================== Quote Selection ====================

class TestSelectBestQuote:
    @pytest.mark.asyncio
    async def test_selects_quote_by_index(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value.content = "2"

        quotes = [
            {"quote": "First quote", "author": "Author 1"},
            {"quote": "Second quote", "author": "Author 2"},
            {"quote": "Third quote", "author": "Author 3"},
        ]

        result = await select_best_quote(mock_llm, quotes, "I'm frustrated", "collecting zip code")

        assert result["quote"] == "Second quote"
        assert result["author"] == "Author 2"

    @pytest.mark.asyncio
    async def test_fallback_to_first_on_invalid_index(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value.content = "not a number"

        quotes = [
            {"quote": "First quote", "author": "Author 1"},
            {"quote": "Second quote", "author": "Author 2"},
        ]

        result = await select_best_quote(mock_llm, quotes, "Help", "context")

        assert result["quote"] == "First quote"

    @pytest.mark.asyncio
    async def test_fallback_on_out_of_range_index(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value.content = "99"

        quotes = [
            {"quote": "Only quote", "author": "Author"},
        ]

        result = await select_best_quote(mock_llm, quotes, "Help", "context")

        assert result["quote"] == "Only quote"

    @pytest.mark.asyncio
    async def test_returns_none_for_empty_quotes(self):
        mock_llm = AsyncMock()

        result = await select_best_quote(mock_llm, [], "Message", "context")

        assert result is None
        mock_llm.ainvoke.assert_not_called()

    @pytest.mark.asyncio
    async def test_includes_context_in_prompt(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value.content = "1"

        quotes = [{"quote": "Test", "author": "Author"}]

        await select_best_quote(mock_llm, quotes, "I'm upset about email", "collecting email address")

        call_args = mock_llm.ainvoke.call_args[0][0][0].content
        assert "I'm upset about email" in call_args
        assert "collecting email address" in call_args


# ==================== Human Handoff Message ====================

class TestGenerateHumanHandoffMessage:
    @pytest.mark.asyncio
    async def test_generates_message_with_quote(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.side_effect = [
            MagicMock(content="1"),  # Quote selection
            MagicMock(content="I understand your frustration. A team member will reach out shortly."),  # Handoff message
        ]

        mock_quotes = [{"quote": "Stay positive", "author": "Anonymous"}]

        with patch("app.services.conversation.fetch_quotes", return_value=mock_quotes):
            result = await generate_human_handoff_message(
                mock_llm,
                "I want to talk to someone",
                {"key": "zip_code", "label": "ZIP Code"}
            )

        assert "team member" in result.lower() or "reach out" in result.lower()
        assert "Stay positive" in result
        assert "Anonymous" in result

    @pytest.mark.asyncio
    async def test_generates_message_without_quote_on_api_failure(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value.content = "I understand. A representative will contact you soon."

        with patch("app.services.conversation.fetch_quotes", return_value=[]):
            result = await generate_human_handoff_message(
                mock_llm,
                "Help!",
                {"key": "email", "label": "Email"}
            )

        assert "representative" in result.lower() or "contact" in result.lower()
        # No quote section since fetch_quotes returned empty
        assert "While you wait" not in result

    @pytest.mark.asyncio
    async def test_includes_field_context(self):
        mock_llm = AsyncMock()
        mock_llm.ainvoke.return_value.content = "We'll help you with your vehicle info."

        with patch("app.services.conversation.fetch_quotes", return_value=[]):
            await generate_human_handoff_message(
                mock_llm,
                "This is too hard",
                {"key": "vehicle_info", "label": "Vehicle Information"}
            )

        # Check that field label was passed to the prompt
        call_args = mock_llm.ainvoke.call_args[0][0][0].content
        assert "Vehicle Information" in call_args
