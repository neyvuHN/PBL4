"""
Shim Layer Tương Thích Ngược: controller.flow_manager
Đã tái cấu trúc và di chuyển về backend_ai/adapters/sdn/flow_manager.py (Refactor Bước 4).
File này duy trì tính tương thích ngược 100% cho các module Ryu Controller và Unit Test cũ.
"""

import sys
from backend_ai.adapters.sdn import flow_manager

# Re-export các symbols phục vụ from-import
from backend_ai.adapters.sdn.flow_manager import (
    FlowManager,
    invert_match_fields,
    REROUTE_COOKIE,
    EXACT_COOKIE_MASK,
)

# Proxy cấp module để các thao tác đọc/ghi biến module được đồng bộ 100% hai chiều
class _FlowManagerShim(sys.modules[__name__].__class__):
    def __getattr__(self, name):
        return getattr(flow_manager, name)

    def __setattr__(self, name, value):
        setattr(flow_manager, name, value)
        super().__setattr__(name, value)

sys.modules[__name__].__class__ = _FlowManagerShim

__all__ = ["FlowManager", "invert_match_fields", "REROUTE_COOKIE", "EXACT_COOKIE_MASK"]
