# -*- coding: utf-8 -*-
"""从各周 notes.md 真相源生成根 index.html 总入口（全 36 周，按阶段分组，带侧边目录）。"""
import os, re, importlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
WEEKLY = os.path.join(ROOT, 'weekly')
NOTES = os.path.join(ROOT, 'weekly-html')

def esc(s):
    return (s or '').replace('&','&amp;').replace('<','&lt;').replace('>','&gt;')

# 阶段分组：(阶段名, 状态, 周次, 色标, 阶段说明)
GROUPS = [
 ('P0 · OCR 起步', '已跑通 · 真实笔记', [1,2], 'ok',
  '边用边学 PaddleOCR：跑通检测+识别 demo、判断 PDF 有无文本层、建 bad case 库，达到 <b>L1 会用</b>。这两周不碰深度学习，先把工具用起来、把"什么场景效果差"的直觉攒下来。'),
 ('P1-A · 神经网络地基', 'week-03 已完成 / week-04 可开始', [3,4], 'ok',
  '补直觉 + 补数学：3Blue1Brown 神经网络、just-in-time 数学（矩阵/梯度/链式），numpy 手写线性回归与 softmax 回归。<b>里程碑</b>＝纯 numpy 手写两层网络训练 MNIST ≥95%，能逐行讲清反向传播。'),
 ('P1-B · PyTorch', '材料就绪 · 待实跑回填', [5,6], 'warn',
  '从手写切到框架：张量 / autograd / nn.Module / DataLoader，把第 4 周手写的每一步对回框架组件；再加 dropout / 权重衰减 / GPU / 模型保存。<b>里程碑</b>＝FashionMNIST &gt;90% 且能解释 train/val 曲线。'),
 ('P1-C · CNN', '材料就绪 · 待实跑回填', [7,8], 'warn',
  '卷积 / 池化 / 感受野 / 通道：先用 numpy 手写卷积核对 shape，再用 PyTorch 搭 LeNet。<b>里程碑</b>＝能口头讲清"卷积在做什么 / 感受野 / 为何适合图像"，且 CNN 优于 MLP。这是 OCR 文字检测的地基。'),
 ('P1-D/E · 分类实战 + 迁移', '材料就绪 · 预习视图', [9,10,11,12], 'warn',
  '把模型搭得更好、更会用：ResNet 残差 + BN、数据增强与混淆矩阵诊断（P1-D），预训练模型微调适配真实小数据集（P1-E）。<b>里程碑</b>＝独立完成分类项目并过 P1 总验收——不依赖教程搭完整 pipeline。'),
 ('P2 · 检测 + 分割', '材料就绪 · 预习视图', [13,14,15,16,17,18], 'warn',
  '通用 CV 主战场：bbox / IoU / NMS / mAP + YOLO 训练（周13-15），语义分割 / U-Net / 文本行分割（周16-18）。<b>为什么先学</b>：文字检测是目标检测的特例，DBNet 本质是分割——知识复用率极高。'),
 ('P3 · 序列建模 + Transformer', '材料就绪 · 预习视图', [19,20,21,22], 'warn',
  '文字是有序的（cat≠tac），识别离不开序列：RNN / LSTM 门控（周19-20）、Attention / Transformer / ViT（周21-22）。<b>里程碑</b>＝看到 CRNN 的"CNN+RNN+CTC"能说出每部分作用，理解 Attention 的加权求和。'),
 ('P4 · OCR 核心技术', '材料就绪 · 预习视图（重头戏）', [23,24,25,26,27,28,29,30], 'warn',
  '本计划的重头戏：文字检测 EAST / DBNet 可微二值化（周23-25）、文字识别 CRNN / ⭐CTC / SVTR（周26-28）、端到端 + 低质量鲁棒性（周29-30）。<b>里程碑</b>＝端到端跑通、能系统归因 bad case，达到 <b>L2 会调</b>。'),
 ('P5 · 工程化落地', '材料就绪 · 预习视图', [31,32,33,34,35,36], 'warn',
  '发挥工程优势的护城河：业务微调 + 数据工程、ONNX / TensorRT 量化、FastAPI 封装 + Docker（周31-35），最后整理成完整项目（周36）。<b>里程碑</b>＝可讲清每处技术选择的端到端 OCR 项目，达到 <b>L2-L3</b>。'),
]

