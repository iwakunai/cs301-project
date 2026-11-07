"""Release capabilities are server policy, never caller-selected permissions."""
import os
import re


def email_intake_policy(actor):
    """Operator-published availability, not a live provider health check."""
    address = os.getenv("EMAIL_INTAKE_ADDRESS", "")
    valid = (isinstance(address, str) and len(address) <= 254
             and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,63}@(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}", address))
    if actor.get("role") != "AGENT" or os.getenv("EMAIL_INTAKE_AVAILABLE", "0") != "1" or not valid:
        return {"enabled": False}
    return {"enabled": True, "address": address}


def demo_tools_allowed(actor):
    # Explicit opt-in only. Unknown values and every non-Agent role fail closed.
    return os.getenv("CRM_DEMO_TOOLS_ENABLED", "0") == "1" and actor.get("role") == "AGENT"


def session_policy(actor):
    return {"capabilities": {"demoTools": demo_tools_allowed(actor), "emailIntake": email_intake_policy(actor)},
            "environment": {"syntheticDataOnly": True}}
