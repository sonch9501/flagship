"""Regenerate shared/api-contracts/openapi.json from FLAGSHIP Core."""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.core.config import CoreConfig  # noqa: E402
from app.main import create_app  # noqa: E402

app = create_app(CoreConfig(data_dir=Path(tempfile.mkdtemp()), shared_dir=ROOT / "shared"))
(ROOT / "shared/api-contracts/openapi.json").write_text(json.dumps(app.openapi(), ensure_ascii=False, indent=2))
print("ok")
