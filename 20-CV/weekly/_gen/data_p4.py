# -*- coding: utf-8 -*-
"""week 23-30 · P4 OCR 核心技术：文字检测 + 文字识别 + 端到端 + 鲁棒性"""
from common import flow_svg, concept_cards, quiz_html, steps_html

WEEKS={}

WEEKS[23]=dict(
 num=23, stage='P4 · 文字检测（上）', title='文字检测任务与 EAST',
 sub='终于进入 OCR 核心！文字检测 = 找图中文字位置，是目标检测的特例。先看简单的 EAST，再进 DBNet。',
 prereq='P3 完成（懂检测/分割/序列建模）',
 milestone='讲清文字检测与普通检测的差异，跑通 EAST/检测 demo',
 position='P4 重头戏开始。文字检测的输出常是四边形（不只是矩形框），且文字密集、大小不一。EAST 是简单高效的代表，DBNet 是工业界主流（week-24）。',
 badcase='翻出 P0 bad case：漏检的文字、框歪的文字行。现在你能用检测语言（召回/IoU/后处理）解释它们了吗？P4 每周都回看这些。',
 goal='理解文字检测任务特点，跑通一个文字检测模型（EAST 或 PaddleOCR 检测模块）。',
 order_table='| 1 | `a_textdet_demo.py` | 模块 A · Day 1 | 脚手架：PaddleOCR 检测模块跑通 |\n| 2 | `b_ex_text_det.py` | 模块 B · Day 2-周末 | 练习：TODO 四边形框/后处理 |\n| — | `data_utils.py` | 共享 | 脚手架：框可视化 |',
 days=[('Day 1','1.5h','文字检测 vs 通用检测；跑 PaddleOCR 检测'),('Day 2','1.5h','四边形框表示 vs 矩形 bbox'),('Day 3','1.5h','EAST 思路：全卷积 + 像素级预测'),('Day 4','1.5h','后处理：阈值 + 连通域/多边形'),('Day 5','1h','密集/倾斜文字测试'),('周末','4-6h','检测 bad case 归因 + 回看')],
 mods_md=[
  '### 模块 A · 文字检测特点（Day 1）\n**概念**：文字区域常是倾斜四边形、密集排列、尺度跨度大。PaddleOCR 检测：`ocr = PaddleOCR(...); ocr.det` 或 `PaddleOCR.det_models`。\n**产出**：跑通检测，看到文字框。',
  '### 模块 B · EAST 与表示（Day 2-4）\n**概念**：EAST 用全卷积网络直接预测每个像素是否文字 + 到四边的距离/角度，后处理得四边形。文字区域表示：四边形 box（四点）vs 像素掩码（DBNet）。\n**产出**：理解四边形框后处理。',
 ],
 resources=[('EAST 论文','https://arxiv.org/abs/1704.00750'),('PaddleOCR 检测文档','https://github.com/PaddlePaddle/PaddleOCR/blob/release/2.7/doc/doc_ch/detection.md'),('ICDAR 2015','https://rrc.cvc.uab.es/')],
 checklist=['文字检测 vs 通用检测讲得出','PaddleOCR 检测跑通','四边形框表示理解','EAST 思路说得出','后处理流程理解','bad case 检测归因'],
 pitfalls=['文字框常是四边形/多边形，不是简单矩形','密集文字 NMS 要小心（week-15 经验）','倾斜文字需要角度信息','检测只找位置，不认字（识别在 week-26+）','小字检测用高分辨率输入'],
 notes_body='''## 一句话总结
文字检测 = 找文字位置，是通用检测特例：框常是倾斜四边形、文字密集、尺度跨度大。EAST 是简单代表，DBNet 是主流。

## 文字检测 vs 通用检测
- 目标从"物体"变成"文字区域"：框常是四边形（倾斜文本），不是轴对齐矩形。
- 文字密集、大小差异大、可能竖排/弯曲。
- 后处理要输出多边形或四点框。

## EAST 思路
全卷积网络直接预测：每像素是否文字（score）+ 到文本框四边的距离 + 角度。后处理（阈值、连通域、多边形回归）得四边形框。

## 文字区域表示
- 四边形 box（四点坐标）：EAST、TextBox++ 等。
- 像素级掩码 + 二值化：DBNet（week-24），更灵活。

## 与 P2 的关系
P2 的检测概念（bbox/IoU/NMS/mAP）和分割（U-Net/概率图）全用得上——文字检测就是它们的特化。

## bad case 回看
漏检：召回低，查小字/密集/阈值；框歪：定位/角度问题；重复框：NMS。用 P2 的诊断语言。''',
 sections=[
  ('map','文字检测在 OCR 里的位置', '<div class="figure">'+flow_svg([
    ('输入图像','含文字的场景图','plain'),
    ('文字检测（本周）','找文字区域：四边形框','accent'),
    ('裁剪文字区域','按框裁出每个文字行','ok'),
    ('文字识别（week-26+）','图→字符串','warn'),
    ('端到端（week-29）','检测+识别拼起来','accent'),
   ])+'<div class="cap">图 1 · OCR 流水线与文字检测的位置</div></div>'),
  ('diff','文字检测的独特性', concept_cards([
    ('文字框为什么常是四边形？','文字可能倾斜、旋转、透视变形，轴对齐矩形框不准，四点四边形能贴合。'),
    ('EAST 怎么检测文字？','全卷积直接预测每像素是否文字 + 到四边的距离和角度，后处理回归出四边形。'),
    ('文字检测和普通检测的关系？','特例：类别主要是"文字"，框形式不同（四边形），后处理不同。P2 概念全部复用。'),
   ])),
  ('quiz','自测题', quiz_html([
    ('1. 文字检测 vs 通用检测的差异？','文字框常是倾斜四边形、文字密集、尺度跨度大。'),
    ('2. EAST 的核心思路？','全卷积预测像素文字分数+到边距离+角度，后处理得四边形。'),
    ('3. 文字区域有哪两种表示？','四边形四点框（EAST）或像素掩码+二值化（DBNet）。'),
    ('4. 检测阶段能识别字吗？','不能。检测只定位，识别是后续（CRNN 等）。'),
   ])),
  ('next','通向 week-24', '<div class="note ok">EAST 之后学工业界主流 DBNet：可微二值化让文字分割端到端训练——把你 week-17 学的文本行分割升级成可训练的检测头。</div>'),
 ],
 exercise='''"""
【导读】week-23 练习 · 模块 B（Day 2-周末）· 核心练习：TODO 自己填
先修：week-17 b_ex_text_seg.py｜后续：week-24 b_ex_dbnet.py
运行：python b_ex_text_det.py
观察：文字四边形框可视化
"""
import numpy as np, cv2
from data_utils import det_postprocess

def quad_from_offsets(score_map, geo_map, thresh=0.5):
    """EAST 风格：从分数图+偏移图还原四边形框。"""
    # TODO 1: score_map > thresh 的像素作候选
    # TODO 2: 连通域 + 每区域根据 geo_map 回归四点
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 3: 跑 PaddleOCR 检测拿结果，画四边形框到 output/
    # TODO 4: 对密集/倾斜文字图测试，统计漏检/框歪
    raise NotImplementedError
''',
)

