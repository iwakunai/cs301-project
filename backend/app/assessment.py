"""Explicit assessment identities; passwords and browser flags are never authority."""
import os

ACCOUNTS = {"admin@crm.com": ("Assessment Admin", "ADMIN"),
            "agent1@crm.com": ("Assessment Agent", "AGENT")}


def active():
    return os.getenv("ASSESSMENT_ACCESS_ENABLED", "0") == "1"


def provider_for(user):
    # Existing records need no migration. UserPatch cannot write this internal field.
    return user.get("identityProvider", "staff")


def eligible(user):
    expected = ACCOUNTS.get(user.get("email", ""))
    return bool(expected and expected[1] == user.get("role")
                and provider_for(user) == "assessment")