# 每周一句话摘要（从标题/主题提炼）
SUMMARY = {
 1:'三层架构、OCR=检测+识别、PDF 文本层分流决策树、CropBox 陷阱、表格分层兜底、输出隔离与页码规范。',
 2:'压测矩阵、case_naming 命名规则、表格提取范围两次纠正、单元格坐标回溯、表格专项 case 20~28。',
 3:'五站图、one-hot×softmax 配对翻译器、softmax 四步算术、−log 罚分曲线、dZ 正负、端到端训练动画、九题自测。',
 4:'两层网络 784→128→10：前向四步矩阵、反向逐站（数字实时算）、ReLU 闸门、shape 流转、六题自测。',
 5:'autograd 计算图（拖 x 看导数）、numpy↔PyTorch 组件对照、训练循环五步——对回第 4 周手写代码。',
 6:'dropout/weight_decay、过拟合曲线（拖正则看 gap）、train/val/test 分工、GPU、state_dict，冲 >90%。',
 7:'卷积滑动窗口动画、输出尺寸公式（四滑块实时算）、最大池化、多通道参数量、感受野滑块。',
 8:'nn.Conv2d 搭 LeNet：逐层 shape 推演（28→24→12→8→4）、CNN vs MLP、卷积核可视化、P1-C 自测。',
 9:'BN 稳定训练、残差连接 y=F(x)+x 解决退化、小 ResNet 上 CIFAR-10 冲 90%+、消融对照。',
 10:'数据增强、混淆矩阵（谁混谁）、P/R/F1、train/val gap 诊断过拟合/欠拟合——诊断→改进闭环。',
 11:'预训练模型：特征提取（冻结 backbone）vs 微调（小 lr 解冻），三种方式对比与选择。',
 12:'迁移学习实战 + P1 总验收：完整 pipeline、项目 README、bad case 系统归因、闭卷自检。',
 13:'bbox/IoU/NMS/mAP、YOLO demo、两阶段 vs 单阶段——文字检测的通用语言。',
 14:'YOLO 标注格式（归一化 cxcywh）、data.yaml、训练/推理/评估 mAP，自定义检测集实战。',
 15:'PR 曲线与 AP、mAP@0.5 vs @0.5:0.95、小目标/密集目标诊断——文字检测痛点。',
 16:'语义 vs 实例分割、U-Net 编解码+跳连、Dice loss、分割 IoU——DBNet 的底座。',
 17:'文本行分割：框→掩码→概率图→阈值化→连通域→框，直通 P4 DBNet 的可微二值化。',
 18:'分割项目实战 + P2 验收：完整检测/分割项目、bad case 系统归因、P2 结业自测。',
 19:'为什么序列建模（cat≠tac）、RNN 隐藏状态/时间步、BPTT 梯度消失——识别的顺序问题。',
 20:'LSTM 三门前（遗忘/输入/输出）+ 记忆高速路 C_t，解决长期依赖；门控直觉不需手推。',
 21:'Attention = 可学加权求和：Q/K/V、softmax 权重、信息瓶颈、Seq2Seq+Attention。',
 22:'Transformer 自注意力+位置编码+多头、ViT 切 patch、CRNN/SVTR 结构图——P3 收官。',
 23:'文字检测任务特点（倾斜四边形/密集）、EAST 思路、四边形框后处理——OCR 核心开篇。',
 24:'DBNet 三分支（概率图/阈值图/二值图）、可微二值化 B=sigmoid(k(P−T))、端到端训练。',
 25:'检测头微调 + 后处理调优（阈值/膨胀/NMS/过滤）、小目标/密集专项、bad case 攻坚。',
 26:'CRNN = CNN 提列特征 + BiLSTM 序列 + CTC 对齐，经典识别 baseline，三段归因。',
 27:'⭐最难：对齐问题、blank、collapse、所有合法路径概率和、贪心解码——理解原理不手推。',
 28:'SVTR（ViT 思路识别器）、注意力解码 vs CTC、识别 bad case 归因、够用即可护栏。',
 29:'端到端六步（预处理→检测→裁剪→识别→后处理→输出）、分步可视化、bad case 系统归因。',
 30:'低质量鲁棒性：OpenCV 预处理 + 鲁棒增强 + 困难样本挖掘，P4 验收（L2 会调）。',
 31:'数据工程（清洗/去重/标注评估）+ 业务微调（检测头/识别头/字典）+ bad case 攻坚。',
 32:'PaddleOCR→ONNX 导出、ONNXRuntime 推理、前后处理对齐（头号坑）、精度/速度 benchmark。',
 33:'TensorRT + FP16/INT8 量化、校准集、精度-速度权衡——量化坑多。',
 34:'FastAPI 封装推理服务：接口设计、模型单例、并发、错误处理、健康检查、Swagger。',
 35:'Docker 容器化：Dockerfile、镜像构建、模型卷挂载、GPU 支持、compose 一键部署。',
 36:'完整项目整理 + L1-L4 自评 + bad case 终极归因 + 达到 L2-L3——整条路线收官。',
}