WEEKS[24]=dict(
 num=24, stage='P4 · 文字检测（中）', title='DBNet 可微二值化',
 sub='工业界主流文字检测：把"阈值化"改成可微操作，让分割和检测端到端训练——你 week-17 文本分割的升级版。',
 prereq='第 23 周（懂文字检测任务/EAST）',
 milestone='讲清 DBNet 流程与可微二值化，跑通 DBNet 检测',
 position='DBNet 是 P4 检测的难点与重点。核心创新"可微二值化（DB）"解决了 week-17 提到的硬阈值不可导问题——分割头能端到端训练，检测更准。',
 badcase='DBNet 对小/密集文字更友好（week-15 的经验用上了）。回看你的密集小字漏检：DBNet 的自适应阈值能改善吗？',
 goal='理解 DBNet 的概率图、阈值图、二值化图三分支，跑通 PaddleOCR DBNet 检测。',
 order_table='| 1 | `a_db_viz.py` | 模块 A · Day 1 | 脚手架：三分支可视化 |\n| 2 | `b_ex_dbnet.py` | 模块 B · Day 2-周末 | 练习：TODO DB 损失/后处理 |\n| — | `data_utils.py` | 共享 | 脚手架：可视化 |',
 days=[('Day 1','1.5h','DBNet 三分支：概率图/阈值图/二值图'),('Day 2','1.5h','可微二值化 DB 原理（理解，不硬推）'),('Day 3','1.5h','DB loss：可训练的关键'),('Day 4','1.5h','后处理：二值图→连通域→框'),('Day 5','1h','跑 PaddleOCR DBNet 检测'),('周末','4-6h','密集/小字测试 + bad case 回看')],
 mods_md=[
  '### 模块 A · DBNet 结构（Day 1-2）\n**概念**：主干（ResNet+FPN）出三个分支：概率图 P（每像素是文字概率）、阈值图 T（每像素自适应阈值）、二值图 B̂（用 DB 从 P/T 算出）。\n**产出**：可视化三分支。',
  '### 模块 B · 可微二值化（Day 3-周末）\n**概念**：硬二值化 `B = 1[P>T]` 不可导。DB 用 `B̂ = 1/(1+exp(-k(P-T)))` 近似（k 大时接近阶跃但可导），让训练能回传。\n**产出**：跑通 DBNet，理解可微为何关键。',
 ],
 resources=[('DBNet 论文','https://arxiv.org/abs/1911.08947'),('PaddleOCR DBNet 文档','https://github.com/PaddlePaddle/PaddleOCR/blob/release/2.7/doc/doc_ch/detection.md'),('DBNet 解读（知乎等搜）','B/知乎搜「DBNet 可微二值化」')],
 checklist=['三分支作用讲得清','可微二值化原理理解','DB loss 作用','后处理流程','DBNet 检测跑通','密集小字测试 + 回看'],
 pitfalls=['DB 的核心是让二值化可导，能端到端训','阈值图是自适应的（每像素不同），非全局固定','推理时用二值图或概率图做后处理','k 控制二值化陡峭程度','别硬推 DB 公式，理解"近似阶跃但可导"即可'],
 notes_body='''## 一句话总结
DBNet = 分割文字概率图 + 可微二值化。DB 把"硬阈值"换成可导的近似阶跃，让整个检测头端到端训练。

## 三分支
- 概率图 P：每像素是文字的概率（来自分割）。
- 阈值图 T：每像素自适应阈值（不同位置不同）。
- 二值图 B̂：由 P、T 经 DB 算出的近似二值结果。

## 可微二值化（DB）——核心创新
- 硬二值化：`B=1 if P>T else 0`，阶跃函数，不可导 → 训练时梯度断在阈值这步。
- DB：`B̂ = 1/(1+exp(-k(P−T)))`，用 sigmoid 近似阶跃（k 越大越像阶跃），**处处可导**。
- 好处：分割与后处理能一起端到端训练，检测更准、对小/密集文字更友好。

## DB loss
概率图、二值图、阈值图各有损失，联合优化。二值图用"近似二值交叉熵"，可导是关键。

## 后处理
推理时对二值图（或概率图）连通域分析 → 膨胀（把断开的文字连起来）→ 外接框。

## 与 week-17 的关系
week-17 文本分割的硬阈值不可导问题，DBNet 用可微二值化解决——这就是我当初埋的伏笔。

## bad case 回看
密集小字：自适应阈值 + DB 让边缘更清晰。但输入对比度丢了（反光）仍救不回 → 数据增强。''',
 sections=[
  ('map','DBNet 流程', '<div class="figure">'+flow_svg([
    ('主干 (ResNet+FPN)','提取多尺度特征','plain'),
    ('概率图 P + 阈值图 T','两个预测分支','accent'),
    ('DB: B̂=sigmoid(k(P−T))','可微二值化（核心创新）','warn'),
    ('DB loss 端到端训练','三图联合优化','ok'),
    ('后处理 → 文字框','连通域+膨胀+外接框','accent'),
   ])+'<div class="cap">图 1 · DBNet 三分支与可微二值化</div></div>'),
  ('db','可微二值化 DB（可拖 k）', steps_html('理解 DB',[
    ('硬阈值','B = 1[P>T]：阶跃函数，不可导，训练梯度断在这里。','这是 week-16/17 分割遇到的问题'),
    ('可微近似','B̂ = 1/(1+exp(−k(P−T)))：sigmoid 近似阶跃，处处可导。','k 越大越接近硬阈值'),
    ('端到端','因为可导，分割头和二值化能一起训练 → 检测更准。','这就是 DBNet 的核心贡献'),
   ])),
  ('three','三分支理解', concept_cards([
    ('概率图和阈值图分别是什么？','概率图 P 是每像素是文字的概率；阈值图 T 是每像素自适应阈值，让不同位置用不同阈值。'),
    ('为什么要自适应阈值？','全局固定阈值难兼顾文字边缘和内部、不同亮度区域。自适应阈值更鲁棒。'),
    ('DBNet 为什么对小/密集文字友好？','端到端训练让概率图质量高、边缘清晰，二值化更准，连通域不易粘连或断裂。'),
   ])),
  ('quiz','自测题', quiz_html([
    ('1. DBNet 三分支？','概率图 P、阈值图 T、二值图 B̂。'),
    ('2. 可微二值化解决什么问题？','硬阈值不可导，DB 用 sigmoid 近似阶跃使其可导，实现端到端训练。'),
    ('3. 阈值图为什么自适应？','每像素不同阈值，比全局固定阈值更鲁棒（应对亮度/边缘差异）。'),
    ('4. DBNet 和 week-17 文本分割的关系？','week-17 硬阈值不可导是伏笔，DBNet 用可微二值化解决。'),
   ])),
  ('next','通向 week-25', '<div class="note ok">理解 DBNet 原理了。下周在业务数据/公开集上微调检测头，动手调阈值与后处理——从"懂"到"会调"。</div>'),
 ],
 exercise='''"""
【导读】week-24 练习 · 模块 B（Day 2-周末）· 核心练习：TODO 自己填
先修：week-23 b_ex_text_det.py｜后续：week-25 b_ex_dbnet_finetune.py
运行：python b_ex_dbnet.py
观察：P/T/B̂ 三分支可视化 + 检测框
"""
import torch, torch.nn as nn, numpy as np

def differentiable_binarize(P, T, k=50):
    # TODO 1: B̂ = 1/(1+exp(-k(P-T)))  可导
    raise NotImplementedError

def db_loss(P, T, B_hat, gt_prob, gt_thresh, gt_mask):
    # TODO 2: 概率图 BCE + 二值图近似 BCE + 阈值图 L1（查 DBNet 论文/文档）
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 3: 造 P/T 张量验证 DB 输出接近硬阈值但可导（能 backward）
    # TODO 4: 跑 PaddleOCR DBNet 检测，可视化三分支
    raise NotImplementedError
''',
)

