"""
【导读】week-05 动手 2/3 · Part1=模块 B（Day 2 autograd）、Part2=模块 C（Day 3 nn.Module）· 已补全实现 + 逐行教学注释
先修：a_env_check.py 跑通｜后续：d_ex_train_loop.py（本文件的 MLP 可复用过去）
运行：python b_ex_pytorch_fundamentals.py（week-05 目录下）
观察：x.grad=6.0、dz/dw=a、MLP 输出 shape (4,10)、参数量与第4周 numpy 版对得上
关键对照：autograd 自动做的，就是你第4周手写的 backward()——能指出对应关系才算真懂

第5周练习① · PyTorch 张量 / 自动求导 / nn.Module

⚠️ 学习规则（本周最重要，请遵守）：
    1. 【状态】代码已补全（用户 12-27 要求），每个 TODO 的实现都附教学注释解释"为什么这样写"。
       认真学的话：先自己遮住实现写一遍，再对照注释；逐行精讲见 code-walkthrough.html。
    2. 先跑通 Part1（autograd 自动求梯度），再写 Part2（nn.Module 搭 MLP）。
       top-down：先看到结果，再回头懂原理。
    3. 卡住超过 2 小时：看 PyTorch 官方 "Learn the Basics" + d2l 第5章（深度学习计算）。
    4. 关键对照：你第4周用 numpy 手写了 backward()。本周 autograd 帮你自动做了那一步——
       能讲清"对应哪一步"才算真懂。

参考：PyTorch 官方教程 https://pytorch.org/tutorials/beginner/basics/intro.html
"""
import torch
import torch.nn as nn


# ============ Part 1：Tensor 与自动求导 ============
def demo_autograd_scalar():
    """标量情形：求 f(x)=x^2 在 x=3 处的导数（手算应为 6）。"""
    x = torch.tensor(3.0, requires_grad=True)
    # TODO 1.1: 建计算图 y = x²。只要碰了 requires_grad=True 的 x，PyTorch 就记下"平方"怎么求导
    y = x ** 2
    # TODO 1.2: 沿计算图反向传播；y 是标量（单个数字），所以 backward() 不用传权重
    y.backward()
    # TODO 1.3: 梯度存在叶子张量 x.grad 里，手算 dy/dx = 2x = 6.0
    print('dy/dx at x=3:', x.grad)
    return x.grad


def demo_autograd_vector():
    """向量情形：z = sum(w * a) + b，对 w 和 a 求梯度。"""
    a = torch.randn(4, requires_grad=True)
    w = torch.randn(4, requires_grad=True)
    b = torch.randn(1, requires_grad=True)
    # TODO 1.4: 必须先 .sum() 把向量压成标量才能 backward()；+ b 广播到 4 个位置
    # 逐元素相乘再求和：∂z/∂wᵢ = aᵢ，∂z/∂aᵢ = wᵢ，∂z/∂b = 1
    z = (w * a).sum() + b
    z.backward()
    # 想一想：dz/dw 应该等于 a，dz/da 应该等于 w（打印验证）
    print('dz/dw (=a?):', w.grad)
    print('dz/da (=w?):', a.grad)
    print('dz/db (=1?):', b.grad)
    return w.grad, a.grad


# ============ Part 2：用 nn.Module 搭 MLP ============
class MLP(nn.Module):
    def __init__(self, n_in=784, n_hid=128, n_out=10):
        super().__init__()
        # TODO 2.1: nn.Sequential 按顺序串层；nn.Linear 内部存 W(out,in)，前向做 x @ W.T + b
        # 默认 kaiming_uniform_ 初始化（He 家族），与 week-04 手写的 sqrt(2/fan_in) 同思路
        # 提示：若输入是 (B,1,28,28)，先用 nn.Flatten() 展平成 (B,784)。
        # 可以用 nn.Sequential 一次写完，也可以逐层定义后写在 forward 里。
        self.net = nn.Sequential(
            nn.Flatten(),                # (B,1,28,28) → (B,784)，衔接图像与全连接层
            nn.Linear(n_in, n_hid),      # 对应 week-04 的 Z1 = X @ W1 + b1
            nn.ReLU(),                   # 对应 week-04 的 A1 = relu(Z1)
            nn.Linear(n_hid, n_out),     # 对应 week-04 的 Z2 = A1 @ W2 + b2
        )

    def forward(self, x):
        # TODO 2.2: 把 x 送入 self.net，返回 logits，shape 应为 (B, n_out)
        # 输出是未归一分数 logits，不要自己套 softmax（CrossEntropyLoss 内部含 softmax）
        return self.net(x)


if __name__ == '__main__':
    # ---- Part1 自检 ----
    print('=== Part1: autograd ===')
    demo_autograd_scalar()
    demo_autograd_vector()

    # ---- Part2 自检 ----
    print('=== Part2: nn.Module MLP ===')
    model = MLP()
    xb = torch.randn(4, 1, 28, 28)        # 一个 batch：4 张 1x28x28 图像
    out = model(xb)
    print('输出 shape（应为 (4,10)）:', tuple(out.shape))
    n_params = sum(p.numel() for p in model.parameters())
    print('总参数量:', n_params, '（对比第4周 numpy 的 784*128 + 128*10 + 偏置）')
