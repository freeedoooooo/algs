# 第 5 周笔记（P1-B 上 · PyTorch 入门）

> 📄 **派生练习视图**：[`weekly-html/week-05.html`](../../weekly-html/week-05.html) —— 由本 MD 派生的完整网页版，含 autograd 计算图交互、numpy↔PyTorch 组件对照、训练循环五步演示、Tensor shape 演示，离线可开。
> 🎬 **矩阵方块图代码理解页**：[`./code-walkthrough.html`](./code-walkthrough.html) —— 与 week-04 同款，逐行读懂 `b_ex_pytorch_fundamentals.py` 与 `d_ex_train_loop.py`：左侧完整源码、右侧 Word 审阅式批注（含"为什么"教学区），方块数值由同款公式现算，点格子看计算来源。
> **本 MD 是真相源**：所有知识点以这里为准；网页是派生视图，内容变更后按 `weekly-html/README.md` 规则重新生成，不手工双份维护。
>
> ⚠️ **数字口径**：本 MD 只写公式、规律与组件对应关系；会随演示变的梯度数字由派生视图 JS 实时算出，**不在这里固化**。个人实测数据留占位，学到时回填。

## 本周定位（从手写切换到框架）

第 4 周你用 numpy 手写了前向和反向。本周切换到 PyTorch，目标不是"又学一个工具"，而是**印证你第 4 周的理解**：PyTorch 的每一步都对应你手写过的东西。

> 🔗 **bad case 回看锚点（1h）**：把 PaddleOCR 当成"训练好的模型"，理解它的**输入预处理 / 输出后处理**。回想 P0 跑 PaddleOCR 时图片进模型前做了什么（归一化、resize、转 tensor）？本周 DataLoader 里的 `ToTensor()/÷255` 正是那个预处理步骤——这是"别人训好的模型"和"自己训模型"之间最重要的桥。

## 一句话总结本周

用 PyTorch 的张量 / 自动求导 / nn.Module / DataLoader 搭一个 MLP 跑通 FashionMNIST 训练循环，并能讲清"每个组件对应我第 4 周手写的哪一步"。

## 核心：autograd = 你手写的 backward()

PyTorch 在你做运算时**偷偷建一张计算图**，`backward()` 沿图自动链式求导。这就是你第 4 周手写的那一套，框架替你算。

标量例子（`f(x)=x²`，x=3 处导数应为 6）：
```python
x = torch.tensor(3.0, requires_grad=True)
y = x ** 2          # 建图：y 依赖 x
y.backward()        # 沿图反向，自动算 dy/dx
print(x.grad)       # 6.0（= 2x）
```
向量例子 `z = sum(w*a) + b`：`dz/dw = a`、`dz/da = w`。**动手验证**：改 a/w 的值，打印的梯度应跟着变。

三个名词的关系：
- `requires_grad=True`：给 tensor 装上"记账本"，碰它的运算都被记进计算图
- `backward()`：从 loss 出发沿图反向、逐站套链式法则（= 你第 4 周的 `backward()`）
- `.grad`：算出来的梯度存在这里（= 你第 4 周的 `dW1/dW2/db1/db2`）

> **⚠️ 常见坑**：对非标量调用 `backward()` 会报错——loss 必须是单个数字。标量例子别忘了 `requires_grad=True`。

## 组件对照表（本周验收核心）

| 第 4 周 numpy（你手写） | 第 5 周 PyTorch（框架自动化） |
|---|---|
| `relu()` / `softmax()` | `nn.ReLU()`；softmax 含在 `nn.CrossEntropyLoss` 里 |
| `X@W + b` | `nn.Linear(in, out)` |
| `forward()` 四步 | `model(xb)`（nn.Module 的 forward） |
| `backward()` 推 7 个梯度 | `loss.backward()`（autograd 自动） |
| `W -= lr*dW` | `optimizer.step()`（先 `optimizer.zero_grad()` 清旧梯度） |
| minibatch 切片 + 打乱 | `DataLoader(dataset, batch_size, shuffle=True)` |
| `one_hot(y)` | `nn.CrossEntropyLoss` 直接吃整数标签，不用 one-hot |
| 全量 loss 记录 | 每 batch 累计 loss / 正确数 |

