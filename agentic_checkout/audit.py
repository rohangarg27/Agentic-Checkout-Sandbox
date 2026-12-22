"""Append-only audit log, one JSON object per line."""
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path


class AuditLog:
    def __init__(self, path: str | Path = "audit.jsonl"):
        self.path = Path(path)
        self.run_id = ""
        self.start_run()

    def start_run(self) -> None:
        """Give the events of one checkout a shared id."""
        self.run_id = uuid.uuid4().hex

    def record(self, event: str, **data) -> None:
        entry = {"ts": datetime.now(timezone.utc).isoformat(), "run_id": self.run_id, "event": event, **data}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
