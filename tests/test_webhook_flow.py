"""
Comprehensive Test Suite for ElevateBox AI Voice Sales Agent.
Tests all webhook handlers, tool executions, lead classification, time parsing, and mock flows.
"""
import pytest
from datetime import datetime
from fastapi.testclient import TestClient

from src.main import app
from src.config.settings import settings
from src.services.call_store import call_store
from src.services.llm_service import llm_service
from src.services.whatsapp_service import whatsapp_service

client = TestClient(app)


def test_root_endpoint():
    """Verify root endpoint."""
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "ElevateBox AI Voice Sales Agent"
    assert data["status"] == "online"


def test_health_check():
    """Verify healthcheck reporting."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert "mock_mode" in data
    assert "assets" in data
    assert data["assets"]["resume_exists"] is True
    assert data["assets"]["architecture_exists"] is True


def test_classify_lead_tool_call():
    """Test mid-call classify_lead tool execution."""
    call_id = "test_call_classify_01"
    payload = {
        "type": "tool-calls",
        "call": {
            "id": call_id,
            "customer": {"number": "6382161818", "name": "Dinakaran"}
        },
        "toolCalls": [
            {
                "id": "tc_01",
                "function": {
                    "name": "classify_lead",
                    "arguments": {
                        "classification": "HOT",
                        "reasoning": "High urgency, budget of ₹50k confirmed.",
                        "budget_mentioned": "₹50,000",
                        "timeline": "Immediate",
                        "products_interested": ["Voice AI Outbound Dialer"]
                    }
                }
            }
        ]
    }

    response = client.post("/vapi-webhook", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "results" in data
    assert len(data["results"]) == 1
    assert "HOT" in data["results"][0]["result"]

    # Verify store updated
    call = call_store.get_call(call_id)
    assert call is not None
    assert call.lead_status == "HOT"
    assert call.budget == "₹50,000"


def test_send_whatsapp_midcall_tool():
    """Test mid-call WhatsApp trigger while still on live call."""
    call_id = "test_call_wa_midcall_01"
    payload = {
        "type": "tool-calls",
        "call": {
            "id": call_id,
            "customer": {"number": "6382161818", "name": "Dinakaran"}
        },
        "toolCalls": [
            {
                "id": "tc_02",
                "function": {
                    "name": "send_whatsapp_midcall",
                    "arguments": {
                        "products_discussed": ["Automated Voice Pipeline", "Instant WhatsApp Follow-up"],
                        "pricing_or_timeline_info": "Enterprise Plan (₹50k/month)",
                        "custom_note": "Sent live during call"
                    }
                }
            }
        ]
    }

    response = client.post("/vapi-webhook", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "results" in data
    assert "WhatsApp" in data["results"][0]["result"]

    call = call_store.get_call(call_id)
    assert call.whatsapp_midcall_sent is True


def test_schedule_callback_tool():
    """Test schedule_callback tool with natural spoken time."""
    call_id = "test_call_callback_01"
    payload = {
        "type": "tool-calls",
        "call": {
            "id": call_id,
            "customer": {"number": "6382161818", "name": "Dinakaran"}
        },
        "toolCalls": [
            {
                "id": "tc_03",
                "function": {
                    "name": "schedule_callback",
                    "arguments": {
                        "callback_time_spoken": "tomorrow morning at 11am",
                        "reason_or_topic": "Review with team before signing"
                    }
                }
            }
        ]
    }

    response = client.post("/vapi-webhook", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "results" in data

    call = call_store.get_call(call_id)
    assert call.callback_requested is True
    assert call.callback_scheduled_datetime is not None


def test_end_of_call_report_and_followup():
    """Test end of call report triggering 4-part follow-up package."""
    call_id = "test_call_end_01"
    # Seed initial record
    call_store.get_or_create_call(call_id, customer_phone="6382161818", customer_name="Dinakaran")
    call_store.update_call(
        call_id=call_id,
        lead_status="HOT",
        budget="₹50,000",
        timeline="Next week",
        products_discussed=["AI Outbound Dialer"]
    )

    payload = {
        "type": "end-of-call-report",
        "call": {
            "id": call_id,
            "customer": {"number": "6382161818", "name": "Dinakaran"}
        },
        "transcript": "Agent: Hi! Customer: We need the bot for next week with budget ₹50,000.",
        "summary": "Customer confirmed ₹50k budget.",
        "endedReason": "customer-ended-call"
    }

    response = client.post("/vapi-webhook", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"

    call = call_store.get_call(call_id)
    assert call.whatsapp_followup_sent is True
    assert call.transcript is not None


def test_outbound_call_endpoint_mock():
    """Test /call endpoint in mock mode."""
    response = client.post("/call", json={
        "phone_number": "6382161818",
        "customer_name": "Test Prospect",
        "force_mock": True
    })
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["is_mock"] is True
    assert data["call_id"] != ""


def test_mock_simulation_flow():
    """Test /test/mock-flow endpoint for all 3 lead types."""
    for scenario in ["HOT", "WARM", "COLD"]:
        response = client.post(f"/test/mock-flow?scenario={scenario}")
        assert response.status_code == 200
        data = response.json()
        assert data["scenario"] == scenario
        assert len(data["steps"]) >= 2
        assert data["final_call_context"]["lead_status"] == scenario


def test_natural_language_time_parser():
    """Test heuristic and LLM time parsing for diverse spoken expressions."""
    ref_time = datetime(2026, 8, 24, 12, 0, 0)
    
    # 1. Tomorrow morning
    t1 = llm_service.parse_callback_time("tomorrow morning", base_time=ref_time)
    assert t1.day == 25
    assert t1.hour == 10

    # 2. Kal shaam (Hindi: tomorrow evening)
    t2 = llm_service.parse_callback_time("kal shaam 5 baje", base_time=ref_time)
    assert t2.day == 25
    assert t2.hour == 17

    # 3. Relative minutes
    t3 = llm_service.parse_callback_time("in 20 minutes", base_time=ref_time)
    assert t3.minute == 20
