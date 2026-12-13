"""
【导读】week-16 练习 · 模块 B-C（Day 2-周末）· 核心练习：TODO 自己填
先修：week-15 b_ex_map_eval.py｜后续：week-17 b_ex_text_seg.py
运行：python b_ex_unet.py
观察：分割 IoU + 掩码可视化
"""
import torch, torch.nn as nn
from data_utils import get_seg_loader, plot_mask

class UNet(nn.Module):
    def __init__(self, in_ch=3, out_ch=1):
        super().__init__()
        # TODO 1: 编码器 3 层（Conv+ReLU+Pool），通道逐层翻倍
        # TODO 2: 瓶颈
        # TODO 3: 解码器 3 层（上采样+Conv），通道减半
        raise NotImplementedError
    def forward(self, x):
        # TODO 4: 编码保存浅层 → 瓶颈 → 解码时 concat 对应浅层 → 输出
        raise NotImplementedError

def dice_loss(pred, target):
    # TODO 5: Dice = 2|交|/(|pred|+|target|)，loss=1-Dice
    raise NotImplementedError

if __name__ == '__main__':
    loader = get_seg_loader()
    device='cuda' if torch.cuda.is_available() else 'cpu'
    # TODO 6: 训练 + 分割 IoU + plot_mask 可视化
    raise NotImplementedError
