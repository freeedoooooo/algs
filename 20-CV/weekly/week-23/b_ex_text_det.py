"""
【导读】week-23 练习 · 模块 B（Day 2-周末）· 核心练习：TODO 自己填
先修：week-17 b_ex_text_seg.py｜后续：week-24 b_ex_dbnet.py
运行：python b_ex_text_det.py
观察：文字四边形框可视化
"""
import numpy as np, cv2
from data_utils import det_postprocess

def quad_from_offsets(score_map, geo_map, thresh=0.5):
    """EAST 风格：从分数图+偏移图还原四边形框。"""
    # TODO 1: score_map > thresh 的像素作候选
    # TODO 2: 连通域 + 每区域根据 geo_map 回归四点
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 3: 跑 PaddleOCR 检测拿结果，画四边形框到 output/
    # TODO 4: 对密集/倾斜文字图测试，统计漏检/框歪
    raise NotImplementedError
