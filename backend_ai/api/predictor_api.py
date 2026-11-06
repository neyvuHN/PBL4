"""
FastAPI Microservice: Predictor API
Cung cấp REST Endpoint dự báo phân bổ 6 lớp QoS bằng mô hình RNN-BLSTM
"""

from fastapi import FastAPI
from backend_ai.ai.predictor import predictor_instance

app = FastAPI(title="PBL4 - QoS Prediction Microservice", version="2.0.0")


@app.get("/api/predict_qos")
def predict_qos():
    """
    Endpoint trả về dự đoán lưu lượng của 6 lớp QoS (Mbps)
    sử dụng mô hình deep learning RNN-BLSTM đã huấn luyện.
    """
    result = predictor_instance.predict_qos_classes()
    return result


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "has_blstm_checkpoint": predictor_instance.has_blstm_weights,
        "has_lstm_checkpoint": predictor_instance.has_lstm_weights,
        "device": str(predictor_instance.device)
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
