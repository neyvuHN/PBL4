"""
API Routes: Telemetry, Status & Manual Override Endpoints
Cung cấp RESTful APIs phục vụ SDN Controller và Web Dashboard Frontend Next.js.
"""

import asyncio
from fastapi import APIRouter
from typing import Dict, Any, List
from backend_ai.schemas import (
    TelemetryData,
    ControlRequest,
    NetworkStatusResponse,
    PredictionResponse,
    MarlStatusResponse,
    MarlEvaluateRequest
)
from backend_ai.ai.predictor import predictor_instance
from backend_ai.decision.policy import policy_engine
from backend_ai.marl.orchestrator import marl_orchestrator
from controller.monitor import ControllerMonitor
from controller.flow_manager import FlowManager

router = APIRouter(prefix="/api/network", tags=["Network Telemetry & Control"])

monitor_instance = ControllerMonitor()
flow_manager_instance = FlowManager()

# Bộ nhớ tạm in-memory theo dõi trạng thái hệ thống
system_state = {
    "status": "online",
    "current_bandwidth": 0.0,
    "predicted_bandwidth": 0.0,
    "latency_ms": 10.0,
    "packet_loss": 0.0,
    "active_path": "PATH_A",
    "mode": "AUTO_MARL",
    "surge_active": False,
    "history": [0.0] * 5,
    "marl_class": "Efficient",
    "marl_action": "A1"
}


async def ryu_polling_loop():
    """Vòng lặp tự động đọc chỉ số từ Ryu Controller (cổng 8080) và cập nhật system_state."""
    log_counter = 0
    while True:
        try:
            telemetry = await asyncio.to_thread(monitor_instance.get_network_telemetry)
            if telemetry.get("is_connected"):
                bw = telemetry.get("max_bandwidth_mbps", 0.0)
                system_state["status"] = "online"
                system_state["current_bandwidth"] = bw

                system_state["history"].append(bw)
                if len(system_state["history"]) > 20:
                    system_state["history"].pop(0)

                predicted = predictor_instance.predict(system_state["history"])
                system_state["predicted_bandwidth"] = predicted

                # Tính latency, packet loss và jitter dựa trên băng thông thật
                calc_delay = round(10.0 + (bw / 100.0) ** 2 * 40.0, 1)
                calc_loss = round((bw - 85.0) * 0.1, 2) if bw > 85 else 0.0
                calc_jitter = round(max((bw / 100.0) * 15.0, 3.0), 1)
                calc_util = round(min((bw / 50.0) * 100.0, 150.0), 1)

                system_state["latency_ms"] = calc_delay
                system_state["packet_loss"] = calc_loss

                # VẬN HÀNH BỘ ĐIỀU PHỐI MARL (Agent 1 + Agent 2)
                if system_state["mode"] in ("AUTO_MARL", "AUTO_AI"):
                    marl_res = marl_orchestrator.process_telemetry(
                        delay_ms=calc_delay,
                        loss_pct=calc_loss,
                        jitter_ms=calc_jitter,
                        throughput_mbps=bw,
                        utilization_pct=calc_util
                    )
                    system_state["active_path"] = marl_orchestrator.current_path
                    system_state["marl_class"] = marl_res["agent_1"]["congestion_class"]
                    system_state["marl_action"] = marl_res["agent_2"]["action_name"]

                log_counter += 1
                if log_counter % 5 == 0:  # In log thông số mỗi 1 giây (5 x 0.2s)
                    sw_cnt = telemetry.get("active_switches", 0)
                    m_cls = system_state.get("marl_class", "N/A")
                    m_act = system_state.get("marl_action", "N/A")
                    print(
                        f"[Backend MARL] BW: {bw:.1f}M | Delay: {calc_delay}ms | "
                        f"Class: {m_cls} | Action: {m_act} | Path: {system_state['active_path']} | Switches: {sw_cnt}",
                        flush=True
                    )
            else:
                log_counter += 1
                if log_counter % 10 == 0:  # In cảnh báo chưa kết nối Ryu mỗi 2 giây
                    print("[Backend Telemetry] Warning: Ryu Controller (http://localhost:8080) not connected yet.", flush=True)
        except Exception as e:
            print(f"[Backend Telemetry Error] {e}", flush=True)
        await asyncio.sleep(0.2)



