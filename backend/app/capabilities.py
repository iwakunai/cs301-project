"""Release capabilities are server policy, never caller-selected permissions."""
import os


def demo_tools_allowed(actor):
    # Explicit opt-in only. Unknown values and every non-Agent role fail closed.
    return os.getenv("CRM_DEMO_TOOLS_ENABLED", "0") == "1" and actor.get("role") == "AGENT"


def session_policy(actor):
    return {"capabilities": {"demoTools": demo_tools_allowed(actor)},
            "environment": {"syntheticDataOnly": True}}
