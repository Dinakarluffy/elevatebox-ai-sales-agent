"""
Automated Setup Script for Vapi Assistant.
Creates or updates the Vapi Voice Assistant with system prompt, ElevenLabs voice, Deepgram STT, and 3 mid-call tools.
"""
import sys
import os
import requests
import json
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from src.config.settings import settings
from src.config.prompts import SALES_AGENT_SYSTEM_PROMPT
from src.config.vapi_tools import get_vapi_tools_schema
from src.utils.logger import log_banner, logger, log_service_error


def create_or_update_assistant(webhook_url: Optional[str] = None):
    vapi_key = settings.VAPI_API_KEY
    if not vapi_key or "your_" in vapi_key:
        logger.error("❌ VAPI_API_KEY is not configured in .env! Please set your Vapi API Key first.")
        return None

    public_webhook = webhook_url or f"{settings.WEBHOOK_BASE_URL.rstrip('/')}/vapi-webhook"
    log_banner("VAPI ASSISTANT SETUP", f"Webhook Destination: {public_webhook}")

    tools = get_vapi_tools_schema(webhook_url=public_webhook)

    # Declarative Vapi Assistant Configuration
    assistant_payload = {
        "name": "ElevateBox Sales Discovery Specialist",
        "firstMessage": "Hi! This is Priya calling from ElevateBox. I saw you were looking into our AI voice and sales automation systems, and wanted to quickly see how we could help with your lead pipeline?",
        "firstMessageMode": "assistant-speaks-first",
        "silenceTimeoutSeconds": 30,
        "maxDurationSeconds": 600,
        
        # Model & Prompt Layer
        "model": {
            "provider": "openai",
            "model": "gpt-4o-mini",
            "temperature": 0.25,
            "systemPrompt": SALES_AGENT_SYSTEM_PROMPT,
            "tools": tools
        },
        
        # Voice Layer (ElevenLabs)
        "voice": {
            "provider": "11labs",
            "voiceId": "21m00Tcm4TlvDq8ikWAM",  # Rachel (natural conversational female)
            "model": "eleven_turbo_v2_5",
            "stability": 0.45,
            "similarityBoost": 0.75
        },
        
        # Speech-to-Text Layer (Deepgram)
        "transcriber": {
            "provider": "deepgram",
            "model": "nova-2",
            "language": "en",  # handles English, with multilingual contextual comprehension
            "smartFormat": True
        },
        
        # Interruption & Turn Taking Configuration
        "stopSpeakingPlan": {
            "numWords": 1,
            "voiceSeconds": 0.2,
            "backoffSeconds": 0.8,
            "acknowledgementPhrases": ["yes", "yeah", "sure", "okay", "right", "theek hai", "haan", "sari"]
        },

        "serverUrl": public_webhook
    }

    headers = {
        "Authorization": f"Bearer {vapi_key.strip()}",
        "Content-Type": "application/json"
    }

    # If ASSISTANT_ID already exists, update it via PATCH; otherwise create new via POST
    if settings.VAPI_ASSISTANT_ID and "your_" not in settings.VAPI_ASSISTANT_ID:
        url = f"https://api.vapi.ai/assistant/{settings.VAPI_ASSISTANT_ID.strip()}"
        logger.info(f"🔄 Updating existing Vapi Assistant: {settings.VAPI_ASSISTANT_ID}...")
        resp = requests.patch(url, json=assistant_payload, headers=headers)
    else:
        url = "https://api.vapi.ai/assistant"
        logger.info("✨ Creating new Vapi Assistant...")
        resp = requests.post(url, json=assistant_payload, headers=headers)

    if resp.status_code in [200, 201]:
        data = resp.json()
        assistant_id = data.get("id")
        logger.info(f"🎉 SUCCESS! Vapi Assistant ID: {assistant_id}")
        print("\n" + "=" * 60)
        print(f"📋 ASSISTANT CREATED / UPDATED:")
        print(f"• ID: {assistant_id}")
        print(f"• Name: {data.get('name')}")
        print(f"• Webhook URL: {public_webhook}")
        print(f"• Save this to your .env: VAPI_ASSISTANT_ID={assistant_id}")
        print("=" * 60 + "\n")
        return assistant_id
    else:
        log_service_error(
            "Vapi Platform",
            "create_or_update_assistant",
            Exception(f"Vapi returned {resp.status_code}"),
            status_code=resp.status_code,
            response_text=resp.text,
            suggestion="Verify VAPI_API_KEY in .env"
        )
        return None


if __name__ == "__main__":
    custom_url = sys.argv[1] if len(sys.argv) > 1 else None
    create_or_update_assistant(custom_url)
