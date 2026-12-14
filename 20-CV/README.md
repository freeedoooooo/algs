# CV 学习笔记 · 项目总览

> 一套从零基础到能独立做 OCR 项目的 36 周学习材料：**周计划（做什么）+ 手写代码（动手）+ 笔记真相源（知识）+ 交互网页（练习）+ 专题可视化（补直觉）**。
> 全部离线可开、单文件自包含、深浅主题自适应、无外部依赖。

## 一句话定位

这是「从只会 sklearn/XGBoost 的表格 ML → 能独立跑通、微调、部署一套完整 OCR 系统」的**里程碑驱动学习计划**及配套材料。顶层设计见 [`plan/OCR-PLAN-A.md`](plan/OCR-PLAN-A.md)，路径选择思考见 [`plan/CV_vs_LLM.md`](plan/CV_vs_LLM.md)，后续补充见 [`plan/工业缺陷-PLAN-B.md`](plan/工业缺陷-PLAN-B.md)。

## 从哪开始

| 想做什么 | 打开这个 |
|---|---|
| **通读 36 周、按阶段找内容** | [`index.html`](index.html) —— 唯一总入口，9 阶段侧边目录，点卡片进每周 |
| 看某周的真实执行计划（逐日安排/验收） | [`weekly/week-NN/README.md`](weekly/) |
| 复习某周知识（交互练习页） | [`weekly-html/week-NN.html`](weekly-html/) |
| 补某个卡点的直觉（ReLU / softmax / MLP 训练 / MNIST） | [`topics/`](topics/) 专题可视化 |
| 改内容、重新生成派生页 | 本文「维护规则」一节 |

## 目录结构

```
./
├── index.html          总入口（由 weekly/_gen/build_index.py 从真相源生成，勿手改）
├── README.md           本文件 · 项目总览
├── plan/               分析计划文档（3 份）
│   ├── CV_vs_LLM.md            CV vs LLM 学习路径选择思考
│   ├── OCR-PLAN-A.md           OCR 学习计划（零基础完整版 · 里程碑驱动）
│   └── 工业缺陷-PLAN-B.md      工业缺陷检测学习计划（OCR 之后补充）
├── weekly/             ★ 真相源 + 执行计划（所有知识点/计划的唯一维护处）
│   ├── README.md              周计划总索引（36 周目录与状态）
│   ├── 周计划生成规范.md        如何生成后面几周的规则
│   ├── week-NN/               每周：README（逐日计划）+ notes.md（笔记真相源）
│   │                          + requirements.txt + 脚手架/空白练习 .py
│   └── _gen/                  数据驱动生成器（生成 week-09~36 材料与派生页）
├── weekly-html/        交互式练习页（派生视图，非第二份笔记）
│   ├── README.md              派生规则、清单、数字一致性约定
│   └── week-01.html … week-36.html   （36 周扁平，每周一个单文件自包含 HTML）
├── topics/             专题可视化（从概念/数据派生的补充视图）
│   ├── relu/relu.html              ReLU 非线性：为何需要、为何是它、多折拼曲线
│   ├── softmax/softmax.html        softmax/sigmoid：互斥 vs 独立、梯度、交叉熵
│   ├── mlp-train/                  MLP 训练聚焦式可视化 + 真实训练导出脚本/数据
│   └── mnist/                      MNIST 训练五视角 + 生成链脚本/数据
└── data/               共享数据（本地 MNIST 等）
```

> 早期的 `c1_structure/` 已移到 `algs/50-idp/`，与本目录平级（不在 CV 项目内）。

## 三层内容：真相源 → 派生 → 专题

项目刻意把「知识」「计划」「练习」分开维护，避免双份漂移：

1. **真相源在 `weekly/week-NN/notes.md`**：所有知识点、公式、结论、个人理解只在这里维护。周执行计划在 `weekly/week-NN/README.md`。
2. **派生视图在 `weekly-html/week-NN.html`**：由 AI 从真相源生成的完整阅读/练习页，**不手工双份维护**；MD 变更即重新生成。交互只加在「动手试过才记得住」的主题。
3. **专题可视化在 `topics/`**：跨周卡点的深度交互页，从概念（relu/softmax）或真实数据（mlp-train/mnist）派生，单文件自包含。

核心原则（详见 [`weekly-html/README.md`](weekly-html/README.md)）：

> **HTML 是更好的练习载体，Markdown 是更好的知识载体。杠杆是「记录一次、导出两种视图」，不是全面改用 HTML。**

## 学习纪律

- **核心练习先自己写**：`weekly/week-NN/` 里带 `ex_` 的空白练习只给签名 + TODO + shape 提示，**不给答案**；卡住超过 2 小时再看标准答案。抄答案 = 本周价值归零。脚手架脚本（环境/数据下载/画图）是预搭好的。
- **week-01/03 是已实跑回填**；week-04~36 是**提前派生的预习视图**——知识完整，但实测准确率/个人理解留占位，学到时回填，**不编造数字**。
- **随演示变化的数字 JS 实时算**，不写死在正文（数字一致性规则）。

## 维护规则（改内容时怎么同步）

| 改了什么 | 同步动作 |
|---|---|
| 某周 `weekly/week-NN/notes.md` | 按 [`weekly-html/README.md`](weekly-html/README.md) 的重新生成流程派生该周 HTML |
| 真相源结构/周数变化 | `cd weekly/_gen && python build.py && python build_index.py` 重生成周材料与根 `index.html` |
| 专题页内容 | 改 `topics/<专题>/` 下 HTML；若依赖导出数据，跑对应 `build_*.py` 再内联 |
| 目录/路径调整 | 全仓搜索旧路径替换，并用链接校验（页面 href + 真相源 `](...)`）确认零失效 |

运行环境：Python 用 `D:/miniforge3/envs/paddle-cpu`。所有 HTML 单文件自包含，双击即可离线打开。

## 当前进度

- **已完成实跑**：P0（环境+OCR 跑通）、P1-A 前半（神经网络直觉、softmax 回归）。
- **材料就绪可推进**：week-04 手写两层网络训练 MNIST（P1-A 里程碑）及其后各周预习视图。
- 详细逐周状态见 [`weekly/README.md`](weekly/README.md) 目录表与 [`index.html`](index.html) 阶段卡片。
