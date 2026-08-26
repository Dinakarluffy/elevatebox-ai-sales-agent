"""
Logging utilities for ElevateBox Voice AI Sales Agent.
Provides formatted console logging with clear error diagnostics and service indicators.
Safely handles Windows encoding (cp1252/utf-8).
"""
import sys
import logging
from typing import Optional, Any, Dict
from datetime import datetime

# Ensure standard stdout uses UTF-8 if possible
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# Initialize standard logger
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[logging.StreamHandler(sys.stdout)]
)

logger = logging.getLogger("ElevateBox")

# Try to use rich for beautiful formatting if installed
try:
    from rich.console import Console
    from rich.panel import Panel
    from rich.table import Table
    from rich.text import Text
    console = Console(highlight=False)
    HAS_RICH = True
except Exception:
    console = None
    HAS_RICH = False


def log_banner(title: str, subtitle: str = ""):
    """Print an eye-catching startup banner."""
    try:
        if HAS_RICH and console:
            text = Text()
            text.append(f">> {title}\n", style="bold green")
            if subtitle:
                text.append(f"{subtitle}\n", style="dim white")
            console.print(Panel(text, border_style="bright_blue"))
            return
    except Exception:
        pass

    print("\n" + "=" * 70)
    print(f">> {title}")
    if subtitle:
        print(f"   {subtitle}")
    print("=" * 70 + "\n")


def log_tool_call(tool_name: str, call_id: str, args: Dict[str, Any], result: Any):
    """Log a mid-call tool execution clearly."""
    try:
        if HAS_RICH and console:
            table = Table(title=f"[TOOL EXECUTED] {tool_name}", border_style="cyan", show_header=True)
            table.add_column("Property", style="bold yellow")
            table.add_column("Value", style="white")
            table.add_row("Call ID", str(call_id))
            for k, v in args.items():
                table.add_row(f"Arg: {k}", str(v))
            table.add_row("Result", str(result))
            console.print(table)
            return
    except Exception:
        pass

    logger.info(f"[TOOL] {tool_name} | Call: {call_id} | Args: {args} | Result: {result}")


def log_whatsapp_event(phone: str, msg_type: str, content: str, is_mock: bool = False, attachments: Optional[list] = None):
    """Log WhatsApp send events (mock or real) with formatted box."""
    tag = "[MOCK WHATSAPP]" if is_mock else "[LIVE WHATSAPP]"
    border_color = "yellow" if is_mock else "green"
    
    try:
        if HAS_RICH and console:
            desc = f"Recipient: {phone}\nType: {msg_type}\nMode: {'MOCK (Safe - No credits spent)' if is_mock else 'REAL (Green API)'}"
            if attachments:
                desc += f"\nAttachments: {', '.join(attachments)}"
            desc += f"\n\n--- Message Preview ---\n{content}"
            console.print(Panel(desc, title=f"{tag} {msg_type.upper()}", border_style=border_color))
            return
    except Exception:
        pass

    print(f"\n--- {tag} {msg_type.upper()} to {phone} ---")
    if attachments:
        print(f"Attachments: {attachments}")
    print(content)
    print("------------------------------------------\n")


def log_lead_classification(phone: str, classification: str, reasoning: str, budget: Optional[str], timeline: Optional[str]):
    """Log lead classification status with color tags."""
    try:
        if HAS_RICH and console:
            panel_content = (
                f"Phone: {phone}\n"
                f"Status: {classification.upper()}\n"
                f"Reasoning: {reasoning}\n"
                f"Budget: {budget or 'Not specified'}\n"
                f"Timeline: {timeline or 'Not specified'}"
            )
            console.print(Panel(panel_content, title="[LEAD QUALIFIED]", border_style="red" if classification.upper()=="HOT" else "yellow"))
            return
    except Exception:
        pass

    logger.info(f"[LEAD QUALIFIED] [{classification.upper()}] for {phone} | Reason: {reasoning} | Budget: {budget} | Timeline: {timeline}")


def log_service_error(service_name: str, action: str, error: Exception, status_code: Optional[int] = None, response_text: Optional[str] = None, suggestion: Optional[str] = None):
    """
    Log detailed, actionable error diagnostic for external service failures.
    Explains exactly which service failed, why, and how to fix it.
    """
    err_msg = (
        f"[SERVICE FAILURE] {service_name.upper()}\n"
        f"Action: {action}\n"
        f"Error Type: {type(error).__name__}\n"
        f"Error Message: {str(error)}\n"
    )
    if status_code:
        err_msg += f"HTTP Status: {status_code}\n"
    if response_text:
        err_msg += f"Response Body: {response_text[:300]}\n"
    if suggestion:
        err_msg += f"Remediation: {suggestion}\n"
        
    try:
        if HAS_RICH and console:
            console.print(Panel(err_msg, title=f"[{service_name.upper()} ERROR]", border_style="bold red"))
            return
    except Exception:
        pass

    logger.error(f"\n{err_msg}")
