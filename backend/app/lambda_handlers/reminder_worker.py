"""reminder-worker: not implemented yet (only the core-audit slice has handlers). Refuses every event."""
from ._disabled import refuse

handler = refuse("reminder-worker")
