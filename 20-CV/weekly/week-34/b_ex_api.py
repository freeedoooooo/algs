"""
【导读】week-34 练习 · 模块 B（Day 2-周末）· 核心练习：TODO 自己填
先修：week-33 b_ex_tensorrt.py｜后续：week-35 b_ex_docker.py
运行：uvicorn b_ex_api:app --reload
观察：POST /ocr 返回识别结果，/health 正常
"""
from fastapi import FastAPI, File, UploadFile, HTTPException
from data_utils import ModelSingleton, preprocess, postprocess

app = FastAPI(title="OCR Service")
model = None  # TODO 1: 启动时单例加载模型

@app.get("/health")
def health():
    # TODO 2: 返回服务健康状态
    raise NotImplementedError

@app.post("/ocr")
async def ocr(file: UploadFile = File(...)):
    # TODO 3: 读图 → 尺寸检查 → 推理（线程池）→ 后处理 → 返回
    #   CPU 密集推理放线程池，别阻塞事件循环
    raise NotImplementedError

if __name__ == '__main__':
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