@router.get("/status", response_model=NetworkStatusResponse)
def get_network_status():
    """Lấy thông tin trạng thái toàn bộ mạng hiện tại."""
    return NetworkStatusResponse(
        status=system_state["status"],
        current_bandwidth=system_state["current_bandwidth"],
        predicted_bandwidth=system_state["predicted_bandwidth"],
        latency_ms=system_state["latency_ms"],
        packet_loss=system_state["packet_loss"],
        active_path=system_state["active_path"],
        mode=system_state["mode"],
        surge_active=system_state["surge_active"]
    )


@router.post("/telemetry")
def receive_telemetry(telemetry: TelemetryData):
    """Tiếp nhận dữ liệu đo đạc telemetry từ Controller hoặc Client."""
    system_state["current_bandwidth"] = telemetry.bandwidth_mbps
    system_state["latency_ms"] = telemetry.latency_ms
    system_state["packet_loss"] = telemetry.packet_loss
    system_state["active_path"] = telemetry.active_path

    # Cập nhật chuỗi lịch sử để đưa vào AI Predictor
    system_state["history"].append(telemetry.bandwidth_mbps)
    if len(system_state["history"]) > 20:
        system_state["history"].pop(0)

    # Chạy AI Predictor
    predicted = predictor_instance.predict(system_state["history"])
    system_state["predicted_bandwidth"] = predicted

    # Đánh giá Policy nếu đang ở chế độ AUTO_AI
    action, decision_meta = "NONE", {}
    if system_state["mode"] == "AUTO_AI":
        action, decision_meta = policy_engine.evaluate(
            current_bw=telemetry.bandwidth_mbps,
            predicted_bw=predicted,
            current_path=system_state["active_path"]
        )
        if action == "REROUTE" and system_state["active_path"] != "BACKUP":
            system_state["active_path"] = "BACKUP"
            flow_manager_instance.reroute_path(dpid="1", target_port=3)
        elif action == "RESTORE" and system_state["active_path"] != "PRIMARY":
            system_state["active_path"] = "PRIMARY"
            flow_manager_instance.reroute_path(dpid="1", target_port=2)

    return {
        "success": True,
        "current_bandwidth": telemetry.bandwidth_mbps,
        "predicted_bandwidth": predicted,
        "decision": action,
        "decision_details": decision_meta
    }


@router.post("/control")
def control_network(req: ControlRequest):
    """Tiếp nhận lệnh điều khiển thủ công từ Web NOC (Manual Override / Bật Tắt Surge / Đổi Chế Độ)."""
    if req.mode is not None:
        system_state["mode"] = req.mode

    if req.action == "TOGGLE_SURGE":
        system_state["surge_active"] = bool(req.value)

    if req.action == "REROUTE":
        system_state["active_path"] = "BACKUP"
        flow_manager_instance.reroute_path(dpid="1", target_port=3)
    elif req.action == "RESTORE":
        system_state["active_path"] = "PRIMARY"
        flow_manager_instance.reroute_path(dpid="1", target_port=2)

    return {
        "success": True,
        "action": req.action,
        "mode": system_state["mode"],
        "active_path": system_state["active_path"],
        "surge_active": system_state["surge_active"],
        "message": f"Hành động điều khiển [{req.action or 'UPDATE_MODE'}] đã được tiếp nhận thành công."
    }


