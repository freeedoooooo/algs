# 第 14 周 · YOLO 训练自定义检测集（P2 · 目标检测（中））

> **阶段**：P2 · 目标检测（中）　|　**参考投入**：10-15h　|　**前置**：第 13 周（懂 bbox/IoU/NMS/mAP）
> **本周产出**：独立用 YOLO 训练一个自定义检测集并评估

---

## 本周定位
概念落地：选一个公开检测数据集（或自建安全帽/口罩），用 ultralytics 走标注→训练→推理全流程。这是"能训练检测模型"的第一战。

> 🔗 **本周 bad case 回看锚点（1h）**：训练完拿你的模糊/反光图试：检测框还在吗？如果漏检，是图像质量问题还是训练数据里没有类似样本？——检测阶段的 bad case 归因。

## 本周目标
用 ultralytics YOLO 在自己的数据集上训练、验证、推理，导出结果。

## 动手顺序表
| 1 | `a_label_viz.py` | 模块 A · Day 1 | 脚手架：标注格式检查/可视化 |
| 2 | `b_ex_yolo_custom.py` | 模块 B-C · Day 2-周末 | 练习：TODO 训练与推理配置 |
| — | `data_utils.py` | 共享 | 脚手架：数据集组织检查 |

## 逐日安排
| 天 | 时长 | 任务 |
|---|---|---|
| Day 1 | 1.5h | 选数据集 + 了解 YOLO 标注格式（归一化 cxcywh） |
| Day 2 | 1.5h | 组织目录结构 + 写 data.yaml |
| Day 3 | 1.5h | 训练 YOLO（小 epoch 跑通） |
| Day 4 | 1.5h | 推理 + 可视化结果，看置信度 |
| Day 5 | 1h | 调参：epoch/尺寸/增强 |
| 周末 | 4-6h | 完整训练 + mAP 评估 + bad case 回看 |

## 学什么 & 怎么学
### 模块 A · 标注格式（Day 1）
**概念**：YOLO 标注每行 `class cx cy w h`，坐标归一化到 0-1。标注工具：LabelImg / X-AnyLabeling。
**产出**：看懂并可视化几条标注。
### 模块 B · 数据组织与训练（Day 2-3）
**概念**：数据集分 train/val，图片 + 同名 .txt 标签，写 `data.yaml` 指路径和类别名。`model.train(data="data.yaml", epochs=50, imgsz=640)`。
**产出**：训练跑通，看到 mAP 上升。
### 模块 C · 推理与评估（Day 4-周末）
**概念**：`model.predict()` 推理，看框和置信度；`model.val()` 看 mAP。调超参优化。
**产出**：推理结果图 + mAP 报告。

## 本周资源清单
| 用途 | 链接 |
|---|---|
| ultralytics 训练文档 | https://docs.ultralytics.com/modes/train/ |
| Roboflow 公开数据集 | https://universe.roboflow.com/ |
| X-AnyLabeling 标注工具 | https://github.com/CVHub520/X-AnyLabeling |

## 验收清单（周末打勾）
- [ ] 数据集选好并组织成 YOLO 格式
- [ ] data.yaml 写对
- [ ] 训练跑通 mAP 上升
- [ ] 推理可视化结果
- [ ] model.val() 看 mAP
- [ ] bad case 回看

## 常见坑 & 卡住怎么办
- 标注坐标要归一化（除以图宽高）
- 类别索引从 0 开始且 data.yaml 名字对应
- 小数据集别训太多 epoch，会过拟合
- imgsz 越大越准但越慢
- mAP 低先查标注质量，再查超参

## 进度日志（本周日填）
```
第 14 周（日期 ____）｜阶段 P2 · 目标检测（中）
· 本周跑通了什么：____________________（一定要有能运行的东西）
· 肉眼看到了什么：____________________
· 卡在哪、怎么解决的：________________
· 下周第一件事：____________
```
