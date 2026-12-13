"""
【导读】week-11 练习 · 模块 B-C（Day 2-4）· 核心练习：TODO 自己填
先修：week-10 b_ex_eval.py｜后续：week-12 b_ex_transfer_project.py
运行：python b_ex_transfer.py
观察：特征提取 / 微调两种模式的准确率对比
"""
import torch, torch.nn as nn
from torchvision import models
from data_utils import get_small_dataset

def build_feature_extractor(num_classes):
    # TODO 1: 加载预训练 resnet18(weights=DEFAULT)，冻结所有参数
    model = None
    # TODO 2: 把 fc 换成 num_classes 的新 Linear
    return model

def build_finetune(num_classes, unfreeze_last_block=True):
    model = models.resnet18(weights=models.ResNet18_Weights.DEFAULT)
    # TODO 3: 先冻结全部，再解冻 layer4（最后一块）
    # TODO 4: 换 fc，且优化器只传 requires_grad=True 的参数
    return model

if __name__ == '__main__':
    train_ld, test_ld, n_cls = get_small_dataset()
    device='cuda' if torch.cuda.is_available() else 'cpu'
    # TODO 5: 分别用特征提取 / 微调训练，对比准确率
    #   微调 lr 用 1e-4 量级（比从零小 10-100 倍）
    raise NotImplementedError
