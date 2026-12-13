"""
【导读】week-30 练习 · 模块 B（Day 2-周末）· P4 收官 · TODO 自己填
先修：week-29 b_ex_e2e_ocr.py｜后续：week-31 P5 工程化
运行：python b_ex_robust.py
观察：鲁棒性改善对比 + P4 验收
"""
import cv2, numpy as np, albumentations as A
from data_utils import load_badcases, eval_e2e

def preprocess(img):
    # TODO 1: 去噪 + CLAHE 光照均衡 + 二值化（注意别过度）
    raise NotImplementedError

def build_low_quality_aug():
    # TODO 2: albumentations 造模糊/亮度扰动/遮挡/噪声
    raise NotImplementedError

def hard_example_mining(model, data, top_k=100):
    # TODO 3: 找 loss 最高的 top_k 样本
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 4: 预处理对比 + 鲁棒增强训练 + 挖掘重训 + P0 bad case 库系统处理
    # TODO 5: 写 P4 验收报告：能救回的 vs 救不回的，各自归因
    raise NotImplementedError
