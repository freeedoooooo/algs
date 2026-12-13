"""
【导读】week-24 练习 · 模块 B（Day 2-周末）· 核心练习：TODO 自己填
先修：week-23 b_ex_text_det.py｜后续：week-25 b_ex_dbnet_finetune.py
运行：python b_ex_dbnet.py
观察：P/T/B̂ 三分支可视化 + 检测框
"""
import torch, torch.nn as nn, numpy as np

def differentiable_binarize(P, T, k=50):
    # TODO 1: B̂ = 1/(1+exp(-k(P-T)))  可导
    raise NotImplementedError

def db_loss(P, T, B_hat, gt_prob, gt_thresh, gt_mask):
    # TODO 2: 概率图 BCE + 二值图近似 BCE + 阈值图 L1（查 DBNet 论文/文档）
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 3: 造 P/T 张量验证 DB 输出接近硬阈值但可导（能 backward）
    # TODO 4: 跑 PaddleOCR DBNet 检测，可视化三分支
    raise NotImplementedError
