"""
================================================================================
PBL4 - Topology Version 1 Wrapper (topo_v1.py)
================================================================================
File wrapper ở thư mục gốc để cho phép gọi trực tiếp:
  sudo PYTHONPATH=. python3 topo_v1.py
hoặc:
  mn --custom topo_v1.py --topo topo_v1
"""

import os
import sys

# Mininet nạp file bằng hàm execfile() nên biến __file__ không tồn tại.
# Sử dụng os.getcwd() và path inspect an toàn để nạp thư mục hiện tại vào sys.path:
_proj_dir = os.path.abspath(os.getcwd())
if _proj_dir not in sys.path:
    sys.path.insert(0, _proj_dir)

from network.topo_v1 import PBL4ComplexTopoV1, create_topology, topos

if __name__ == '__main__':
    create_topology()
