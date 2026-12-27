"""
【导读】week-04 动手 1/1（P1-A 毕业作品）· 一个文件贯穿模块 A-D · 已补全实现 + 逐行教学注释
TODO 对照：1-3 初始化/激活/前向=模块 B（Day 2）｜4 交叉熵=模块 B/C｜5 backward=模块 C（Day 3，⭐最难）
          6 训练循环=模块 D（Day 4）｜7 评估=周末达标
先修：week-03 两个练习（softmax+交叉熵梯度结论这里复用）｜后续：week-05 b_ex_pytorch_fundamentals.py
运行：python b_ex_mlp_mnist.py（week-04 目录下；首次会下载 MNIST 到 data/）
观察：测试集准确率 ≥95%、生成 output/mlp_curve.png；达标后对着 backward() 逐行讲清（验收核心）

第4周练习（P1-A 毕业作品）· 纯 numpy 手写 2 层神经网络训练 MNIST

【状态】代码已补全（用户 12-14 要求），每个 TODO 的实现都附教学注释解释"为什么这样写"。
        认真学的话：先自己遮住实现写一遍，再对照注释；backward() 能逐行讲清仍是验收核心。
        逐行精讲见 notes.md「反向传播逐行精讲」一节，README 模块 C 有精简版答案。

结构：784 → 128(隐藏层, ReLU) → 10(输出层, softmax)，交叉熵损失。
参考：d2l 第4章 https://zh.d2l.ai/chapter_multilayer-perceptrons/index.html
"""
import numpy as np
import os

# ===== 数据与工具（boilerplate，已替你写好，不是本周学习重点）=====
def load_mnist(data_root=None):
    """加载 MNIST。默认指向项目根 data/（绝对路径，与当前工作目录无关），
    避免在不同周目录下执行时重复下载到各自的 ./data。"""
    if data_root is None:
        # 本文件在 <项目根>/weekly/week-04/，上两级就是项目根
        data_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', 'data'))
    from torchvision import datasets, transforms
    tf = transforms.Compose([transforms.ToTensor()])
    tr = datasets.MNIST(root=data_root, train=True, download=True, transform=tf)
    te = datasets.MNIST(root=data_root, train=False, download=True, transform=tf)
    Xtr = tr.data.numpy().reshape(-1, 784).astype('float32') / 255.0
    ytr = tr.targets.numpy()
    Xte = te.data.numpy().reshape(-1, 784).astype('float32') / 255.0
    yte = te.targets.numpy()
    return Xtr, ytr, Xte, yte

def one_hot(y, num_cls=10):
    oh = np.zeros((len(y), num_cls)); oh[np.arange(len(y)), y] = 1; return oh

def plot_curves(losses, accs, save='output/mlp_curve.png'):
    import os
    import matplotlib.pyplot as plt
    os.makedirs(os.path.dirname(save) or '.', exist_ok=True)
    fig, a1 = plt.subplots(figsize=(8, 4))
    a1.plot(losses, color='tab:red', label='loss'); a1.set_xlabel('epoch')
    a1.set_ylabel('loss', color='tab:red')
    a2 = a1.twinx(); a2.plot(accs, color='tab:blue', label='acc')
    a2.set_ylabel('accuracy', color='tab:blue')
    plt.savefig(save); print(f'曲线已存 {save}')

# ===== 超参 =====
N_IN, N_HID, N_OUT = 784, 128, 10     # 隐藏层太小(如32)可能不够，可试 256
LR = 0.1
np.random.seed(0)


# ---- TODO 1: 初始化参数（He 初始化，配 ReLU）----
# He = 何恺明(Kaiming He, 2015《Delving Deep into Rectifiers》)，也叫 Kaiming/MSRA 初始化；
#   sqrt(2/fan_in) 是乘在 randn 上的标准差倍数：1/√fan_in 抵消 fan_in 项相加的 √fan_in 放大，
#   √2 补偿 ReLU 砍掉的一半方差（tanh/sigmoid 用 1/fan_in 的 Xavier）。b=0 只做平移，对称性由随机 W 打破；
#   本周记住结论即可：合理量级内换初始化也能收敛，但 W 全 0 学不动、不缩放 randn*1.0 会爆炸。
W1 = np.random.randn(N_IN, N_HID) * np.sqrt(2.0 / N_IN)    # (784,128)
b1 = np.zeros((1, N_HID))                                  # (1,128)
W2 = np.random.randn(N_HID, N_OUT) * np.sqrt(2.0 / N_HID)  # (128,10)
b2 = np.zeros((1, N_OUT))                                  # (1,10)


# ---- TODO 2: 激活函数 ----
def relu(z):
    """ReLU = max(0, z)。逐元素，负数归零、正数原样通过。
    它给网络带来非线性：没有它，两层线性会塌成 x@(W1@W2) 单层。"""
    return np.maximum(0, z)

def softmax(z):
    """数值稳定：先减每行最大值再 exp，然后除以每行和。
    减最大值不改变结果（分子分母同除一个常数），但避免 exp(大数) 溢出为 inf。
    axis=-1 表示对每行（每个样本的 10 个类别）做归一化。"""
    z_shift = z - z.max(axis=1, keepdims=True)
    e = np.exp(z_shift)
    return e / e.sum(axis=1, keepdims=True)


