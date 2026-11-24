"""
Shim Layer Tương Thích Ngược: controller.monitor
Đã tái cấu trúc và di chuyển về backend_ai/adapters/sdn/controller_monitor.py (Refactor Bước 4).
File này duy trì tính tương thích ngược 100% cho các module Ryu Controller và Unit Test cũ.
"""

import sys
from backend_ai.adapters.sdn import controller_monitor

# Re-export các symbols phục vụ from-import
from backend_ai.adapters.sdn.controller_monitor import (
    ControllerMonitor,
    _parse_dpid,
    _parse_bandwidth_str,
    _parse_delay_str,
    _load_dpid_metadata,
    _DPID_BY_HEX,
    _DPID_BY_INT,
    _DPID_BY_NAME,
    _PORT_CAPACITY_MAP,
    _LINK_DELAY_MAP,
    _LINK_PORTS_MAP,
    _METADATA_LOADED,
    _LOADING_METADATA,
)

# Proxy cấp module để các thao tác đọc/ghi biến module (như _METADATA_LOADED trong tests)
# được đồng bộ 100% hai chiều với target module
class _MonitorShim(sys.modules[__name__].__class__):
    def __getattr__(self, name):
        return getattr(controller_monitor, name)

    def __setattr__(self, name, value):
        setattr(controller_monitor, name, value)
        super().__setattr__(name, value)

sys.modules[__name__].__class__ = _MonitorShim

__all__ = [
    "ControllerMonitor",
    "_parse_dpid",
    "_parse_bandwidth_str",
    "_parse_delay_str",
    "_load_dpid_metadata",
    "_DPID_BY_HEX",
    "_DPID_BY_INT",
    "_DPID_BY_NAME",
    "_PORT_CAPACITY_MAP",
    "_LINK_DELAY_MAP",
    "_LINK_PORTS_MAP",
    "_METADATA_LOADED",
    "_LOADING_METADATA",
]
