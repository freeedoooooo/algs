# weekly-html/ · 交互式练习页（派生视图，非第二份笔记）

## 一句话原则

> **交互式 HTML 是更好的「练习载体」，Markdown 是更好的「知识载体」。**
> 真正的杠杆是「记录一次、导出两种视图」，而不是全面改用 HTML。

## 当作流水线，而非二选一

```
weekly/week-0X/notes.md   （真相源：所有知识点/公式/结论只在这里维护）
        │
        │  AI 按需派生（只挑「需要反复练」的主题）
        ▼
weekly-html/week-0X.html  （派生视图：交互练习页，可随时从 MD 重新生成；根 index.html 带阶段目录）
```

- **MD 作真相源**：所有知识点、公式、结论先用 MD 记录，保持单一可维护版本。
- **按需派生 HTML**：只对需要反复练的主题生成交互练习页；纯事实性、流水性笔记不必转。
- **AI 负责转换**：HTML 由 AI 从 MD 源文件生成，不手工维护两份；源内容变更时重新生成，避免内容漂移。

## 关于"完整度"与"派生粒度"

**HTML 可以完整呈现一个周的全部内容**（不必只挑交互主题）——它作为该周的"阅读视图"，方便通读与复习。真正要守的只有一条：**内容不手工双份维护，HTML 由 AI 从 MD 派生、MD 变更时重新生成**。所以每周一个完整 HTML 页面是可以的，只要它始终是从 MD 派生的产物。

其中"需要反复练"的主题，派生时额外配交互（这是 HTML 相对 MD 的真正增量）：

| 主题类型 | 举例 | 派生时的处理 |
|---|---|---|
| 概念辨析 | one-hot vs softmax、"自信地错" vs "瞎猜" | 完整呈现 + 对比 / 可切换交互 |
| 流程判断 | PDF 载体分流、表格提取命中判定 | 完整呈现 + 决策树 / 判定演示 |
| 参数模拟 | −log 罚分曲线、softmax 温度、学习率发散 | 完整呈现 + 滑块 / 实时重算 |
| 纯事实 / 流水 / 命令清单 | 三层架构、API 改名、每日改动、目录规范 | 完整呈现即可，不强行加交互 |

判据：**内容一律完整派生；交互只加在"动手试过才记得住"的主题上**，不为炫技给流水记录加按钮。

## 当前派生清单

| 阅读视图 | 真相源 MD | 交互点 |
|---|---|---|
| `week-01.html` | `../weekly/week-01/notes.md` | 三层架构图、PDF 分流决策树（静态可视化，内容为查阅型） |
| `week-02.html` | `../weekly/week-02/notes.md` | 压测矩阵、两次纠正时间线、坐标回溯方案图（静态可视化） |
| `week-03.html` | `../weekly/week-03/notes.md` + `notes_softmax_串讲.md` | ① one-hot×softmax 配对翻译器 ② softmax 四步算术（可改分数）③ −log 罚分曲线（可拖 p）④ dZ 正负号（讲解数字实时渲染）④⁺ 推力步进动画（欠越多推越猛）④² **端到端训练动画**（8×8 像素矩阵→10 类概率，可改图/单步/自动训练/loss 曲线）⑤ 九题折叠自测 |
| `week-04.html` | `../weekly/week-04/notes.md` | ① 两层网络前向/反向六站图 ② shape 流转表 ③ 前向四步矩阵（点选切换）④ 反向逐站（dZ2→dW2→dA1→dZ1→dW1，数字 JS 实算）⑤ ReLU 闸门滑块 ⑥ 对照 week-03 ⑦ 六题折叠自测 |
| `week-05.html` | `../weekly/week-05/notes.md` | ① 手写↔框架映射图 ② autograd 计算图（拖 x 看导数）③ numpy↔PyTorch 组件对照（可展开）④ Tensor/image shape 表 ⑤ 训练循环五步（点选）⑥ 四题自测 |
| `week-06.html` | `../weekly/week-06/notes.md` | ① 过拟合机制 ② train/val 曲线（拖正则强度看 gap，机制示意）③ 两种正则折叠 ④ train/val/test 分工表 ⑤ GPU/state_dict 代码 ⑥ 五题自测 |
| `week-07.html` | `../weekly/week-07/notes.md` | ① 卷积三特性表 ② **卷积滑动窗口动画**（单步/自动/重置，5×5 输入+3×3 核）③ 输出尺寸公式（四滑块实时算）④ 最大池化窗口切换 ⑤ 多通道参数量 ⑥ 感受野滑块 ⑦ 通向 week-08 |
| `week-08.html` | `../weekly/week-08/notes.md` | ① LeNet 结构 ② 逐层 shape 推演（k/pool 滑块实时算 28→…→4）③ 验收三句话折叠 ④ CNN vs MLP 对照 ⑤ 卷积核可视化（三种示意核点选）⑥ P1-C 里程碑自测 ⑦ 通向 week-09 |
| `week-09~12.html` | `../weekly/week-09~12/notes.md` | P1-D/E：BN/残差、混淆矩阵诊断、预训练微调、P1 通关。每周含阶段流程图 + 概念折叠卡 + 结业自测 |
| `week-13~18.html` | `../weekly/week-13~18/notes.md` | P2：bbox/IoU/NMS/mAP、YOLO 训练、mAP 深入、U-Net、文本行分割、分割项目。含流程图 + 概念卡 + 自测 |
| `week-19~22.html` | `../weekly/week-19~22/notes.md` | P3：RNN、LSTM 三门、Attention 加权求和、Transformer/ViT/CRNN。含三流图 + 门控/注意力概念卡 + P3 自测 |
| `week-23~30.html` | `../weekly/week-23~30/notes.md` | P4（重头戏）：EAST、DBNet 可微二值化、检测微调、CRNN、⭐CTC（路径 collapse 步骤交互）、SVTR、端到端、鲁棒性 |
| `week-31~36.html` | `../weekly/week-31~36/notes.md` | P5：数据工程、ONNX、TensorRT 量化、FastAPI、Docker、结业项目。含部署链路图 + 工程要点卡 + L1-L4 自评 |

