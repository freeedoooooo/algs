"""
【导读】week-33 练习 · 模块 B（Day 2-周末）· 核心练习：TODO 自己填
先修：week-32 b_ex_onnx.py｜后续：week-34 b_ex_api.py
运行：python b_ex_tensorrt.py
观察：FP16/INT8 精度-速度对比（无 GPU 学概念+读文档）
"""
from data_utils import load_onnx, calib_data, eval_precision_speed

def build_engine(onnx_path, precision='fp16'):
    # TODO 1: 按 precision (fp32/fp16/int8) 构建 TensorRT engine
    #   int8 需要 calib_data 做校准
    raise NotImplementedError

def benchmark_precision(engine, test_data):
    # TODO 2: 精度（vs FP32 基线）+ 速度（延迟/吞吐）
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 3: 三种精度各跑一遍，出精度-速度对比表与结论
    raise NotImplementedError
