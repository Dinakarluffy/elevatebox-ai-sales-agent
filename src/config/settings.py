"""
Configuration settings for ElevateBox Voice AI Sales Agent.
Uses Pydantic Settings with .env auto-loading and runtime validation.
"""
import os
import re
from pathlib import Path
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, field_validator

# Base project directory
BASE_DIR = Path(__file__).resolve().parent.parent.parent


def normalize_phone_number(phone: str, default_country_code: str = "91") -> str:
    """
    Normalizes Indian & international phone numbers into digits-only E.164 without '+'
    Example: '+91 6382161818' -> '916382161818'
             '06382161818'    -> '916382161818'
             '6382161818'     -> '916382161818'
    """
    if not phone:
        return ""
    # Strip all non-digit characters
    digits = re.sub(r"\D", "", phone)
    
    # Handle leading zero in Indian mobile numbers
    if len(digits) == 11 and digits.startswith("0"):
        digits = default_country_code + digits[1:]
    elif len(digits) == 10:
        digits = default_country_code + digits
        
    return digits


class Settings(BaseSettings):
    """Application Settings Schema."""
    
    # Mode toggles
    MOCK_MODE: bool = Field(default=False, description="Master mock switch")
    MOCK_WHATSAPP: bool = Field(default=False, description="Mock Green API WhatsApp messages")
    MOCK_VAPI: bool = Field(default=True, description="Mock Vapi outbound calls")
    MOCK_LLM: bool = Field(default=False, description="Mock LLM reasoning if Groq key missing")

    # Server settings
    APP_HOST: str = Field(default="0.0.0.0")
    APP_PORT: int = Field(default=8000)
    LOG_LEVEL: str = Field(default="INFO")
    WEBHOOK_BASE_URL: str = Field(default="https://fresh-jars-take.loca.lt")

    # Candidate & Contact info
    MY_PHONE_NUMBER: str = Field(default="6382161818")
    MY_NAME: str = Field(default="Dinakaran")
    AGENT_NAME: str = Field(default="Allen")
    TARGET_COMPANY_PHONE: str = Field(default="8688664337")
    
    # Asset paths (resolved relative to project root)
    RESUME_PATH: str = Field(default="assets/resume.pdf")
    ARCHITECTURE_IMAGE_PATH: str = Field(default="assets/architecture.jpg")

    # Vapi Credentials
    VAPI_API_KEY: Optional[str] = Field(default=None)
    VAPI_PHONE_NUMBER_ID: Optional[str] = Field(default=None)
    VAPI_ASSISTANT_ID: Optional[str] = Field(default="36aa6dd1-e6b5-4c79-a02a-8ba8cc548a26")

    # Groq LLM
    GROQ_API_KEY: Optional[str] = Field(default=None)
    GROQ_MODEL: str = Field(default="llama-3.1-70b-versatile")

    # Green API (WhatsApp)
    GREEN_API_INSTANCE_ID: Optional[str] = Field(default="710722717463")
    GREEN_API_TOKEN: Optional[str] = Field(default="3dcc678c7d724db8a4e08f77819a964f399ca84a746c4265ae")
    GREEN_API_HOST: str = Field(default="https://api.green-api.com")

    # Optional BYOK
    ELEVENLABS_API_KEY: Optional[str] = Field(default=None)
    DEEPGRAM_API_KEY: Optional[str] = Field(default=None)

    # Database
    SQLITE_DB_PATH: str = Field(default="elevatebox_calls.db")

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore"
    )

    @property
    def normalized_my_phone(self) -> str:
        return normalize_phone_number(self.MY_PHONE_NUMBER)

    @property
    def normalized_target_phone(self) -> str:
        return normalize_phone_number(self.TARGET_COMPANY_PHONE)

    @property
    def resolved_resume_path(self) -> Path:
        p = Path(self.RESUME_PATH)
        if not p.is_absolute():
            p = BASE_DIR / p
        return p

    @property
    def resolved_architecture_path(self) -> Path:
        p = Path(self.ARCHITECTURE_IMAGE_PATH)
        if not p.is_absolute():
            p = BASE_DIR / p
        return p

    def check_asset_files(self) -> dict:
        """Verify presence of resume and architecture image assets."""
        return {
            "resume_exists": self.resolved_resume_path.is_file(),
            "resume_path": str(self.resolved_resume_path),
            "architecture_exists": self.resolved_architecture_path.is_file(),
            "architecture_path": str(self.resolved_architecture_path)
        }

    def get_service_status(self) -> dict:
        """Returns readiness summary for external services."""
        assets = self.check_asset_files()
        return {
            "mock_mode": self.MOCK_MODE,
            "mock_whatsapp": self.MOCK_WHATSAPP,
            "mock_vapi": self.MOCK_VAPI,
            "mock_llm": self.MOCK_LLM,
            "groq_ready": bool(self.GROQ_API_KEY and len(self.GROQ_API_KEY) > 5),
            "vapi_ready": bool(self.VAPI_API_KEY and len(self.VAPI_API_KEY) > 5),
            "green_api_ready": bool(self.GREEN_API_INSTANCE_ID and self.GREEN_API_TOKEN),
            "resume_ready": assets["resume_exists"],
            "architecture_ready": assets["architecture_exists"],
        }


# Global singleton instance
settings = Settings()