week-01/03 三页（含 `topics/02-mnist/mnist.html`）是**已实跑回填**的完整笔记；week-04~36 是**提前派生**的预习视图——知识讲解完整，但**实测准确率/个人理解留占位**（学到时回填），所有随演示变化的数字由 JS 实时算、不在正文写死（见「数字一致性规则」）。week-01/02 以流程图和表格辅助阅读即可。

**全 36 周已一次性生成完毕**（2026-12-13）。week-09~36 的派生 HTML 由 `weekly/_gen/` 下的**数据驱动生成器**产出：各周差异化内容集中在 `data_p1de.py` / `data_p2.py` / `data_p3.py` / `data_p4.py` / `data_p5.py`，公共模板在 `common.py`。MD 变更后的重新生成流程：

```bash
cd weekly/_gen
python build.py            # 重生成 week-09~36 的 README/notes.md/练习脚本/派生HTML
python build_index.py      # 从真相源重生成根 index.html 总入口（带侧边阶段目录）
```
> week-04~08 为手工精修的单文件 HTML（交互更定制），不在生成器范围内；week-01~03 为已实跑笔记，均不纳入批量生成。

另有 `topics/02-mnist/mnist.html`（MNIST 训练五视角，真实数据）——由 `topics/02-mnist/build_viz.py` 从本地 MNIST 真实训练导出 `viz_data.json`、`make_html.py` 内联成自包含页。重跑：先 build_viz.py 再 make_html.py（均用 paddle-cpu 环境）。真相源仍是 `weekly/week-03/data_utils.py` + 训练逻辑；这是"从数据派生可视化"的另一种形式。

`topics/04-mlp-train/mlp-train.html`（MLP 训练 · 聚焦式全过程）——week-04 的附加专题，由 `topics/04-mlp-train/build_data.py` 从本地 MNIST 真实训练 64→12→10 MLP（与 week-04 的 784→128→10 结构同构、公式同款，仅维度缩小）导出 `viz_data.json`，HTML 内联成单文件自包含页、0 外部依赖、离线可开。**聚焦式 2D 五视图**（一次只看清一件事）：① 8×8 输入像素板（格子放大可读数值）② 单隐藏神经元逐项计算（输入像素 + 权重模板 + Σ→ReLU 全展开）③ 10 类概率条（softmax 四步）④ dZ2/dZ1 反向追责（正负/推压）⑤ 总览训练曲线（正确类概率 + loss/acc）；共享轮次滑块，固定一张真实数字图（开局判错、训练后判对）。重跑：paddle-cpu 环境 `python topics/04-mlp-train/build_data.py` 后把新 JSON 内联进 HTML 的 `const DATA`（当前已内联）。注：早期做过等距 3D 版（mlp-3d-viz），因一屏塞太多看不清、像素网格投影错乱已删除，本页是取代方案。

