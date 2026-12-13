"""
【导读】week-13 练习 · 模块 B-C（Day 2-4）· 核心练习：TODO 自己填
先修：week-13 a_yolo_demo.py｜后续：week-14 b_ex_yolo_custom.py
运行：python b_ex_iou_nms.py
观察：IoU/NMS 与手算一致
"""
import numpy as np

def iou(boxA, boxB):
    """两 bbox 的 IoU。box = (x1,y1,x2,y2)。"""
    # TODO 1: 算交集宽高（注意 max/min 与 clamp 到 0）
    # TODO 2: 交集面积 / 并集面积
    raise NotImplementedError

def nms(boxes, scores, iou_thresh=0.5):
    """非极大值抑制，返回保留框的索引。"""
    # TODO 3: 按 scores 降序排序
    # TODO 4: 取最高分框，删掉与其 IoU>阈值的其余框，重复
    raise NotImplementedError

if __name__ == '__main__':
    a=(0,0,10,10); b=(5,5,15,15)
    print('IoU 应为 25/175≈0.143：', iou(a,b))
    boxes=[(0,0,10,10),(1,1,11,11),(100,100,120,120)]
    print('NMS 保留索引（应保留第0和第2）：', nms(boxes,[0.9,0.8,0.7]))
