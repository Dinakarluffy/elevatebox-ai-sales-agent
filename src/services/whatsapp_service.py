"""
WhatsApp Messaging Service via Green API.
Includes comprehensive Mock Mode support, error diagnostics, and media attachments (Resume PDF + Architecture Diagram).
"""
import os
import requests
from pathlib import Path
from typing import Optional, Dict, Any, List
from datetime import datetime

from src.config.settings import settings, normalize_phone_number
from src.models.schemas import CallContext
from src.utils.logger import logger, log_whatsapp_event, log_service_error


class WhatsAppService:
    """Handles WhatsApp message and file delivery via Green API or Mock Engine."""

    def __init__(self):
        self.instance_id = settings.GREEN_API_INSTANCE_ID
        self.api_token = settings.GREEN_API_TOKEN
        self.base_url = settings.GREEN_API_HOST.rstrip("/")

    @property
    def is_mock(self) -> bool:
        """Determines if mock mode is active."""
        if settings.MOCK_WHATSAPP or settings.MOCK_MODE:
            return True
        # If credentials are empty or placeholder, force mock mode safely
        if not self.instance_id or not self.api_token:
            return True
        if "your_" in str(self.instance_id) or "your_" in str(self.api_token):
            return True
        return False

    def format_chat_id(self, phone: str) -> str:
        """
        Formats normalized phone into Green API chat ID format.
        e.g., '6382161818' -> '916382161818@c.us'
        """
        normalized = normalize_phone_number(phone)
        if not normalized.endswith("@c.us"):
            return f"{normalized}@c.us"
        return normalized

    def send_text_message(self, phone: str, text: str) -> Dict[str, Any]:
        """Sends a plain text WhatsApp message."""
        chat_id = self.format_chat_id(phone)

        # 1. Mock Mode (Safe - Zero quota consumed)
        if self.is_mock:
            log_whatsapp_event(phone=phone, msg_type="TEXT MESSAGE", content=text, is_mock=True)
            return {
                "success": True,
                "mock": True,
                "idMessage": f"mock_msg_{int(datetime.now().timestamp())}",
                "chatId": chat_id,
                "timestamp": datetime.now().isoformat()
            }

        # 2. Live Green API Request
        endpoint = f"{self.base_url}/waInstance{self.instance_id}/sendMessage/{self.api_token}"
        payload = {
            "chatId": chat_id,
            "message": text
        }

        try:
            response = requests.post(endpoint, json=payload, timeout=15)
            if response.status_code == 200:
                data = response.json()
                log_whatsapp_event(phone=phone, msg_type="TEXT MESSAGE", content=text, is_mock=False)
                logger.info(f"✅ [Green API] WhatsApp text delivered! Message ID: {data.get('idMessage')}")
                return {"success": True, "mock": False, "data": data}
            else:
                log_service_error(
                    service_name="Green API WhatsApp",
                    action="send_text_message",
                    error=Exception(f"API returned status {response.status_code}"),
                    status_code=response.status_code,
                    response_text=response.text,
                    suggestion="Verify GREEN_API_INSTANCE_ID and GREEN_API_TOKEN in .env. Ensure QR code is scanned in Green API console."
                )
                return {"success": False, "error": response.text, "status_code": response.status_code}
        except Exception as e:
            log_service_error(
                service_name="Green API WhatsApp",
                action="send_text_message",
                error=e,
                suggestion="Check internet connection and Green API endpoint host URL."
            )
            return {"success": False, "error": str(e)}

    def send_file_by_upload(self, phone: str, file_path: Path, filename: str, caption: Optional[str] = None) -> Dict[str, Any]:
        """Uploads and sends a local file (PDF or Image) to WhatsApp via Green API."""
        chat_id = self.format_chat_id(phone)

        if not file_path.exists():
            err_msg = f"Attachment file not found at: {file_path}"
            logger.warning(f"⚠️ [WhatsApp Attachment] {err_msg}")
            return {"success": False, "error": err_msg}

        # 1. Mock Mode
        if self.is_mock:
            log_whatsapp_event(
                phone=phone,
                msg_type="FILE ATTACHMENT",
                content=caption or f"Attached file: {filename}",
                is_mock=True,
                attachments=[f"{filename} ({file_path.stat().st_size} bytes)"]
            )
            return {
                "success": True,
                "mock": True,
                "idMessage": f"mock_file_{int(datetime.now().timestamp())}",
                "file": filename
            }

        # 2. Live Green API File Upload
        endpoint = f"{self.base_url}/waInstance{self.instance_id}/sendFileByUpload/{self.api_token}"
        
        try:
            with open(file_path, "rb") as f:
                files = {"file": (filename, f)}
                data = {
                    "chatId": chat_id,
                    "fileName": filename
                }
                if caption:
                    data["caption"] = caption

                response = requests.post(endpoint, data=data, files=files, timeout=30)

            if response.status_code == 200:
                resp_data = response.json()
                logger.info(f"✅ [Green API] File '{filename}' delivered to {phone}! Message ID: {resp_data.get('idMessage')}")
                return {"success": True, "mock": False, "data": resp_data}
            else:
                log_service_error(
                    service_name="Green API WhatsApp",
                    action=f"send_file_by_upload ({filename})",
                    error=Exception(f"Status {response.status_code}"),
                    status_code=response.status_code,
                    response_text=response.text,
                    suggestion="Verify file size and Green API plan limits."
                )
                return {"success": False, "error": response.text, "status_code": response.status_code}
        except Exception as e:
            log_service_error("Green API WhatsApp", f"send_file ({filename})", e)
            return {"success": False, "error": str(e)}

    def send_midcall_message(self, phone: str, products: List[str], pricing_info: Optional[str] = None, custom_note: Optional[str] = None) -> Dict[str, Any]:
        """
        Fires an immediate WhatsApp message to the caller WHILE THE CALL IS LIVE.
        """
        products_str = ", ".join(products) if products else "ElevateBox AI Voice Sales System"
        pricing_str = f"\n• *Requested Info:* {pricing_info}" if pricing_info else ""
        note_str = f"\n• *Note:* {custom_note}" if custom_note else ""

        message = (
            f"Hi! 👋 This is {settings.AGENT_NAME} from *ElevateBox*.\n\n"
            f"As we're discussing on the call right now, here are the details you asked for:\n"
            f"• *Solutions Discussed:* {products_str}"
            f"{pricing_str}"
            f"{note_str}\n\n"
            f"⚡ *I am still live on the call with you* — feel free to ask any specific questions right now!\n\n"
            f"📞 Direct Contact: *{settings.MY_PHONE_NUMBER}* ({settings.MY_NAME})"
        )

        return self.send_text_message(phone, message)

    def send_followup_package(self, phone: str, call: CallContext, followup_text: str) -> Dict[str, Any]:
        """
        Delivers the comprehensive 4-part post-call follow-up package required by Section 06:
        1. Contextual conversation text
        2. Candidate mobile number
        3. Resume PDF attachment
        4. Architecture flow diagram image
        """
        results = {
            "text_sent": False,
            "resume_sent": False,
            "architecture_sent": False,
            "errors": []
        }

        # 1. Send Main Text Message
        text_res = self.send_text_message(phone, followup_text)
        results["text_sent"] = text_res.get("success", False)
        if not text_res.get("success"):
            results["errors"].append(f"Text delivery failed: {text_res.get('error')}")

        # 2. Send Architecture Diagram Image
        arch_path = settings.resolved_architecture_path
        if arch_path.is_file():
            arch_res = self.send_file_by_upload(
                phone=phone,
                file_path=arch_path,
                filename="ElevateBox_System_Architecture.jpg",
                caption=f"🏗️ ElevateBox Outbound Voice AI System Architecture — Built by {settings.MY_NAME} ({settings.MY_PHONE_NUMBER})"
            )
            results["architecture_sent"] = arch_res.get("success", False)
            if not arch_res.get("success"):
                results["errors"].append(f"Architecture image failed: {arch_res.get('error')}")
        else:
            msg = f"Architecture image missing at {arch_path}"
            logger.warning(f"⚠️ {msg}")
            results["errors"].append(msg)

        # 3. Send Resume PDF Document
        resume_path = settings.resolved_resume_path
        if resume_path.is_file():
            resume_res = self.send_file_by_upload(
                phone=phone,
                file_path=resume_path,
                filename=f"Resume_{settings.MY_NAME}_SDE_Intern.pdf",
                caption=f"📄 Resume of {settings.MY_NAME} (SDE Intern Application | ElevateBox) | 📞 {settings.MY_PHONE_NUMBER}"
            )
            results["resume_sent"] = resume_res.get("success", False)
            if not resume_res.get("success"):
                results["errors"].append(f"Resume PDF failed: {resume_res.get('error')}")
        else:
            msg = f"Resume PDF missing at {resume_path}"
            logger.warning(f"⚠️ {msg}")
            results["errors"].append(msg)

        return results


# Global WhatsApp service singleton
whatsapp_service = WhatsAppService()
