"""
Outbound Phone Calling Service via Vapi.
Initiates phone calls to leads and provides comprehensive mock testing capabilities.
"""
import os
import requests
from typing import Optional, Dict, Any
from datetime import datetime

from src.config.settings import settings, normalize_phone_number
from src.models.schemas import OutboundCallResponse, CallContext
from src.services.call_store import call_store
from src.utils.logger import logger, log_service_error


class CallService:
    """Manages outbound voice calls using Vapi REST API or Mock Dialer."""

    def __init__(self):
        self.api_key = settings.VAPI_API_KEY
        self.phone_number_id = settings.VAPI_PHONE_NUMBER_ID
        self.assistant_id = settings.VAPI_ASSISTANT_ID
        self.base_url = "https://api.vapi.ai"

    @property
    def is_mock(self) -> bool:
        """Checks if outbound calls should be simulated."""
        if settings.MOCK_VAPI or settings.MOCK_MODE:
            return True
        if not self.api_key or not self.phone_number_id or not self.assistant_id:
            return True
        if "your_" in str(self.api_key) or "your_" in str(self.phone_number_id):
            return True
        return False

    def initiate_outbound_call(
        self,
        phone_number: str,
        customer_name: Optional[str] = "Prospect",
        custom_context: Optional[str] = None,
        force_mock: Optional[bool] = None
    ) -> OutboundCallResponse:
        """
        Dials an outbound phone call to the target phone number.
        """
        use_mock = force_mock if force_mock is not None else self.is_mock
        normalized_phone = "+" + normalize_phone_number(phone_number)

        # 1. Mock Mode (Zero telephony credits spent)
        if use_mock:
            call_id = f"mock_call_{int(datetime.now().timestamp())}"
            logger.info(f"📞 [MOCK CALL INITIATED] Dialing {normalized_phone} ({customer_name}) | Call ID: {call_id}")
            
            # Store initial context
            call_store.get_or_create_call(
                call_id=call_id,
                customer_phone=normalized_phone,
                customer_name=customer_name
            )

            return OutboundCallResponse(
                success=True,
                call_id=call_id,
                message=f"[MOCK] Simulated call initiated to {normalized_phone}",
                is_mock=True,
                details={
                    "customer_name": customer_name,
                    "target_phone": normalized_phone,
                    "timestamp": datetime.now().isoformat()
                }
            )

        # 2. Live Vapi REST API Call
        endpoint = f"{self.base_url}/call/phone"
        headers = {
            "Authorization": f"Bearer {self.api_key.strip()}",
            "Content-Type": "application/json"
        }

        payload: Dict[str, Any] = {
            "phoneNumberId": self.phone_number_id.strip(),
            "assistantId": self.assistant_id.strip(),
            "customer": {
                "number": normalized_phone,
                "name": customer_name
            },
            "assistantOverrides": {
                "variableValues": {
                    "customer_name": customer_name,
                    "candidate_name": settings.MY_NAME,
                    "candidate_phone": settings.MY_PHONE_NUMBER
                }
            },
            "maxDurationSeconds": 600
        }

        if custom_context:
            payload["assistantOverrides"]["variableValues"]["custom_context"] = custom_context

        try:
            response = requests.post(endpoint, json=payload, headers=headers, timeout=20)
            if response.status_code in [200, 201]:
                data = response.json()
                call_id = data.get("id", f"vapi_{int(datetime.now().timestamp())}")
                logger.info(f"✅ [Vapi Call Placed] Call ID: {call_id} to {normalized_phone}")
                
                # Store call context
                call_store.get_or_create_call(
                    call_id=call_id,
                    customer_phone=normalized_phone,
                    customer_name=customer_name
                )

                return OutboundCallResponse(
                    success=True,
                    call_id=call_id,
                    message=f"Live call successfully initiated to {normalized_phone}",
                    is_mock=False,
                    details=data
                )
            else:
                log_service_error(
                    service_name="Vapi Platform",
                    action="initiate_outbound_call",
                    error=Exception(f"Vapi returned HTTP {response.status_code}"),
                    status_code=response.status_code,
                    response_text=response.text,
                    suggestion="Verify VAPI_API_KEY, VAPI_PHONE_NUMBER_ID, and VAPI_ASSISTANT_ID. Ensure you have balance credits on Vapi."
                )
                return OutboundCallResponse(
                    success=False,
                    call_id="",
                    message=f"Failed to place call: {response.text}",
                    is_mock=False,
                    details={"status_code": response.status_code, "error": response.text}
                )
        except Exception as e:
            log_service_error("Vapi Platform", "initiate_outbound_call", e)
            return OutboundCallResponse(
                success=False,
                call_id="",
                message=f"Network error calling Vapi: {str(e)}",
                is_mock=False,
                details={"error": str(e)}
            )


# Global call service singleton
call_service = CallService()
