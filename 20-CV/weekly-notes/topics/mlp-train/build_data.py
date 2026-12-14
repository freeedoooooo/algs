# -*- coding: utf-8 -*-
"""真实 MNIST 训练 64→12→10 MLP，导出聚焦式可视化快照。
运行：D:/miniforge3/envs/paddle-cpu/python.exe weekly-notes/mlp-train-viz/build_data.py
数据真相源：weekly/week-03/data_utils.py 的 load_mnist（本地 data/MNIST）。
产出：weekly-notes/mlp-train-viz/viz_data.json（真实数字，HTML 内联成自包含页）。
叙事：固定一张“开局预测错、训练后预测对”的图，用每轮真实模型重放它的前向/反向。
网络与 week-04 同构：ReLU + softmax + 交叉熵，反向 7 步梯度，仅维度缩小。
"""
import os, sys, json
import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'weekly', 'week-03'))
from data_utils import load_mnist

N_IN, N_HID, N_OUT = 64, 12, 10
N_TRAIN, EPOCHS, LR, BATCH = 8000, 15, 0.5, 128
rng = np.random.default_rng(7)

def relu(z): return np.maximum(0, z)
def softmax(a):
    m = a.max(axis=1, keepdims=True); e = np.exp(a - m)
    return e / e.sum(axis=1, keepdims=True)
def downsample8(X):
    X = X.reshape(-1, 28, 28)
    edges = np.linspace(0, 28, 9).astype(int)
    out = np.empty((len(X), 8, 8), np.float32)
    for i in range(8):
        for j in range(8):
            out[:, i, j] = X[:, edges[i]:edges[i+1], edges[j]:edges[j+1]].mean(axis=(1, 2))
    return out.reshape(-1, 64)
def rnd(a, n=3): return [round(float(v), n) for v in np.asarray(a).ravel()]

def forward(x, W1, b1, W2, b2, Y=None):
    Xb = x[None, :]
    Z1 = Xb @ W1 + b1; A1 = relu(Z1)
    Z2 = A1 @ W2 + b2; A2 = softmax(Z2)
    d = None
    if Y is not None:
        Yb = Y[None, :]; dZ2 = A2 - Yb
        dA1 = dZ2 @ W2.T; dZ1 = dA1 * (Z1 > 0)
        d = {'dZ2': rnd(dZ2[0]), 'dA1': rnd(dA1[0]), 'dZ1': rnd(dZ1[0]),
             'dW2': rnd(A1.T @ dZ2), 'dW1': rnd(Xb.T @ dZ1)}
    return Z1[0], A1[0], Z2[0], A2[0], d

def main():
    Xtr, ytr, Xte, yte = load_mnist()
    X = downsample8(Xtr)[:N_TRAIN]; y = ytr[:N_TRAIN]; Xte8 = downsample8(Xte)
    n = len(X); Y = np.eye(N_OUT)[y]
    W1 = rng.normal(0, np.sqrt(2/N_IN), (N_IN, N_HID)).astype(np.float32); b1 = np.zeros((1, N_HID), np.float32)
    W2 = rng.normal(0, np.sqrt(2/N_HID), (N_HID, N_OUT)).astype(np.float32); b2 = np.zeros((1, N_OUT), np.float32)

    hist, models = [], []
    for ep in range(EPOCHS):
        P = softmax(relu(X @ W1 + b1) @ W2 + b2)
        loss = -np.log(np.maximum(P[np.arange(n), y], 1e-12)).mean()
        acc = (P.argmax(1) == y).mean()
        te_acc = (softmax(relu(Xte8 @ W1 + b1) @ W2 + b2).argmax(1) == yte).mean()
        hist.append({'ep': ep, 'loss': round(float(loss), 4),
                     'train': round(float(acc), 4), 'test': round(float(te_acc), 4)})
        models.append((W1.copy(), b1.copy(), W2.copy(), b2.copy()))
        for s in range(0, n, BATCH):
            xb, yb = X[s:s+BATCH], Y[s:s+BATCH]
            z1 = xb @ W1 + b1; a1 = relu(z1); z2 = a1 @ W2 + b2; a2 = softmax(z2)
            dz2 = (a2 - yb) / len(xb)
            dw2 = a1.T @ dz2; db2_ = dz2.sum(axis=0, keepdims=True)
            da1 = dz2 @ W2.T; dz1 = da1 * (z1 > 0)
            dw1 = xb.T @ dz1; db1_ = dz1.sum(axis=0, keepdims=True)
            W1 -= LR * dw1; b1 -= LR * db1_; W2 -= LR * dw2; b2 -= LR * db2_

    P0 = softmax(relu(X @ models[0][0] + models[0][1]) @ models[0][2] + models[0][3])
    Pf = softmax(relu(X @ W1 + b1) @ W2 + b2)
    cand = np.where((P0.argmax(1) != y) & (Pf.argmax(1) == y))[0]
    pick = int(cand[len(cand)//2]) if len(cand) else int(np.where(Pf.argmax(1) == y)[0][0])
    x_show, y_show, Y_show = X[pick], int(y[pick]), np.eye(N_OUT)[y[pick]]

    frames = []
    for ep, (w1, bb1, w2, bb2) in enumerate(models):
        Z1, A1, Z2, A2, d = forward(x_show, w1, bb1, w2, bb2, Y_show)
        frames.append({'ep': ep, 'sample': rnd(x_show), 'label': y_show,
            'Z1': rnd(Z1), 'A1': rnd(A1), 'Z2': rnd(Z2), 'A2': rnd(A2),
            'dZ2': d['dZ2'], 'dA1': d['dA1'], 'dZ1': d['dZ1'],
            'dW2': d['dW2'], 'dW1': d['dW1'], 'W1': rnd(w1), 'W2': rnd(w2),
            'loss': round(float(-np.log(max(A2[y_show], 1e-12))), 4), 'pred': int(A2.argmax())})

    out = {'meta': {'n_in': N_IN, 'n_hid': N_HID, 'n_out': N_OUT,
                    'epochs': EPOCHS, 'lr': LR, 'batch': BATCH, 'n_train': n,
                    'show_label': y_show, 'initial_pred': frames[0]['pred'], 'final_pred': frames[-1]['pred']},
           'hist': hist, 'frames': frames}
    path = os.path.join(os.path.dirname(__file__), 'viz_data.json')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, separators=(',', ':'))
    print('wrote', path, '| frames', len(frames), '| final test acc', hist[-1]['test'])

if __name__ == '__main__':
    main()
