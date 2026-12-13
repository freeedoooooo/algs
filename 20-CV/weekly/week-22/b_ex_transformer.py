"""
【导读】week-22 练习 · 模块 B（Day 2-周末）· P3 收官 · TODO 自己填
先修：week-21 b_ex_attention.py｜后续：week-23 P4 文字检测
运行：python b_ex_transformer.py
观察：多头注意力 forward + 读懂 CRNN 结构
"""
import torch, torch.nn as nn

class MultiHeadAttention(nn.Module):
    def __init__(self, dim, n_heads):
        super().__init__()
        # TODO 1: 定义 Q/K/V 投影（dim→dim）+ 输出投影
        raise NotImplementedError
    def forward(self, x):
        # TODO 2: 投影 → reshape 成多头 → 每头算注意力 → 拼接 → 输出投影
        raise NotImplementedError

def describe_crnn():
    # TODO 3: 用文字写出 CRNN 三段（CNN/RNN/CTC）各自作用与数据流
    # TODO 4: 对比 SVTR 用 Transformer 替代 RNN 的动机
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 5: 小序列跑多头注意力，检查输出 shape
    raise NotImplementedError