# 每周干净短标题（显式维护，避免从含「（上）/（中下）」的复杂标题里正则拆分出错）
TITLE = {
 1:'环境搭建 + PaddleOCR 跑通',
 2:'真实图片实战 + bad case 库',
 3:'从线性回归到 softmax 回归',
 4:'手写神经网络（MLP）',
 5:'PyTorch 入门',
 6:'完整训练 pipeline（FashionMNIST >90%）',
 7:'CNN 原理（numpy 手写卷积）',
 8:'用 PyTorch 搭 CNN（LeNet）',
 9:'经典网络与 ResNet',
 10:'数据增强与严谨评估',
 11:'预训练模型与微调原理',
 12:'迁移学习实战与 P1 通关',
 13:'目标检测基础概念',
 14:'YOLO 训练自定义检测集',
 15:'mAP 深入与小目标/密集场景',
 16:'语义分割与 U-Net',
 17:'文本行分割实战',
 18:'分割项目实战与 P2 验收',
 19:'RNN 与序列直觉',
 20:'LSTM 与门控机制',
 21:'Attention 注意力机制',
 22:'Transformer 与 ViT',
 23:'文字检测任务与 EAST',
 24:'DBNet 可微二值化',
 25:'检测头微调与后处理调优',
 26:'CRNN 识别器结构',
 27:'CTC Loss 理解',
 28:'SVTR 与注意力解码',
 29:'端到端 OCR 流水线',
 30:'低质量鲁棒性与 P4 验收',
 31:'业务微调与数据工程',
 32:'ONNX 导出与推理',
 33:'TensorRT 与量化',
 34:'API 封装（REST 服务）',
 35:'Docker 容器化',
 36:'完整项目整理与 L2-L3 验收',
}

def title_of(n):
    f=os.path.join(WEEKLY,f'week-{n:02d}','notes.md')
    txt=open(f,encoding='utf-8').read()
    m=re.search(r'^#\s+第\s*\d+\s*周笔记（(.+?)）',txt,re.M)
    if m: return m.group(1)
    return ''

