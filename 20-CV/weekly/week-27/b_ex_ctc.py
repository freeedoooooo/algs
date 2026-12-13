"""
【导读】week-27 练习 · 模块 B（Day 2-周末）· ⭐P4 最难 · TODO 自己填
先修：week-26 b_ex_crnn.py｜后续：week-28 b_ex_svtr.py
运行：python b_ex_ctc.py
观察：CTCLoss 能训练 CRNN，贪心解码出文字
"""
import torch, torch.nn as nn

def greedy_decode(logits, charset, blank=0):
    """logits:(T, n_chars+1) → 字符串。collapse 重复 + 去 blank。"""
    # TODO 1: 每列 argmax
    # TODO 2: collapse 连续相同
    # TODO 3: 去 blank，映射回字符
    raise NotImplementedError

def ctc_train_step(model, batch, ctc_loss, optimizer):
    """batch=(images, targets, input_lengths, target_lengths)"""
    # TODO 4: logits = model(images)  (B,T,C)
    # TODO 5: loss = ctc_loss(logits.log_softmax(2), targets, input_lengths, target_lengths)
    # TODO 6: backward + step
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 7: 造小 batch 验证 CTCLoss 能反向；greedy_decode('c-c-a-a-t')='cat'
    raise NotImplementedError
