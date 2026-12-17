import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.main import create_app

if __name__ == "__main__":
    Path("openapi.json").write_text(json.dumps(create_app().openapi(), indent=2), encoding="utf-8")
    print("Exported openapi.json")