def card(n, tone):
    short=TITLE.get(n)  # 显式干净标题；缺表项时退回真相源标题
    if not short:
        t=title_of(n)
        short=t.split('·')[-1].strip() if '·' in t else t
    tag='已实跑回填' if n<=3 else ('可开始' if n==4 else '预习视图 · 待回填')
    tag_cls='ok' if n<=4 else 'warn'
    return f'''<a class="card" href="weekly-html/week-{n:02d}.html">
  <div class="top"><h3>第 {n} 周 · {short}</h3><span class="wk">W{n:02d}</span></div>
  <p>{SUMMARY.get(n,'')}</p>
  <div class="tags"><span class="tag {tag_cls}">{tag}</span><span class="tag">自包含可离线</span></div>
</a>'''

def build():
    # 路径进度 SVG（6 阶段）
    svg='''<svg viewBox="0 0 680 120" role="img" aria-label="学习路径">
<defs><marker id="ar" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M2 1L8 5L2 9" fill="none" stroke="context-stroke" stroke-width="1.5"/></marker></defs>
<rect x="14" y="26" width="96" height="46" rx="9" fill="var(--ok-bg)" stroke="var(--ok)"/>
<text x="62" y="46" fill="var(--ink)" font-size="11" font-weight="600" text-anchor="middle">P0 w1-2</text><text x="62" y="62" fill="var(--ink2)" font-size="10" text-anchor="middle">完成</text>
<line x1="112" y1="49" x2="126" y2="49" stroke="var(--ink2)" marker-end="url(#ar)"/>
<rect x="128" y="26" width="96" height="46" rx="9" fill="var(--ok-bg)" stroke="var(--ok)"/>
<text x="176" y="46" fill="var(--ink)" font-size="11" font-weight="600" text-anchor="middle">P1-A w3-4</text><text x="176" y="62" fill="var(--ink2)" font-size="10" text-anchor="middle">w3✓ w4可学</text>
<line x1="226" y1="49" x2="240" y2="49" stroke="var(--ink2)" marker-end="url(#ar)"/>
<rect x="242" y="26" width="112" height="46" rx="9" fill="var(--accent-bg)" stroke="var(--accent)"/>
<text x="298" y="46" fill="var(--ink)" font-size="11" font-weight="600" text-anchor="middle">P1-B/C w5-8</text><text x="298" y="62" fill="var(--ink2)" font-size="10" text-anchor="middle">材料就绪</text>
<line x1="356" y1="49" x2="370" y2="49" stroke="var(--ink2)" marker-end="url(#ar)"/>
<rect x="372" y="26" width="96" height="46" rx="9" fill="var(--code)" stroke="var(--line)"/>
<text x="420" y="46" fill="var(--ink2)" font-size="11" text-anchor="middle">P1-D/E w9-12</text><text x="420" y="62" fill="var(--ink2)" font-size="10" text-anchor="middle">预习</text>
<line x1="470" y1="49" x2="484" y2="49" stroke="var(--ink2)" marker-end="url(#ar)"/>
<rect x="486" y="26" width="80" height="46" rx="9" fill="var(--code)" stroke="var(--line)"/>
<text x="526" y="46" fill="var(--ink2)" font-size="11" text-anchor="middle">P2 w13-18</text><text x="526" y="62" fill="var(--ink2)" font-size="10" text-anchor="middle">预习</text>
<line x1="568" y1="49" x2="582" y2="49" stroke="var(--ink2)" marker-end="url(#ar)"/>
<rect x="584" y="26" width="82" height="46" rx="9" fill="var(--code)" stroke="var(--line)"/>
<text x="625" y="46" fill="var(--ink2)" font-size="11" text-anchor="middle">P3-P5 w19-36</text><text x="625" y="62" fill="var(--ink2)" font-size="10" text-anchor="middle">预习</text>
<text x="340" y="100" fill="var(--ink2)" font-size="12" text-anchor="middle">当前位置：week-03 收官 → 可开始 week-04（week-04~36 全部材料已提前备好）</text>
</svg>'''

    # 为每个阶段生成锚点 id，供侧边目录跳转
    def anchor(gname, i):
        return f'g{i}'
    toc_items=[]
    section_parts=[]
    for i,(gname,gsub,nums,tone,desc) in enumerate(GROUPS):
        aid=anchor(gname,i)
        # 目录项体现完整阶段代号（如 P1-A），用 <b> 突出代号部分
        code, _, label = gname.partition('·')
        toc_items.append(f'<a href="#{aid}"><span class="t-code">{esc(code.strip())}</span><span class="t-name">{esc(label.strip())}</span><span class="t-wk">W{min(nums)}-{max(nums)}</span></a>')
        section_parts.append(
            f'<h2 id="{aid}">{gname} <span style="font-size:13px;color:var(--ink2);font-weight:400">· {gsub}</span></h2>\n'
            + f'<div class="stage-desc">{desc}</div>\n'
            + '\n'.join(card(n, tone) for n in nums)
        )
    toc_items.append('<a href="#gextra"><span class="t-code">附</span><span class="t-name">衍生可视化</span><span class="t-wk">6 项</span></a>')
    sections='\n'.join(section_parts)
    # 专题可视化卡片加到末尾
    sections += '''
<h2 id="gextra">衍生 · 专题可视化</h2>
<a class="card" href="topics/01-softmax/softmax.html">
  <div class="top"><h3>softmax / sigmoid · 分类输出层专题</h3><span class="wk">W03 衍生</span></div>
  <p>六个交互实验：互斥 vs 独立、softmax 四步算术、one-hot 掩码、−log 罚分曲线、梯度 dZ=probs−Y 正负、为什么配交叉熵不配 MSE。</p>
  <div class="tags"><span class="tag ok">数字实时算</span><span class="tag">自包含离线可开</span></div>
</a>
<a class="card" href="topics/02-mnist/mnist.html">
  <div class="top"><h3>MNIST 训练 · 五个可视化视角</h3><span class="wk">P1-A 衍生</span></div>
  <p>本地 MNIST 真实训练 softmax 回归：输入样本、权重模板（W 每列 reshape 28×28）、单图概率演化、loss/acc 曲线、混淆矩阵。</p>
  <div class="tags"><span class="tag ok">真实训练 test 90.3%</span><span class="tag">自包含离线可开</span></div>
</a>
<a class="card" href="topics/03-relu/relu.html">
  <div class="top"><h3>ReLU 非线性 · 从一处折到弯曲边界</h3><span class="wk">W04 衍生</span></div>
  <p>七个交互实验：环形分布为何直线切不开、ReLU 闸门、一处折即非线性、三个 ReLU 叠加成山峰、逐点相加切片、用真实 ReLU 加权和逼近具体函数（公式实时显示）、为什么选 ReLU。</p>
  <div class="tags"><span class="tag ok">分量三色+三线型区分</span><span class="tag">自包含离线可开</span></div>
</a>
<a class="card" href="topics/04-mlp-train/mlp-train.html">
  <div class="top"><h3>MLP 训练 · 聚焦式全过程</h3><span class="wk">W04 衍生</span></div>
  <p>真实 MNIST 训练 64→12→10（结构同构缩小版），五个可切换视图：输入像素板 / 单神经元逐项计算 / 10 类概率 / dZ 反向追责 / 训练曲线；共享轮次滑块，同一张图从瞎猜到答对。大图清晰、数字真实。</p>
  <div class="tags"><span class="tag ok">真实训练导出</span><span class="tag">自包含离线可开</span></div>
</a>
<a class="card" href="topics/05-boundary-2d/boundary-2d.html">
  <div class="top"><h3>决策边界怎么长出来 · 2D 训练</h3><span class="wk">W04 衍生</span></div>
  <p>80 个二维点、10 类，真实训练 2→12→10：看决策边界从一团乱色块，一步步长成 10 块清晰区域，把每类点圈进自己地盘。Playground 式，一键播放/单步/拖进度。</p>
  <div class="tags"><span class="tag ok">真实训练 13.8%→98.8%</span><span class="tag">自包含离线可开</span></div>
</a>
<a class="card" href="weekly/week-04/code-walkthrough.html">
  <div class="top"><h3>逐行读懂 week-04 代码 · 矩阵方块图</h3><span class="wk">W04 衍生</span></div>
  <p>专门帮助理解代码：把 b_ex_mlp_mnist.py 每一步画成矩阵方块——初始化形状、forward 四步、relu 逐格/softmax 逐行、backward 七行。点任意格子看计算来源。</p>
  <div class="tags"><span class="tag ok">代码理解专用</span><span class="tag">点格子看来源</span></div>
</a>
<a class="card" href="weekly/week-05/code-walkthrough.html">
  <div class="top"><h3>逐行读懂 week-05 代码 · PyTorch 批注</h3><span class="wk">W05 衍生</span></div>
  <p>覆盖 b_ex_pytorch_fundamentals.py 与 d_ex_train_loop.py 两个文件：左侧完整源码、右侧审阅式批注，含 autograd 计算图、nn.Module 形状流水线、参数量对照、CrossEntropyLoss 与 zero_grad 交互推演。</p>
  <div class="tags"><span class="tag ok">代码理解专用</span><span class="tag">点格子看来源</span></div>
</a>'''

    html=f'''<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>CV 学习笔记 · 全 36 周阅读视图</title><style>
:root{{--bg:#f7f8fa;--card:#fff;--ink:#1f2430;--ink2:#5b6474;--line:#e3e7ee;--accent:#2563eb;--accent-bg:#eaf1ff;--ok:#0f9d58;--ok-bg:#e6f6ed;--warn:#c77700;--warn-bg:#fff3e0;--code:#f2f4f8;--shadow:0 1px 3px rgba(16,24,40,.06),0 6px 20px rgba(16,24,40,.04)}}
@media(prefers-color-scheme:dark){{:root{{--bg:#0f1218;--card:#181d26;--ink:#e6eaf2;--ink2:#9aa6b8;--line:#2b3340;--accent:#6ea8fe;--accent-bg:#1b2b45;--ok:#5bd6a0;--ok-bg:#14362a;--warn:#f0b35a;--warn-bg:#3a2c14;--code:#111620;--shadow:0 1px 2px rgba(0,0,0,.4)}}}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.75 -apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Microsoft YaHei',sans-serif}}
.wrap{{max-width:1500px;margin:0 auto;padding:0 32px 80px;display:grid;grid-template-columns:320px minmax(0,1fr);gap:44px;align-items:start}}
header{{grid-column:1/-1;padding:44px 0 26px;border-bottom:1px solid var(--line);margin-bottom:30px}}
@media(max-width:860px){{.wrap{{display:block;padding:0 20px 60px}}header{{margin-bottom:20px}}}}
.kicker{{color:var(--accent);font-weight:600;font-size:13px;letter-spacing:.06em}}h1{{font-size:32px;margin:8px 0 6px}}.sub{{color:var(--ink2);font-size:16px;max-width:640px}}
.toc{{position:sticky;top:24px;border:1px solid var(--line);border-radius:14px;background:var(--card);padding:14px 10px;box-shadow:var(--shadow)}}
.toc .cap{{font-size:12px;color:var(--ink2);padding:0 10px 8px;margin:0;border-bottom:1px solid var(--line);text-align:left}}
.toc nav{{display:flex;flex-direction:column;gap:2px;margin-top:8px;max-height:calc(100vh - 140px);overflow-y:auto}}
.toc nav a{{display:grid;grid-template-columns:60px minmax(0,1fr) 62px;align-items:center;column-gap:6px;color:var(--ink2);text-decoration:none;font-size:13px;padding:8px 10px;border-radius:8px;line-height:1.4;white-space:nowrap}}
.toc nav a:hover{{background:var(--code);color:var(--accent)}}
.toc nav a .t-code{{color:var(--accent);font-weight:700;font-size:12px}}
.toc nav a .t-name{{overflow:hidden;text-overflow:ellipsis}}
.toc nav a .t-wk{{font-size:11px;color:var(--muted-foreground);text-align:right;font-variant-numeric:tabular-nums}}
.stage-desc{{background:var(--code);border:1px solid var(--line);border-radius:10px;padding:11px 15px;margin:8px 0 16px;font-size:13.5px;line-height:1.8;color:var(--ink2)}}
.stage-desc b{{color:var(--accent);font-weight:600}}
.main{{min-width:0}}
@media(max-width:860px){{.toc{{position:static;margin-bottom:24px}}.toc nav{{flex-direction:row;flex-wrap:wrap;max-height:none}}.toc nav a{{white-space:nowrap}}}}
h2{{font-size:20px;margin:38px 0 14px;scroll-margin-top:20px}}
.card{{display:block;text-decoration:none;color:inherit;background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin:12px 0;box-shadow:var(--shadow);transition:border-color .15s,transform .15s}}
.card:hover{{border-color:var(--accent);transform:translateY(-2px)}}
.card .top{{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}}
.card h3{{margin:0;font-size:17px}}.card .wk{{color:var(--accent);font-weight:700;font-size:12px}}
.card p{{color:var(--ink2);margin:7px 0 10px;font-size:14px}}
.tags{{display:flex;flex-wrap:wrap;gap:7px}}.tag{{font-size:12px;padding:3px 10px;border-radius:16px;background:var(--code);color:var(--ink2)}}
.tag.ok{{background:var(--ok-bg);color:var(--ok)}}.tag.warn{{background:var(--warn-bg);color:var(--warn)}}
.path{{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:20px 22px;margin:18px 0}}
.path svg{{width:100%;height:auto;display:block}}
.note{{border-left:3px solid var(--accent);background:var(--accent-bg);border-radius:0 10px 10px 0;padding:12px 18px;margin:14px 0}}
code{{font-family:'SFMono-Regular',Consolas,monospace;font-size:.9em;background:var(--code);padding:2px 6px;border-radius:5px}}
.foot{{color:var(--ink2);font-size:13px;margin-top:36px;border-top:1px solid var(--line);padding-top:18px}}
</style></head><body><div class="wrap">
<header>
  <div class="kicker">CV 学习路线 · 全 36 周阅读视图（派生）</div>
  <h1>从 OCR 工具到完整 OCR 系统</h1>
  <div class="sub">全 36 周学习材料的网页阅读/练习视图，按阶段分组。每周一个自包含 HTML，双击离线可开。<b>知识以 MD 真相源为准</b>；week-03 为已实跑回填的完整笔记，week-04~36 为提前备好的预习视图（知识完整、实测留占位、演示数字 JS 实时算）。</div>
</header>
<aside class="toc"><div class="cap">阶段目录</div><nav>{''.join(toc_items)}</nav></aside>
<main class="main">
<div class="path">{svg}</div>
{sections}
<div class="note"><b>真相源在 MD</b>　所有知识点、公式、结论都在 <code>weekly/week-NN/notes.md</code> 维护（单一可维护版本）。本目录 HTML 由 AI 从 MD <b>派生</b>，不手工维护两份；MD 变更后按 <a href="weekly-html/README.md" style="color:var(--accent)">weekly-html/README.md</a> 规则重新生成。一句话：<b>HTML 是更好的练习载体，Markdown 是更好的知识载体</b>。</div>
<div class="foot">CV 学习笔记 · 36 周全自包含 HTML（无外部依赖、可离线打开、可单独拷走）· 主题随系统深浅色自动切换 · 由 weekly/_gen/build_index.py 从真相源生成</div>
</main>
</div></body></html>'''
    out=os.path.join(ROOT,'index.html')
    open(out,'w',encoding='utf-8').write(html)
    print('built index.html with 36 weeks in', len(GROUPS),'groups + sidebar TOC')

if __name__=='__main__':
    build()
