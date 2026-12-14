# -*- coding: utf-8 -*-
"""2D 点分类 2→12→10 MLP，逐步导出决策边界快照供前端可视化。
运行：D:/miniforge3/envs/paddle-cpu/python.exe topics/05-boundary-2d/build_data.py
产出：topics/05-boundary-2d/viz_data.json（真实训练，HTML 内联成自包含页）。
与 week-04 同构（ReLU+softmax+交叉熵、反向 7 步梯度），输入从 64 降到 2 以便把决策边界画出来。
"""
import os, json
import numpy as np

rng = np.random.default_rng(3)
N_HID, N_OUT, STEPS, LR = 12, 10, 60, 0.5

def relu(z): return np.maximum(0, z)
def softmax(a):
    e = np.exp(a - a.max(1, keepdims=True)); return e / e.sum(1, keepdims=True)
def rnd(a, n=4): return [round(float(v), n) for v in np.asarray(a).ravel()]

def main():
    # 10 类高斯簇，簇心随机散布（非放射状），拒绝采样保证簇间分离
    centers = []
    while len(centers) < N_OUT:
        c = rng.uniform(-0.72, 0.72, 2)
        if all(np.linalg.norm(c - e) > 0.42 for e in centers):
            centers.append(c)
    pts, ys = [], []
    for k, c in enumerate(centers):
        for _ in range(8):
            pts.append(rng.normal(c, 0.07)); ys.append(k)
    X = np.array(pts, np.float32); y = np.array(ys)
    Y = np.eye(N_OUT)[y]

    W1 = rng.normal(0, 1.0, (2, N_HID)).astype(np.float32); b1 = np.zeros((1, N_HID), np.float32)
    W2 = rng.normal(0, 0.5, (N_HID, N_OUT)).astype(np.float32); b2 = np.zeros((1, N_OUT), np.float32)

    frames = []
    for step in range(STEPS):
        z1 = X @ W1 + b1; a1 = relu(z1); z2 = a1 @ W2 + b2; a2 = softmax(z2)
        acc = float((a2.argmax(1) == y).mean())
        loss = float(-np.log(np.maximum(a2[np.arange(len(y)), y], 1e-12)).mean())
        frames.append({'step': step, 'W1': rnd(W1), 'b1': rnd(b1), 'W2': rnd(W2), 'b2': rnd(b2),
                       'acc': round(acc, 4), 'loss': round(loss, 4)})
        dz2 = (a2 - Y) / len(X)
        dw2 = a1.T @ dz2; db2_ = dz2.sum(0, keepdims=True)
        da1 = dz2 @ W2.T; dz1 = da1 * (z1 > 0)
        dw1 = X.T @ dz1; db1_ = dz1.sum(0, keepdims=True)
        W1 -= LR * dw1; b1 -= LR * db1_; W2 -= LR * dw2; b2 -= LR * db2_

    out = {'meta': {'n_in': 2, 'n_hid': N_HID, 'n_out': N_OUT, 'steps': STEPS, 'lr': LR, 'n_pts': len(y)},
           'points': [[round(float(a), 4), round(float(b), 4)] for a, b in X],
           'labels': [int(v) for v in y],
           'frames': frames}
    path = os.path.join(os.path.dirname(__file__), 'viz_data.json')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, separators=(',', ':'))
    print('wrote', path, '| steps', STEPS, '| acc', frames[0]['acc'], '->', frames[-1]['acc'])

if __name__ == '__main__':
    main()
