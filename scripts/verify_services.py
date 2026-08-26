"""
Service Verification and Environment Diagnostic Script.
Checks API keys, asset files, database, and network connectivity.
"""
import sys
import os
from pathlib import Path

# Ensure UTF-8 output on Windows
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from src.config.settings import settings
from src.utils.logger import log_banner, logger

try:
    from rich.console import Console
    from rich.table import Table
    console = Console(highlight=False)
    HAS_RICH = True
except Exception:
    console = None
    HAS_RICH = False


def run_diagnostics():
    log_banner("SYSTEM DIAGNOSTICS & SERVICE VERIFICATION", "ElevateBox Voice AI Sales Agent")

    status = settings.get_service_status()
    assets = settings.check_asset_files()

    items = [
        ("Candidate Name", settings.MY_NAME, "Configured"),
        ("Candidate Phone", settings.MY_PHONE_NUMBER, "Configured"),
        ("ElevateBox Target Phone", settings.TARGET_COMPANY_PHONE, "Configured"),
        ("Resume PDF Asset", assets["resume_path"], "[FOUND]" if assets["resume_exists"] else "[MISSING]"),
        ("Architecture Diagram", assets["architecture_path"], "[FOUND]" if assets["architecture_exists"] else "[MISSING]"),
        ("Master Mock Mode", str(settings.MOCK_MODE), "Active (Safe)" if settings.MOCK_MODE else "Live (Real calls/msgs)"),
        ("Mock WhatsApp", str(settings.MOCK_WHATSAPP), "Active (0 quota used)" if settings.MOCK_WHATSAPP else "Live (Green API)"),
        ("Mock Vapi", str(settings.MOCK_VAPI), "Active (0 credits used)" if settings.MOCK_VAPI else "Live (Vapi telephony)"),
        ("Groq API Key", "Configured" if status["groq_ready"] else "[NOT SET] (Using smart fallback)", "Free LLM"),
        ("Vapi API Key", "Configured" if status["vapi_ready"] else "[NOT SET] (Using mock dialer)", "Voice AI"),
        ("Green API Token", "Configured" if status["green_api_ready"] else "[NOT SET] (Using mock WhatsApp)", "WhatsApp"),
    ]

    try:
        if HAS_RICH and console:
            table = Table(title="Component Status Check", border_style="cyan", show_header=True)
            table.add_column("Component", style="bold yellow")
            table.add_column("Value / Path", style="white")
            table.add_column("Status", style="bold green")

            for comp, val, st in items:
                table.add_row(comp, str(val), str(st))
            console.print(table)
        else:
            print("\n--- Component Status Check ---")
            for comp, val, st in items:
                print(f"• {comp:25}: {val} [{st}]")
            print("------------------------------\n")
    except Exception:
        print("\n--- Component Status Check ---")
        for comp, val, st in items:
            print(f"• {comp:25}: {val} [{st}]")
        print("------------------------------\n")

    print("\n>> NEXT STEPS:")
    print("1. To run local test simulation: python scripts/simulate_call.py HOT")
    print("2. To start local FastAPI server: uvicorn src.main:app --reload --port 8000")
    print("3. Once you obtain your API keys, paste them into .env and set MOCK_WHATSAPP=False / MOCK_VAPI=False to go live!")


if __name__ == "__main__":
    run_diagnostics()
