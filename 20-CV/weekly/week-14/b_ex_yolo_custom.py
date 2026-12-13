"""
【导读】week-14 练习 · 模块 B-C（Day 2-周末）· 核心练习：TODO 自己填
先修：week-13 b_ex_iou_nms.py｜后续：week-15 b_ex_map_eval.py
运行：python b_ex_yolo_custom.py
观察：训练 mAP 上升 + 推理结果图
"""
from ultralytics import YOLO
from data_utils import check_dataset

def train_yolo(data_yaml, epochs=50, imgsz=640):
    # TODO 1: 检查数据集格式（图/标签一一对应，坐标在 0-1）
    check_dataset(data_yaml)
    # TODO 2: 加载预训练 yolov8n，model.train(...)
    model = None
    raise NotImplementedError
    return model

def inference(model, img_path, conf=0.25):
    # TODO 3: model.predict，返回框数/类别/置信度，画结果存 output/
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 4: 训练 → model.val() 看 mAP → 对几张图推理
    raise NotImplementedError
