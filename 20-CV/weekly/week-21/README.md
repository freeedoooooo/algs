# 第 21 周 · Attention 注意力机制（P3 · 序列建模（下））

> **阶段**：P3 · 序列建模（下）　|　**参考投入**：10-15h　|　**前置**：第 20 周（懂 LSTM 门控）
> **本周产出**：讲清 Attention 的加权求和机制，看懂 Seq2Seq+Attention

---

## 本周定位
Attention 是 Transformer 的核心，也是 OCR 现代识别器（SVTR/注意力解码）的基础。计划要求理解"加权求和"直觉，不必陷入每个数学细节。

> 🔗 **本周 bad case 回看锚点（1h）**：识别一个字时，应该看它周围的上下文而不是整行所有字平均——Attention 让模型按需聚焦，解决长行里"该看哪里"的问题。

## 本周目标
理解 Attention 的 Q/K/V 与加权求和，跑通一个简单注意力 demo。

## 动手顺序表
| 1 | `a_attention_viz.py` | 模块 A · Day 1 | 脚手架：注意力权重热力图 |
| 2 | `b_ex_attention.py` | 模块 B · Day 2-周末 | 练习：TODO 手写注意力加权和 |
| — | `data_utils.py` | 共享 | 脚手架：可视化 |

## 逐日安排
| 天 | 时长 | 任务 |
|---|---|---|
| Day 1 | 1.5h | 为什么需要 Attention：信息瓶颈 |
| Day 2 | 1.5h | Query/Key/Value 的直觉 |
| Day 3 | 1.5h | 加权求和：注意力怎么算 |
| Day 4 | 1.5h | Seq2Seq + Attention |
| Day 5 | 1h | 注意力权重可视化 |
| 周末 | 4-6h | 小实验 + bad case 回看 |

## 学什么 & 怎么学
### 模块 A · 为什么需要 Attention（Day 1）
**概念**：Seq2Seq 把整个输入压成一个固定向量（信息瓶颈），长序列装不下。Attention 让解码每一步都能"回看"输入的所有位置，按需取信息。
**产出**：理解信息瓶颈问题。
### 模块 B · Q/K/V 与加权求和（Day 2-4）
**概念**：Query = 我现在想找什么；Key = 每个输入的标签；Value = 输入内容。用 Q·K 算匹配度 → softmax 得权重 → 对 V 加权求和。
**产出**：手写注意力，画权重热力图。

## 本周资源清单
| 用途 | 链接 |
|---|---|
| The Illustrated Transformer（Attention 部分） | https://jalammar.github.io/illustrated-transformer/ |
| d2l Attention | https://zh.d2l.ai/chapter_attention-mechanisms/index.html |
| Attention is All You Need | https://arxiv.org/abs/1706.03762 |

## 验收清单（周末打勾）
- [ ] 信息瓶颈问题说得出
- [ ] Q/K/V 直觉讲得清
- [ ] 手写加权求和注意力
- [ ] 注意力权重可视化
- [ ] Seq2Seq+Attention 理解
- [ ] bad case 回看

## 常见坑 & 卡住怎么办
- Q/K/V 都是从输入线性变换来的，别当三个不同东西
- softmax 让权重和为 1（归一化）
- 缩放点积注意力除以 sqrt(d) 防 softmax 饱和
- 注意力权重可以可视化，是"可解释"的窗口
- 别陷入数学细节，理解加权求和即可

## 进度日志（本周日填）
```
第 21 周（日期 ____）｜阶段 P3 · 序列建模（下）
· 本周跑通了什么：____________________（一定要有能运行的东西）
· 肉眼看到了什么：____________________
· 卡在哪、怎么解决的：________________
· 下周第一件事：____________
```
