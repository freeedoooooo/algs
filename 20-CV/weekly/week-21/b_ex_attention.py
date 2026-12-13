"""
【导读】week-21 练习 · 模块 B（Day 2-周末）· 核心练习：TODO 自己填
先修：week-20 b_ex_lstm.py｜后续：week-22 b_ex_transformer.py
运行：python b_ex_attention.py
观察：注意力权重热力图，输出 = 加权求和
"""
import torch, torch.nn as nn, torch.nn.functional as F

def scaled_dot_attention(Q, K, V):
    """Q:(B,nq,d) K:(B,nk,d) V:(B,nk,dv) → out:(B,nq,dv), weights:(B,nq,nk)"""
    # TODO 1: scores = Q@Kᵀ / sqrt(d)
    # TODO 2: weights = softmax(scores, dim=-1)
    # TODO 3: out = weights @ V
    raise NotImplementedError

class SimpleAttention(nn.Module):
    def __init__(self, dim):
        super().__init__()
        # TODO 4: 定义 Q/K/V 的线性变换
        raise NotImplementedError
    def forward(self, x):
        # TODO 5: 生成 Q/K/V，调用 scaled_dot_attention
        raise NotImplementedError

if __name__ == '__main__':
    # TODO 6: 造序列跑注意力，画权重热力图（a_attention_viz.py）
    raise NotImplementedError
