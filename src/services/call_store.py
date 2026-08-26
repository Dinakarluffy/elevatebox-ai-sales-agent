"""
Call Context and Session Storage.
Provides thread-safe in-memory caching backed by SQLite for persistence.
"""
import sqlite3
import json
import threading
from typing import Optional, List, Dict
from datetime import datetime
from pathlib import Path

from src.models.schemas import CallContext
from src.config.settings import settings, BASE_DIR
from src.utils.logger import logger, log_service_error


class CallStore:
    """Thread-safe SQLite + In-Memory repository for call context and lead qualification data."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or str(BASE_DIR / settings.SQLITE_DB_PATH)
        self._lock = threading.RLock()
        self._memory_cache: Dict[str, CallContext] = {}
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        """Creates the calls table if it does not exist."""
        try:
            with self._lock:
                with self._get_connection() as conn:
                    conn.execute("""
                        CREATE TABLE IF NOT EXISTS calls (
                            call_id TEXT PRIMARY KEY,
                            customer_phone TEXT NOT NULL,
                            customer_name TEXT,
                            lead_status TEXT DEFAULT 'UNKNOWN',
                            classification_reasoning TEXT,
                            budget TEXT,
                            timeline TEXT,
                            barriers TEXT,
                            products_discussed TEXT,
                            whatsapp_midcall_sent INTEGER DEFAULT 0,
                            whatsapp_midcall_time TEXT,
                            whatsapp_followup_sent INTEGER DEFAULT 0,
                            whatsapp_followup_time TEXT,
                            callback_requested INTEGER DEFAULT 0,
                            callback_spoken_phrase TEXT,
                            callback_scheduled_datetime TEXT,
                            transcript TEXT,
                            call_summary TEXT,
                            created_at TEXT,
                            updated_at TEXT
                        )
                    """)
                    conn.commit()
        except Exception as e:
            log_service_error("SQLite Database", "init_db", e, suggestion="Check file write permissions for SQLite DB path")

    def get_or_create_call(self, call_id: str, customer_phone: str, customer_name: Optional[str] = None) -> CallContext:
        """Fetch existing call from cache/DB or create a new one."""
        with self._lock:
            if call_id in self._memory_cache:
                return self._memory_cache[call_id]

            # Try DB lookup
            call = self.get_call(call_id)
            if call:
                self._memory_cache[call_id] = call
                return call

            # Create new
            new_call = CallContext(
                call_id=call_id,
                customer_phone=customer_phone,
                customer_name=customer_name or "Valued Customer"
            )
            self._save_call_to_db(new_call)
            self._memory_cache[call_id] = new_call
            return new_call

    def get_call(self, call_id: str) -> Optional[CallContext]:
        """Fetch single call record by call_id."""
        with self._lock:
            if call_id in self._memory_cache:
                return self._memory_cache[call_id]

            try:
                with self._get_connection() as conn:
                    cursor = conn.execute("SELECT * FROM calls WHERE call_id = ?", (call_id,))
                    row = cursor.fetchone()
                    if row:
                        data = dict(row)
                        data["products_discussed"] = json.loads(data["products_discussed"]) if data["products_discussed"] else []
                        data["whatsapp_midcall_sent"] = bool(data["whatsapp_midcall_sent"])
                        data["whatsapp_followup_sent"] = bool(data["whatsapp_followup_sent"])
                        data["callback_requested"] = bool(data["callback_requested"])
                        call_obj = CallContext(**data)
                        self._memory_cache[call_id] = call_obj
                        return call_obj
            except Exception as e:
                log_service_error("SQLite Database", "get_call", e)
            return None

    def update_call(self, call_id: str, **kwargs) -> Optional[CallContext]:
        """Update fields on a call context and persist."""
        with self._lock:
            call = self.get_call(call_id)
            if not call:
                # If not exists, try to get customer phone from kwargs or default
                phone = kwargs.get("customer_phone", settings.MY_PHONE_NUMBER)
                call = self.get_or_create_call(call_id, customer_phone=phone)

            for key, val in kwargs.items():
                if hasattr(call, key):
                    setattr(call, key, val)
            
            call.updated_at = datetime.now().isoformat()
            self._save_call_to_db(call)
            self._memory_cache[call_id] = call
            return call

    def _save_call_to_db(self, call: CallContext):
        """Internal helper to insert or replace record into SQLite."""
        try:
            with self._get_connection() as conn:
                conn.execute("""
                    INSERT OR REPLACE INTO calls (
                        call_id, customer_phone, customer_name, lead_status,
                        classification_reasoning, budget, timeline, barriers,
                        products_discussed, whatsapp_midcall_sent, whatsapp_midcall_time,
                        whatsapp_followup_sent, whatsapp_followup_time,
                        callback_requested, callback_spoken_phrase, callback_scheduled_datetime,
                        transcript, call_summary, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    call.call_id,
                    call.customer_phone,
                    call.customer_name,
                    call.lead_status,
                    call.classification_reasoning,
                    call.budget,
                    call.timeline,
                    call.barriers,
                    json.dumps(call.products_discussed),
                    1 if call.whatsapp_midcall_sent else 0,
                    call.whatsapp_midcall_time,
                    1 if call.whatsapp_followup_sent else 0,
                    call.whatsapp_followup_time,
                    1 if call.callback_requested else 0,
                    call.callback_spoken_phrase,
                    call.callback_scheduled_datetime,
                    call.transcript,
                    call.call_summary,
                    call.created_at,
                    call.updated_at
                ))
                conn.commit()
        except Exception as e:
            log_service_error("SQLite Database", "save_call_to_db", e)

    def get_recent_calls(self, limit: int = 20) -> List[CallContext]:
        """Fetch list of most recent calls."""
        with self._lock:
            calls = []
            try:
                with self._get_connection() as conn:
                    cursor = conn.execute("SELECT * FROM calls ORDER BY created_at DESC LIMIT ?", (limit,))
                    for row in cursor.fetchall():
                        data = dict(row)
                        data["products_discussed"] = json.loads(data["products_discussed"]) if data["products_discussed"] else []
                        data["whatsapp_midcall_sent"] = bool(data["whatsapp_midcall_sent"])
                        data["whatsapp_followup_sent"] = bool(data["whatsapp_followup_sent"])
                        data["callback_requested"] = bool(data["callback_requested"])
                        calls.append(CallContext(**data))
            except Exception as e:
                log_service_error("SQLite Database", "get_recent_calls", e)
            return calls


# Global call store singleton
call_store = CallStore()
