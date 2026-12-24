"""
Scenario Catalog Discovery & Path Safety Service (SSOT, Zero Hardcoding).
Quét động các file kịch bản *.yaml từ thư mục scenarios/ và xác thực đường dẫn an toàn.
"""

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional
import yaml

from network.config import SCENARIOS_DIR

logger = logging.getLogger("backend_ai.services.scenario_service")


def resolve_scenario_file(scenario_file: str, scenarios_dir: Optional[Path] = None) -> Path:
    """Phân giải và kiểm tra an toàn file kịch bản trong thư mục scenarios/."""
    base_dir = (Path(scenarios_dir) if scenarios_dir is not None else Path(SCENARIOS_DIR)).resolve()
    raw = str(scenario_file or "").strip()
    if not raw:
        raise ValueError("Thiếu tên file kịch bản 'scenario_file'.")
    if "/" in raw or "\\" in raw or ".." in raw:
        raise ValueError(f"Tên file kịch bản không hợp lệ (cấm path traversal): '{raw}'.")

    candidate = (base_dir / raw).resolve()
    try:
        candidate.relative_to(base_dir)
    except ValueError as e:
        raise ValueError(f"Đường dẫn kịch bản '{raw}' nằm ngoài '{base_dir}'.") from e

    if not candidate.is_file() or candidate.suffix.lower() not in (".yaml", ".yml"):
        raise FileNotFoundError(f"Không tìm thấy file kịch bản YAML: '{raw}' trong '{base_dir}'.")
    return candidate


def list_scenarios(scenarios_dir: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Quét động danh sách kịch bản YAML từ thư mục scenarios/ (không hardcode danh sách)."""
    base_dir = (Path(scenarios_dir) if scenarios_dir is not None else Path(SCENARIOS_DIR)).resolve()
    if not base_dir.is_dir():
        raise FileNotFoundError(f"[ScenarioService ERROR] Thư mục kịch bản không tồn tại: '{base_dir}'.")

    catalog: List[Dict[str, Any]] = []
    yaml_files = sorted(list(base_dir.glob("*.yaml")) + list(base_dir.glob("*.yml")))
    for path in yaml_files:
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
        except Exception as e:
            logger.error(f"[ScenarioService ERROR] Không thể đọc YAML '{path.name}': {e}", exc_info=True)
            raise ValueError(f"Lỗi cú pháp YAML trong '{path.name}': {e}") from e

        if not isinstance(data, dict):
            raise ValueError(f"File kịch bản '{path.name}' phải có cấu trúc YAML object.")
        if "total_duration_sec" not in data or data["total_duration_sec"] is None:
            raise KeyError(f"Kịch bản '{path.name}' thiếu trường bắt buộc 'total_duration_sec'.")

        events = data.get("events", [])
        catalog.append(
            {
                "scenario_file": path.name,
                "scenario_name": str(data.get("scenario_name") or path.stem),
                "description": str(data.get("description") or ""),
                "seed": int(data["seed"]) if data.get("seed") is not None else None,
                "total_duration_sec": int(data["total_duration_sec"]),
                "events_count": len(events) if isinstance(events, list) else 0,
            }
        )
    return catalog