WEEKS[25]=dict(
 num=25, stage='P4 · 文字检测（下）', title='检测头微调与后处理调优',
 sub='在业务数据/公开集上微调 DBNet 检测头，动手调阈值与后处理——从"懂原理"到"会调效果"。',
 prereq='第 24 周（懂 DBNet）',
 milestone='微调过检测头，能调阈值/后处理优化小目标/密集目标',
 position='P4 检测的落地周。微调让检测适配你的域数据，后处理（阈值、膨胀、NMS、框过滤）决定最终框质量——bad case 常出在这里。',
 badcase='拿你的真实域数据微调后，看漏检/误检是否改善。这是"会调 OCR"（L2）的核心能力：知道是数据问题还是后处理问题。',
 goal='微调 DBNet 检测头，系统调后处理参数，量化前后差异。',
 order_table='| 1 | `a_det_eval.py` | 模块 A · Day 1 | 脚手架：检测 mAP/召回评估 |\n| 2 | `b_ex_dbnet_finetune.py` | 模块 B · Day 2-周末 | 练习：TODO 微调+后处理调优 |\n| — | `data_utils.py` | 共享 | 脚手架：数据/评估 |',
 days=[('Day 1','1.5h','准备业务/公开检测集，评估基线'),('Day 2','1.5h','PaddleOCR 检测头微调配置'),('Day 3','1.5h','微调训练，看 mAP 变化'),('Day 4','1.5h','后处理调参：阈值/膨胀/NMS/框过滤'),('Day 5','1h','小目标/密集目标专项测试'),('周末','4-6h','前后对比报告 + bad case 归因')],
 mods_md=[
  '### 模块 A · 微调准备（Day 1-2）\n**概念**：准备带标注的业务数据（或 ICDAR），用 PaddleOCR 微调检测头。评估看 precision/recall/mAP。\n**产出**：基线评估结果。',
  '### 模块 B · 微调与后处理（Day 3-周末）\n**概念**：微调训练适配域数据。后处理参数：二值化阈值、膨胀核大小（连断开文字）、NMS 阈值（密集文字）、最小框面积过滤。\n**产出**：微调+调参后 mAP/召回，对比报告。',
 ],
 resources=[('PaddleOCR 检测微调文档','https://github.com/PaddlePaddle/PaddleOCR/blob/release/2.7/doc/doc_ch/detection.md'),('ICDAR 数据集','https://rrc.cvc.uab.es/')],
 checklist=['准备检测数据集+基线评估','检测头微调跑通','后处理参数系统调优','小目标/密集专项测试','前后对比报告','bad case 归因'],
 pitfalls=['微调数据标注质量是上限，先查标注','阈值高漏检低误检，阈值低反之','膨胀核太大把相邻文字连一起','密集文字 NMS 阈值要小','别只看 mAP，看召回（漏检）'],
 notes_body='''## 一句话总结
微调让检测适配域数据；后处理（阈值/膨胀/NMS/过滤）决定最终框质量。bad case 常出在后处理，要系统调。

## 检测头微调
用业务数据（带文字框标注）微调预训练检测模型，让它适配你的字体/背景/尺度。评估看 precision/recall/mAP，尤其关注召回（漏检）。

## 后处理参数
- 二值化阈值：高 → 漏检少误检？实际高阈值更保守（少误检、多漏检）；低阈值反之。
- 膨胀核：把断开的文字笔画/行连起来；太大把相邻行连一起。
- NMS 阈值：密集文字要小，避免误删。
- 最小框面积：过滤噪声小框。

## 调参方法
固定其他，一次调一个参数，看 mAP/召回变化（控制变量）。针对 bad case 类型调对应参数。

## bad case 归因
漏检 → 阈值/小目标/数据；误检 → 阈值/噪声；框断 → 膨胀核；重复 → NMS。

## L2"会调"的体现
知道问题是数据还是后处理、知道调哪个参数——从"能跑"到"能救"。''',
 sections=[
  ('map','检测调优闭环', '<div class="figure">'+flow_svg([
    ('基线评估','mAP / 召回，定位薄弱场景','plain'),
    ('检测头微调','业务数据适配域','accent'),
    ('后处理调参','阈值/膨胀/NMS/过滤','warn'),
    ('专项测试','小目标/密集/倾斜','ok'),
    ('对比+归因','前后差异 + bad case','accent'),
   ])+'<div class="cap">图 1 · 检测调优闭环</div></div>'),
  ('post','后处理参数', concept_cards([
    ('二值化阈值怎么调？','高阈值更保守（少误检、多漏检），低阈值反之。按 bad case 类型（漏检 vs 误检）调。'),
    ('膨胀核的作用与风险？','连接断开的文字笔画/行；太大把相邻文字连成一坨。'),
    ('密集文字 NMS 怎么调？','调小阈值，避免把挨得近的文字行互相删掉。'),
    ('微调为何重要？','通用模型有域偏差，业务数据微调让字体/背景/尺度适配你的场景。'),
   ])),
  ('quiz','自测题', quiz_html([
    ('1. 漏检多该调什么？','阈值调低、检查小目标/数据、增强。'),
    ('2. 膨胀核太大会怎样？','相邻文字行被连成一个框。'),
    ('3. 密集文字 NMS 阈值怎么设？','偏小，避免误删相邻文字。'),
    ('4. 什么是"会调 OCR"（L2）？','知道 bad case 是数据还是后处理问题、知道调哪个参数。'),
   ])),
  ('next','通向 week-26', '<div class="note ok">检测三周完成（EAST/DBNet/微调）。P4 下半转入文字识别：CRNN = CNN+RNN+CTC，把文字图转成字符串——本计划最重头的技术。</div>'),
 ],
 exercise='''"""
【导读】week-25 练习 · 模块 B（Day 2-周末）· 核心练习：TODO 自己填
先修：week-24 b_ex_dbnet.py｜后续：week-26 b_ex_crnn.py
运行：python b_ex_dbnet_finetune.py
观察：微调前后 mAP/召回对比
"""
from data_utils import eval_det, sweep_postprocess

def finetune_and_eval(config):
    # TODO 1: 用 PaddleOCR 微调检测头（配置数据路径/epoch）
    # TODO 2: 基线评估 eval_det（mAP/召回）
    raise NotImplementedError

def tune_postprocess(results):
    # TODO 3: sweep 阈值/膨胀核/NMS，控制变量，记录 mAP/召回
    # TODO 4: 对漏检/误检/框断/重复四类 bad case 各调对应参数
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 5: 跑微调+调参，写前后对比报告
    raise NotImplementedError
''',
)