# ---- TODO 3: 前向传播 ----
def forward(X):
    """
    Z1 = X @ W1 + b1      (N,128)   ← b1 是 (1,128)，靠 numpy 广播加到每一行
    A1 = relu(Z1)         (N,128)
    Z2 = A1 @ W2 + b2     (N,10)
    A2 = softmax(Z2)      (N,10)   每行是类别概率（和为 1）
    返回 Z1, A1, Z2, A2 —— 反向传播要用到这些中间量，所以必须都返回，不能只返回 A2。
    """
    Z1 = X @ W1 + b1
    A1 = relu(Z1)
    Z2 = A1 @ W2 + b2
    A2 = softmax(Z2)
    return Z1, A1, Z2, A2


# ---- TODO 4: 交叉熵损失 ----
def cross_entropy(probs, Y_oh):
    """= -sum(Y_oh * log(probs + 1e-12)) / N。
    Y_oh 是 one-hot：每行只有正确类那格是 1，相乘后等于挑出正确类的概率取 −log。
    加 1e-12 防止 log(0) 得 inf；除 N 是对样本数取平均。"""
    return -np.sum(Y_oh * np.log(probs + 1e-12)) / len(probs)


# ---- TODO 5: 反向传播 ⭐本周最难、最值钱 ----
def backward(X, Y_oh, Z1, A1, Z2, A2):
    """
    逐层往回算梯度，用链式法则。核心直觉（3Blue1Brown 的"愿望"）：
      dZ2 是输出层"希望每个类分数怎么变"，dZ1 是隐藏层"希望每个特征怎么变"。
      softmax+交叉熵的精妙之处：dZ2 = A2 - Y_oh，概率减真值，干净得惊人。
    """
    N = len(X)
    # ① 输出层梯度：softmax+交叉熵的组合结论。
    #    正确类：A2−1 < 0（希望升高）；错误类：A2−0 > 0（希望压低）。
    #    除 N 是因为 loss 除了 N，梯度要对应平均。
    dZ2 = (A2 - Y_oh) / N                          # (N,10)
    # ② W2 的梯度：谁的激活贡献了这个错误？用 A1 的转置乘回去。
    #    (128,N) @ (N,10) = (128,10)，正好匹配 W2 的形状。
    dW2 = A1.T @ dZ2                               # (128,10)
    # ③ b2 的梯度：偏置对每个样本都一样，把 batch 维度求和合并。
    db2 = dZ2.sum(axis=0, keepdims=True)           # (1,10)
    # ④ 把责任传回隐藏层：按 W2 的权重分配回去（注意用 W2.T 转置对齐维度）。
    dA1 = dZ2 @ W2.T                               # (N,128)
    # ⑤ 乘 ReLU 的导数闸门：Z1>0 处导数是 1（放行），Z1<=0 处是 0（截断）。
    #    这一步就是"被 ReLU 关掉的神经元不背锅"。
    dZ1 = dA1 * (Z1 > 0)                           # (N,128)
    # ⑥⑦ 同 ②③：输入 X 的转置乘 dZ1 得 W1 梯度；偏置按 batch 求和。
    dW1 = X.T @ dZ1                                # (784,128)
    db1 = dZ1.sum(axis=0, keepdims=True)           # (1,128)
    return dW1, db1, dW2, db2


# ---- TODO 6: 训练循环（minibatch）----
def train(X, y, epochs=5, batch_size=128, lr=LR):
    global W1, b1, W2, b2
    Y_oh = one_hot(y); N = len(X)
    losses, accs = [], []
    for ep in range(epochs):
        # 6a. 每个 epoch 打乱顺序，避免 batch 组成固定带来的偏差
        idx = np.random.permutation(N)
        # 6b. 按 batch_size 切片：前向 → 反向 → 梯度下降更新
        for start in range(0, N, batch_size):
            bidx = idx[start:start + batch_size]
            Xb, Yb = X[bidx], Y_oh[bidx]
            Z1, A1, Z2, A2 = forward(Xb)           # 前向：留下中间量给反向
            dW1, db1, dW2, db2 = backward(Xb, Yb, Z1, A1, Z2, A2)
            # 沿负梯度方向更新（梯度指向 loss 增大方向，所以要减）
            W1 -= lr * dW1; b1 -= lr * db1
            W2 -= lr * dW2; b2 -= lr * db2
        # 6c. 每轮末在全量数据上评估（不是只看当前 batch），记录曲线
        _, _, _, A2_full = forward(X)
        loss = cross_entropy(A2_full, Y_oh)
        acc = (A2_full.argmax(axis=1) == y).mean()
        losses.append(loss); accs.append(acc)
        print(f'epoch {ep+1}/{epochs}  loss {loss:.4f}  acc {acc:.4f}')
    return losses, accs


# ---- TODO 7: 测试集评估（达标看这里，别只看训练集）----
def evaluate(X, y):
    """返回测试集准确率：forward(X)[3].argmax(axis=1) == y 的比例。
    注意 argmax 只在预测/评估时用，训练全程用的是完整概率分布。"""
    A2 = forward(X)[3]                             # 第 4 个返回量才是 A2
    return (A2.argmax(axis=1) == y).mean()


if __name__ == '__main__':
    Xtr, ytr, Xte, yte = load_mnist()
    # 建议先取 5000 张跑通，确认 loss 下降、acc 上升，再上全量
    losses, accs = train(Xtr[:5000], ytr[:5000], epochs=5)
    print('测试集准确率：', evaluate(Xte, yte))   # 目标 ≥95%
    plot_curves(losses, accs)
    # 达标后：对着 backward() 逐行讲解，写进 notes.md（这是 P1-A 验收核心）
