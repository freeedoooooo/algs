# 第 19 周 · RNN 与序列直觉（P3 · 序列建模（上））

> **阶段**：P3 · 序列建模（上）　|　**参考投入**：10-15h　|　**前置**：P2 完成（懂 CNN/检测/分割）
> **本周产出**：讲清 RNN 如何处理的序列、梯度消失是什么

---

## 本周定位
P3 是完整版 OCR 区别于"载具版"的关键章——识别离不开序列建模。文字、语音都是有序数据，全连接/CNN 假设输入固定、无顺序，处理不了变长序列。

> 🔗 **本周 bad case 回看锚点（1h）**：你的 OCR 识别错字里，有没有"顺序错"（字对但次序乱）？序列建模正是保证输出顺序正确的机制——CNN 只看空间，不管先后。

## 本周目标
理解 RNN 的隐藏状态与时间步，跑通 PyTorch RNN 教程，理解梯度消失。

## 动手顺序表
| 1 | `a_rnn_viz.py` | 模块 A · Day 1 | 脚手架：序列数据/时间步可视化 |
| 2 | `b_ex_rnn.py` | 模块 B · Day 2-周末 | 练习：TODO 手写/调用 RNN |
| — | `data_utils.py` | 共享 | 脚手架：序列数据 |

## 逐日安排
| 天 | 时长 | 任务 |
|---|---|---|
| Day 1 | 1.5h | 序列数据长啥样；为什么 CNN/MLP 不够 |
| Day 2 | 1.5h | RNN 隐藏状态 + 时间步展开 |
| Day 3 | 1.5h | 手写简单 RNN 前向 |
| Day 4 | 1.5h | 梯度消失：为什么长序列训不动 |
| Day 5 | 1h | PyTorch nn.RNN 跑通 |
| 周末 | 4-6h | 序列分类/生成小实验 + bad case 回看 |

## 学什么 & 怎么学
### 模块 A · 为什么需要序列（Day 1）
**概念**：序列数据的元素有顺序、长度可变（一句话、一段文字）。MLP/CNN 输入固定、无顺序概念。RNN 逐个时间步处理，隐藏状态 h_t 携带"到目前为止的信息"。
**产出**：看懂序列 batch 的 shape `(batch, seq_len, feature)`。
### 模块 B · RNN 前向与梯度消失（Day 2-4）
**概念**：`h_t = tanh(W_x x_t + W_h h_{t-1} + b)`，隐藏状态是"记忆"。反向传播沿时间展开，长序列里梯度连乘小手矩阵 → 梯度消失，记不住远期信息。
**产出**：手写 RNN 前向，观察长序列梯度消失。

## 本周资源清单
| 用途 | 链接 |
|---|---|
| PyTorch RNN 教程 | https://pytorch.org/tutorials/beginner/nn_tutorial.html |
| 3B1B/PyTorch 序列 | https://pytorch.org/tutorials/intermediate/seq2seq_translation_tutorial.html |
| d2l 循环神经网络 | https://zh.d2l.ai/chapter_recurrent-neural-networks/index.html |

## 验收清单（周末打勾）
- [ ] 序列数据 shape 清楚
- [ ] RNN 隐藏状态/时间步讲得出
- [ ] 手写 RNN 前向
- [ ] 梯度消失原因说得出
- [ ] nn.RNN 跑通
- [ ] bad case 回看（顺序错）

## 常见坑 & 卡住怎么办
- RNN 输入 shape 是 (seq,batch,feature) 或 (batch,seq,feature)，注意 batch_first
- 隐藏状态初始化常被忽略
- 长序列梯度消失是 RNN  inherent 缺陷，LSTM 解决
- 别把"序列长度"当 batch 维
- 输出是每步一个还是最后一个，看任务

## 进度日志（本周日填）
```
第 19 周（日期 ____）｜阶段 P3 · 序列建模（上）
· 本周跑通了什么：____________________（一定要有能运行的东西）
· 肉眼看到了什么：____________________
· 卡在哪、怎么解决的：________________
· 下周第一件事：____________
```