**能逐行讲清这张表 = 本周真懂。** 反过来问自己：`loss.backward()` 替我做了第 4 周哪几行？答案是 `dZ2/dW2/dA1/dZ1/dW1/db` 那一整段。

## nn.Module 搭 MLP（练习① Part2）

```python
class MLP(nn.Module):
    def __init__(self):
        super().__init__()
        self.net = nn.Sequential(
            nn.Flatten(),        # (B,1,28,28) → (B,784)
            nn.Linear(784,128), nn.ReLU(),
            nn.Linear(128,10),
        )
    def forward(self, x):
        return self.net(x)       # (B,10) logits，注意没 softmax
```
- `nn.Linear(in,out)` 内部就是 `y = x @ W.T + b`，对应你手写的 `X@W+b`（PyTorch 的 W 存成 `(out,in)`，所以转置）。
- `nn.Flatten()` 把图像拉成向量，连接"图像输入"和"全连接层"。
- 前向输出是 **logits**（未归一分数），不要自己套 softmax——`CrossEntropyLoss` 内部含 softmax+交叉熵，直接吃 logits 和整数标签。
- **参数量自检**：`sum(p.numel() for p in model.parameters())` 应等于 `784*128+128 + 128*10+10`，和第 4 周 numpy 版对得上。

## 训练循环（练习②）

标准五步（在 `train_one_epoch` 里）：
1. **送设备**：`xb, yb = xb.to(device), yb.to(device)`
2. **前向**：`logits = model(xb)`
3. **算 loss**：`loss = loss_fn(logits, yb)`
4. **反向+更新**：`optimizer.zero_grad()` → `loss.backward()` → `optimizer.step()`
5. **累计**：`n_correct += (logits.argmax(1)==yb).sum()`

评估用 `@torch.no_grad()` + `model.eval()`：关掉梯度记录和 dropout/BN 的统计行为。

> **铁律**：忘了 `optimizer.zero_grad()` 会导致梯度累加、乱更新——这是本周最高频的 bug。

## 图像思维（P0 护栏第 2 条）

图像是 `H×W×C` 的张量，**别用 Pandas 表格思维**：
- 灰度图 28×28 → `(28,28)`；彩色 → `(28,28,3)`；一个 batch → `(B,1,28,28)`
- 全连接前必须展平成 `(B,784)`（`nn.Flatten()` 干这事）
- FashionMNIST 像素是 0-255，`ToTensor()` 会缩放到 0-1（= 手动 `/255`）

## 卡住的点 & 解决

- "`element 0 does not require grad`" → tensor 没设 `requires_grad=True`，或用了 `.data` 切断计算图。
- shape 对不上 `(B,1,28,28)` vs `(B,784)` → 模型第一层加 `nn.Flatten()`。
- `CrossEntropyLoss` 报错 → 它要 `logits:(B,10)` + `label:(B,)` 整数类别，不是 one-hot；别自己套 softmax。
- 卡住 >2h → PyTorch 官方 "Training with PyTorch" + d2l 第 5 章。

## bad case 回看（输入预处理这座桥）

- PaddleOCR 推理前对图片做 resize + 归一化 + 转张量；本周 DataLoader 的 `ToTensor()`（含 ÷255）就是同一类操作。
- 若你的 bad case 是尺寸异常 / 未归一化 / 通道顺序错（BGR vs RGB）导致的，根因可能在预处理而非模型——这是"会调 OCR"要建立的诊断视角。
- （个人回看留待回填：________）

## 通向 week-06

本周跑通了"能训练"的循环。下周把它 hardening 成生产 pipeline：加 dropout/weight_decay 防过拟合、`to(device)` 上 GPU、state_dict 保存/加载、train/val/test 严谨拆分，冲 FashionMNIST >90%。

## 进度日志（学到时回填，勿提前编造）

```
第 5 周（日期 ____）｜阶段 P1-B（上）
· 本周跑通了什么：____________________（PyTorch MLP 训练 FashionMNIST）
· 最终测试集准确率：____%（本周看到上升即可）
· autograd 我能讲清"替代了第4周哪段"吗：能 / 还有 ____ 处模糊
· 肉眼看到了什么：____________________（loss 下降 / acc 上升曲线）
· bad case 回看的新理解（输入预处理）：____________
· 卡在哪、怎么解决的：________________
· 下周（正则/GPU/保存 + 里程碑）第一件事：____________
```