`topics/05-boundary-2d/boundary-2d.html`（决策边界怎么长出来 · 2D 训练）——week-04 的附加专题，由 `topics/05-boundary-2d/build_data.py` 真实训练 2→12→10 MLP（与 week-04 同构，输入从 64 降到 2 以便把边界画出来）导出 `viz_data.json`，HTML 内联成自包含页。80 个二维点、10 类围成一圈；Canvas 逐格算 `softmax(A1@W2+b2)` 按类别给背景上色 = 决策边界，黑叉标判错的点。可播放/单步/拖进度，看边界从开局一团乱（acc 13.8%）长成 10 块清晰扇形区域（98.8%）。重跑：`python topics/05-boundary-2d/build_data.py` 后把新 JSON 内联进 HTML 的 `const DATA`（当前已内联）。

`../weekly/week-04/code-walkthrough.html`（逐行读懂 week-04 代码 · 矩阵方块图）——**代码理解专用**，与训练可视化不同：把 `b_ex_mlp_mnist.py` 的每一步画成矩阵方块（缩小为 2 样本 / 3→4→3，数值由同款公式现算）。四个 tab：①初始化三种方块的形状与 He 初始化 ②forward 四步逐步 ③relu 逐格 / softmax 逐行 ④backward 七行逐行变换；点任意格子展开该格的计算来源。配套真相源 `weekly/week-04/notes.md` 与补全的练习脚本。

`../weekly/week-05/code-walkthrough.html`（逐行读懂 week-05 代码 · PyTorch 批注）——同款代码审阅页，覆盖 `b_ex_pytorch_fundamentals.py` 与 `d_ex_train_loop.py` 两个补全后的脚本；6 组 18 条批注含「为什么」教学区，交互含 autograd 计算图滑块、向量梯度方块、nn.Linear 形状流水线、参数量 101770 对照、DataLoader shuffle、CrossEntropyLoss 逐格、`zero_grad` 开关、`lr` 与 `step()` 滑块、eval/no_grad 开关。配套真相源 `weekly/week-05/notes.md`。

`topics/01-softmax/softmax.html`（softmax / sigmoid 分类输出层专题，从概念派生）——week-03 的附加专题，单文件自包含、0 外部依赖、离线可开。六个交互实验：互斥 vs 独立（为何 MNIST 用 softmax）、softmax 四步算术、one-hot 掩码、−log 罚分曲线（可拖 p）、梯度 dZ=probs−Y 正负（可换正确类/拖概率）、为什么配交叉熵不配 MSE（梯度强度曲线对比）。真相源是 `weekly/week-03/notes.md` + `notes_softmax_串讲.md`；所有概率/梯度/罚分由 JS 实时算、不写死（遵守数字一致性规则）。与 `topics/03-relu/relu.html` / `topics/02-mnist/mnist.html` 并列，已在 `index.html`「衍生 · 专题可视化」区登记。

`topics/03-relu/relu.html`（ReLU 非线性专题，从概念派生）——week-04 的附加专题，单文件自包含、无外部依赖、离线可开。七个交互实验：环形分布为何直线切不开、ReLU 闸门、一处折即非线性、三个 ReLU 叠加成山峰（f1/f2/f3 用蓝实线/红长划虚线/琥珀点线三色三型区分）、逐点相加切片、用真实 ReLU 加权和逼近具体函数（选函数+拖折点数、系数=折点斜率跳变、公式实时显示）、为什么选 ReLU。真相源是 `weekly/week-04/notes.md`；所有曲线与系数由 JS 实时算、不写死（遵守数字一致性规则）。这是"从概念派生可视化"的形式，与 `topics/02-mnist/mnist.html` 的"从数据派生"并列，均已在 `index.html` 的「衍生 · 专题可视化」区登记。

## 重新生成流程（源变更时）

