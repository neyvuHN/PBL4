"""
DQN Neural Network Architecture
Triển khai mạng nơ-ron Deep Q-Network (PyTorch) theo đúng cấu trúc bài báo:
- 3 Hidden Layers: 64, 64, 128 neurons
- Activation: ReLU trên tất cả các lớp ẩn
- Regularization: L2 penalty (Weight decay 1e-4)
- Optimizer: Adam (lr = 3e-4)
- Discount factor gamma: 0.99
- Target Network cập nhật mỗi 500 bước
"""

import torch
import torch.nn as nn
from typing import List


class DQNetwork(nn.Module):
    """
    Mạng nơ-ron DQN 3 lớp ẩn (64 - 64 - 128 neurons) theo chuẩn Table 1 của paper.
    """

    def __init__(self, input_dim: int = 12, output_dim: int = 6):
        super(DQNetwork, self).__init__()
        self.input_dim = input_dim
        self.output_dim = output_dim

        # Lớp ẩn 1: 64 neurons, ReLU
        self.fc1 = nn.Linear(input_dim, 64)
        self.relu1 = nn.ReLU()

        # Lớp ẩn 2: 64 neurons, ReLU
        self.fc2 = nn.Linear(64, 64)
        self.relu2 = nn.ReLU()

        # Lớp ẩn 3: 128 neurons, ReLU
        self.fc3 = nn.Linear(64, 128)
        self.relu3 = nn.ReLU()

        # Lớp đầu ra: 6 Q-values tương ứng 6 Actions (A1 - A6)
        self.out = nn.Linear(128, output_dim)

        # Khởi tạo trọng số He/Kaiming chuẩn cho ReLU
        self._init_weights()

    def _init_weights(self):
        for m in self.modules():
            if isinstance(m, nn.Linear):
                nn.init.kaiming_normal_(m.weight, nonlinearity='relu')
                if m.bias is not None:
                    nn.init.constant_(m.bias, 0.0)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Lan truyền tiến qua 3 lớp ẩn và xuất Q-values."""
        x = self.relu1(self.fc1(x))
        x = self.relu2(self.fc2(x))
        x = self.relu3(self.fc3(x))
        q_values = self.out(x)
        return q_values


def create_state_vector(
    congestion_level: str,
    congestion_class: str,
    delay_ms: float,
    loss_pct: float,
    jitter_ms: float,
    throughput_mbps: float,
    utilization_pct: float
) -> torch.Tensor:
    """
    Chuẩn hóa và đóng gói State Vector 12 chiều phục vụ đầu vào mạng nơ-ron DQN:
    - One-hot Congestion Level (3 dims: LOW, MODERATE, HIGH)
    - One-hot Congestion Class (4 dims: Efficient, Loss-degraded, Delay-degraded, Congested)
    - Normalized Metrics (5 dims: Delay, Loss, Jitter, Throughput, Utilization)
    """
    # One-hot Congestion Level (3 dims)
    levels = ["LOW", "MODERATE", "HIGH"]
    level_vec = [1.0 if congestion_level.upper() == lvl else 0.0 for lvl in levels]

    # One-hot Congestion Class (4 dims)
    classes = ["Efficient", "Loss-degraded", "Delay-degraded", "Congested"]
    class_vec = [1.0 if congestion_class == cls_name else 0.0 for cls_name in classes]

    # Chuẩn hóa 5 metrics số học (5 dims)
    norm_delay = min(delay_ms / 200.0, 1.5)
    norm_loss = min(loss_pct / 10.0, 1.5)
    norm_jitter = min(jitter_ms / 50.0, 1.5)
    norm_throughput = min(throughput_mbps / 100.0, 2.0)
    norm_util = min(utilization_pct / 100.0, 1.5)

    raw_features: List[float] = level_vec + class_vec + [
        norm_delay,
        norm_loss,
        norm_jitter,
        norm_throughput,
        norm_util
    ]

    return torch.tensor(raw_features, dtype=torch.float32)
