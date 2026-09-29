"""
================================================================================
PBL4 - Topology Version 1 Wrapper (topo_v1.py)
================================================================================
File wrapper ở thư mục gốc để cho phép gọi trực tiếp:
  sudo PYTHONPATH=. python3 topo_v1.py
hoặc:
  mn --custom topo_v1.py --topo topo_v1
"""

from network.topo_v1 import PBL4ComplexTopoV1, create_topology, topos

if __name__ == '__main__':
    create_topology()
