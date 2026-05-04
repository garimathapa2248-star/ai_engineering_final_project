# logger_config.py
# Two logging layers:
#   1. Standard Python logging → logs/app.log (human-readable, timestamped)
#   2. Structured JSONL logging → logs/investigations.jsonl (one JSON line per run)
#
# Import `logger` for runtime messages. Call `log_investigation()` at the end
# of every agent run to persist the full result record.

import json
import logging
import os
from datetime import datetime

os.makedirs("logs", exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("logs/app.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)

logger = logging.getLogger("glitch_investigator")


def log_investigation(data: dict) -> None:
    """Append one JSON record to logs/investigations.jsonl."""
    record = {"timestamp": datetime.now().isoformat(), **data}

    # Remove any non-serialisable values before writing
    safe_record = {}
    for key, value in record.items():
        try:
            json.dumps(value)
            safe_record[key] = value
        except (TypeError, ValueError):
            safe_record[key] = str(value)

    with open("logs/investigations.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(safe_record) + "\n")

    logger.info(
        "Investigation logged | status=%s | category=%s | confidence=%s | guardrail=%s",
        data.get("status", "n/a"),
        data.get("category", "n/a"),
        data.get("confidence", "n/a"),
        data.get("guardrail_passed", "n/a"),
    )
