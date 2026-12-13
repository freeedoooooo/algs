# 第 32 周 · ONNX 导出与推理（P5 · 工程化（中上））

> **阶段**：P5 · 工程化（中上）　|　**参考投入**：10-15h　|　**前置**：第 31 周（业务模型就绪）
> **本周产出**：PaddleOCR 导出 ONNX，ONNXRuntime 跑通推理并对比精度

---

## 本周定位
部署第一站。ONNX 是模型交换格式（框架无关），导出后可用 ONNXRuntime 在多种平台推理。这是从"训练环境"走向"生产环境"的第一步。

> 🔗 **本周 bad case 回看锚点（1h）**：导出后精度掉了吗？量化/算子不支持可能有精度损失——学会 benchmark 对比，别部署了还不知道效果变差。

## 本周目标
导出 ONNX、用 ONNXRuntime 推理、对比精度与速度。

## 动手顺序表
| 1 | `a_onnx_export.py` | 模块 A · Day 1 | 脚手架：ONNX 导出脚本 |
| 2 | `b_ex_onnx.py` | 模块 B · Day 2-周末 | 练习：TODO ONNXRuntime 推理+benchmark |
| — | `data_utils.py` | 共享 | 脚手架：精度对比 |

## 逐日安排
| 天 | 时长 | 任务 |
|---|---|---|
| Day 1 | 1.5h | ONNX 是什么；PaddleOCR 导出 ONNX |
| Day 2 | 1.5h | ONNXRuntime 加载与推理 |
| Day 3 | 1.5h | 前后处理对齐（关键！） |
| Day 4 | 1.5h | 精度对比：ONNX vs 原模型 |
| Day 5 | 1h | 速度 benchmark |
| 周末 | 4-6h | 批量推理 + 报告 |

## 学什么 & 怎么学
### 模块 A · ONNX 导出（Day 1）
**概念**：ONNX = 开放神经网络交换格式，框架无关。PaddleOCR 提供导出脚本，把检测/识别模型导出成 `.onnx`。
**产出**：导出成功。
### 模块 B · 推理与对齐（Day 2-周末）
**概念**：ONNXRuntime 加载 `.onnx` 推理。**关键**：前后处理要和原框架一致（归一化、布局、解码），否则结果对不上。对比精度（输出是否一致）和速度。
**产出**：ONNXRuntime 推理 + benchmark 报告。

## 本周资源清单
| 用途 | 链接 |
|---|---|
| ONNX 官网 | https://onnx.ai/ |
| ONNXRuntime 文档 | https://onnxruntime.ai/docs/ |
| PaddleOCR ONNX 导出 | https://github.com/PaddlePaddle/PaddleOCR/blob/release/2.7/doc/doc_ch/paddle2onnx.md |

## 验收清单（周末打勾）
- [ ] ONNX 导出成功
- [ ] ONNXRuntime 推理跑通
- [ ] 前后处理对齐
- [ ] 精度对比（与原模型一致）
- [ ] 速度 benchmark
- [ ] 批量推理报告

## 常见坑 & 卡住怎么办
- 前后处理不一致是结果对不上的头号原因
- 输入 shape 动态/静态要匹配
- 算子不支持会导致导出失败
- 导出后一定要对比精度，别假设一致
- ONNX 只是格式，不含前后处理

## 进度日志（本周日填）
```
第 32 周（日期 ____）｜阶段 P5 · 工程化（中上）
· 本周跑通了什么：____________________（一定要有能运行的东西）
· 肉眼看到了什么：____________________
· 卡在哪、怎么解决的：________________
· 下周第一件事：____________
```
