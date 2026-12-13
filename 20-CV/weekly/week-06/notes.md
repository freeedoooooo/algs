# 第 6 周笔记（P1-B 下 · 完整 pipeline + 里程碑）

> 📄 **派生练习视图**：[`weekly-notes/week-06/index.html`](../../weekly-notes/week-06/index.html) —— 由本 MD 派生的完整网页版，含过拟合曲线交互（可拖 train/val gap）、dropout 机制演示、train/val/test 分工、state_dict 保存加载，离线可开。
> **本 MD 是真相源**：所有知识点以这里为准；网页是派生视图，内容变更后按 `weekly-notes/README.md` 规则重新生成，不手工双份维护。
>
> ⚠️ **数字口径**：曲线/罚分等会随演示变的数字由派生视图 JS 实时算出，**不在这里固化**。个人实测准确率留占位，学到时回填。

## 本周定位（把循环 hardening 成生产 pipeline）

第 5 周你跑通了"能训练"的循环。本周把它加固成生产可用：加 dropout/权重衰减防过拟合、用 GPU 加速、把模型存下来复用、用 train/val/test 三套数据严谨评估。**这就是 P1 通关验收里"独立搭 PyTorch 训练 pipeline"的样子。**

> 🔗 **bad case 回看锚点（1h）**：PaddleOCR 在你"域外数据"上翻车，往往因为它训在通用数据上、没在你这份数据上微调/正则化。本周的 dropout/weight_decay/评估拆分，正是"让模型适配我的数据、不过拟合训练集"的工具。

## 一句话总结本周

给第 5 周的 MLP 加正则化、GPU、模型保存与严谨评估，达成 FashionMNIST 测试集 >90% 的里程碑。

## 正则化一：Dropout

- **做法**：训练时随机把一部分神经元输出置 0（`nn.Dropout(p)`，p 常 0.2-0.5），测试时关闭。
- **为什么有效**：强迫网络不依赖某几条特定路径 → 等效于训练一堆子网络取平均（模型集成），泛化更好。
- **放哪**：隐藏层激活之后（`relu → drop → fc2`）。
- **关键**：`model.train()` 开 dropout、`model.eval()` 关 dropout。忘了切 eval，测试时还在丢神经元，准确率会掉。
- **易错**：加 dropout 后 train acc 掉到很低是**正常**的（训练时网络被削弱）；看 val/test 才有意义。

## 正则化二：权重衰减 weight_decay（= 第 4 周见过的 L2）

- **做法**：优化器加 `torch.optim.SGD(..., weight_decay=1e-4)`。
- **本质**：在损失里加 `λ·‖W‖²`（L2 正则），惩罚大权重，让决策边界更平滑。这就是**第 4 周在损失里见过的 L2 正则**，只是框架帮你加在优化器里。
- **两种正则的区别**：dropout 随机"断路径"；weight_decay 压制"权重别太大"。两者都是"不让模型太自信地记住训练集"。

## train / val / test 三套数据（严谨评估）

| 数据集 | 用途 | 是否在梯度里 |
|---|---|---|
| train | 更新参数 | 是 |
| val | 选超参（lr/dropout）、早停、挑最佳模型 | 否 |
| test | **只在最后报一次**真实泛化能力 | 否 |

> ⚠️ **铁律**：test 集只能最后看一次。平时调参看 val——用 test 调参 = 用测试集作弊，报出来的准确率是虚的。

**曲线怎么读**（本周要能解释）：
- train loss 持续降、val loss 先降后平/回升 = **过拟合信号** → 加 dropout/weight_decay
- train/val 都高 = **欠拟合** → 模型容量或训练不够
- 准确率 plateau 上不去 → 可能学习率太小

## GPU：`to(device)`

```python
device = 'cuda' if torch.cuda.is_available() else 'cpu'
model = model.to(device)
xb, yb = xb.to(device), yb.to(device)   # 最容易漏这一步
```
- 模型和**每个 batch 的数据**都要 `.to(device)`，漏一个就报 "expected device cuda but got cpu"。
- 无 GPU 完全 OK：`batch_size=64`、隐藏层 128、10 epoch 也能到 90% 左右。

## 模型保存 / 加载（state_dict）

```python
torch.save(model.state_dict(), 'output/best_model.pt')   # 存
model.load_state_dict(torch.load('output/best_model.pt')) # 载入（需先建同结构 model）
```
- `state_dict` 存的是**参数值**，不是网络结构——载入时要先实例化同结构的模型。
- 用法：训练时若 val_acc 创新高就存"最佳模型"，训练结束后载入它在 test 上报一次。避免用最后一个（可能已过拟合）epoch。

## 里程碑：FashionMNIST >90%

配置参考：隐藏层 128/256 + dropout 0.2 + weight_decay 1e-4 + 10-20 epoch。冲不动就：隐藏层加到 256、lr 试 0.05/0.2、epoch 加到 20、确认数据真的 ÷255 了。

**消融对照（强烈建议）**：把 dropout/weight_decay 去掉重跑一次，看 val 曲线是不是更早变差——亲手看到正则化的效果，比看书十遍管用。

## 卡住的点 & 解决

- 测试准确率比验证低很多 → 你可能用 test 调过参（作弊）。test 只看最后 1 次。
- GPU device 报错 → 模型和数据都要 `.to(device)`，最常见漏 `xb, yb`。
- 载入 size mismatch → 载入时模型结构必须和保存时完全一致。
- 卡在 88% 上不去 → 隐藏层 256 / epoch 20 / lr 0.2 / 确认 ÷255。
- 卡住 >2h → d2l 第 4 章 + PyTorch saving/loading 文档。

## bad case 回看（微调/正则为何对域数据有用）

- 预训练/正则之所以对真实域数据有用：通用数据训出的模型带领域偏差，正则抑制它死记通用数据的噪声，微调让它适配你的分布。
- 对应你的反光/模糊 bad case：若在**你这份数据**上重训 + 加正则 + 数据增强，泛化会更稳。
- （个人回看留待回填：________）

## 通向 week-07（P1-C CNN 原理）

本周的 MLP 把图像展平成 784 维向量，丢了空间结构。下周学 CNN：用卷积核保留空间结构、权值共享大幅省参数——这是解决"图大参数多"的正解，也是 OCR 的地基。

## 进度日志（学到时回填，勿提前编造）

```
第 6 周（日期 ____）｜阶段 P1-B（下 · 里程碑）
· 本周跑通了什么：____________________（完整 pipeline + 模型保存）
· 测试集准确率：____%（里程碑目标 >90%）
· 加了哪些正则：dropout=____ / weight_decay=____
· 去掉正则后 val 曲线变化：____________（消融对照）
· 曲线我看出了什么（过拟合/欠拟合信号）：____________
· bad case 回看的新理解：____________
· ✅ P1-B 是否通关（能独立搭 PyTorch pipeline 吗）：____________
· 下周（CNN 原理）第一件事：____________
```
