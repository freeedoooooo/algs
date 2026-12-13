"""
【导读】week-32 练习 · 模块 B（Day 2-周末）· 核心练习：TODO 自己填
先修：week-31 b_ex_finetune_data.py｜后续：week-33 b_ex_tensorrt.py
运行：python b_ex_onnx.py
观察：ONNXRuntime 推理结果与原模型一致 + benchmark
"""
import numpy as np, onnxruntime as ort
from data_utils import preprocess, postprocess, load_images

def run_onnx(model_path, images):
    # TODO 1: sess = ort.InferenceSession(model_path)
    # TODO 2: 预处理 → 推理 → 后处理
    raise NotImplementedError

def compare_precision(onnx_out, paddle_out):
    # TODO 3: 逐样本对比输出差异（max/mean abs error）
    raise NotImplementedError

def benchmark(sess, dummy_input, n=100):
    # TODO 4: 测延迟/吞吐
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 5: 导出 ONNX → 推理 → 精度对比 → benchmark 报告
    raise NotImplementedError
