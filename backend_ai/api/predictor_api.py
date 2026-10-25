from fastapi import FastAPI
import torch

app = FastAPI()

@app.get("/api/predict_qos")
def predict_qos():
    # Model inference integration here
    preds = [5.0, 10.0, 25.0, 5.0, 2.0, 8.0]
    return {
        "qos1": preds[0],
        "qos2": preds[1],
        "qos3": preds[2],
        "qos4": preds[3],
        "qos5": preds[4],
        "qos6": preds[5],
        "total_demand": sum(preds)
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
