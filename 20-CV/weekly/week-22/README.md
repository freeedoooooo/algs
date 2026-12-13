# 第 22 周 · Transformer 与 ViT（P3 · Transformer 与 P3 收官）

> **阶段**：P3 · Transformer 与 P3 收官　|　**参考投入**：10-15h　|　**前置**：第 21 周（懂 Attention）
> **本周产出**：看懂 Transformer 结构，理解 ViT 把图当序列，能读 CRNN 结构图

---

## 本周定位
P3 收官。Transformer 用自注意力和位置编码替代 RNN，成为主流架构。计划要求：懂原理、能读结构图，不必深入每个数学细节。

> 🔗 **本周 bad case 回看锚点（1h）**：看 CRNN 的"CNN+RNN+CTC"结构图能说出每部分作用吗？再加 SVTR（Transformer 识别器）你知道区别吗？这是 P3 的验收点。

## 本周目标
理解 Transformer 自注意力/位置编码/多头，了解 ViT，读懂 CRNN 结构。

## 动手顺序表
| 1 | `a_vit_patch_viz.py` | 模块 A · Day 1 | 脚手架：图像切 patch 可视化 |
| 2 | `b_ex_transformer.py` | 模块 B · Day 2-周末 | 练习：TODO 多头注意力/读 CRNN |
| — | `data_utils.py` | 共享 | 脚手架：可视化 |

## 逐日安排
| 天 | 时长 | 任务 |
|---|---|---|
| Day 1 | 1.5h | 自注意力 vs RNN：为什么能并行 |
| Day 2 | 1.5h | 位置编码：attention 本身无顺序 |
| Day 3 | 1.5h | 多头注意力 + 前馈层 |
| Day 4 | 1.5h | ViT：图像切 patch 当序列 |
| Day 5 | 1h | 读 CRNN/SVTR 结构图 |
| 周末 | 4-6h | 小实验 + P3 验收 + bad case 回看 |

## 学什么 & 怎么学
### 模块 A · 自注意力与位置编码（Day 1-2）
**概念**：自注意力 = Q/K/V 都来自同一序列，让每个位置与其他所有位置交互。Transformer 去掉 RNN，可并行。但注意力本身无顺序概念 → 加位置编码注入顺序信息。
**产出**：理解为什么需要位置编码。
### 模块 B · 多头 + ViT + P3 验收（Day 3-周末）
**概念**：多头注意力 = 多组 Q/K/V 并行，学不同关系。ViT 把图切成 patch，展平成序列喂 Transformer。CRNN = CNN+RNN+CTC；SVTR 用 Transformer 替代 RNN。
**产出**：读懂 CRNN 结构图，P3 验收。

## 本周资源清单
| 用途 | 链接 |
|---|---|
| The Illustrated Transformer | https://jalammar.github.io/illustrated-transformer/ |
| ViT 论文 | https://arxiv.org/abs/2010.11929 |
| d2l Transformer | https://zh.d2l.ai/chapter_attention-mechanisms/transformer.html |
| CRNN 论文 | https://arxiv.org/abs/1507.05717 |

## 验收清单（周末打勾）
- [ ] 自注意力 vs RNN 并行性说得出
- [ ] 位置编码作用讲得清
- [ ] 多头注意力理解
- [ ] ViT 把图当序列理解
- [ ] 读懂 CRNN 三段结构
- [ ] P3 验收 + bad case 回看

## 常见坑 & 卡住怎么办
- 自注意力 Q/K/V 同源（同一序列）
- 没有位置编码 Transformer 不知道顺序
- 多头是不同子空间学不同关系
- ViT Patch 大小影响序列长度与计算
- 不必手推 Transformer 全部数学，懂结构即可

## 进度日志（本周日填）
```
第 22 周（日期 ____）｜阶段 P3 · Transformer 与 P3 收官
· 本周跑通了什么：____________________（一定要有能运行的东西）
· 肉眼看到了什么：____________________
· 卡在哪、怎么解决的：________________
· 下周第一件事：____________
```
