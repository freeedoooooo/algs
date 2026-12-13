# 第 10 周 · 数据增强与严谨评估（P1-D · 图像分类实战（下））

> **阶段**：P1-D · 图像分类实战（下）　|　**参考投入**：10-15h　|　**前置**：第 9 周（会搭 ResNet、懂 BN 与残差）
> **本周产出**：能独立看混淆矩阵/P-R 诊断模型，数据增强后泛化提升

---

## 本周定位
P1-D 的下半场从"训出来"转向"看明白"。一个 accuracy 数字不够——你要能从混淆矩阵、P/R 曲线、train/val gap 里读出模型哪里不行，再对症下药（增强/正则/调阈值）。

> 🔗 **本周 bad case 回看锚点（1h）**：你的 OCR bad case 里，某类字符总被认成另一类（如 8↔B）？混淆矩阵正是把这种"类间混淆"显式画出来的工具——分类阶段的诊断能力直接迁移到 P4 的识别错误归因。

## 本周目标
做数据增强、算混淆矩阵与 P/R、看过拟合 gap，形成"诊断→改进"闭环。

## 动手顺序表
| 1 | `a_augment_viz.py` | 模块 A · Day 1 | 脚手架：增强效果可视化 |
| 2 | `b_ex_eval.py` | 模块 B-C · Day 2-4 | 练习：TODO 混淆矩阵 + P/R + 诊断 |
| — | `data_utils.py` | 共享 | 脚手架：数据/画图 |

## 逐日安排
| 天 | 时长 | 任务 |
|---|---|---|
| Day 1 | 1.5h | 系统的数据增强： flips/crop/color jitter，看增强后图 |
| Day 2 | 1.5h | 混淆矩阵：怎么读、哪类易混 |
| Day 3 | 1.5h | precision/recall/F1：类别不均衡时 acc 的陷阱 |
| Day 4 | 1.5h | train/val gap 诊断过拟合/欠拟合 + 早停 |
| Day 5 | 1h | 综合改进并重训，对比改进前后 |
| 周末 | 4-6h | 诊断报告 + bad case 回看 |

## 学什么 & 怎么学
### 模块 A · 数据增强（Day 1）
**概念**：随机翻转/裁剪/旋转/颜色扰动，扩大数据多样性 = 免费正则。`torchvision.transforms` 或 `albumentations`。
**注意**：增强只用于 train，测试集不增强；增强要符合任务语义（数字 6↔9 翻转会变标签，不能乱翻）。
**产出**：增强前后对比图。
### 模块 B · 混淆矩阵（Day 2）
**概念**：行=真实类、列=预测类，对角线=判对，非对角=混淆。一眼看出哪两类最常混。
**产出**：CIFAR-10 混淆矩阵热力图，指出最易混的两类。
### 模块 C · P/R/F1 与过拟合诊断（Day 3-4）
**概念**：precision（ predicted 里多少对）、recall（真实里多少被找到）、F1 平衡两者。类别不均衡时单看 acc 会骗人。train/val gap 大 = 过拟合，两者都低 = 欠拟合。
**产出**：每类 P/R/F1 表 + gap 判断 + 早停。

## 本周资源清单
| 用途 | 链接 |
|---|---|
| d2l 数据增强 | https://zh.d2l.ai/chapter_computer-vision/augmentation.html |
| torchvision transforms | https://pytorch.org/vision/stable/transforms.html |
| sklearn 分类报告 | https://scikit-learn.org/stable/modules/generated/sklearn.metrics.classification_report.html |
| albumentations | https://albumentations.ai/ |

## 验收清单（周末打勾）
- [ ] 系统数据增强并可视化
- [ ] 混淆矩阵热力图，指出易混类
- [ ] 算每类 P/R/F1
- [ ] train/val gap 判断过拟合/欠拟合
- [ ] 改进前后对比
- [ ] bad case 回看记录

## 常见坑 & 卡住怎么办
- 数字/字符任务别乱用水平翻转（6↔9）
- 测试集绝不能做随机增强
- 类别不均衡时 acc 高不代表好，看 P/R
- 混淆矩阵归一化后更易读（按行）
- gap 大先加数据/正则，别急着加深网络

## 进度日志（本周日填）
```
第 10 周（日期 ____）｜阶段 P1-D · 图像分类实战（下）
· 本周跑通了什么：____________________（一定要有能运行的东西）
· 肉眼看到了什么：____________________
· 卡在哪、怎么解决的：________________
· 下周第一件事：____________
```
