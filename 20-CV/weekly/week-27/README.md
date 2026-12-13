# 第 27 周 · CTC Loss 理解（P4 · 文字识别（中）⭐最难）

> **阶段**：P4 · 文字识别（中）⭐最难　|　**参考投入**：10-15h　|　**前置**：第 26 周（懂 CRNN 三段）
> **本周产出**：能回答"长度不对齐 CTC 怎么算损失"，看懂 Distill 可视化

---

## 本周定位
CTC 是 P4 唯一的高门槛点，但计划明确：有极好的可视化资源（Distill），理解核心问题即可，不用手推前向-后向算法。你要能回答一句话：序列长度不对齐，CTC 怎么算损失。

> 🔗 **本周 bad case 回看锚点（1h）**：连写字、重复字符（"11"、"上海"）为什么识别错？CTC 的 blank 和对齐机制正是为这些设计的——理解 CTC 才能诊断这类错。

## 本周目标
理解 CTC 的对齐问题、blank 机制、贪心解码，跑通 CTCLoss。

## 动手顺序表
| 1 | `a_ctc_viz.py` | 模块 A · Day 1 | 脚手架：CTC 路径可视化（Distill 思想） |
| 2 | `b_ex_ctc.py` | 模块 B · Day 2-周末 | 练习：TODO CTCLoss/贪心解码 |
| — | `data_utils.py` | 共享 | 脚手架：编码/解码 |

## 逐日安排
| 天 | 时长 | 任务 |
|---|---|---|
| Day 1 | 1.5h | 看 Distill CTC 可视化，理解对齐问题 |
| Day 2 | 1.5h | blank 符号与对齐路径 |
| Day 3 | 1.5h | CTC 损失直觉：所有合法路径概率和 |
| Day 4 | 1.5h | 贪心解码：collapse+去 blank |
| Day 5 | 1h | torch.nn.CTCLoss 跑通 |
| 周末 | 4-6h | CRNN+CTC 训练 + bad case 回看 |

## 学什么 & 怎么学
### 模块 A · 对齐问题与 Distill（Day 1）
**概念**：特征序列长 T（如 40 列），文字短（如 "cat" 3 字），不知道哪几列对应哪个字。CTC 允许"多列对应一字 + blank"，自动对齐。
**产出**：看完 Distill，能复述对齐问题。
### 模块 B · blank/路径/解码（Day 2-周末）
**概念**：对齐路径 = 每列选一个字符或 blank。多条路径 collapse 后都得同一文字（如 c-c-a-a-t、c-a-t 都→"cat"）。CTC loss = 所有能 collapse 成目标的路径概率之和的负对数。解码 = 取每列最大概率 → collapse 重复 → 去 blank。
**产出**：CTCLoss 跑通，贪心解码实现。

## 本周资源清单
| 用途 | 链接 |
|---|---|
| Distill CTC 可视化（强烈推荐） | https://distill.pub/2017/ctc/ |
| PyTorch CTCLoss | https://pytorch.org/docs/stable/generated/torch.nn.CTCLoss.html |
| CRNN+CTC 实践 | https://github.com/PaddlePaddle/PaddleOCR |

## 验收清单（周末打勾）
- [ ] 对齐问题说得出（长度不等）
- [ ] blank 作用理解
- [ ] CTC loss 直觉（路径概率和）
- [ ] 贪心解码实现
- [ ] CTCLoss 跑通
- [ ] 能回答"CTC 怎么算损失"

## 常见坑 & 卡住怎么办
- CTC 不需字符级位置标注，这是它的价值
- blank 既表空白又分隔重复字符
- CTC loss 对所有合法路径求和（用动态规划高效算，不用你手推）
- 输入 T 要足够长（≥ 2×文字长度）
- 贪心解码是近似，beam search 更好但更复杂

## 进度日志（本周日填）
```
第 27 周（日期 ____）｜阶段 P4 · 文字识别（中）⭐最难
· 本周跑通了什么：____________________（一定要有能运行的东西）
· 肉眼看到了什么：____________________
· 卡在哪、怎么解决的：________________
· 下周第一件事：____________
```