WEEKS[26]=dict(
 num=26, stage='P4 · 文字识别（上）', title='CRNN 识别器结构',
 sub='文字识别把图转成字符串。CRNN = CNN 提特征 + RNN 序列建模 + CTC 对齐，经典 baseline。',
 prereq='第 25 周（检测完成）、P3 序列建模',
 milestone='讲清 CRNN 三段结构，跑通 CRNN 识别',
 position='P4 最重头的技术。CRNN 把"图像识别"转成"序列识别"：CNN 提每列特征，RNN 读序列，CTC 解决对齐。week-22 已读过结构图，本周落地。',
 badcase='识别错字分两类：字形认错（识别问题）vs 顺序乱（序列问题）。CRNN 的 CNN 管字形、RNN 管顺序——归因时能对上号。',
 goal='理解并跑通 CRNN，能讲清 CNN/RNN/CTC 三段各自作用。',
 order_table='| 1 | `a_crnn_probe.py` | 模块 A · Day 1 | 脚手架：特征序列形状探查 |\n| 2 | `b_ex_crnn.py` | 模块 B · Day 2-周末 | 练习：TODO 搭 CRNN |\n| — | `data_utils.py` | 共享 | 脚手架：字符字典/编码 |',
 days=[('Day 1','1.5h','识别任务定义 + 字符字典/CTC Blank'),('Day 2','1.5h','CNN 提列特征：H→1，得特征序列'),('Day 3','1.5h','RNN 读序列 + 每列字符分布'),('Day 4','1.5h','CTC 解码入门（week-27 详学）'),('Day 5','1h','跑通 CRNN 识别'),('周末','4-6h','结构讲解 + bad case 识别归因')],
 mods_md=[
  '### 模块 A · 识别任务与字典（Day 1）\n**概念**：输入文字行图，输出字符序列。字符表（字典）把字符映射成索引，加一个 CTC blank 符号。\n**产出**：看懂字典与标签编码。',
  '### 模块 B · CRNN 三段（Day 2-周末）\n**概念**：CNN 把图 `(H,W,C)` 变成特征序列 `(T, feat)`（高度压到 1，保留宽度 T）；RNN（双向 LSTM）读序列出每列字符分布；CTC 把分布转成字符串（去重复+去 blank）。\n**产出**：搭 CRNN，跑通识别。',
 ],
 resources=[('CRNN 论文','https://arxiv.org/abs/1507.05717'),('PaddleOCR 识别文档','https://github.com/PaddlePaddle/PaddleOCR/blob/release/2.7/doc/doc_ch/recognition.md'),('Distill CTC（下周细看）','https://distill.pub/2017/ctc/')],
 checklist=['字符字典/CTC blank 理解','CNN 提列特征 shape 说得出','RNN 段作用','CTC 解码初步','CRNN 跑通','三段作用能讲清'],
 pitfalls=['CNN 把高度压到 1，保留宽度作为序列长度','CTC 需要 blank 符号处理对齐','RNN 常用双向（看左右上下文）','识别输入是裁剪后的文字行，不是整图','每列输出是字符概率分布，长度 T 与文字长度不同'],
 notes_body='''## 一句话总结
CRNN = CNN（图像→列特征序列）+ RNN（读序列、建模顺序）+ CTC（对齐、图→字符串）。经典 OCR 识别 baseline。

## 三段结构
1. **CNN 特征提取**：把文字行图 `(H,W,C)` 卷积到高度=1，得到 `(T, feat)` 特征序列——每列对应原图一个横向位置的特征。
2. **RNN 序列建模**：双向 LSTM 读特征序列，输出每个时间步的字符概率分布（字典大小+1 个 blank）。
3. **CTC 解码**：把概率序列转成字符串（collapse 重复、去 blank）。解决"特征序列长度 T ≠ 文字长度"的对齐问题。

## 为什么这样设计
- 图像横向有顺序（文字从左到右）→ 用序列模型。
- 每个字符对应多少列不确定（字宽不一）→ 用 CTC 自动对齐，无需字符级标注。

## 字符字典与 blank
字典把字符映射成索引。CTC 额外加 blank（空白）符号，用于表示"这里没有字符/分隔重复字符"。

## bad case 回看
字形认错 → CNN 特征/训练数据问题；顺序乱 → RNN 段问题；连字被拆/重复字符错 → CTC 解码问题。三段对应三类错，归因清晰。''',
 sections=[
  ('map','CRNN 结构', '<div class="figure">'+flow_svg([
    ('文字行图像','(H,W,C) 裁剪后的行','plain'),
    ('CNN → 列特征序列','(T, feat)，高度压到1','accent'),
    ('BiLSTM → 每列字符分布','(T, 字典+blank)','ok'),
    ('CTC 解码','去重复+去blank → 字符串','warn'),
    ('识别结果','有序字符序列','accent'),
   ])+'<div class="cap">图 1 · CRNN = CNN + RNN + CTC</div></div>'),
  ('three','三段作用', concept_cards([
    ('CNN 段做了什么？','把文字行图卷成高度=1 的特征序列，每列是原图一个横向位置的特征。'),
    ('为什么用双向 RNN？','识别当前字符要看左右上下文（字形相似时靠上下文区分），双向能同时看两边。'),
    ('CTC 解决什么问题？','特征序列长度 T 和真实文字长度不等、字符对应哪些列不确定——CTC 自动对齐，不需要字符级位置标注。'),
    ('blank 符号干什么？','表示"无字符"、分隔相同字符（如"11"中间要 blank 才能区分）。'),
   ])),
  ('quiz','自测题', quiz_html([
    ('1. CRNN 三段各干什么？','CNN 提列特征、RNN 建模顺序、CTC 对齐出字符串。'),
    ('2. 为什么 CNN 把高度压到 1？','把二维图转成沿宽度的一维特征序列，供 RNN 按序读取。'),
    ('3. 为什么要双向 RNN？','当前字符需左右上下文区分，双向同时利用两边信息。'),
    ('4. 识别错字怎么按 CRNN 归因？','字形错→CNN/数据；顺序乱→RNN；重复/连字错→CTC 解码。'),
   ])),
  ('next','通向 week-27', '<div class="note ok">CRNN 三段里 CTC 最难。下周专攻 CTC：为什么长度不对齐？CTC 怎么算损失？看 Distill 可视化，理解原理即可，不手推前向-后向。</div>'),
 ],
 exercise='''"""
【导读】week-26 练习 · 模块 B（Day 2-周末）· 核心练习：TODO 自己填
先修：week-22 b_ex_transformer.py｜后续：week-27 b_ex_ctc.py
运行：python b_ex_crnn.py
观察：CRNN 识别文字行
"""
import torch, torch.nn as nn
from data_utils import CHARSET, encode

class CRNN(nn.Module):
    def __init__(self, n_chars):
        super().__init__()
        # TODO 1: CNN：几层 Conv+Pool，把 H 压到 1，通道作特征维
        self.cnn = None
        # TODO 2: BiLSTM：feat → hidden，双向
        self.rnn = None
        # TODO 3: 输出层 hidden → n_chars+1（+blank）
        self.fc = None
    def forward(self, x):
        # TODO 4: x(B,1,H,W) → CNN → (B,T,feat) → BiLSTM → (B,T,n+1)
        raise NotImplementedError

if __name__ == '__main__':
    # TODO 5: 造 batch 跑前向，检查输出 (B,T,n+1)，T 是序列长度
    # TODO 6: 接 week-27 的 CTC loss 训练
    raise NotImplementedError
''',
)

