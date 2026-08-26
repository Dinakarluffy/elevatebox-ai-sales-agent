"""
Pydantic Data Models and Schemas for Vapi Webhooks, Tool Calls, and WhatsApp events.
"""
from typing import Optional, List, Dict, Any, Literal
from datetime import datetime
from pydantic import BaseModel, Field


# ------------------------------------------------------------------------------
# 1. TOOL CALL ARGUMENT SCHEMAS (Called by LLM mid-call)
# ------------------------------------------------------------------------------
class ClassifyLeadArgs(BaseModel):
    """Arguments passed by LLM when invoking classify_lead tool."""
    classification: Literal["HOT", "WARM", "COLD"] = Field(
        ...,
        description="HOT (wants now, asking price/timeline), WARM (interested with barrier), COLD (just looking)"
    )
    reasoning: str = Field(..., description="Detailed justification based on caller's exact words")
    budget_mentioned: Optional[str] = Field(None, description="Budget range or number if spoken by caller")
    timeline: Optional[str] = Field(None, description="Timeline (e.g. 'immediately', 'next quarter')")
    barriers: Optional[str] = Field(None, description="Any objection or barrier (e.g. 'needs manager approval', 'budget tight')")
    products_interested: Optional[List[str]] = Field(default=[], description="Products, services or features mentioned")


class SendWhatsAppMidcallArgs(BaseModel):
    """Arguments passed by LLM when invoking send_whatsapp_midcall tool."""
    customer_phone: Optional[str] = Field(None, description="Caller's phone number")
    products_discussed: List[str] = Field(default=[], description="List of products or features discussed on call")
    pricing_or_timeline_info: Optional[str] = Field(None, description="Any pricing or timeline details requested")
    custom_note: Optional[str] = Field(None, description="Short human personalized note to include")


class ScheduleCallbackArgs(BaseModel):
    """Arguments passed by LLM when invoking schedule_callback tool."""
    callback_time_spoken: str = Field(
        ..., 
        description="The exact natural time spoken by caller (e.g. 'tomorrow morning', 'kal shaam 5 baje', 'next Monday at 2pm')"
    )
    customer_phone: Optional[str] = Field(None, description="Caller's phone number")
    reason_or_topic: Optional[str] = Field(None, description="What to discuss in the callback")


# ------------------------------------------------------------------------------
# 2. VAPI WEBHOOK SCHEMAS
# ------------------------------------------------------------------------------
class VapiCustomer(BaseModel):
    number: Optional[str] = None
    name: Optional[str] = None


class VapiCallObject(BaseModel):
    id: str
    customer: Optional[VapiCustomer] = None
    phoneNumberId: Optional[str] = None
    assistantId: Optional[str] = None
    status: Optional[str] = None
    startedAt: Optional[str] = None
    endedAt: Optional[str] = None


class VapiFunctionDetail(BaseModel):
    name: str
    arguments: Optional[Dict[str, Any]] = None


class VapiToolCallItem(BaseModel):
    id: str
    type: Optional[str] = "function"
    function: VapiFunctionDetail


class VapiToolCallsMessage(BaseModel):
    type: Literal["tool-calls"]
    call: Optional[VapiCallObject] = None
    toolCalls: List[VapiToolCallItem] = []


class VapiTranscriptMessage(BaseModel):
    role: str
    message: str
    time: Optional[float] = None
    secondsFromStart: Optional[float] = None


class VapiEndOfCallReport(BaseModel):
    type: Literal["end-of-call-report"]
    call: Optional[VapiCallObject] = None
    summary: Optional[str] = None
    transcript: Optional[str] = None
    messages: Optional[List[VapiTranscriptMessage]] = None
    endedReason: Optional[str] = None
    cost: Optional[float] = None
    durationSeconds: Optional[float] = None


class VapiStatusUpdate(BaseModel):
    type: Literal["status-update"]
    status: Optional[str] = None
    call: Optional[VapiCallObject] = None


class VapiWebhookPayload(BaseModel):
    message: Optional[Dict[str, Any]] = None


# ------------------------------------------------------------------------------
# 3. INTERNAL CALL CONTEXT & DATABASE MODEL
# ------------------------------------------------------------------------------
class CallContext(BaseModel):
    """Complete lifecycle state of an active or past call."""
    call_id: str
    customer_phone: str
    customer_name: Optional[str] = "Valued Customer"
    lead_status: Literal["UNKNOWN", "HOT", "WARM", "COLD"] = "UNKNOWN"
    classification_reasoning: Optional[str] = None
    budget: Optional[str] = None
    timeline: Optional[str] = None
    barriers: Optional[str] = None
    products_discussed: List[str] = []
    
    # Flags & Timestamps
    whatsapp_midcall_sent: bool = False
    whatsapp_midcall_time: Optional[str] = None
    whatsapp_followup_sent: bool = False
    whatsapp_followup_time: Optional[str] = None
    
    callback_requested: bool = False
    callback_spoken_phrase: Optional[str] = None
    callback_scheduled_datetime: Optional[str] = None
    
    transcript: Optional[str] = None
    call_summary: Optional[str] = None
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.now().isoformat())


# ------------------------------------------------------------------------------
# 4. OUTBOUND CALL TRIGGER & API SCHEMAS
# ------------------------------------------------------------------------------
class OutboundCallRequest(BaseModel):
    phone_number: str = Field(..., description="Target phone number (e.g. 6382161818 or +918688664337)")
    customer_name: Optional[str] = Field(default="Prospect", description="Name of the lead")
    custom_context: Optional[str] = Field(default=None, description="Any initial notes for the assistant")
    force_mock: Optional[bool] = Field(default=None, description="Override mock setting for this call")


class OutboundCallResponse(BaseModel):
    success: bool
    call_id: str
    message: str
    is_mock: bool = False
    details: Optional[Dict[str, Any]] = None


class HealthResponse(BaseModel):
    status: str
    timestamp: str
    services: Dict[str, Any]
    mock_mode: Dict[str, bool]
    assets: Dict[str, Any]
