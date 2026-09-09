"""
Closed-loop Autonomous Management (MAPE-K Coordinator)
Service: OrchestrationEngine
Điều phối toàn bộ chu trình 4 bước: Monitor -> Analyze -> Plan -> Execute dựa trên Knowledge Base.
"""

from typing import Dict, Any
from .state_manager import StateManager
from .allocate_resources import AllocateResourcesUseCase
from .execute_policy import ExecutePolicyUseCase
from ...telemetry.application.collect_telemetry import CollectTelemetryUseCase
from ...prediction.application.predict_traffic import PredictTrafficUseCase


class OrchestrationEngine:
    """Động cơ điều phối tự trị vòng lặp kín MAPE-K."""

    def __init__(
        self,
        state_manager: StateManager,
        collect_use_case: CollectTelemetryUseCase,
        predict_use_case: PredictTrafficUseCase,
        allocate_use_case: AllocateResourcesUseCase,
        execute_use_case: ExecutePolicyUseCase
    ):
        self.state_manager = state_manager
        self.collect_use_case = collect_use_case
        self.predict_use_case = predict_use_case
        self.allocate_use_case = allocate_use_case
        self.execute_use_case = execute_use_case

    def step(self) -> Dict[str, Any]:
        """
        Thực hiện một bước trong chu trình MAPE-K:
        1. [M - Monitor]: Thu thập telemetry mới.
        2. [A - Analyze]: Dự báo lưu lượng T+5s bằng AI.
        3. [P - Plan]: Ra quyết định hành động điều phối.
        4. [E - Execute]: Đẩy luật xuống Data Plane nếu ở chế độ AUTO_AI.
        """
        # 1. MONITOR
        telemetry = self.collect_use_case.execute(window_seconds=1.0)

        # 2. ANALYZE
        prediction = self.predict_use_case.execute(
            history_series=self.state_manager.bandwidth_history,
            horizon_seconds=5
        )
        self.state_manager.predicted_bandwidth = prediction["predicted_bandwidth_mbps"]

        # 3. PLAN
        plan = self.allocate_use_case.execute(self.state_manager.get_state_space())

        # 4. EXECUTE
        if self.state_manager.control_mode == "AUTO_AI" and plan["action"] != "NORMAL":
            success = self.execute_use_case.execute(plan)
            if success:
                self.state_manager.active_path = plan["target_path"]
                self.state_manager.add_log("ORCHESTRATE", plan["reason"])

        return {
            "telemetry": telemetry,
            "prediction": prediction,
            "plan": plan,
            "current_state": self.state_manager.get_state_space()
        }