WEEKS[27]=dict(
 num=27, stage='P4 · 文字识别（中）⭐最难', title='CTC Loss 理解',
 sub='本路线最难的数学点：输入特征序列与输出文字长度不对齐，CTC 怎么算损失？理解原理即可，不手推前向-后向。',
 prereq='第 26 周（懂 CRNN 三段）',
 milestone='能回答"长度不对齐 CTC 怎么算损失"，看懂 Distill 可视化',
 position='CTC 是 P4 唯一的高门槛点，但计划明确：有极好的可视化资源（Distill），理解核心问题即可，不用手推前向-后向算法。你要能回答一句话：序列长度不对齐，CTC 怎么算损失。',
 badcase='连写字、重复字符（"11"、"上海"）为什么识别错？CTC 的 blank 和对齐机制正是为这些设计的——理解 CTC 才能诊断这类错。',
 goal='理解 CTC 的对齐问题、blank 机制、贪心解码，跑通 CTCLoss。',
 order_table='| 1 | `a_ctc_viz.py` | 模块 A · Day 1 | 脚手架：CTC 路径可视化（Distill 思想） |\n| 2 | `b_ex_ctc.py` | 模块 B · Day 2-周末 | 练习：TODO CTCLoss/贪心解码 |\n| — | `data_utils.py` | 共享 | 脚手架：编码/解码 |',
 days=[('Day 1','1.5h','看 Distill CTC 可视化，理解对齐问题'),('Day 2','1.5h','blank 符号与对齐路径'),('Day 3','1.5h','CTC 损失直觉：所有合法路径概率和'),('Day 4','1.5h','贪心解码：collapse+去 blank'),('Day 5','1h','torch.nn.CTCLoss 跑通'),('周末','4-6h','CRNN+CTC 训练 + bad case 回看')],
 mods_md=[
  '### 模块 A · 对齐问题与 Distill（Day 1）\n**概念**：特征序列长 T（如 40 列），文字短（如 "cat" 3 字），不知道哪几列对应哪个字。CTC 允许"多列对应一字 + blank"，自动对齐。\n**产出**：看完 Distill，能复述对齐问题。',
  '### 模块 B · blank/路径/解码（Day 2-周末）\n**概念**：对齐路径 = 每列选一个字符或 blank。多条路径 collapse 后都得同一文字（如 c-c-a-a-t、c-a-t 都→"cat"）。CTC loss = 所有能 collapse 成目标的路径概率之和的负对数。解码 = 取每列最大概率 → collapse 重复 → 去 blank。\n**产出**：CTCLoss 跑通，贪心解码实现。',
 ],
 resources=[('Distill CTC 可视化（强烈推荐）','https://distill.pub/2017/ctc/'),('PyTorch CTCLoss','https://pytorch.org/docs/stable/generated/torch.nn.CTCLoss.html'),('CRNN+CTC 实践','https://github.com/PaddlePaddle/PaddleOCR')],
 checklist=['对齐问题说得出（长度不等）','blank 作用理解','CTC loss 直觉（路径概率和）','贪心解码实现','CTCLoss 跑通','能回答"CTC 怎么算损失"'],
 pitfalls=['CTC 不需字符级位置标注，这是它的价值','blank 既表空白又分隔重复字符','CTC loss 对所有合法路径求和（用动态规划高效算，不用你手推）','输入 T 要足够长（≥ 2×文字长度）','贪心解码是近似，beam search 更好但更复杂'],
 notes_body='''## 一句话总结
CTC 解决"特征序列长度 T ≠ 文字长度"的对齐：允许多列对应一字 + blank，对所有能 collapse 成目标的路径概率求和算损失。理解原理，不手推。

## 核心问题：长度不对齐
CRNN 输出 T 个时间步的字符分布（T 可能 40），但文字只有几个字。不知道哪几列对应哪个字，也没有字符级位置标注。

## CTC 的解法
- 引入 **blank**（空白）符号。每列可输出字符或 blank。
- **对齐路径**：T 列各选一个符号，构成一条路径。
- **collapse 规则**：合并连续相同字符 → 去掉 blank。多条不同路径可 collapse 成同一文字（"cat" 可由 c-c-a-a-t、c-−-a-t 等多条路径得到）。

## CTC Loss
目标文字对应的所有合法路径（collapse 后=目标）的概率之和，取负对数 = 损失。训练让这些路径概率变大。
- 路径数爆炸，但用**动态规划（前向-后向算法）**高效计算——**你不需要手推这个**，理解"对所有合法路径求和"即可。

## 解码（推理）
贪心解码：每列取概率最大的符号 → collapse 重复 → 去 blank = 识别结果。（更优的 beam search 更复杂，了解即可。）

## 为什么是"本路线最难的数学"
动态规划的前向-后向推导复杂。但 Distill 的可视化极好，看完能建立直觉。计划要求：**理解原理，不手推**。

## bad case 回看
重复字符（"11"）识别错：需要 blank 分隔，否则 collapse 会把 "11" 变 "1"。连写字：对齐路径模糊，CTC 需更多数据学好。''',
 sections=[
  ('map','CTC 对齐问题', '<div class="figure">'+flow_svg([
    ('特征序列 T 列','比如 40 个时间步的字符分布','plain'),
    ('目标文字较短','比如 "cat" 只有 3 字','warn'),
    ('问题：哪列对应哪字？','无字符级位置标注','warn'),
    ('CTC：多列对一字 + blank','允许重复和空白，自动对齐','accent'),
    ('collapse → 字符串','合并相同+去blank → "cat"','ok'),
   ])+'<div class="cap">图 1 · CTC 如何解决对齐</div></div>'),
  ('path','对齐路径与 collapse（Distill 思想）', steps_html('理解 CTC 路径',[
    ('每列选一个符号','T 列各输出字符或 blank，形成一条对齐路径。','路径长度固定 = T'),
    ('collapse 合并','把连续相同字符合并成一个。','ccaat → cat'),
    ('去掉 blank','blank 表空白，去掉；它也能分隔重复字符。','c-−-a-t → cat（− 是 blank）'),
    ('多条路径同一结果','很多路径 collapse 后都等于目标文字。','CTC loss 对这些路径概率求和'),
   ])),
  ('loss','CTC Loss 直觉', concept_cards([
    ('CTC loss 在算什么？','所有"collapse 后等于目标文字"的路径，概率加起来，取负对数。训练让这个和变大。'),
    ('要用动态规划手推吗？','不用。路径数指数级，框架用前向-后向动态规划高效算。你只需理解"对所有合法路径求和"。'),
    ('blank 为什么能分隔重复字符？','"11" 若直接 collapse 会变 "1"；写成 1-blank-1，collapse 后才是 "11"。'),
    ('贪心解码是什么？','每列取概率最大的符号，再 collapse + 去 blank。快速但近似。'),
   ])),
  ('quiz','自测题', quiz_html([
    ('1. CTC 解决的核心问题？','输入特征序列长度 T 与输出文字长度不等、无字符级标注的对齐问题。'),
    ('2. collapse 规则？','合并连续相同字符 → 去掉 blank。'),
    ('3. CTC loss 怎么算？','所有能 collapse 成目标的路径概率之和的负对数（用动态规划高效算）。'),
    ('4. 重复字符为什么要 blank？','否则 collapse 会把重复字符合并掉；blank 分隔后才是正确重复。'),
   ])),
  ('next','通向 week-28', '<div class="note ok">CTC 理解了。下周看 SVTR（Transformer 识别器）与注意力解码——现代识别器的 SOTA 方向，了解即可。然后 P4 进入端到端。</div>'),
 ],
 exercise='''"""
【导读】week-27 练习 · 模块 B（Day 2-周末）· ⭐P4 最难 · TODO 自己填
先修：week-26 b_ex_crnn.py｜后续：week-28 b_ex_svtr.py
运行：python b_ex_ctc.py
观察：CTCLoss 能训练 CRNN，贪心解码出文字
"""
import torch, torch.nn as nn

def greedy_decode(logits, charset, blank=0):
    """logits:(T, n_chars+1) → 字符串。collapse 重复 + 去 blank。"""
    # TODO 1: 每列 argmax
    # TODO 2: collapse 连续相同
    # TODO 3: 去 blank，映射回字符
    raise NotImplementedError

def ctc_train_step(model, batch, ctc_loss, optimizer):
    """batch=(images, targets, input_lengths, target_lengths)"""
    # TODO 4: logits = model(images)  (B,T,C)
    # TODO 5: loss = ctc_loss(logits.log_softmax(2), targets, input_lengths, target_lengths)
    # TODO 6: backward + step
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 7: 造小 batch 验证 CTCLoss 能反向；greedy_decode('c-c-a-a-t')='cat'
    raise NotImplementedError
''',
)

