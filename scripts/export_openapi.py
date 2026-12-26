"""Export FastAPI OpenAPI schema to frontend/openapi.json for TypeScript codegen."""

from __future__ import annotations

import json
from pathlib import Path

from app.main import app


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    out_path = root / "frontend" / "openapi.json"
    schema = app.openapi()
    out_path.write_text(
        json.dumps(schema, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Exported OpenAPI schema to {out_path} ({len(schema.get('paths', {}))} paths)")


if __name__ == "__main__":
    main()
