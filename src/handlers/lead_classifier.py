"""
Lead Qualification and Classification Handler.
Evaluates caller intent, updates call store, and determines conversational steering instructions.
"""
from typing import Dict, Any, Optional
from src.models.schemas import ClassifyLeadArgs, CallContext
from src.services.call_store import call_store
from src.utils.logger import logger, log_lead_classification


class LeadClassifier:
    """Manages lead intent classification and action routing."""

    def handle_classification(self, call_id: str, args: ClassifyLeadArgs, customer_phone: str) -> Dict[str, Any]:
        """
        Processes classify_lead tool invocation during call.
        Returns a prompt instruction string back to the voice agent LLM.
        """
        classification = args.classification.upper()
        reasoning = args.reasoning
        budget = args.budget_mentioned
        timeline = args.timeline
        barriers = args.barriers
        products = args.products_interested or []

        # 1. Update Call Record in Store
        call_store.update_call(
            call_id=call_id,
            customer_phone=customer_phone,
            lead_status=classification,
            classification_reasoning=reasoning,
            budget=budget,
            timeline=timeline,
            barriers=barriers,
            products_discussed=products
        )

        log_lead_classification(
            phone=customer_phone,
            classification=classification,
            reasoning=reasoning,
            budget=budget,
            timeline=timeline
        )

        # 2. Formulate Specific Steering Instructions for Voice Agent
        if classification == "HOT":
            instruction = (
                "Lead successfully qualified as HOT. Trigger send_whatsapp_midcall tool immediately "
                "to send them the details on WhatsApp right now, and tell the caller: 'I've just sent those details to your WhatsApp right now!'."
            )
        elif classification == "WARM":
            barrier_note = f" (Barrier: {barriers})" if barriers else ""
            instruction = (
                f"Lead qualified as WARM{barrier_note}. Politely ask the caller when is the best time to follow up, "
                "and invoke schedule_callback tool as soon as they provide a time."
            )
        else: # COLD
            instruction = (
                "Lead classified as COLD. Politely thank the caller for their time, let them know we will share an overview brochure, "
                "and wrap up the call warmly."
            )

        return {
            "status": "success",
            "classification": classification,
            "instruction": instruction
        }


# Global lead classifier singleton
lead_classifier = LeadClassifier()
