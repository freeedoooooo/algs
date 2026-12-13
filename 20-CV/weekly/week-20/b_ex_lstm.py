"""
【导读】week-20 练习 · 模块 B（Day 2-周末）· 核心练习：TODO 自己填
先修：week-19 b_ex_rnn.py｜后续：week-21 b_ex_attention.py
运行：python b_ex_lstm.py
观察：LSTM 在长序列上优于 RNN
"""
import torch, torch.nn as nn

class LSTMCellManual(nn.Module):
    """手动实现一步 LSTM（理解门控，公式查 d2l，不手推）。"""
    def __init__(self, in_dim, hid_dim):
        super().__init__()
        # TODO 1: 定义四个线性层（f/i/o/g）
        raise NotImplementedError
    def forward(self, x_t, state):
        h_prev, c_prev = state
        # TODO 2: f=sigmoid, i=sigmoid, o=sigmoid, g=tanh
        # TODO 3: c = f*c_prev + i*g ; h = o*tanh(c)
        raise NotImplementedError
        return h, c

class SeqClassifier(nn.Module):
    def __init__(self, in_dim, hid_dim, n_cls):
        super().__init__()
        # TODO 4: nn.LSTM + 取最后状态接分类层
        raise NotImplementedError

if __name__ == '__main__':
    # TODO 5: 长序列任务，对比 RNN(week-19) 与 LSTM 准确率
    raise NotImplementedError
