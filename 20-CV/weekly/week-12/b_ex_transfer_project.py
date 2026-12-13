"""
【导读】week-12 练习 · 模块 B-C（Day 2-周末）· P1 毕业项目 · TODO 自己填
先修：week-11 b_ex_transfer.py｜后续：week-13 P2 目标检测
运行：python b_ex_transfer_project.py
观察：完整 pipeline 跑通 + 项目 README + P1 验收表全勾
"""
import torch, torch.nn as nn
from data_utils import get_dataset, split_loaders, plot_curves, save_best, load_best

class Pipeline:
    def __init__(self, model, loss_fn, opt, device):
        self.model, self.loss_fn, self.opt, self.device = model, loss_fn, opt, device
    # TODO 1: train_one_epoch（train 模式，累计 loss/acc）
    def train_one_epoch(self, loader): raise NotImplementedError
    # TODO 2: evaluate（eval 模式 no_grad，返回 loss/acc）
    @torch.no_grad()
    def evaluate(self, loader): raise NotImplementedError

if __name__ == '__main__':
    # TODO 3: 数据（加载→拆分→增强→loaders）
    # TODO 4: 模型（预训练 + 换头）
    # TODO 5: 训练（早停 + 保存最佳）
    # TODO 6: 评估（混淆矩阵 + P/R）
    # TODO 7: 可视化曲线 + 写项目 README（每个技术选择写理由）
    raise NotImplementedError
