"""
Main Webhook Router for Vapi Voice Platform Events.
Processes tool-calls (mid-call actions), end-of-call-reports (follow-up generation), and status-updates.
"""
from typing import Dict, Any, List
from datetime import datetime

from src.models.schemas import (
    ClassifyLeadArgs,
    SendWhatsAppMidcallArgs,
    ScheduleCallbackArgs,
    CallContext
)
from src.services.call_store import call_store
from src.services.whatsapp_service import whatsapp_service
from src.services.llm_service import llm_service
from src.handlers.lead_classifier import lead_classifier
from src.handlers.callback_scheduler import callback_scheduler
from src.config.settings import settings
from src.utils.logger import logger, log_tool_call, log_service_error


class WebhookHandler:
    """Processes incoming Vapi webhook payloads and executes mid-call and post-call workflows."""

    def process_webhook(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Entry point for all incoming Vapi webhooks."""
        # Vapi wraps messages in a 'message' object, or sends directly
        msg = payload.get("message", payload)
        msg_type = msg.get("type", "unknown")

        if msg_type == "tool-calls":
            return self._handle_tool_calls(msg)
        elif msg_type == "end-of-call-report":
            return self._handle_end_of_call(msg)
        elif msg_type == "status-update":
            return self._handle_status_update(msg)
        else:
            logger.debug(f"ℹ️ [Vapi Webhook] Received event type: {msg_type}")
            return {"status": "ignored", "event_type": msg_type}

    def _handle_tool_calls(self, msg: Dict[str, Any]) -> Dict[str, Any]:
        """
        Handles synchronous mid-call tool execution.
        Must return response within ~800ms formatted as:
        {"results": [{"toolCallId": "...", "result": "..."}]}
        """
        call_obj = msg.get("call", {})
        call_id = call_obj.get("id", f"call_{int(datetime.now().timestamp())}")
        customer_info = call_obj.get("customer", {})
        customer_phone = customer_info.get("number") or settings.MY_PHONE_NUMBER
        customer_name = customer_info.get("name") or "Valued Customer"

        # Ensure call is recorded in store
        call_ctx = call_store.get_or_create_call(call_id=call_id, customer_phone=customer_phone, customer_name=customer_name)

        tool_calls = msg.get("toolCalls", [])
        results: List[Dict[str, Any]] = []

        for tc in tool_calls:
            tc_id = tc.get("id", "")
            func = tc.get("function", {})
            func_name = func.get("name")
            raw_args = func.get("arguments", {})

            # Arguments might be pre-parsed dict or JSON string
            if isinstance(raw_args, str):
                import json
                try:
                    args_dict = json.loads(raw_args)
                except Exception:
                    args_dict = {}
            else:
                args_dict = raw_args or {}

            result_str = ""

            try:
                # 1. TOOL: classify_lead
                if func_name == "classify_lead":
                    parsed_args = ClassifyLeadArgs(**args_dict)
                    res = lead_classifier.handle_classification(
                        call_id=call_id,
                        args=parsed_args,
                        customer_phone=customer_phone
                    )
                    result_str = res.get("instruction", "Lead classification logged.")

                # 2. TOOL: send_whatsapp_midcall
                elif func_name == "send_whatsapp_midcall":
                    parsed_args = SendWhatsAppMidcallArgs(**args_dict)
                    target_phone = parsed_args.customer_phone or customer_phone
                    
                    # Deduplication guard: only send once per call
                    current_record = call_store.get_call(call_id)
                    if current_record and current_record.whatsapp_midcall_sent:
                        result_str = "WhatsApp message already delivered earlier in the call. Continue the conversation."
                        logger.info(f"ℹ️ [Mid-Call WhatsApp] Skipped duplicate send for call {call_id}")
                    else:
                        # Fire WhatsApp while the call is live!
                        wa_res = whatsapp_service.send_midcall_message(
                            phone=target_phone,
                            products=parsed_args.products_discussed,
                            pricing_info=parsed_args.pricing_or_timeline_info,
                            custom_note=parsed_args.custom_note
                        )

                        # Update call store
                        call_store.update_call(
                            call_id=call_id,
                            whatsapp_midcall_sent=True,
                            whatsapp_midcall_time=datetime.now().isoformat()
                        )

                        if wa_res.get("success"):
                            result_str = "WhatsApp message successfully delivered to caller's phone right now! Tell the caller: 'I have just sent you the details on WhatsApp right now'."
                        else:
                            result_str = "WhatsApp message attempted. Continue the conversation naturally."

                # 3. TOOL: schedule_callback
                elif func_name == "schedule_callback":
                    parsed_args = ScheduleCallbackArgs(**args_dict)
                    res = callback_scheduler.handle_schedule_callback(
                        call_id=call_id,
                        args=parsed_args,
                        default_phone=customer_phone
                    )
                    result_str = res.get("spoken_confirmation", "Callback has been booked.")

                else:
                    result_str = f"Unknown tool: {func_name}"
                    logger.warning(f"⚠️ Unrecognized tool called by Vapi: {func_name}")

            except Exception as e:
                log_service_error("Webhook Tool Execution", func_name or "unknown", e)
                result_str = f"Tool executed with warning: {str(e)}"

            log_tool_call(
                tool_name=func_name or "unknown",
                call_id=call_id,
                args=args_dict,
                result=result_str
            )

            results.append({
                "toolCallId": tc_id,
                "result": result_str
            })

        return {"results": results}

    def _handle_end_of_call(self, msg: Dict[str, Any]) -> Dict[str, Any]:
        """
        Processes post-call analysis and triggers the complete WhatsApp follow-up package.
        """
        call_obj = msg.get("call", {})
        call_id = call_obj.get("id", f"call_{int(datetime.now().timestamp())}")
        customer_info = call_obj.get("customer", {})
        customer_phone = customer_info.get("number") or settings.MY_PHONE_NUMBER
        customer_name = customer_info.get("name") or "Valued Customer"

        transcript = msg.get("transcript", "")
        summary = msg.get("summary", "")
        ended_reason = msg.get("endedReason", "")

        logger.info(f"📞 [CALL ENDED] Call {call_id} | Phone: {customer_phone} | Reason: {ended_reason}")

        # Update Call Context
        call = call_store.update_call(
            call_id=call_id,
            customer_phone=customer_phone,
            customer_name=customer_name,
            transcript=transcript,
            call_summary=summary
        )

        # Generate Contextual Follow-Up Text
        followup_text = llm_service.generate_followup_message(call)

        # Send WhatsApp Follow-Up Package (Text + Resume + Architecture Diagram)
        delivery_res = whatsapp_service.send_followup_package(
            phone=customer_phone,
            call=call,
            followup_text=followup_text
        )

        # Mark Follow-up Sent
        call_store.update_call(
            call_id=call_id,
            whatsapp_followup_sent=delivery_res.get("text_sent", False),
            whatsapp_followup_time=datetime.now().isoformat()
        )

        logger.info(f"✅ [POST-CALL WORKFLOW COMPLETED] Call {call_id} follow-up delivered.")
        return {
            "status": "success",
            "call_id": call_id,
            "delivery": delivery_res
        }

    def _handle_status_update(self, msg: Dict[str, Any]) -> Dict[str, Any]:
        """Handles call status changes (queued, ringing, in-progress, ended)."""
        call_obj = msg.get("call", {})
        call_id = call_obj.get("id", "unknown")
        status = msg.get("status", "unknown")
        logger.info(f"📊 [CALL STATUS] Call {call_id} is now: {status.upper()}")
        return {"status": "ok", "call_status": status}


# Global webhook handler singleton
webhook_handler = WebhookHandler()
