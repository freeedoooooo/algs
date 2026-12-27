"""
【导读】week-05 动手 3/3 · 对应 README 模块 D（Day 4-5）· 已补全实现 + 逐行教学注释
先修：b_ex_pytorch_fundamentals.py（MLP 可直接复用）｜后续：week-06 b_ex_classifier.py
运行：python d_ex_train_loop.py（week-05 目录下；首次会下载 FashionMNIST 到 data/）
观察：loss 下降、acc 上升、生成 output/week5_curve.png；先 5000 张跑通再上全量
本周不强求 >90%（那是第6周里程碑）；重点是对照第4周 numpy train()，说清 PyTorch 自动化了哪几步

第5周练习② · DataLoader + PyTorch 训练循环

⚠️ 学习规则：
    1. 【状态】代码已补全（用户 12-27 要求），每个 TODO 的实现都附教学注释解释"为什么这样写"。
       认真学的话：先自己遮住实现写一遍，再对照注释；逐行精讲见 code-walkthrough.html。
    2. 训练循环必须自己写，对照你第4周 numpy 的 train()，理解 PyTorch 如何"自动化"了它。
    3. 卡住超过 2 小时：看 PyTorch "Learn the Basics: Training with PyTorch" + d2l 第4/5章。
    4. 目标：FashionMNIST 上跑通，看到 loss 下降、acc 上升。
       （本周不强求 >90%，那是第6周的里程碑。）

参考：https://pytorch.org/tutorials/beginner/basics/optimization_tutorial.html
"""
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

from data_utils import load_fashion_mnist, plot_curves

X_train, y_train, X_test, y_test = load_fashion_mnist(flatten=True)
N_TRAIN_USE = 60000                  # 首次跑通可临时改成 5000，确认 loss 下降后再改回 60000


# TODO 1: 定义一个 MLP（可直接复用练习①的 MLP，这里重写一份也行）
class MLP(nn.Module):
    def __init__(self, n_in=784, n_hid=128, n_out=10):
        super().__init__()
        self.flatten = nn.Flatten()
        # TODO 1.1: 定义 fc1 = nn.Linear(n_in, n_hid)，激活 ReLU，fc2 = nn.Linear(n_hid, n_out)
        # 这里输入已被 load_fashion_mnist(flatten=True) 展平成 (N,784)，Flatten 是恒等映射；
        # 保留它是为了和练习①一样，能直接吃 (B,1,28,28) 的原始图像
        self.fc1 = nn.Linear(n_in, n_hid)
        self.relu = nn.ReLU()
        self.fc2 = nn.Linear(n_hid, n_out)

    def forward(self, x):
        # TODO 1.2: flatten → fc1 → relu → fc2，返回 logits (B,10)
        # 与 week-04 的 forward 逐行对应：Z1=X@W1+b1 → A1=relu(Z1) → Z2=A1@W2+b2
        x = self.flatten(x)
        x = self.relu(self.fc1(x))
        return self.fc2(x)                # logits，不套 softmax


# TODO 2: 把 numpy 数据包装成 TensorDataset + DataLoader
# TensorDataset 按第 0 维一一对齐 (X, y)；DataLoader 自动切片、打乱、拼 batch
# y_train 是 int64 整数类别标签，CrossEntropyLoss 直接吃它，不需要 one-hot
train_ds = TensorDataset(torch.from_numpy(X_train[:N_TRAIN_USE]), torch.from_numpy(y_train[:N_TRAIN_USE]))
train_loader = DataLoader(train_ds, batch_size=128, shuffle=True)


def train_one_epoch(model, loader, loss_fn, optimizer, device):
    """训练一个 epoch。返回 (平均 loss, 准确率)。"""
    model.train()
    total_loss, n_correct, n = 0.0, 0, 0
    for xb, yb in loader:
        # TODO 3a: xb/yb 送 device；前向得到 logits（= week-04 的 forward(Xb)）
        xb, yb = xb.to(device), yb.to(device)
        logits = model(xb)
        # TODO 3b: 算 loss = loss_fn(logits, yb)
        # nn.CrossEntropyLoss 内部 = log_softmax + 取正确类 + 取负 + 平均；别自己套 softmax
        loss = loss_fn(logits, yb)
        # TODO 3c: optimizer.zero_grad() → loss.backward() → optimizer.step()
        # PyTorch 默认梯度累加，忘写 zero_grad() 会把上一批的梯度混进来（本周最高频 bug）
        optimizer.zero_grad()
        loss.backward()                   # = week-04 手写 backward() 推 7 个梯度，但自动
        optimizer.step()                  # = week-04 的 W -= lr*dW，按 .grad 更新所有参数
        # TODO 3d: 累计 loss 和 正确预测数（logits.argmax(1) == yb）
        # 末批可能不足 batch_size，按实际样本数加权比按 batch 数平均更准
        bs = yb.size(0)
        total_loss += loss.item() * bs
        n_correct += (logits.argmax(1) == yb).sum().item()
        n += bs
    return total_loss / max(n, 1), n_correct / max(n, 1)


@torch.no_grad()
def evaluate(model, X, y, loss_fn, device, batch_size=256):
    """在给定数据上算 (loss, 准确率)。"""
    model.eval()
    # TODO 4: 用 TensorDataset+DataLoader 或直接矩阵运算逐 batch 算
    #   累计 loss 与正确数，最后返回平均。注意用 model.eval() + no_grad 关掉 dropout/batchnorm 统计
    # 评估不打乱顺序；@torch.no_grad() 关掉计算图，省显存和计算
    eval_ds = TensorDataset(torch.from_numpy(X), torch.from_numpy(y))
    eval_loader = DataLoader(eval_ds, batch_size=batch_size, shuffle=False)
    total_loss, n_correct, n = 0.0, 0, 0
    for xb, yb in eval_loader:
        xb, yb = xb.to(device), yb.to(device)
        logits = model(xb)
        loss = loss_fn(logits, yb)
        bs = yb.size(0)
        total_loss += loss.item() * bs
        n_correct += (logits.argmax(1) == yb).sum().item()
        n += bs
    return total_loss / max(n, 1), n_correct / max(n, 1)


if __name__ == '__main__':
    device = 'cpu'                      # 本周用 CPU 即可
    model = MLP().to(device)
    loss_fn = nn.CrossEntropyLoss()
    optimizer = torch.optim.SGD(model.parameters(), lr=0.1)

    # 建议先取 5000 张小数据跑通，确认 loss 下降，再上全量 60000
    # 改小数据只需：small_ds = TensorDataset(torch.from_numpy(X_train[:5000]), torch.from_numpy(y_train[:5000]))
    #              train_loader = DataLoader(small_ds, batch_size=128, shuffle=True)
    losses, accs = [], []
    for ep in range(5):
        tr_loss = train_one_epoch(model, train_loader, loss_fn, optimizer, device)
        te_loss, te_acc = evaluate(model, X_test, y_test, loss_fn, device)
        losses.append(tr_loss); accs.append(te_acc)
        print(f'epoch {ep+1}/5  train_loss={tr_loss:.4f}  test_loss={te_loss:.4f}  test_acc={te_acc:.3f}')

    plot_curves(losses, accs, save='output/week5_curve.png')
    print('最终测试集准确率（目标：本周看到明显上升即可，>90% 是第6周里程碑）：', accs[-1] if accs else None)
