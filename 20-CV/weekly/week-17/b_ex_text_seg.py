"""
【导读】week-17 练习 · 模块 B（Day 2-周末）· 核心练习：TODO 自己填
先修：week-16 b_ex_unet.py｜后续：week-18 b_ex_seg_project.py
运行：python b_ex_text_seg.py
观察：文字区域概率图 + 提取的文本行框
"""
import torch, numpy as np, cv2
from week16_bridge import UNet  # 或复制 week-16 的 U-Net

def prob_to_boxes(prob, thresh=0.5, min_area=20):
    # TODO 1: prob 阈值化 → uint8 二值图
    # TODO 2: cv2.connectedComponents 找连通域，过滤小区域，返回外接框
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 3: 用 U-Net 在文本行数据上训练，输出概率图
    # TODO 4: prob_to_boxes 提框，与 GT 比 IoU/召回
    # TODO 5: 对反光/模糊样本，可视化概率图是否碎裂
    raise NotImplementedError
