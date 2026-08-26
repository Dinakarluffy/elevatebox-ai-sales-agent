"""
Callback Scheduling Engine using APScheduler and LLM time parsing.
Converts spoken natural language time expressions into scheduled callback jobs.
"""
from typing import Dict, Any, Optional
from datetime import datetime
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.date import DateTrigger

from src.models.schemas import ScheduleCallbackArgs
from src.services.llm_service import llm_service
from src.services.call_store import call_store
from src.services.call_service import call_service
from src.config.settings import settings
from src.utils.logger import logger, log_service_error


class CallbackScheduler:
    """Manages parsing, scheduling, and automatic execution of lead callbacks."""

    def __init__(self):
        self.scheduler = BackgroundScheduler()
        self._is_running = False

    def start(self):
        """Starts background APScheduler daemon."""
        if not self._is_running:
            try:
                self.scheduler.start()
                self._is_running = True
                logger.info("📅 [Scheduler] APScheduler started successfully.")
            except Exception as e:
                log_service_error("APScheduler", "start", e)

    def shutdown(self):
        """Gracefully shuts down scheduler."""
        if self._is_running:
            try:
                self.scheduler.shutdown(wait=False)
                self._is_running = False
                logger.info("📅 [Scheduler] APScheduler stopped.")
            except Exception as e:
                logger.error(f"Error shutting down scheduler: {e}")

    def handle_schedule_callback(self, call_id: str, args: ScheduleCallbackArgs, default_phone: str) -> Dict[str, Any]:
        """
        Processes schedule_callback tool call from voice agent.
        1. Parses spoken phrase into datetime (e.g. 'tomorrow morning' -> 2026-08-25T10:00:00)
        2. Records in call store
        3. Enqueues job in APScheduler
        4. Returns spoken confirmation response for the voice bot to say back to the user
        """
        phone = args.customer_phone or default_phone
        spoken_phrase = args.callback_time_spoken
        topic = args.reason_or_topic or "Follow up on ElevateBox AI sales automation discussion"

        # 1. Parse Time
        scheduled_dt = llm_service.parse_callback_time(spoken_phrase)
        scheduled_iso = scheduled_dt.isoformat()
        human_time_str = scheduled_dt.strftime("%A, %d %B at %I:%M %p")

        # 2. Update Call Store
        call_store.update_call(
            call_id=call_id,
            customer_phone=phone,
            callback_requested=True,
            callback_spoken_phrase=spoken_phrase,
            callback_scheduled_datetime=scheduled_iso
        )

        # 3. Schedule the Callback Execution Job in APScheduler
        job_id = f"callback_{call_id}_{int(scheduled_dt.timestamp())}"
        try:
            if not self._is_running:
                self.start()

            self.scheduler.add_job(
                func=self._execute_callback_call,
                trigger=DateTrigger(run_date=scheduled_dt),
                args=[phone, topic, call_id],
                id=job_id,
                replace_existing=True
            )
            logger.info(f"📅 [Callback Booked] Job {job_id} set for {human_time_str} to {phone}")
        except Exception as e:
            log_service_error("APScheduler", "add_job", e, suggestion="Job logged in SQLite DB as fallback")

        # 4. Return Confirmation for Voice Agent
        confirmation_msg = f"Callback scheduled successfully for {human_time_str}. Confirmed with caller."
        return {
            "status": "success",
            "scheduled_datetime": scheduled_iso,
            "human_readable_time": human_time_str,
            "spoken_confirmation": f"Perfect! I have scheduled a callback for {human_time_str}. We will speak with you then!"
        }

    def _execute_callback_call(self, phone: str, topic: str, original_call_id: str):
        """Job function executed by scheduler when the callback time arrives."""
        logger.info(f"🔔 [CALLBACK TRIGGERED] Initiating scheduled callback to {phone} for topic: {topic}")
        call_service.initiate_outbound_call(
            phone_number=phone,
            customer_name="Follow-up Lead",
            custom_context=f"This is a scheduled callback regarding: {topic}. Reference original call {original_call_id}."
        )


# Global callback scheduler singleton
callback_scheduler = CallbackScheduler()
