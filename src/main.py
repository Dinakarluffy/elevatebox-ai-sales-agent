"""
FastAPI Server Entry Point for ElevateBox AI Voice Sales Agent.
Exposes endpoints for Vapi Webhooks, Outbound Call Triggers, Health Checks, Interactive Web Voice Demo, and Mock Flow Testing.
"""
from contextlib import asynccontextmanager
from typing import Dict, Any, List, Optional
from datetime import datetime
from pathlib import Path
from fastapi import FastAPI, Request, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, HTMLResponse

from src.config.settings import settings, BASE_DIR
from src.models.schemas import (
    OutboundCallRequest,
    OutboundCallResponse,
    HealthResponse,
    CallContext
)
from src.handlers.webhook_handler import webhook_handler
from src.handlers.callback_scheduler import callback_scheduler
from src.services.call_service import call_service
from src.services.call_store import call_store
from src.utils.logger import logger, log_banner


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle manager for FastAPI app startup and shutdown."""
    log_banner(
        title="ElevateBox AI Voice Sales Agent",
        subtitle=f"Candidate: {settings.MY_NAME} ({settings.MY_PHONE_NUMBER}) | ElevateScale Technologies"
    )
    # Start background callback scheduler
    callback_scheduler.start()
    
    # Print status summary
    status = settings.get_service_status()
    logger.info(f"Configuration: Mock Mode={status['mock_mode']} | Groq Ready={status['groq_ready']} | Vapi Ready={status['vapi_ready']} | Green API Ready={status['green_api_ready']}")
    logger.info(f"Assets: Resume={status['resume_ready']} | Architecture Diagram={status['architecture_ready']}")

    yield

    # Shutdown
    callback_scheduler.shutdown()
    logger.info("ElevateBox server shutdown complete.")


app = FastAPI(
    title="ElevateBox AI Voice Sales Agent API",
    description="Autonomous Outbound Voice Caller with Lead Qualification, Mid-call WhatsApp, and Contextual Follow-up",
    version="1.0.0",
    lifespan=lifespan
)

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", tags=["General"])
async def root():
    """Root landing check."""
    return {
        "service": "ElevateBox AI Voice Sales Agent",
        "candidate": f"{settings.MY_NAME} ({settings.MY_PHONE_NUMBER})",
        "status": "online",
        "demo_page": "/demo",
        "docs": "/docs",
        "health": "/health"
    }


@app.get("/demo", response_class=HTMLResponse, tags=["Demo Web UI"])
async def get_demo_page():
    """Interactive Live Web Voice Demo UI."""
    template_path = BASE_DIR / "src" / "templates" / "demo.html"
    if template_path.is_file():
        with open(template_path, "r", encoding="utf-8") as f:
            return f.read()
    return "<h1>Demo UI template not found</h1>"


@app.get("/health", response_model=HealthResponse, tags=["General"])
async def health_check():
    """
    Comprehensive health check showing status of all services and asset readiness.
    """
    status = settings.get_service_status()
    assets = settings.check_asset_files()

    return HealthResponse(
        status="healthy",
        timestamp=datetime.now().isoformat(),
        services={
            "groq_llm": "ready" if status["groq_ready"] else "mock_or_missing_key",
            "vapi_telephony": "ready" if status["vapi_ready"] else "mock_or_missing_key",
            "green_api_whatsapp": "ready" if status["green_api_ready"] else "mock_or_missing_key",
        },
        mock_mode={
            "master_mock": status["mock_mode"],
            "mock_whatsapp": status["mock_whatsapp"],
            "mock_vapi": status["mock_vapi"],
            "mock_llm": status["mock_llm"]
        },
        assets=assets
    )


@app.post("/vapi-webhook", tags=["Vapi Integration"])
async def handle_vapi_webhook(request: Request):
    """
    Primary webhook endpoint configured in Vapi Assistant / Server Tools.
    Handles:
    1. 'tool-calls' -> classify_lead, send_whatsapp_midcall, schedule_callback
    2. 'end-of-call-report' -> generates follow-up and sends resume + architecture + context
    3. 'status-update' -> logs call progress
    """
    try:
        payload = await request.json()
    except Exception:
        payload = {}

    response = webhook_handler.process_webhook(payload)
    return JSONResponse(content=response, status_code=200)


@app.post("/call", response_model=OutboundCallResponse, tags=["Outbound Calling"])
async def trigger_outbound_call(call_req: OutboundCallRequest):
    """
    Initiates an outbound AI voice call to the target phone number.
    Can be used to call yourself (6382161818) or ElevateBox (8688664337).
    """
    result = call_service.initiate_outbound_call(
        phone_number=call_req.phone_number,
        customer_name=call_req.customer_name,
        custom_context=call_req.custom_context,
        force_mock=call_req.force_mock
    )
    return result


@app.get("/calls", response_model=List[CallContext], tags=["Call Analytics"])
async def list_recent_calls(limit: int = 20):
    """Returns recent calls and lead qualification records."""
    return call_store.get_recent_calls(limit=limit)


@app.get("/calls/{call_id}", response_model=CallContext, tags=["Call Analytics"])
async def get_call_detail(call_id: str):
    """Returns single call context by ID."""
    call = call_store.get_call(call_id)
    if not call:
        raise HTTPException(status_code=404, detail="Call record not found")
    return call


@app.post("/test/mock-flow", tags=["Testing & Simulation"])
async def simulate_mock_call_flow(
    scenario: str = "HOT",
    target_phone: Optional[str] = None
):
    """
    Simulates a full end-to-end call lifecycle locally without calling real phones or spending credits!
    Scenarios:
    - 'HOT': Triggers mid-call WhatsApp + post-call follow-up package
    - 'WARM': Triggers lead qualification + callback scheduling ('tomorrow morning') + follow-up
    - 'COLD': Triggers cold qualification + brochure follow-up
    """
    phone = target_phone or settings.MY_PHONE_NUMBER
    sim_call_id = f"sim_{scenario.lower()}_{int(datetime.now().timestamp())}"

    # Step 1: Initialize Call Context
    call_store.get_or_create_call(
        call_id=sim_call_id,
        customer_phone=phone,
        customer_name="Test Lead"
    )

    results_summary = {"scenario": scenario, "call_id": sim_call_id, "steps": []}

    # Step 2: Simulate Mid-Call Tool Calls based on scenario
    if scenario.upper() == "HOT":
        # Tool 1: Classify Hot
        t1_payload = {
            "type": "tool-calls",
            "call": {"id": sim_call_id, "customer": {"number": phone, "name": "Test Lead"}},
            "toolCalls": [{
                "id": "tc_01",
                "function": {
                    "name": "classify_lead",
                    "arguments": {
                        "classification": "HOT",
                        "reasoning": "Caller needs 5,000 automated calls/day starting next Monday. Budget is ₹80,000/month.",
                        "budget_mentioned": "₹80,000/month",
                        "timeline": "Next Monday",
                        "products_interested": ["Voice AI Outbound Dialer", "CRM Webhooks"]
                    }
                }
            }]
        }
        res1 = webhook_handler.process_webhook(t1_payload)
        results_summary["steps"].append({"step": "classify_lead (HOT)", "response": res1})

        # Tool 2: Send WhatsApp Mid-Call
        t2_payload = {
            "type": "tool-calls",
            "call": {"id": sim_call_id, "customer": {"number": phone, "name": "Test Lead"}},
            "toolCalls": [{
                "id": "tc_02",
                "function": {
                    "name": "send_whatsapp_midcall",
                    "arguments": {
                        "products_discussed": ["Voice AI Outbound Dialer", "CRM Webhooks"],
                        "pricing_or_timeline_info": "Enterprise Tier (5k calls/day) ready for launch next Monday",
                        "custom_note": "Sent pricing sheet and system architecture overview"
                    }
                }
            }]
        }
        res2 = webhook_handler.process_webhook(t2_payload)
        results_summary["steps"].append({"step": "send_whatsapp_midcall", "response": res2})

    elif scenario.upper() == "WARM":
        # Tool 1: Classify Warm
        t1_payload = {
            "type": "tool-calls",
            "call": {"id": sim_call_id, "customer": {"number": phone, "name": "Test Lead"}},
            "toolCalls": [{
                "id": "tc_01",
                "function": {
                    "name": "classify_lead",
                    "arguments": {
                        "classification": "WARM",
                        "reasoning": "Interested in sales bot, but needs to discuss budget with business partner first.",
                        "budget_mentioned": "₹30,000",
                        "barriers": "Needs partner approval",
                        "products_interested": ["Sales Discovery Voice Agent"]
                    }
                }
            }]
        }
        res1 = webhook_handler.process_webhook(t1_payload)
        results_summary["steps"].append({"step": "classify_lead (WARM)", "response": res1})

        # Tool 2: Schedule Callback
        t2_payload = {
            "type": "tool-calls",
            "call": {"id": sim_call_id, "customer": {"number": phone, "name": "Test Lead"}},
            "toolCalls": [{
                "id": "tc_02",
                "function": {
                    "name": "schedule_callback",
                    "arguments": {
                        "callback_time_spoken": "tomorrow morning at 11am",
                        "reason_or_topic": "Follow up after partner discussion"
                    }
                }
            }]
        }
        res2 = webhook_handler.process_webhook(t2_payload)
        results_summary["steps"].append({"step": "schedule_callback", "response": res2})

    else: # COLD
        t1_payload = {
            "type": "tool-calls",
            "call": {"id": sim_call_id, "customer": {"number": phone, "name": "Test Lead"}},
            "toolCalls": [{
                "id": "tc_01",
                "function": {
                    "name": "classify_lead",
                    "arguments": {
                        "classification": "COLD",
                        "reasoning": "Just curious, no active business or budget.",
                        "budget_mentioned": "none"
                    }
                }
            }]
        }
        res1 = webhook_handler.process_webhook(t1_payload)
        results_summary["steps"].append({"step": "classify_lead (COLD)", "response": res1})

    # Step 3: Simulate Call End & Follow-up Delivery
    end_payload = {
        "type": "end-of-call-report",
        "call": {"id": sim_call_id, "customer": {"number": phone, "name": "Test Lead"}},
        "transcript": (
            "Agent: Hi, this is Priya calling from ElevateBox. "
            "Customer: Hi Priya, I wanted to know if you can automate our outbound lead qualification calls. "
            "Agent: Absolutely! We handle high-volume outbound calling with real-time lead qualification. "
            f"Customer: {'Sounds great, send me the details right now!' if scenario == 'HOT' else 'Let me think and talk to my partner.'} "
            "Agent: Wonderful, I have recorded your requirements."
        ),
        "summary": f"Discovery call completed with {scenario} lead qualification.",
        "endedReason": "customer-ended-call",
        "durationSeconds": 68.0
    }
    end_res = webhook_handler.process_webhook(end_payload)
    results_summary["steps"].append({"step": "end-of-call-report", "response": end_res})

    # Step 4: Final Call Context
    results_summary["final_call_context"] = call_store.get_call(sim_call_id)
    return results_summary


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "src.main:app",
        host=settings.APP_HOST,
        port=settings.APP_PORT,
        reload=True
    )
