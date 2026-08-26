"""
Declarative Tool Definitions for Vapi Assistant.
These tools are exposed to the LLM during live phone calls to enable real-time function calling.
"""
from typing import List, Dict, Any


def get_vapi_tools_schema(webhook_url: str) -> List[Dict[str, Any]]:
    """
    Returns the array of Vapi tool configurations pointing to our backend webhook URL.
    """
    return [
        {
            "type": "function",
            "function": {
                "name": "classify_lead",
                "description": "Classify the lead's buying intent as HOT, WARM, or COLD based on their statements and needs.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "classification": {
                            "type": "string",
                            "enum": ["HOT", "WARM", "COLD"],
                            "description": "HOT (high intent, ready to buy/asking price), WARM (interested but barrier/timing constraint), COLD (just browsing/no budget)."
                        },
                        "reasoning": {
                            "type": "string",
                            "description": "Clear reasoning citing the caller's actual words and situation."
                        },
                        "budget_mentioned": {
                            "type": "string",
                            "description": "Budget mentioned by caller (or 'none')."
                        },
                        "timeline": {
                            "type": "string",
                            "description": "Expected timeline (e.g. 'immediate', '1 month', 'next quarter')."
                        },
                        "barriers": {
                            "type": "string",
                            "description": "Any blockers, approvals needed, or timing limitations."
                        },
                        "products_interested": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Products or features of interest."
                        }
                    },
                    "required": ["classification", "reasoning"]
                }
            },
            "server": {
                "url": webhook_url
            }
        },
        {
            "type": "function",
            "function": {
                "name": "send_whatsapp_midcall",
                "description": "Trigger an immediate WhatsApp message with product details to the caller WHILE STILL ON THE LIVE CALL.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "customer_phone": {
                            "type": "string",
                            "description": "Customer phone number (if known)."
                        },
                        "products_discussed": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Products/services discussed so far."
                        },
                        "pricing_or_timeline_info": {
                            "type": "string",
                            "description": "Summary of pricing or timeline details requested."
                        },
                        "custom_note": {
                            "type": "string",
                            "description": "Personalized context note to include."
                        }
                    },
                    "required": ["products_discussed"]
                }
            },
            "server": {
                "url": webhook_url
            }
        },
        {
            "type": "function",
            "function": {
                "name": "schedule_callback",
                "description": "Book a follow-up callback based on the caller's natural spoken time (e.g. 'tomorrow morning', 'kal shaam 5 baje', 'next Monday 3pm').",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "callback_time_spoken": {
                            "type": "string",
                            "description": "The exact natural time expression spoken by the caller."
                        },
                        "customer_phone": {
                            "type": "string",
                            "description": "Customer phone number."
                        },
                        "reason_or_topic": {
                            "type": "string",
                            "description": "Brief topic to follow up on during the callback."
                        }
                    },
                    "required": ["callback_time_spoken"]
                }
            },
            "server": {
                "url": webhook_url
            }
        }
    ]