WEEKS[28]=dict(
 num=28, stage='P4 · 文字识别（下）', title='SVTR 与注意力解码',
 sub='现代识别器方向：用 Transformer/ViT 替代 RNN（SVTR），或用注意力解码。了解 SOTA，知道与 CRNN 的区别。',
 prereq='第 27 周（懂 CTC）、P3 Transformer',
 milestone='了解 SVTR 与注意力解码，知道与 CRNN+CTC 的区别',
 position='识别最后一站。SVTR 把 ViT 思路用于文字识别（切 patch 当序列），注意力解码是另一种解码方式（不依赖 CTC）。了解即可，不必实现到 SOTA。',
 badcase='SVTR 全局建模更强，对弯曲/艺术字更稳（了解）。你的规则印刷体 bad case 用 CRNN 通常够，不必盲目追 SOTA（护栏：够用即可）。',
 goal='了解 SVTR 结构与注意力解码，能与 CRNN+CTC 对比。',
 order_table='| 1 | `a_svtr_probe.py` | 模块 A · Day 1 | 脚手架：SVTR 结构探查/论文图对照 |\n| 2 | `b_ex_svtr.py` | 模块 B · Day 2-周末 | 练习：TODO 了解性实验 |\n| — | `data_utils.py` | 共享 | 脚手架：可视化 |',
 days=[('Day 1','1.5h','SVTR：图像切 patch 当序列（回顾 ViT）'),('Day 2','1.5h','SVTR 的 mixing block 思路（了解）'),('Day 3','1.5h','注意力解码 vs CTC 解码'),('Day 4','1.5h','PaddleOCR 识别模型切换体验'),('Day 5','1h','CRNN/SVTR 对比测试'),('周末','4-6h','识别 bad case 总结 + 回看')],
 mods_md=[
  '### 模块 A · SVTR（Day 1-2）\n**概念**：SVTR 把文字行图切成 patch，用类似 ViT 的 Transformer 块（含局部/全局 mixing）建模，直接输出字符序列。全局感受野强，SOTA。\n**产出**：了解 SVTR 与 CRNN 区别。',
  '### 模块 B · 注意力解码与对比（Day 3-周末）\n**概念**：注意力解码 = 解码时逐步用注意力聚焦特征、生成字符（类似 seq2seq），不依赖 CTC 对齐。CRNN+CTC 简单稳，SVTR 强但重。\n**产出**：对比测试，写结论。',
 ],
 resources=[('SVTR 论文','https://arxiv.org/abs/2205.15931'),('PaddleOCR 识别模型列表','https://github.com/PaddlePaddle/PaddleOCR/blob/release/2.7/doc/doc_ch/recognition.md')],
 checklist=['SVTR 与 CRNN 区别说得出','注意力解码 vs CTC 理解','PaddleOCR 切模型体验','对比测试','识别 bad case 总结'],
 pitfalls=['SVTR 是了解级，不必手写到 SOTA','规则印刷体 CRNN 通常够，别盲目追新（护栏）','注意力解码训练/推理更复杂','SVTR 对弯曲/艺术字更强但更重','按任务够用即可，别自我感动'],
 notes_body='''## 一句话总结
SVTR 用 Transformer（ViT 思路）替代 CRNN 的 RNN 段，全局建模更强；注意力解码是另一种不依赖 CTC 的解码方式。了解 SOTA，知道区别。

## SVTR（了解）
- 把文字行图切成 patch → 序列 → Transformer 块（局部/全局 mixing）→ 字符序列。
- 相比 CRNN 的 RNN，全局感受野更强，对弯曲/艺术字更稳。
- SOTA 但更重，训练和推理成本更高。

## 注意力解码 vs CTC
- CTC：假设字符条件独立、单调对齐，解码简单（greedy/beam search）。
- 注意力解码：解码每步用注意力聚焦特征、逐步生成字符，能建模更灵活的依赖，但更复杂。
- 现代识别器两条路线都有。

## 计划的分寸（护栏）
识别器 SOTA 是"够用即可"的兔子洞边缘：你的规则印刷体 bad case 用 CRNN+CTC 通常够。**只在你工作中的确需要（手写/艺术字）时才深入 SVTR**。

## 识别 bad case 总结（P4 识别段收官）
字形认错→CNN/数据；顺序乱→RNN/序列；重复字符→CTC blank；弯曲/艺术字→可能需要 SVTR（若工作需要）。

## bad case 回看
按 CRNN 三段 + 解码归因后，判断是否需要更强识别器。多数场景 CRNN 够——把精力放在数据质量上。''',
 sections=[
  ('map','识别器演进', '<div class="figure">'+flow_svg([
    ('CRNN (CNN+RNN+CTC)','经典 baseline，简单稳','plain'),
    ('SVTR (ViT 思路)','切 patch + Transformer，全局更强','accent'),
    ('注意力解码','不依赖 CTC，逐步聚焦生成','ok'),
    ('对比与选择','按任务够用即可（护栏）','warn'),
    ('识别 bad case 归因','字形/顺序/重复/弯曲 → 对应环节','accent'),
   ])+'<div class="cap">图 1 · 识别器演进与选择</div></div>'),
  ('compare','SVTR vs CRNN', concept_cards([
    ('SVTR 和 CRNN 的核心区别？','CRNN 用 RNN 建模序列；SVTR 用 Transformer（ViT 切 patch）建模，全局感受野更强。'),
    ('注意力解码和 CTC 的区别？','CTC 假设单调对齐、解码简单；注意力解码逐步聚焦特征生成字符，更灵活但更复杂。'),
    ('什么时候需要 SVTR？','弯曲/艺术字/手写等 CRNN 搞不定时；规则印刷体 CRNN 通常够，别盲目追 SOTA。'),
   ])),
  ('quiz','自测题', quiz_html([
    ('1. SVTR 的核心思路？','把文字行切 patch 当序列，用 Transformer 建模（ViT 思路）替代 RNN。'),
    ('2. 注意力解码 vs CTC？','CTC 单调对齐、解码简单；注意力解码逐步聚焦、更灵活复杂。'),
    ('3. 识别 bad case 按什么归因？','字形→CNN/数据，顺序→RNN，重复→CTC blank，弯曲/艺术字→可能需 SVTR。'),
    ('4. 该不该总追 SOTA 识别器？','不该。按任务够用即可，规则印刷体 CRNN 够，精力放数据质量（护栏）。'),
   ])),
  ('next','通向 week-29', '<div class="note ok">识别段完成（CRNN/CTC/SVTR）。P4 最后两周：把检测+识别拼成端到端 OCR，并攻低质量鲁棒性——回看 P0 的 bad case 库，做系统归因。</div>'),
 ],
 exercise='''"""
【导读】week-28 练习 · 模块 B（Day 2-周末）· 了解级实验 · TODO 自己填
先修：week-27 b_ex_ctc.py｜后续：week-29 b_ex_e2e_ocr.py
运行：python b_ex_svtr.py
观察：SVTR vs CRNN 对比结论
"""
from data_utils import load_rec_models, eval_rec

def compare_recognizers(test_data):
    # TODO 1: PaddleOCR 分别加载 CRNN 与 SVTR 识别模型
    models = load_rec_models()
    # TODO 2: 同一测试集评估准确率/速度
    # TODO 3: 按 bad case 类型（规则/弯曲/艺术字）分别统计
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 4: 跑对比，写结论：我的任务该用哪个？（多数情况 CRNN 够）
    raise NotImplementedError
''',
)

