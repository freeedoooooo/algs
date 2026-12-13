"""week-22 共享脚手架 · Transformer 与 ViT（数据加载/画图/保存，非学习重点，可直接改）。"""
import os, numpy as np, torch
from torch.utils.data import DataLoader, TensorDataset

def plot_curves(train, val, save='output/curve.png', labels=('train','val')):
    import matplotlib.pyplot as plt
    os.makedirs(os.path.dirname(save) or '.', exist_ok=True)
    plt.figure(figsize=(8,4))
    plt.plot(train, label=labels[0]); plt.plot(val, label=labels[1])
    plt.xlabel('epoch'); plt.legend(); plt.savefig(save); print('曲线已存', save)

def save_best(model, path='output/best.pt'):
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    torch.save(model.state_dict(), path)

def load_best(model, path='output/best.pt'):
    model.load_state_dict(torch.load(path, weights_only=True)); return model

def num_params(model):
    return sum(p.numel() for p in model.parameters())

# 具体数据集加载按本周 README 模块 A 的说明补充（torchvision.datasets / 自定义 Dataset）
