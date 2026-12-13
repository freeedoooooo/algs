# 第 28 周 · SVTR 与注意力解码（P4 · 文字识别（下））

> **阶段**：P4 · 文字识别（下）　|　**参考投入**：10-15h　|　**前置**：第 27 周（懂 CTC）、P3 Transformer
> **本周产出**：了解 SVTR 与注意力解码，知道与 CRNN+CTC 的区别

---

## 本周定位
识别最后一站。SVTR 把 ViT 思路用于文字识别（切 patch 当序列），注意力解码是另一种解码方式（不依赖 CTC）。了解即可，不必实现到 SOTA。

> 🔗 **本周 bad case 回看锚点（1h）**：SVTR 全局建模更强，对弯曲/艺术字更稳（了解）。你的规则印刷体 bad case 用 CRNN 通常够，不必盲目追 SOTA（护栏：够用即可）。

## 本周目标
了解 SVTR 结构与注意力解码，能与 CRNN+CTC 对比。

## 动手顺序表
| 1 | `a_svtr_probe.py` | 模块 A · Day 1 | 脚手架：SVTR 结构探查/论文图对照 |
| 2 | `b_ex_svtr.py` | 模块 B · Day 2-周末 | 练习：TODO 了解性实验 |
| — | `data_utils.py` | 共享 | 脚手架：可视化 |

## 逐日安排
| 天 | 时长 | 任务 |
|---|---|---|
| Day 1 | 1.5h | SVTR：图像切 patch 当序列（回顾 ViT） |
| Day 2 | 1.5h | SVTR 的 mixing block 思路（了解） |
| Day 3 | 1.5h | 注意力解码 vs CTC 解码 |
| Day 4 | 1.5h | PaddleOCR 识别模型切换体验 |
| Day 5 | 1h | CRNN/SVTR 对比测试 |
| 周末 | 4-6h | 识别 bad case 总结 + 回看 |

## 学什么 & 怎么学
### 模块 A · SVTR（Day 1-2）
**概念**：SVTR 把文字行图切成 patch，用类似 ViT 的 Transformer 块（含局部/全局 mixing）建模，直接输出字符序列。全局感受野强，SOTA。
**产出**：了解 SVTR 与 CRNN 区别。
### 模块 B · 注意力解码与对比（Day 3-周末）
**概念**：注意力解码 = 解码时逐步用注意力聚焦特征、生成字符（类似 seq2seq），不依赖 CTC 对齐。CRNN+CTC 简单稳，SVTR 强但重。
**产出**：对比测试，写结论。

## 本周资源清单
| 用途 | 链接 |
|---|---|
| SVTR 论文 | https://arxiv.org/abs/2205.15931 |
| PaddleOCR 识别模型列表 | https://github.com/PaddlePaddle/PaddleOCR/blob/release/2.7/doc/doc_ch/recognition.md |

## 验收清单（周末打勾）
- [ ] SVTR 与 CRNN 区别说得出
- [ ] 注意力解码 vs CTC 理解
- [ ] PaddleOCR 切模型体验
- [ ] 对比测试
- [ ] 识别 bad case 总结

## 常见坑 & 卡住怎么办
- SVTR 是了解级，不必手写到 SOTA
- 规则印刷体 CRNN 通常够，别盲目追新（护栏）
- 注意力解码训练/推理更复杂
- SVTR 对弯曲/艺术字更强但更重
- 按任务够用即可，别自我感动

## 进度日志（本周日填）
```
第 28 周（日期 ____）｜阶段 P4 · 文字识别（下）
· 本周跑通了什么：____________________（一定要有能运行的东西）
· 肉眼看到了什么：____________________
· 卡在哪、怎么解决的：________________
· 下周第一件事：____________
```