WEEKS[29]=dict(
 num=29, stage='P4 · 端到端 + 鲁棒性（上）', title='端到端 OCR 流水线',
 sub='把检测+识别拼起来：图像→预处理→检测→裁剪→识别→后处理。串起来跑通真实场景，才能系统归因 bad case。',
 prereq='第 28 周（检测+识别都会了）',
 milestone='端到端跑通真实场景，能系统分析 bad case 归因',
 position='P4 收官阶段。前面检测和识别分开学，本周拼成完整 OCR。这是你从 P0 就开始用的 PaddleOCR 的完整内部流程——现在你能讲清每一步了。',
 badcase='回看 P0 bad case 库：现在能判断每个失败是"检测漏检 / 识别错字 / 后处理问题 / 预处理问题"吗？这是 L2"会调 OCR"的标志。',
 goal='跑通端到端 OCR，建立 bad case 系统归因能力。',
 order_table='| 1 | `a_e2e_pipeline.py` | 模块 A · Day 1 | 脚手架：端到端流程跑通 |\n| 2 | `b_ex_e2e_ocr.py` | 模块 B · Day 2-周末 | 练习：TODO 分步归因 |\n| — | `data_utils.py` | 共享 | 脚手架：流程/可视化 |',
 days=[('Day 1','1.5h','端到端六步：预处理→检测→裁剪→识别→后处理'),('Day 2','1.5h','用 PaddleOCR 跑通完整流程'),('Day 3','1.5h','分步可视化：每步的中间结果'),('Day 4','1.5h','bad case 归因框架：定位到具体步骤'),('Day 5','1h','真实场景测试'),('周末','4-6h','系统归因报告 + 回看 P0 bad case')],
 mods_md=[
  '### 模块 A · 端到端流程（Day 1-2）\n**概念**：图像 → 预处理（去噪/矫正）→ 文字检测（找框）→ 按框裁剪 → 文字识别（图转字）→ 后处理（拼接/纠错）。PaddleOCR `ocr()` 一次做完，也能拆开看每步。\n**产出**：端到端跑通。',
  '### 模块 B · 分步可视化与归因（Day 3-周末）\n**概念**：把每步中间结果存下来，失败时定位是哪步出问题。归因四类：预处理、检测、识别、后处理。\n**产出**：bad case 系统归因报告。',
 ],
 resources=[('PaddleOCR 全流程文档','https://github.com/PaddlePaddle/PaddleOCR'),('PaddleOCR pipeline 说明','https://github.com/PaddlePaddle/PaddleOCR/blob/release/2.7/doc/doc_ch/ocr_pipeline.md')],
 checklist=['端到端流程六步说得出','PaddleOCR 全流程跑通','每步中间结果可视化','bad case 归因框架建立','真实场景测试','P0 bad case 系统归因报告'],
 pitfalls=['检测框错会导致裁剪错、识别跟着错（错误传播）','预处理过度会丢信息（ Week-03 判断）','后处理纠错要小心别改错','归因要看中间结果，别猜','检测/识别分开评估再定位'],
 notes_body='''## 一句话总结
端到端 OCR = 预处理→检测→裁剪→识别→后处理。串起来跑通，把每步中间结果可视化，就能把 bad case 归因到具体步骤。

## 六步流程
1. 预处理：去噪、矫正、光照均衡（OpenCV，week-30 详学）。
2. 检测：找文字区域框（DBNet，week-23~25）。
3. 裁剪：按框裁出每个文字行。
4. 识别：文字行图→字符串（CRNN/CTC，week-26~28）。
5. 后处理：拼接文字行、纠错、格式化。
6. 输出：最终文本 + 位置。

## 错误传播
检测框错 → 裁剪错 → 识别必然错。所以归因要从前往后看：先确认检测对不对，再看识别。

## bad case 归因框架（L2 核心）
- 预处理问题：图太糊/反光/倾斜，信息已丢。
- 检测问题：漏检、框歪、重复框（用 P2/P4 检测指标）。
- 识别问题：字形错、顺序乱、重复字符（用 CRNN 三段）。
- 后处理问题：拼接错、纠错改错。

## 从 P0 到 P4 的闭环
P0 你只会"跑通、记录 bad case"；P4 你能"系统归因、知道调哪"。这就是 L1→L2 的跨越。''',
 sections=[
  ('map','端到端流程', '<div class="figure">'+flow_svg([
    ('预处理','去噪/矫正/光照（week-30）','plain'),
    ('文字检测','DBNet 找框（week-23~25）','accent'),
    ('裁剪文字行','按框裁图','ok'),
    ('文字识别','CRNN+CTC 图转字（week-26~28）','warn'),
    ('后处理→输出','拼接/纠错/格式化','accent'),
   ])+'<div class="cap">图 1 · 端到端 OCR 六步</div></div>'),
  ('attr','bad case 归因框架', concept_cards([
    ('为什么要看中间结果？','错误会传播（检测错→识别错）。只看最终输出无法定位根因，必须逐步查看。'),
    ('四类归因是什么？','预处理（信息丢失）、检测（漏检/框歪）、识别（字形/顺序/重复）、后处理（拼接/纠错）。'),
    ('怎么判断是检测还是识别错？','看检测框：框错/漏检 → 检测问题；框对但字错 → 识别问题。分开评估。'),
    ('这标志什么能力？','L2"会调"：知道是数据/检测/识别/后处理哪的问题，知道调哪。'),
   ])),
  ('quiz','自测题', quiz_html([
    ('1. 端到端 OCR 六步？','预处理→检测→裁剪→识别→后处理→输出。'),
    ('2. 什么是错误传播？','检测框错导致裁剪错、识别跟着错，所以归因要从前往后看。'),
    ('3. bad case 四类归因？','预处理、检测、识别、后处理。'),
    ('4. L1→L2 的跨越是什么？','从"跑通+记录 bad case"到"系统归因+知道调哪"。'),
   ])),
  ('next','通向 week-30', '<div class="note ok">最后一周：低质量鲁棒性。OpenCV 预处理 + 故意造低质样本训练 + 困难样本挖掘——正面解决你 P0 记下的反光/模糊 bad case。</div>'),
 ],
 exercise='''"""
【导读】week-29 练习 · 模块 B（Day 2-周末）· 核心练习：TODO 自己填
先修：week-28 b_ex_svtr.py｜后续：week-30 b_ex_robust.py
运行：python b_ex_e2e_ocr.py
观察：端到端结果 + 分步中间结果 + bad case 归因报告
"""
from data_utils import run_det, crop_by_boxes, run_rec, postprocess

def e2e_ocr(img):
    # TODO 1: 预处理
    # TODO 2: 检测 → boxes
    # TODO 3: 按 boxes 裁剪文字行
    # TODO 4: 每行识别 → 文本
    # TODO 5: 后处理拼接
    raise NotImplementedError

def attribute_failure(img, intermediates, gt_text):
    # TODO 6: 逐步检查：预处理图/检测框/裁剪/识别结果/后处理，定位是哪步错
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 7: 跑真实场景，对 P0 bad case 库逐个归因，写报告
    raise NotImplementedError
''',
)

