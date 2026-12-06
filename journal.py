from collections import deque
from datetime import datetime
import json
from pathlib import Path
from threading import Lock


class Journal:
    def __init__(self, path):
        self.path = Path(path)
        self.lock = Lock()

    def add(self, notification, status, detail):
        row = {
            "time": datetime.now().astimezone().isoformat(timespec="seconds"),
            "channel": notification.channel,
            "recipient": notification.recipient,
            "status": status,
            "detail": detail,
        }
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as log:
                log.write(json.dumps(row, ensure_ascii=False) + "\n")

    def recent(self, limit=30):
        with self.lock:
            if not self.path.exists():
                return []
            rows = deque(maxlen=limit)
            with self.path.open(encoding="utf-8") as log:
                for line in log:
                    try:
                        rows.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
            return list(reversed(rows))
