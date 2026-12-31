from __future__ import annotations

import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def load(path: Path | None = None) -> dict:
    cfg = yaml.safe_load((path or ROOT / "configs" / "project.yaml").read_text(encoding="utf-8"))
    if os.environ.get("BACKHAUL_WAREHOUSE"):  # lets tests point the app at a temporary warehouse
        cfg["warehouse"] = os.environ["BACKHAUL_WAREHOUSE"]
    return cfg