WEEKS[30]=dict(
 num=30, stage='P4 · 端到端 + 鲁棒性（下 · 收官）', title='低质量鲁棒性与 P4 验收',
 sub='正面解决反光/模糊 bad case：OpenCV 预处理 + 故意造低质样本训练 + 困难样本挖掘，完成 P4 验收。',
 prereq='第 29 周（端到端跑通、会归因）',
 milestone='端到端真实场景跑通 + 系统 bad case 归因 + P4 验收',
 position='P4 收官周。从 week-03 就埋下的"反光/模糊信息在输入侧丢失"判断，今天正面解决：预处理尽量恢复信息 + 训练时见过低质样本（数据增强）+ 困难样本挖掘。',
 badcase='把 P0 bad case 库全部翻出来，用本周方法处理，看能救回多少、哪些救不回（信息真丢了）——这是 P4 的终极答卷，也是 L2 的能力证明。',
 goal='用预处理+鲁棒增强+困难样本挖掘改善低质量场景，完成 P4 验收（L2 会调）。',
 order_table='| 1 | `a_preprocess_viz.py` | 模块 A · Day 1 | 脚手架：OpenCV 预处理效果对比 |\n| 2 | `b_ex_robust.py` | 模块 B · Day 2-周末 | 练习：TODO 造低质样本+训练+挖掘 |\n| — | `data_utils.py` | 共享 | 脚手架：增强/可视化 |',
 days=[('Day 1','1.5h','OpenCV 预处理：去噪/透视/光照/二值化'),('Day 2','1.5h','albumentations 造低质样本（模糊/反光/遮挡/噪声）'),('Day 3','1.5h','用低质增强数据训练/微调'),('Day 4','1.5h','困难样本挖掘：找模型错最多的样本重训'),('Day 5','1h','端到端真实场景测试'),('周末','4-6h','P0 bad case 库系统处理 + P4 验收')],
 mods_md=[
  '### 模块 A · OpenCV 预处理（Day 1）\n**概念**：去噪（滤波）、倾斜矫正、透视变换、光照均衡（CLAHE）、二值化。目的：尽量恢复输入信息，但别过度（会丢笔画）。\n**产出**：预处理前后对比图。',
  '### 模块 B · 鲁棒增强 + 困难样本（Day 2-周末）\n**概念**：`albumentations` 故意造模糊/反光/遮挡/噪声样本加入训练，让模型见过低质分布。困难样本挖掘：找出模型错得最多的样本重点重训。\n**产出**：鲁棒性改善对比 + P4 验收。',
 ],
 resources=[('OpenCV 官方文档','https://docs.opencv.org/'),('albumentations 文档','https://albumentations.ai/docs/'),('PaddleOCR 数据增强','https://github.com/PaddlePaddle/PaddleOCR/blob/release/2.7/doc/doc_ch/data_synthesis.md')],
 checklist=['OpenCV 预处理效果对比','低质增强样本生成','鲁棒训练/微调','困难样本挖掘','端到端真实场景测试','P0 bad case 库系统处理','P4 验收（L2）'],
 pitfalls=['预处理过度会丢笔画信息（week-03 判断）','低质增强要像真实 bad case，别乱加','困难样本挖掘别过拟合到少数样本','有些 bad case 信息真丢了，救不回是正常的','L2 的标志是能归因+会调，不是 100% 识别'],
 notes_body='''## 一句话总结
低质量鲁棒性 = 预处理（恢复信息）+ 鲁棒增强（训练见过低质）+ 困难样本挖掘（重点攻难点）。正面回应 week-03 的判断。

## OpenCV 预处理
- 去噪（高斯/中值滤波）、倾斜矫正（旋转）、透视变换（拉正）、光照均衡（CLAHE）、二值化。
- **分寸**：预处理要恢复信息，别过度——过度二值化会丢浅色笔画（week-03："信息在输入侧丢的"）。

## 鲁棒增强
用 albumentations 故意造模糊（GaussianBlur）、反光（亮度/对比度扰动）、遮挡（CoarseDropout）、噪声，加入训练集。让模型在训练时见过低质分布——这是 week-03 就预告的解法。

## 困难样本挖掘
跑模型找错得最多的样本（loss 高/置信度低），重点加入重训。让模型集中攻难点。

## 哪些救不回
信息在输入侧彻底丢失（如严重反光把笔画盖住）的样本，再好的模型也救不回——这时只能靠采集时改善（更好的光照/拍摄）。诚实接受。

## P4 验收（L2 会调）
端到端跑通真实场景 + 能系统归因 bad case（预处理/检测/识别/后处理）+ 知道调哪。达到 L2。

## 从 week-03 到 week-30 的闭环
week-03 判断"反光/模糊信息在输入侧丢、模型侧救不回、解法在数据增强"——今天用鲁棒增强+预处理验证了这个判断。地基知识贯穿始终。''',
 sections=[
  ('map','鲁棒性三招', '<div class="figure">'+flow_svg([
    ('预处理恢复信息','去噪/矫正/光照/二值化（别过度）','accent'),
    ('鲁棒增强','故意造模糊/反光/遮挡/噪声样本','warn'),
    ('困难样本挖掘','找错最多的样本重点重训','ok'),
    ('端到端验证','真实场景 + P0 bad case 库','accent'),
    ('诚实结论','能救回的 vs 信息真丢救不回的','plain'),
   ])+'<div class="cap">图 1 · 低质量鲁棒性三招</div></div>'),
  ('pre','预处理的分寸', concept_cards([
    ('预处理为了什么？','尽量恢复输入信息（去噪、矫正、光照均衡），让后续检测/识别看到更清楚的文字。'),
    ('为什么别过度？','过度二值化/去噪会连浅色笔画一起丢——week-03 的判断：信息在输入侧丢，模型救不回。'),
    ('鲁棒增强为什么有效？','训练时见过低质分布，模型对反光/模糊更鲁棒。这是 week-03 预告的解法。'),
    ('困难样本挖掘怎么做？','找出模型错最多（loss 高）的样本，重点加入重训，集中攻难点。'),
   ])),
  ('quiz','P4 结业自测', quiz_html([
    ('1. 低质量鲁棒性三招？','预处理恢复信息、鲁棒增强（造低质样本）、困难样本挖掘。'),
    ('2. 为什么预处理别过度？','过度会丢笔画信息，信息在输入侧丢了模型救不回。'),
    ('3. 哪些 bad case 救不回？','信息在输入侧彻底丢失的（严重反光盖住笔画），只能改善采集。'),
    ('4. P4 验收（L2）标准？','端到端跑通真实场景 + 系统归因 bad case + 知道调哪。'),
   ])),
  ('next','通向 week-31', '<div class="note ok">P4 完成，达到 L2"会调"！P5 工程化与落地——发挥你的 Java/工程优势：微调+数据工程、ONNX/TensorRT 部署量化、API 封装+Docker。这是差异化护城河。</div>'),
 ],
 exercise='''"""
【导读】week-30 练习 · 模块 B（Day 2-周末）· P4 收官 · TODO 自己填
先修：week-29 b_ex_e2e_ocr.py｜后续：week-31 P5 工程化
运行：python b_ex_robust.py
观察：鲁棒性改善对比 + P4 验收
"""
import cv2, numpy as np, albumentations as A
from data_utils import load_badcases, eval_e2e

def preprocess(img):
    # TODO 1: 去噪 + CLAHE 光照均衡 + 二值化（注意别过度）
    raise NotImplementedError

def build_low_quality_aug():
    # TODO 2: albumentations 造模糊/亮度扰动/遮挡/噪声
    raise NotImplementedError

def hard_example_mining(model, data, top_k=100):
    # TODO 3: 找 loss 最高的 top_k 样本
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 4: 预处理对比 + 鲁棒增强训练 + 挖掘重训 + P0 bad case 库系统处理
    # TODO 5: 写 P4 验收报告：能救回的 vs 救不回的，各自归因
    raise NotImplementedError
''',
)
