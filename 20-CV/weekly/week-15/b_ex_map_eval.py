"""
【导读】week-15 练习 · 模块 B（Day 2-4）· 核心练习：TODO 自己填
先修：week-14 b_ex_yolo_custom.py｜后续：week-16 b_ex_unet.py
运行：python b_ex_map_eval.py
观察：分阈值/分尺度 mAP 输出
"""
from ultralytics import YOLO

def analyze_by_size(model, data_yaml):
    # TODO 1: model.val() 拿 results
    # TODO 2: 打印 mAP@0.5 与 mAP@0.5:0.95
    # TODO 3: 若结果含分尺度指标，指出 small/medium/large 哪个最低
    raise NotImplementedError

def nms_sweep(preds, thresholds=(0.3,0.45,0.6)):
    # TODO 4: 对不同 NMS IoU 阈值重新后处理，比较密集场景框数量与 mAP 变化
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 5: 用 week-14 训好的模型跑分析，写一段诊断结论
    raise NotImplementedError
