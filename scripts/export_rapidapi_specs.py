"""Export clean OpenAPI 3.0.3 specs for RapidAPI Studio and Zyla API Hub."""

from __future__ import annotations

import json
import sys
from pathlib import Path

LAB_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB_ROOT / "src"))

from config import load_config  # noqa: E402
from gateway_bridge import build_gateway_openapi_30  # noqa: E402

PUBLIC_URL = "https://neonforge-x402-node.onrender.com"
OUT_FILES = {
    "solana-defi": "rapidapi_solana_defi.json",
    "brand-web": "rapidapi_brand_web.json",
    "all": "rapidapi_all.json",
}


def main() -> None:
    """Write RapidAPI/Zyla OpenAPI 3.0.3 specs into state/."""
    cfg = load_config()
    state_dir = LAB_ROOT / "state"
    state_dir.mkdir(parents=True, exist_ok=True)
    for bundle, filename in OUT_FILES.items():
        spec = build_gateway_openapi_30(cfg, PUBLIC_URL, bundle)
        out_path = state_dir / filename
        out_path.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Wrote {out_path} ({len(spec['paths'])} paths)")


if __name__ == "__main__":
    main()
