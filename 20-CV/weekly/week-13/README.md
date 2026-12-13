# 第 13 周 · 目标检测基础概念（P2 · 目标检测（上））

> **阶段**：P2 · 目标检测（上）　|　**参考投入**：10-15h　|　**前置**：P1 通关（会搭/训/诊断 CNN）
> **本周产出**：讲清 bbox/IoU/NMS/mAP，跑通一个 YOLO demo

---

## 本周定位
P2 开始学通用 CV。先学目标检测——找物体位置。文字检测就是它的特例（目标从"物体"变成"文字区域"），所以这一步直接为 P4 铺路。

> 🔗 **本周 bad case 回看锚点（1h）**：你的 bad case 里"漏检"（明明有字没框出来）是检测问题，"框歪了"是定位精度问题。学会了 IoU/mAP 你就能量化这些，而不是凭肉眼。

## 本周目标
理解检测核心概念，用 ultralytics YOLO 跑通官方 demo，看懂输出。

## 动手顺序表
| 1 | `a_yolo_demo.py` | 模块 A · Day 1 | 脚手架：YOLO 官方 demo 跑通 |
| 2 | `b_ex_iou_nms.py` | 模块 B-C · Day 2-4 | 练习：TODO 手写 IoU 与 NMS |
| — | `data_utils.py` | 共享 | 脚手架：画框/可视化 |

## 逐日安排
| 天 | 时长 | 任务 |
|---|---|---|
| Day 1 | 1.5h | 检测 vs 分类的区别；跑 YOLO demo 看输出 |
| Day 2 | 1.5h | bbox 表示形式（xyxy / cxcywh）+ IoU 手算 |
| Day 3 | 1.5h | NMS：为什么需要、怎么去重框 |
| Day 4 | 1.5h | mAP 概念 + 精度/召回在检测里的含义 |
| Day 5 | 1h | 两阶段 vs 单阶段（Faster R-CNN vs YOLO） |
| 周末 | 4-6h | 手写 IoU/NMS + bad case 回看 |

## 学什么 & 怎么学
### 模块 A · 检测是什么（Day 1）
**概念**：检测 = 分类 + 定位。输出每个物体的类别 + bbox（边界框）。YOLO demo：`from ultralytics import YOLO; YOLO("yolov8n.pt")("img.jpg")`。
**产出**：跑通 demo，看到带框图片。
### 模块 B · bbox 与 IoU（Day 2）
**概念**：bbox 两种表示 `(x1,y1,x2,y2)` 或 `(cx,cy,w,h)`。IoU = 交集面积 / 并集面积，衡量两个框重叠程度。
**产出**：手写 IoU，配对自检。
### 模块 C · NMS 与 mAP（Day 3-4）
**概念**：模型会输出很多重叠候选框，NMS（非极大值抑制）按置信度排序、删掉与高分框 IoU 过高的低分框。mAP = 各类 AP 平均，AP 是 PR 曲线下面积。
**产出**：手写 NMS，理解 mAP@0.5。

## 本周资源清单
| 用途 | 链接 |
|---|---|
| ultralytics YOLO 文档 | https://docs.ultralytics.com/ |
| d2l 目标检测基础 | https://zh.d2l.ai/chapter_object-detection/index.html |
| IoU/NMS 图解 | https://www.pyimagesearch.com/2020/08/17/non-maximum-suppression-nms/ |

## 验收清单（周末打勾）
- [ ] YOLO demo 跑通看到框
- [ ] bbox 两种表示会互换
- [ ] 手写 IoU 通过自检
- [ ] 手写 NMS 去重框
- [ ] 讲清 mAP@0.5
- [ ] bad case 回看（漏检/框歪）

## 常见坑 & 卡住怎么办
- bbox 坐标格式别混（xyxy vs cxcywh）
- IoU 交并集算错常见是边界 +1 问题
- NMS 阈值太大漏框、太小重框
- mAP 不是简单的 accuracy，是 PR 曲线面积
- 检测框不一定贴文字，P4 会用四边形/分割

## 进度日志（本周日填）
```
第 13 周（日期 ____）｜阶段 P2 · 目标检测（上）
· 本周跑通了什么：____________________（一定要有能运行的东西）
· 肉眼看到了什么：____________________
· 卡在哪、怎么解决的：________________
· 下周第一件事：____________
```
