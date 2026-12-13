# -*- coding: utf-8 -*-
"""从真实 MNIST 训练 softmax 回归，导出可视化数据 + 生成自包含 HTML。
运行：D:/miniforge3/envs/paddle-cpu/python.exe weekly-notes/mnist-viz/build_viz.py
数据真相源：weekly/week-03/data_utils.py 的 load_mnist（本地 data/MNIST）。
产出：weekly-notes/mnist-viz/index.html（自包含，离线可开，无外部依赖）。
"""
import os, sys, json, math
import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
W03 = os.path.join(ROOT, 'weekly', 'week-03')
sys.path.insert(0, W03)
from data_utils import load_mnist

N_TRAIN = 6000      # 训练样本数
EPOCHS = 8          # 轮数
LR = 0.5
BATCH = 128
SNAP_EPOCHS = {0, 1, 2, 4, 7}   # 记录权重模板的轮次

def softmax(a):
    m = a.max(axis=1, keepdims=True)
    e = np.exp(a - m)
    return e / e.sum(axis=1, keepdims=True)

def main():
    Xtr, ytr, Xte, yte = load_mnist()
    rng = np.random.default_rng(42)
    idx = rng.choice(len(Xtr), N_TRAIN, replace=False)
    X, y = Xtr[idx], ytr[idx]
    n, D = X.shape
    Y = np.eye(10)[y]
    W = rng.normal(0, 0.01, (D, 10)).astype(np.float32)
    b = np.zeros(10, np.float32)

    hist = []               # 每轮 train loss / train acc / test acc
    wsnap = {}              # 权重模板快照（每列 reshape 28×28）
    model_snap = {}         # 每轮 W/b 拷贝，训练后挑一张有代表性的图重放概率演化

    for ep in range(EPOCHS):
        P = softmax(X @ W + b)
        loss = -np.log(np.maximum(P[np.arange(n), y], 1e-12)).mean()
        acc = (P.argmax(1) == y).mean()
        te_acc = (softmax(Xte @ W + b).argmax(1) == yte).mean()
        hist.append({'ep': ep, 'loss': round(float(loss), 4),
                     'train': round(float(acc), 4), 'test': round(float(te_acc), 4)})
        model_snap[ep] = (W.copy(), b.copy())   # 每轮深拷贝，供挑图后重放
        if ep in SNAP_EPOCHS:
            # 必须 .copy()：reshape 是视图，不拷贝则所有快照都指向最终 W（曾导致滑轮次无变化）
            wsnap[ep] = W.reshape(28, 28, 10).transpose(2, 0, 1).copy()  # (10,28,28)

        for s in range(0, n, BATCH):
            xb, yb = X[s:s+BATCH], Y[s:s+BATCH]
            pb = softmax(xb @ W + b)
            dz = (pb - yb) / len(xb)
            dW = xb.T @ dz
            db = dz.sum(0)
            W -= LR * dW
            b -= LR * db

    # 最终混淆矩阵
    Pt = softmax(Xte @ W + b)
    pred = Pt.argmax(1)
    cm = np.zeros((10, 10), int)
    for t, p in zip(yte, pred):
        cm[t, p] += 1

    # 挑一张"有过程"的测试图：轮0预测错、末轮预测对、轮0正确类概率在 0.05~0.4
    # （避免选到一轮就 0.99 的简单图，否则概率演化看不出变化）
    W0, b0 = model_snap[0]
    p0_all = softmax(Xte @ W0 + b0)
    p_last_all = Pt
    prob_track = []
    pick = None
    for i in range(len(Xte)):
        c = int(yte[i])
        p0c = p0_all[i, c]
        if p0_all[i].argmax() != c and p_last_all[i].argmax() == c and 0.05 < p0c < 0.5:
            pick = i
            break
    if pick is None:   # 兜底：找轮0概率最低但最终对的
        for i in range(len(Xte)):
            c = int(yte[i])
            if p_last_all[i].argmax() == c and (pick is None or p0_all[i, c] < p0_all[pick, yte[pick]]):
                pick = i
    for ep in range(EPOCHS):
        Wk, bk = model_snap[ep]
        prob_track.append([round(float(v), 4) for v in softmax(Xte[pick:pick+1] @ Wk + bk)[0]])
    print('picked test idx', pick, 'label', int(yte[pick]),
          'p0', round(float(p0_all[pick, yte[pick]]), 3),
          'plast', round(float(p_last_all[pick, yte[pick]]), 3))

    # 测试样本图（每类挑一张预测对的）
    samples = []
    for c in range(10):
        cand = np.where((yte == c) & (pred == c))[0]
        i = cand[0] if len(cand) else np.where(yte == c)[0][0]
        samples.append({'label': int(c), 'pix': [round(float(v), 3) for v in Xte[i]]})

    # 权重模板：归一化到 0-255（每列独立拉伸，便于看清轮廓）
    def norm_img(img):
        lo, hi = img.min(), img.max()
        if hi - lo < 1e-8:
            return [0] * 784
        z = (img - lo) / (hi - lo)
        return [int(round(v * 255)) for v in z.ravel()]

    tmpl = {str(ep): [norm_img(wsnap[ep][c]) for c in range(10)] for ep in SNAP_EPOCHS}

    data = {
        'meta': {'n_train': N_TRAIN, 'epochs': EPOCHS, 'lr': LR,
                 'test_acc': hist[-1]['test']},
        'hist': hist,
        'templates': tmpl,
        'template_epochs': sorted(SNAP_EPOCHS),
        'samples': samples,
        'prob_track': prob_track,
        'pick_label': int(yte[pick]),
        'pick_pix': [round(float(v), 3) for v in Xte[pick]],   # 被跟踪那张图本身
        'confusion': cm.tolist(),
    }
    here = os.path.dirname(__file__)
    with open(os.path.join(here, 'viz_data.json'), 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False)
    print('test acc %.4f  loss %.4f->%.4f' % (hist[-1]['test'], hist[0]['loss'], hist[-1]['loss']))
    print('data bytes', os.path.getsize(os.path.join(here, 'viz_data.json')))
    return data

if __name__ == '__main__':
    main()
