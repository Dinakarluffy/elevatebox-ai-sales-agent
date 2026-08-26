"""
Interactive CLI Script to Simulate Call Scenarios (Hot, Warm, Cold).
Tests mid-call WhatsApp, callback scheduling, and follow-up generation in Mock or Live mode.
"""
import sys
import os
from pathlib import Path

# Add project root to path
ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from src.config.settings import settings
from src.handlers.webhook_handler import webhook_handler
from src.services.call_store import call_store
from src.utils.logger import log_banner, logger


def run_simulation(scenario: str, phone: str = "6382161818"):
    scenario = scenario.upper()
    sim_id = f"cli_sim_{scenario.lower()}_101"

    log_banner(f"SIMULATING {scenario} LEAD SCENARIO", f"Target Phone: {phone} | Call ID: {sim_id}")

    # 1. Start Call
    call_store.get_or_create_call(sim_id, customer_phone=phone, customer_name="Dinakaran (Test)")
    logger.info("📞 Call connected. Priya is speaking...")

    if scenario == "HOT":
        # Mid-call: Classify Hot
        logger.info("\n--- 1. Caller expresses strong interest & asks for pricing/timeline ---")
        webhook_handler.process_webhook({
            "type": "tool-calls",
            "call": {"id": sim_id, "customer": {"number": phone, "name": "Dinakaran"}},
            "toolCalls": [{
                "id": "tc_hot_1",
                "function": {
                    "name": "classify_lead",
                    "arguments": {
                        "classification": "HOT",
                        "reasoning": "Caller wants automated voice calls setup for 2,000 leads/day immediately. Budget is ₹50,000.",
                        "budget_mentioned": "₹50,000/month",
                        "timeline": "Immediate (this week)",
                        "products_interested": ["AI Voice Pipeline", "WhatsApp Instant Follow-up"]
                    }
                }
            }]
        })

        # Mid-call: Fire WhatsApp
        logger.info("\n--- 2. Bot fires WhatsApp MID-CALL while still talking! ---")
        webhook_handler.process_webhook({
            "type": "tool-calls",
            "call": {"id": sim_id, "customer": {"number": phone, "name": "Dinakaran"}},
            "toolCalls": [{
                "id": "tc_hot_2",
                "function": {
                    "name": "send_whatsapp_midcall",
                    "arguments": {
                        "products_discussed": ["AI Voice Pipeline", "WhatsApp Instant Follow-up"],
                        "pricing_or_timeline_info": "Setup ready in 48 hours. Standard starter pack.",
                        "custom_note": "Sent system architecture overview and pricing details"
                    }
                }
            }]
        })

    elif scenario == "WARM":
        logger.info("\n--- 1. Caller is interested but has a timing/approval constraint ---")
        webhook_handler.process_webhook({
            "type": "tool-calls",
            "call": {"id": sim_id, "customer": {"number": phone, "name": "Dinakaran"}},
            "toolCalls": [{
                "id": "tc_warm_1",
                "function": {
                    "name": "classify_lead",
                    "arguments": {
                        "classification": "WARM",
                        "reasoning": "Has budget of ₹35,000, but needs brother's approval before proceeding.",
                        "budget_mentioned": "₹35,000",
                        "barriers": "Needs brother's approval",
                        "products_interested": ["Voice AI Outbound Dialer"]
                    }
                }
            }]
        })

        logger.info("\n--- 2. Caller says 'call me back tomorrow morning' -> Bot schedules callback ---")
        webhook_handler.process_webhook({
            "type": "tool-calls",
            "call": {"id": sim_id, "customer": {"number": phone, "name": "Dinakaran"}},
            "toolCalls": [{
                "id": "tc_warm_2",
                "function": {
                    "name": "schedule_callback",
                    "arguments": {
                        "callback_time_spoken": "tomorrow morning at 10:30am",
                        "reason_or_topic": "Discuss after reviewing with brother"
                    }
                }
            }]
        })

    else: # COLD
        logger.info("\n--- 1. Caller is just browsing, no budget or immediate requirement ---")
        webhook_handler.process_webhook({
            "type": "tool-calls",
            "call": {"id": sim_id, "customer": {"number": phone, "name": "Dinakaran"}},
            "toolCalls": [{
                "id": "tc_cold_1",
                "function": {
                    "name": "classify_lead",
                    "arguments": {
                        "classification": "COLD",
                        "reasoning": "Student inquiring about features, no current business budget.",
                        "budget_mentioned": "none"
                    }
                }
            }]
        })

    # End of call follow-up package
    logger.info("\n--- 3. Call ends -> Dispatches full 4-part WhatsApp follow-up package ---")
    webhook_handler.process_webhook({
        "type": "end-of-call-report",
        "call": {"id": sim_id, "customer": {"number": phone, "name": "Dinakaran"}},
        "transcript": (
            f"Agent: Hi Dinakaran, Priya here from ElevateBox. "
            f"Caller: I'm interested in testing your outbound voice bot. "
            f"Agent: Great! What kind of timeline and budget are you looking at? "
            f"Caller: {'We need this right away, budget is ₹50,000.' if scenario == 'HOT' else 'My brother handles this, call me back tomorrow morning.'} "
            f"Agent: Understood! I have noted your details."
        ),
        "summary": f"Completed {scenario} lead discovery call.",
        "endedReason": "customer-ended-call",
        "durationSeconds": 52.0
    })

    # Summary
    final_context = call_store.get_call(sim_id)
    print("\n" + "=" * 60)
    print(f"🎉 SIMULATION COMPLETE for {scenario} LEAD")
    print(f"• Lead Status: {final_context.lead_status}")
    print(f"• Mid-Call WhatsApp Sent: {final_context.whatsapp_midcall_sent}")
    print(f"• Callback Requested: {final_context.callback_requested} ({final_context.callback_scheduled_datetime})")
    print(f"• Follow-Up Sent: {final_context.whatsapp_followup_sent}")
    print("=" * 60 + "\n")


if __name__ == "__main__":
    choice = sys.argv[1].upper() if len(sys.argv) > 1 else "HOT"
    if choice not in ["HOT", "WARM", "COLD"]:
        choice = "HOT"
    run_simulation(choice)