@router.get("/marl/status", response_model=MarlStatusResponse)
def get_marl_status():
    """Lấy thông tin trạng thái hoạt động của bộ điều phối MARL (Agent 1 + Agent 2)."""
    status_info = marl_orchestrator.get_status()
    last = status_info.get("last_decision", {}) or {}

    agent_1 = last.get("agent_1", {}) if isinstance(last, dict) else {}
    agent_2 = last.get("agent_2", {}) if isinstance(last, dict) else {}
    reward_info = last.get("reward", {}) if isinstance(last, dict) else {}

    if isinstance(reward_info, dict):
        reward_val = float(reward_info.get("total", 11.0))
        qos_tier = str(reward_info.get("qos_tier", "High QoS"))
        reward_details = reward_info
    else:
        reward_val = float(reward_info) if reward_info is not None else 11.0
        qos_tier = "High QoS"
        reward_details = None

    c_class = agent_1.get("congestion_class", last.get("congestion_class", "Efficient"))
    c_level = agent_1.get("congestion_level", last.get("congestion_level", "LOW"))
    a_id = agent_2.get("action_id", last.get("last_action_id", 0))
    a_name = agent_2.get("action_name", last.get("last_action_name", "A1"))
    a_desc = agent_2.get("description", last.get("last_action_desc", "Maintain bandwidth, keep current path"))

    return MarlStatusResponse(
        orchestrator_mode=status_info.get("orchestrator_mode", "PAPER_GUIDED"),
        total_decisions=status_info.get("total_decisions", 0),
        active_path=status_info.get("current_path", "PATH_A"),
        meter_rate_mbps=float(status_info.get("meter_rate_mbps", 20.0)),
        congestion_class=c_class,
        congestion_level=c_level,
        last_action_id=a_id,
        last_action_name=a_name,
        last_action_desc=a_desc,
        reward=reward_val,
        qos_tier=qos_tier,
        reward_details=reward_details
    )



@router.post("/marl/evaluate")
def evaluate_marl(req: MarlEvaluateRequest):
    """
    Thực hiện đánh giá thủ công hoặc kiểm thử phản xạ MARL với các tham số truyền vào:
    (delay_ms, loss_pct, jitter_ms, throughput_mbps, utilization_pct)
    """
    delay = req.delay_ms if req.delay_ms is not None else system_state["latency_ms"]
    loss = req.loss_pct if req.loss_pct is not None else system_state["packet_loss"]
    jitter = req.jitter_ms if req.jitter_ms is not None else 10.0
    throughput = req.throughput_mbps if req.throughput_mbps is not None else system_state["current_bandwidth"]
    util = req.utilization_pct if req.utilization_pct is not None else min((throughput / 50.0) * 100.0, 150.0)

    result = marl_orchestrator.process_telemetry(
        delay_ms=delay,
        loss_pct=loss,
        jitter_ms=jitter,
        throughput_mbps=throughput,
        utilization_pct=util
    )

    # Đồng bộ sang system_state
    system_state["active_path"] = marl_orchestrator.current_path
    system_state["marl_class"] = result["agent_1"]["congestion_class"]
    system_state["marl_action"] = result["agent_2"]["action_name"]

    return {
        "success": True,
        "evaluation": result
    }


@router.post("/marl/mode")
def set_marl_mode(mode: str):
    """
    Chuyển đổi chế độ hoạt động của MARL Orchestrator:
    - PAPER_GUIDED: Chế độ demo tối ưu theo tham số bài báo (Khuyên dùng)
    - TRAINING: Chế độ khám phá epsilon-greedy phục vụ huấn luyện
    - EVAL_MODEL: Chế độ suy luận thuần túy bằng mạng nơ-ron DQN
    """
    success = marl_orchestrator.set_mode(mode)
    if success:
        return {"success": True, "current_mode": marl_orchestrator.mode}
    return {"success": False, "error": f"Invalid mode '{mode}'. Choose from: PAPER_GUIDED, TRAINING, EVAL_MODEL"}

