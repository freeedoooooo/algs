"""
【导读】week-26 练习 · 模块 B（Day 2-周末）· 核心练习：TODO 自己填
先修：week-22 b_ex_transformer.py｜后续：week-27 b_ex_ctc.py
运行：python b_ex_crnn.py
观察：CRNN 识别文字行
"""
import torch, torch.nn as nn
from data_utils import CHARSET, encode

class CRNN(nn.Module):
    def __init__(self, n_chars):
        super().__init__()
        # TODO 1: CNN：几层 Conv+Pool，把 H 压到 1，通道作特征维
        self.cnn = None
        # TODO 2: BiLSTM：feat → hidden，双向
        self.rnn = None
        # TODO 3: 输出层 hidden → n_chars+1（+blank）
        self.fc = None
    def forward(self, x):
        # TODO 4: x(B,1,H,W) → CNN → (B,T,feat) → BiLSTM → (B,T,n+1)
        raise NotImplementedError

if __name__ == '__main__':
    # TODO 5: 造 batch 跑前向，检查输出 (B,T,n+1)，T 是序列长度
    # TODO 6: 接 week-27 的 CTC loss 训练
    raise NotImplementedError