当 `weekly/week-0X/notes.md` 修改后，对 AI 说：

> 按 `weekly-html/README.md` 的规则，从 `weekly/week-0X/notes.md` 重新生成 `weekly-html/week-0X.html` 练习页。

AI 执行要点：
1. **只读 MD 真相源**（必要时含该周附属笔记），不读取旧 HTML 作为内容来源。
2. 按上表判据**只挑需要反复练的主题**，纯事实/流水内容不搬进 HTML。
3. 生成**单文件自包含 HTML**：内联 CSS/JS、SVG 画图、无外部 CDN 依赖、离线可开、深浅主题自适应。
4. 页头**标注真相源路径 + 生成日期**，并写明"本页为派生练习视图，知识以 MD 为准"。
5. 改完只更新 HTML，**不反向改写 MD**（MD 是唯一真相源）。
6. 更新本文件的「当前派生清单」表。

## 数字一致性规则（全局，必须遵守）

> 用户明确要求：**笔记讲解数字必须与演示数字一致，且要全局解决，不能逐处打补丁。**

根因：讲解文字若手写具体数字，而演示数字由 JS 计算，就是两套来源，必然漂移。三个层次一次解决：

1. **跟演示绑定的讲解数字 → 由 JS 实时渲染**。凡讲解里出现"当前例子里 dZ=−0.991"这类数字，不要写死在 HTML 文本中；改为把数字放进一个容器（如 `id="dzExplain"`），在演示的渲染函数里用当前状态（logits、truth 等）算出并填入。**所有状态变更（切案例、改分数、切 truth）都要汇聚到同一个渲染函数**，保证文字与表格同源。示例：`week-03` 的 `renderDZ(sc)` 内部调用 `renderDZExplain(pr, pred)`。
2. **自测题/概念讲解 → 只讲公式与规律，不写具体数字**。如"正确类 dZ = p−1 必为负"而非"0.009−1=−0.991"。规律不随案例变，永远不会漂移；具体数字留给上方演示去展示。
3. **独立的固定事实 → 可写死**。实测数据（train/test 准确率）、数学恒等式（−ln(0.9)=2.303）、纯假设例子（罚分曲线表里 p=0.5→0.693）本身自洽、不依赖演示状态，可以写死。

判据一句话：**"这个数字会随演示案例变吗？"** 会 → 必须 JS 实时渲染或改成公式；不会 → 可写死。MD 真相源同样遵守：规律用公式表达，具体数值注明"见派生视图实时演示"，不在 MD 里固化某个案例的数字。

**显示精度统一为 2 位小数**（用户定稿：位数少看着方便）：同一页面用一个全局格式化函数（如 `fmt()` = `toFixed(PREC)`，`PREC=2`）显示所有概率/梯度/loss，表格、readout、讲解文字都调它；禁止各处写死不同的 `.toFixed(n)`。改精度只改一处常量 `PREC`。SVG 绘图坐标的 `toFixed(1)` 属像素坐标，不受此限。

**独立 HTML 的颜色变量（用户反馈"图/动画背景看不清、矩阵点看不见"）**：这是自包含 HTML、没有 widget 宿主的语义变量，凡 SVG 或 JS 用到的变量（`--muted`/`--border`/`--muted-foreground`/`--viz-series-*` 等）**必须在 `:root` 和深色 `@media` 里都定义**，否则填充色失效。且通过 `innerHTML` 注入的 SVG 里 `var(--x)` 部分环境不解析——用 `cv(name)` 读 `getComputedStyle` 把颜色解析成实际值再写进 SVG；静态写在 HTML 里的 SVG 可直接用 `var()`。像素格子用"实心强调色 + 同色描边"、空格用卡片色 + 明显边框，保证明暗两主题都看得清。

## 维护红线

- ❌ 不要在 HTML 里写 MD 中没有的新结论——会变成第三份漂移源。
- ❌ 不要为了"页面好看"把流水记录搬进 HTML。
- ❌ 不要手工改 HTML 里的知识点——改 MD，然后重新生成。
- ❌ 不要在讲解文字里手写"会随演示变化"的数字——用上面的数字一致性规则。
- ✅ HTML 可以加**交互逻辑和可视化**（这是它的价值），但知识点文本须与 MD 一致。
