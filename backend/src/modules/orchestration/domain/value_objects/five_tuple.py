"""
Value Object: FiveTuple
Bộ 5 thông số định danh gói tin IP tầng giao vận.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class FiveTuple:
    src_ip: str
    dst_ip: str
    src_port: int
    dst_port: int
    protocol: str  # 'TCP' | 'UDP' | 'ICMP'

    def __str__(self) -> str:
        return f"{self.protocol}:{self.src_ip}:{self.src_port}->{self.dst_ip}:{self.dst_port}"
