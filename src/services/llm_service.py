"""
LLM Service for Groq (Llama 3.1 70B) with rule-based heuristic fallbacks.
Handles natural language time parsing, lead classification analysis, and contextual follow-up text generation.
"""
import os
import json
import re
from typing import Optional, Tuple
from datetime import datetime, timedelta
from dateutil import parser as dateutil_parser

from src.config.settings import settings
from src.config.prompts import FOLLOWUP_GENERATION_PROMPT
from src.models.schemas import CallContext
from src.utils.logger import logger, log_service_error

# Try importing Groq SDK
try:
    from groq import Groq
    HAS_GROQ = True
except ImportError:
    HAS_GROQ = False
    Groq = None


class LLMService:
    """Client for Groq LLM with offline heuristic fallbacks."""

    def __init__(self):
        self.client = None
        self._init_client()

    def _init_client(self):
        """Initializes Groq client if API key is provided."""
        if HAS_GROQ and settings.GROQ_API_KEY and len(settings.GROQ_API_KEY.strip()) > 5:
            try:
                self.client = Groq(api_key=settings.GROQ_API_KEY.strip())
                logger.info("✅ Groq LLM client initialized successfully.")
            except Exception as e:
                log_service_error("Groq LLM", "Client Initialization", e, suggestion="Check GROQ_API_KEY in .env")
                self.client = None
        else:
            self.client = None

    def is_ready(self) -> bool:
        return self.client is not None

    def parse_callback_time(self, natural_phrase: str, base_time: Optional[datetime] = None) -> datetime:
        """
        Parses phrases like:
        - 'tomorrow morning' -> Next day 10:00 AM
        - 'kal shaam 5 baje' -> Next day 5:00 PM
        - 'next Monday at 2pm' -> Next Monday 2:00 PM
        - 'in 30 minutes' -> +30 mins
        - 'repu evening' -> Next day 6:00 PM
        """
        now = base_time or datetime.now()

        # 1. Try Groq LLM if available
        if self.is_ready() and not settings.MOCK_LLM:
            try:
                prompt = f"""You are an expert date and time parsing engine.
Current reference timestamp: {now.strftime('%Y-%m-%d %H:%M:%S (%A)')}
Timezone: Asia/Kolkata (IST, UTC+5:30)

Spoken phrase by caller: "{natural_phrase}"

Task:
Convert the caller's spoken phrase into an exact future datetime in ISO-8601 format (YYYY-MM-DDTHH:MM:SS).
Context rules:
- 'morning' = 10:00:00
- 'afternoon' / 'lunch' = 14:00:00
- 'evening' / 'shaam' = 18:00:00
- 'kal' / 'repu' = tomorrow
- 'parso' = day after tomorrow
- If only a time is mentioned and it is already past today, assume tomorrow.

Return ONLY a valid JSON object:
{{"scheduled_datetime": "YYYY-MM-DDTHH:MM:SS", "confidence": "high|medium|low", "explanation": "..."}}
"""
                response = self.client.chat.completions.create(
                    model=settings.GROQ_MODEL,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.1,
                    response_format={"type": "json_object"}
                )
                raw_text = response.choices[0].message.content
                data = json.loads(raw_text)
                dt_str = data.get("scheduled_datetime")
                if dt_str:
                    parsed_dt = datetime.fromisoformat(dt_str)
                    logger.info(f"⏰ [LLM Time Parse] '{natural_phrase}' -> {parsed_dt.isoformat()} ({data.get('explanation')})")
                    return parsed_dt
            except Exception as e:
                log_service_error("Groq LLM", "parse_callback_time", e, suggestion="Falling back to heuristic date parser")

        # 2. Heuristic Rule-Based Fallback Engine
        return self._heuristic_time_parse(natural_phrase, now)

    def _heuristic_time_parse(self, phrase: str, now: datetime) -> datetime:
        """Robust offline rule-based time parser for English, Hindi, and Telugu common phrases."""
        p = phrase.lower().strip()

        # Relative minutes/hours
        match_min = re.search(r"(\d+)\s*(?:min|minute)", p)
        if match_min:
            return now + timedelta(minutes=int(match_min.group(1)))

        match_hr = re.search(r"(\d+)\s*(?:hour|hr)", p)
        if match_hr:
            return now + timedelta(hours=int(match_hr.group(1)))

        # Day offset
        days_ahead = 0
        if any(w in p for w in ["tomorrow", "kal", "repu", "next day"]):
            days_ahead = 1
        elif any(w in p for w in ["parso", "day after tomorrow"]):
            days_ahead = 2
        elif "today" in p or "aaj" in p or "ee roju" in p:
            days_ahead = 0
        elif "next week" in p:
            days_ahead = 7

        target_date = (now + timedelta(days=days_ahead)).date()

        # Time of day
        hour = 10
        minute = 0

        # Look for explicit numbers e.g. "5 pm", "5 baje", "11 am", "4:30"
        match_time = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm|baje|o'clock)?", p)
        if match_time:
            raw_hour = int(match_time.group(1))
            raw_min = int(match_time.group(2)) if match_time.group(2) else 0
            meridiem = match_time.group(3)

            if meridiem == "pm" and raw_hour < 12:
                raw_hour += 12
            elif meridiem == "am" and raw_hour == 12:
                raw_hour = 0
            elif meridiem == "baje" or not meridiem:
                if any(w in p for w in ["shaam", "evening", "afternoon", "dopahar"]) and raw_hour < 12:
                    raw_hour += 12

            hour = raw_hour
            minute = raw_min
        else:
            if any(w in p for w in ["morning", "subah", "podunna"]):
                hour, minute = 10, 0
            elif any(w in p for w in ["afternoon", "dopahar", "madhyanam"]):
                hour, minute = 14, 0
            elif any(w in p for w in ["evening", "shaam", "sayantram"]):
                hour, minute = 18, 0
            elif any(w in p for w in ["night", "raat"]):
                hour, minute = 20, 0

        scheduled = datetime(target_date.year, target_date.month, target_date.day, hour, minute, 0)
        # If scheduled time is in the past, bump to tomorrow
        if scheduled <= now:
            scheduled += timedelta(days=1)

        logger.info(f"⏰ [Heuristic Time Parse] '{phrase}' -> {scheduled.isoformat()}")
        return scheduled

    def generate_followup_message(self, call: CallContext) -> str:
        """
        Generates a human-like personalized follow-up message using Groq LLM,
        or uses structured template fallback.
        """
        # 1. Try Groq LLM if ready
        if self.is_ready() and not settings.MOCK_LLM:
            try:
                prompt = FOLLOWUP_GENERATION_PROMPT.format(
                    customer_name=call.customer_name or "Valued Partner",
                    customer_phone=call.customer_phone,
                    lead_status=call.lead_status,
                    classification_reasoning=call.classification_reasoning or "Discussed AI sales calling and pipeline automation",
                    budget=call.budget or "Not explicitly stated",
                    timeline=call.timeline or "Immediate to near term",
                    barriers=call.barriers or "None discussed",
                    products_discussed=", ".join(call.products_discussed) if call.products_discussed else "AI Voice Outbound Pipeline",
                    transcript=call.transcript or "Short discovery call discussing voice AI requirements.",
                    my_name=settings.MY_NAME,
                    my_phone=settings.MY_PHONE_NUMBER
                )

                response = self.client.chat.completions.create(
                    model=settings.GROQ_MODEL,
                    messages=[
                        {"role": "system", "content": "You are a professional sales engineer writing a personalized follow-up on WhatsApp."},
                        {"role": "user", "content": prompt}
                    ],
                    temperature=0.4,
                    max_tokens=600
                )
                msg = response.choices[0].message.content.strip()
                return msg
            except Exception as e:
                log_service_error("Groq LLM", "generate_followup_message", e, suggestion="Falling back to structured template")

        # 2. High-quality Rule-Based Template Fallback
        return self._template_followup(call)

    def _template_followup(self, call: CallContext) -> str:
        """Structured human-like follow-up message."""
        name = call.customer_name or "there"
        products_str = ", ".join(call.products_discussed) if call.products_discussed else "AI Outbound Voice Automation"
        
        specifics = []
        if call.products_discussed:
            specifics.append(f"• *Solutions Discussed:* {products_str}")
        if call.budget:
            specifics.append(f"• *Target Budget:* {call.budget}")
        if call.timeline:
            specifics.append(f"• *Deployment Timeline:* {call.timeline}")
        if call.barriers:
            specifics.append(f"• *Key Considerations:* {call.barriers}")
            
        specifics_block = "\n".join(specifics) if specifics else f"• *Discussed:* AI Voice pipeline automation and lead qualification"

        if call.lead_status == "HOT":
            status_intro = "It was great speaking with you just now! Given your strong interest and timeline, I've prioritized our team's deployment architecture for you."
            action_line = "I'm ready to walk you through a live setup whenever you're free today."
        elif call.lead_status == "WARM":
            status_intro = "Thank you for taking the time to speak with me! I understand the constraints and timing you mentioned."
            action_line = f"As discussed, I have noted down our callback time to reconnect once you've reviewed the materials."
        else:
            status_intro = "Thank you for chatting with me earlier today regarding ElevateBox's voice automation platform."
            action_line = "I have attached our overview architecture so you can review it at your convenience."

        msg = (
            f"Hi {name},\n\n"
            f"{status_intro}\n\n"
            f"*Summary of Our Call:*\n"
            f"{specifics_block}\n\n"
            f"{action_line}\n\n"
            f"📎 *Attached with this message:*\n"
            f"1. *Architecture Flow Diagram* (How we built the real-time AI Voice + Mid-call WhatsApp pipeline)\n"
            f"2. *My Resume PDF* ({settings.MY_NAME})\n\n"
            f"Feel free to call or WhatsApp me directly anytime at: *{settings.MY_PHONE_NUMBER}*\n\n"
            f"Best regards,\n"
            f"*{settings.MY_NAME}*\n"
            f"SDE Intern Candidate | ElevateBox"
        )
        return msg


# Global LLM service singleton
llm_service = LLMService()
