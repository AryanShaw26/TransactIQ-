import os
import sys
from pathlib import Path

import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "services" / "ingest"))

from app.main import create_app


class FakeProducer:
    def publish(self, topic: str, key: bytes, value: bytes) -> None:
        return None

    def flush(self, timeout: float = 5.0) -> int:
        return 0


def resolve_key(raw_key: str) -> str | None:
    return "CO-PERF" if raw_key == "test-api-key" else None


app = create_app(
    producer=FakeProducer(),
    key_resolver=resolve_key,
)

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PERF_PORT", "8011")), log_level="warning")
