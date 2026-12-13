"""
【导读】week-19 练习 · 模块 B（Day 2-周末）· 核心练习：TODO 自己填
先修：week-18 P2 项目｜后续：week-20 b_ex_lstm.py
运行：python b_ex_rnn.py
观察：手写 RNN 前向与 nn.RNN 输出对齐
"""
import torch, torch.nn as nn, numpy as np

def rnn_step(x_t, h_prev, Wx, Wh, b):
    # TODO 1: h_t = tanh(x_t@Wx + h_prev@Wh + b)
    raise NotImplementedError

def rnn_forward_seq(X, h0, Wx, Wh, b):
    """X: (seq_len, input_dim) → H: (seq_len, hidden_dim)"""
    # TODO 2: 逐个时间步调用 rnn_step，收集所有 h_t
    raise NotImplementedError

class SimpleRNN(nn.Module):
    def __init__(self, in_dim, hid_dim, out_dim):
        super().__init__()
        # TODO 3: 用 nn.RNN + 输出层
        raise NotImplementedError
    def forward(self, x):
        raise NotImplementedError

if __name__ == '__main__':
    # TODO 4: 验证手写 rnn_forward_seq 与 nn.RNN 在同样权重下输出一致
    # TODO 5: 长序列实验，观察梯度范数随步数衰减（梯度消失）
    raise NotImplementedError
