# -*- coding: utf-8 -*-
"""week 13-18 · P2 通用 CV：目标检测 + 图像分割"""
from common import flow_svg, concept_cards, quiz_html, steps_html

WEEKS={}

WEEKS[13]=dict(
 num=13, stage='P2 · 目标检测（上）', title='目标检测基础概念',
 sub='从分类走向检测：不止"是什么"，还要"在哪里"。bbox、IoU、NMS、mAP 是检测的地基，也是文字检测的通用语言。',
 prereq='P1 通关（会搭/训/诊断 CNN）',
 milestone='讲清 bbox/IoU/NMS/mAP，跑通一个 YOLO demo',
 position='P2 开始学通用 CV。先学目标检测——找物体位置。文字检测就是它的特例（目标从"物体"变成"文字区域"），所以这一步直接为 P4 铺路。',
 badcase='你的 bad case 里"漏检"（明明有字没框出来）是检测问题，"框歪了"是定位精度问题。学会了 IoU/mAP 你就能量化这些，而不是凭肉眼。',
 goal='理解检测核心概念，用 ultralytics YOLO 跑通官方 demo，看懂输出。',
 order_table='| 1 | `a_yolo_demo.py` | 模块 A · Day 1 | 脚手架：YOLO 官方 demo 跑通 |\n| 2 | `b_ex_iou_nms.py` | 模块 B-C · Day 2-4 | 练习：TODO 手写 IoU 与 NMS |\n| — | `data_utils.py` | 共享 | 脚手架：画框/可视化 |',
 days=[('Day 1','1.5h','检测 vs 分类的区别；跑 YOLO demo 看输出'),('Day 2','1.5h','bbox 表示形式（xyxy / cxcywh）+ IoU 手算'),('Day 3','1.5h','NMS：为什么需要、怎么去重框'),('Day 4','1.5h','mAP 概念 + 精度/召回在检测里的含义'),('Day 5','1h','两阶段 vs 单阶段（Faster R-CNN vs YOLO）'),('周末','4-6h','手写 IoU/NMS + bad case 回看')],
 mods_md=[
  '### 模块 A · 检测是什么（Day 1）\n**概念**：检测 = 分类 + 定位。输出每个物体的类别 + bbox（边界框）。YOLO demo：`from ultralytics import YOLO; YOLO("yolov8n.pt")("img.jpg")`。\n**产出**：跑通 demo，看到带框图片。',
  '### 模块 B · bbox 与 IoU（Day 2）\n**概念**：bbox 两种表示 `(x1,y1,x2,y2)` 或 `(cx,cy,w,h)`。IoU = 交集面积 / 并集面积，衡量两个框重叠程度。\n**产出**：手写 IoU，配对自检。',
  '### 模块 C · NMS 与 mAP（Day 3-4）\n**概念**：模型会输出很多重叠候选框，NMS（非极大值抑制）按置信度排序、删掉与高分框 IoU 过高的低分框。mAP = 各类 AP 平均，AP 是 PR 曲线下面积。\n**产出**：手写 NMS，理解 mAP@0.5。',
 ],
 resources=[('ultralytics YOLO 文档','https://docs.ultralytics.com/'),('d2l 目标检测基础','https://zh.d2l.ai/chapter_object-detection/index.html'),('IoU/NMS 图解','https://www.pyimagesearch.com/2020/08/17/non-maximum-suppression-nms/')],
 checklist=['YOLO demo 跑通看到框','bbox 两种表示会互换','手写 IoU 通过自检','手写 NMS 去重框','讲清 mAP@0.5','bad case 回看（漏检/框歪）'],
 pitfalls=['bbox 坐标格式别混（xyxy vs cxcywh）','IoU 交并集算错常见是边界 +1 问题','NMS 阈值太大漏框、太小重框','mAP 不是简单的 accuracy，是 PR 曲线面积','检测框不一定贴文字，P4 会用四边形/分割'],
 notes_body='''## 一句话总结
检测 = 分类 + 定位。bbox 说位置，IoU 量重叠，NMS 去重复框，mAP 评整体好坏。文字检测是它的特例。

## bbox 表示
- `(x1,y1,x2,y2)`：左上右下角。
- `(cx,cy,w,h)`：中心点 + 宽高。两者可互换。
- 检测模型通常预测相对 anchor 的偏移量，而不是绝对坐标。

## IoU（交并比）
- IoU = 两框交集面积 / 并集面积，取值 0-1。完全重合=1，不相交=0。
- 用途：评判预测框好坏、NMS 去重的依据、匹配 ground truth 与预测框。

## NMS（非极大值抑制）
- 问题：模型对同一物体会输出多个重叠候选框。
- 做法：按置信度排序 → 取最高分框 → 删掉与它 IoU > 阈值的其他框 → 重复。
- 阈值权衡：太大留重复框，太小误删相邻物体。

## mAP
- 对每个类别算 AP（PR 曲线下面积），再对各类平均 = mAP。
- mAP@0.5 表示 IoU 阈值 0.5 时的 mAP；mAP@0.5:0.95 是多个阈值平均（COCO 标准）。

## 两阶段 vs 单阶段
- 两阶段（Faster R-CNN）：先生成候选区域，再分类+回归。准但慢。
- 单阶段（YOLO）：直接回归，快。工程常用。

## bad case 回看
漏检 → 召回低 / 阈值太高；框歪 → 定位精度 / IoU 低；重复框 → NMS 阈值。这套语言 P4 检测头会反复用。''',
 sections=[
  ('map','检测任务全景', '<div class="figure">'+flow_svg([
    ('输入图像','一张图里可能有多个物体','plain'),
    ('找候选框','模型输出若干 bbox + 类别 + 置信度','accent'),
    ('NMS 去重','删掉重叠的低分框','warn'),
    ('IoU / mAP 评估','量化框得准不准','ok'),
    ('文字检测=特例','目标从物体换成文字区域（P4 DBNet）','accent'),
   ])+'<div class="cap">图 1 · 检测流水线</div></div>'),
  ('iou','IoU 交互：拖动看交并比', '<div class="card"><div style="font-size:13px;color:var(--ink2)">移动预测框位置，看 IoU 怎么变（绿=真实框 GT，蓝=预测框 Pred）。</div>'+steps_html('IoU 计算步骤',[
    ('步骤1','先算交集面积 = 两框重叠区域的宽 × 高','交集越大越接近真实框'),
    ('步骤2','再算并集面积 = 框A面积 + 框B面积 − 交集面积','避免重叠部分被算两次'),
    ('步骤3','IoU = 交集 / 并集','完全重合 IoU=1；不相交 IoU=0；工程常用阈值 0.5'),
   ])+'</div>'),
  ('nms','NMS：为什么需要', concept_cards([
    ('为什么有很多重叠框？','检测器会在物体附近密集预测多个候选框，每个带置信度。NMS 把它们收敛成一个。'),
    ('NMS 流程？','按置信度降序 → 取最高分框保留 → 删掉与它 IoU 超过阈值的框 → 对剩余重复。'),
    ('阈值怎么选？','阈值高：保留更多框（可能重复）；阈值低：删得狠（可能误删靠得近的不同物体）。'),
   ])),
  ('quiz','自测题', quiz_html([
    ('1. IoU 怎么定义？用途？','交集面积/并集面积。用于评估框好坏、NMS 去重、匹配 GT。'),
    ('2. 检测里 mAP 是什么？','各类 AP（PR 曲线面积）的平均，综合衡量检测精度与召回。'),
    ('3. NMS 解决什么问题？','同一物体的多个重叠候选框去重，保留最高分的。'),
    ('4. 文字检测和普通检测什么关系？','特例：类别只有"文字"，框可能是四边形而非矩形。'),
   ])),
  ('next','通向 week-14', '<div class="note ok">概念齐了。下周用 YOLO 训练一个自定义检测集（安全帽/口罩/Roboflow 公开集），走完整训练-评估流程。</div>'),
 ],
 exercise='''"""
【导读】week-13 练习 · 模块 B-C（Day 2-4）· 核心练习：TODO 自己填
先修：week-13 a_yolo_demo.py｜后续：week-14 b_ex_yolo_custom.py
运行：python b_ex_iou_nms.py
观察：IoU/NMS 与手算一致
"""
import numpy as np

def iou(boxA, boxB):
    """两 bbox 的 IoU。box = (x1,y1,x2,y2)。"""
    # TODO 1: 算交集宽高（注意 max/min 与 clamp 到 0）
    # TODO 2: 交集面积 / 并集面积
    raise NotImplementedError

def nms(boxes, scores, iou_thresh=0.5):
    """非极大值抑制，返回保留框的索引。"""
    # TODO 3: 按 scores 降序排序
    # TODO 4: 取最高分框，删掉与其 IoU>阈值的其余框，重复
    raise NotImplementedError

if __name__ == '__main__':
    a=(0,0,10,10); b=(5,5,15,15)
    print('IoU 应为 25/175≈0.143：', iou(a,b))
    boxes=[(0,0,10,10),(1,1,11,11),(100,100,120,120)]
    print('NMS 保留索引（应保留第0和第2）：', nms(boxes,[0.9,0.8,0.7]))
''',
)

WEEKS[14]=dict(
 num=14, stage='P2 · 目标检测（中）', title='YOLO 训练自定义检测集',
 sub='从跑 demo 到训自己的检测器：标注、数据组织（YOLO 格式）、训练、推理、看结果。',
 prereq='第 13 周（懂 bbox/IoU/NMS/mAP）',
 milestone='独立用 YOLO 训练一个自定义检测集并评估',
 position='概念落地：选一个公开检测数据集（或自建安全帽/口罩），用 ultralytics 走标注→训练→推理全流程。这是"能训练检测模型"的第一战。',
 badcase='训练完拿你的模糊/反光图试：检测框还在吗？如果漏检，是图像质量问题还是训练数据里没有类似样本？——检测阶段的 bad case 归因。',
 goal='用 ultralytics YOLO 在自己的数据集上训练、验证、推理，导出结果。',
 order_table='| 1 | `a_label_viz.py` | 模块 A · Day 1 | 脚手架：标注格式检查/可视化 |\n| 2 | `b_ex_yolo_custom.py` | 模块 B-C · Day 2-周末 | 练习：TODO 训练与推理配置 |\n| — | `data_utils.py` | 共享 | 脚手架：数据集组织检查 |',
 days=[('Day 1','1.5h','选数据集 + 了解 YOLO 标注格式（归一化 cxcywh）'),('Day 2','1.5h','组织目录结构 + 写 data.yaml'),('Day 3','1.5h','训练 YOLO（小 epoch 跑通）'),('Day 4','1.5h','推理 + 可视化结果，看置信度'),('Day 5','1h','调参：epoch/尺寸/增强'),('周末','4-6h','完整训练 + mAP 评估 + bad case 回看')],
 mods_md=[
  '### 模块 A · 标注格式（Day 1）\n**概念**：YOLO 标注每行 `class cx cy w h`，坐标归一化到 0-1。标注工具：LabelImg / X-AnyLabeling。\n**产出**：看懂并可视化几条标注。',
  '### 模块 B · 数据组织与训练（Day 2-3）\n**概念**：数据集分 train/val，图片 + 同名 .txt 标签，写 `data.yaml` 指路径和类别名。`model.train(data="data.yaml", epochs=50, imgsz=640)`。\n**产出**：训练跑通，看到 mAP 上升。',
  '### 模块 C · 推理与评估（Day 4-周末）\n**概念**：`model.predict()` 推理，看框和置信度；`model.val()` 看 mAP。调超参优化。\n**产出**：推理结果图 + mAP 报告。',
 ],
 resources=[('ultralytics 训练文档','https://docs.ultralytics.com/modes/train/'),('Roboflow 公开数据集','https://universe.roboflow.com/'),('X-AnyLabeling 标注工具','https://github.com/CVHub520/X-AnyLabeling')],
 checklist=['数据集选好并组织成 YOLO 格式','data.yaml 写对','训练跑通 mAP 上升','推理可视化结果','model.val() 看 mAP','bad case 回看'],
 pitfalls=['标注坐标要归一化（除以图宽高）','类别索引从 0 开始且 data.yaml 名字对应','小数据集别训太多 epoch，会过拟合','imgsz 越大越准但越慢','mAP 低先查标注质量，再查超参'],
 notes_body='''## 一句话总结
标注 → 组织目录 → 写 data.yaml → 训练 → 推理 → 看 mAP。YOLO 封装得很好，你的价值在"数据对不对、诊断准不准"。

## YOLO 标注格式
每行：`class_id cx cy w h`，坐标按图宽高归一化到 0-1。一行一个物体。

## 数据组织
```
dataset/
  images/train/, images/val/
  labels/train/, labels/val/
  data.yaml  (train/val 路径 + nc 类别数 + names)
```

## 训练与推理
- `model = YOLO("yolov8n.pt")`（可从头或加载预训练）
- `model.train(data="data.yaml", epochs=50, imgsz=640)`
- `model.predict("test.jpg")` 推理、`model.val()` 评估 mAP。

## 调参方向
mAP 低：查标注质量 → 加数据/增强 → 调 imgsz → 调 epoch → 换更大模型（n/s/m/l/x）。

## bad case 回看
漏检：训练数据里有无类似低质量样本？框歪：标注质量如何？重复框：NMS 阈值。检测阶段的诊断为 P4 文字检测打底。''',
 sections=[
  ('map','自定义检测流程', '<div class="figure">'+flow_svg([
    ('标注（YOLO 格式）','class cx cy w h，归一化','plain'),
    ('组织目录 + data.yaml','images/labels 分 train/val','accent'),
    ('训练 model.train()','加载预训练，epochs/imgsz','ok'),
    ('推理 model.predict()','看框 + 置信度','warn'),
    ('评估 model.val() → mAP','诊断 + bad case 回看','accent'),
   ])+'<div class="cap">图 1 · YOLO 自定义检测流程</div></div>'),
  ('fmt','标注格式要点', concept_cards([
    ('YOLO 标签每行是什么？','class_id cx cy w h，坐标按图宽高归一化到 0-1，一行一个物体。'),
    ('data.yaml 要写什么？','train/val 图片路径、nc（类别数）、names（类别名列表）。类别索引从 0 开始。'),
    ('imgsz 怎么选？','越大越准但越慢、越占显存。先用默认 640，够用即可。'),
    ('预训练 vs 从头训？','一般用预训练权重（COCO），收敛快、小数据集也好用。'),
   ])),
  ('tune','诊断方向', concept_cards([
    ('mAP 低先查什么？','先查标注质量（错标/漏标/坐标错），再查数据量/增强，最后才调超参。'),
    ('小数据集注意什么？','别训太多 epoch，会过拟合；用预训练 + 数据增强。'),
    ('漏检怎么分析？','看训练数据有无类似样本（尤其是低质量图）；阈值是否过高。'),
   ])),
  ('quiz','自测题', quiz_html([
    ('1. YOLO 标签格式？','class cx cy w h，归一化到 0-1。'),
    ('2. data.yaml 的作用？','告诉模型训练/验证数据路径、类别数与类别名。'),
    ('3. mAP 低第一步查什么？','标注质量，其次数据量/增强，最后超参。'),
    ('4. 文字检测与普通检测的区别？','类别是文字，框常是四边形，需要专门的后处理（P4 DBNet）。'),
   ])),
  ('next','通向 week-15', '<div class="note ok">会训检测器了。下周把评估做扎实：IoU 阈值对 mAP 的影响、PR 曲线、小目标/密集目标的特殊处理。</div>'),
 ],
 exercise='''"""
【导读】week-14 练习 · 模块 B-C（Day 2-周末）· 核心练习：TODO 自己填
先修：week-13 b_ex_iou_nms.py｜后续：week-15 b_ex_map_eval.py
运行：python b_ex_yolo_custom.py
观察：训练 mAP 上升 + 推理结果图
"""
from ultralytics import YOLO
from data_utils import check_dataset

def train_yolo(data_yaml, epochs=50, imgsz=640):
    # TODO 1: 检查数据集格式（图/标签一一对应，坐标在 0-1）
    check_dataset(data_yaml)
    # TODO 2: 加载预训练 yolov8n，model.train(...)
    model = None
    raise NotImplementedError
    return model

def inference(model, img_path, conf=0.25):
    # TODO 3: model.predict，返回框数/类别/置信度，画结果存 output/
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 4: 训练 → model.val() 看 mAP → 对几张图推理
    raise NotImplementedError
''',
)

WEEKS[15]=dict(
 num=15, stage='P2 · 目标检测（下）', title='mAP 深入与小目标/密集场景',
 sub='把检测评估讲透：IoU 阈值如何改变 mAP、PR 曲线怎么看、小目标和密集文字为什么难。',
 prereq='第 14 周（会训 YOLO 自定义集）',
 milestone='讲清 mAP@0.5 与 mAP@0.5:0.95，能诊断小目标/密集场景',
 position='P2 检测收尾。mAP 是检测的核心指标却常被误读——本周把它拆开看。小目标/密集目标正是 OCR 文字检测的痛点，这里的经验直接带到 P4。',
 badcase='你的密集小字 bad case：检测框挤在一起、小字漏检。本周学会用 IoU 阈值和 mAP 分尺度分析，定位到底是定位不准还是分类错。',
 goal='理解不同 IoU 阈值下 mAP 的意义，掌握小目标/密集目标的常见处理手段。',
 order_table='| 1 | `a_map_curve.py` | 模块 A · Day 1 | 脚手架：PR 曲线/mAP 可视化 |\n| 2 | `b_ex_map_eval.py` | 模块 B · Day 2-4 | 练习：TODO 分阈值/分尺度评估 |\n| — | `data_utils.py` | 共享 | 脚手架：结果解析 |',
 days=[('Day 1','1.5h','PR 曲线与 AP 的严格定义'),('Day 2','1.5h','IoU 阈值 0.5 vs 0.5:0.95 区别'),('Day 3','1.5h','小目标为什么难：特征弱、anchor 不匹配'),('Day 4','1.5h','密集目标：NMS 阈值与后处理'),('Day 5','1h','分尺度评估（small/medium/large）'),('周末','4-6h','针对 bad case 做诊断实验')],
 mods_md=[
  '### 模块 A · AP 与 PR 曲线（Day 1）\n**概念**：对每个类别，按置信度排序预测，算不同召回点的 precision，画 PR 曲线，曲线下面积 = AP。mAP = 各类 AP 平均。\n**产出**：画一条 PR 曲线。',
  '### 模块 B · IoU 阈值与分尺度（Day 2-4）\n**概念**：mAP@0.5 用 IoU≥0.5 算"命中"；mAP@0.5:0.95 在多个阈值平均，更严格。COCO 还分 small/medium/large 尺度报告。\n**产出**：读一份 COCO 风格评估输出，指出小目标 mAP 是否明显低。',
 ],
 resources=[('COCO 评估指标说明','https://cocodataset.org/#detection-eval'),('ultralytics 指标文档','https://docs.ultralytics.com/guides/yolo-performance-metrics/')],
 checklist=['讲清 PR 曲线与 AP','mAP@0.5 vs 0.5:0.95 说得出区别','会看分尺度 mAP','小目标难的原因说得出','密集场景 NMS 调参','bad case 诊断实验'],
 pitfalls=['mAP@0.5:0.95 比 @0.5 低很多是正常的（更严格）','小目标 mAP 低常见因特征弱/anchor 不匹配','密集目标 NMS 阈值要调小，否则误删','PR 曲线的召回点是关键，不是单点 precision','别只看总体 mAP，要看分尺度'],
 notes_body='''## 一句话总结
AP = PR 曲线下面积，mAP = 各类平均。IoU 阈值越严 mAP 越低；小目标/密集目标是检测最难的部分，也是文字检测的痛点。

## PR 曲线与 AP
按置信度降序遍历预测，每加入一个预测重算 precision/recall，得到 PR 曲线。AP = 曲线下面积（插值近似）。

## IoU 阈值的影响
- 判定一个预测"对"要先看它和 GT 的 IoU 是否过阈值。
- mAP@0.5：阈值 0.5，宽松；mAP@0.5:0.95：0.5 到 0.95 多阈值平均，严格——数值更低但更反映定位精度。

## 小目标为什么难
- 尺寸小 → 卷积后特征弱、定位误差相对大。
- anchor 尺寸不匹配 → 检测头难回归。
- 处理：高分辨率输入、多尺度特征（FPN）、专门的小 anchor。

## 密集目标
- 目标挨得近 → NMS 容易误删。调小 NMS IoU 阈值；或用更好的后处理（Soft-NMS）。

## bad case 回看
密集小字漏检：分尺度 mAP 看是不是 small 特别低；框重叠看 NMS。这套诊断在 P4 文字检测（密集文字行）直接复用。''',
 sections=[
  ('map','mAP 拆解', '<div class="figure">'+flow_svg([
    ('按置信度排序预测','逐个加入，重算 P/R','plain'),
    ('画 PR 曲线','横轴 recall，纵轴 precision','accent'),
    ('AP = 曲线下面积','单类的综合精度','ok'),
    ('mAP = 各类 AP 平均','整体检测性能','warn'),
    ('加 IoU 阈值维度','@0.5 宽松 / @0.5:0.95 严格','accent'),
   ])+'<div class="cap">图 1 · 从 PR 到 mAP</div></div>'),
  ('thr','IoU 阈值对比', concept_cards([
    ('mAP@0.5 和 @0.5:0.95 差别？','前者只在 IoU≥0.5 判命中（宽松）；后者在 0.5~0.95 多个阈值平均（严格），数值更低、更看定位精度。'),
    ('为什么严格阈值数值低？','同样的预测框，阈值越高越容易判为"没命中"，所以 mAP 降。这是正常现象。'),
    ('为什么要分尺度报告？','总体 mAP 会被大目标主导。分 small/medium/large 才能发现小目标是否特别差。'),
   ])),
  ('small','小目标与密集场景', concept_cards([
    ('小目标为什么难？','尺寸小特征弱、定位误差相对大、anchor 常不匹配。用高分辨率输入、多尺度特征（FPN）、小 anchor。'),
    ('密集目标 NMS 怎么调？','目标挨得近时 NMS 阈值要调小，否则互相误删；也可考虑 Soft-NMS。'),
    ('这和 OCR 什么关系？','文字常小而密（尤其密集文字行、小字号）——P4 DBNet 的后处理就是在解决这个。'),
   ])),
  ('quiz','自测题', quiz_html([
    ('1. AP 是什么？和 mAP 关系？','AP 是单类 PR 曲线下面积；mAP 是各类 AP 的平均。'),
    ('2. mAP@0.5:0.95 为什么比 @0.5 低？','阈值更严格，更多预测被判为未命中，数值自然更低。'),
    ('3. 小目标 mAP 低的原因？','特征弱、定位误差大、anchor 不匹配。'),
    ('4. 密集文字检测 NMS 阈值该怎么调？','调小，避免相邻文字框互相被抑制。'),
   ])),
  ('next','通向 week-16', '<div class="note ok">检测三周结束。P2 下半进入图像分割：语义分割 vs 实例分割、U-Net 结构、像素级分类。文字检测的 DBNet 本质是分割——继续铺路。</div>'),
 ],
 exercise='''"""
【导读】week-15 练习 · 模块 B（Day 2-4）· 核心练习：TODO 自己填
先修：week-14 b_ex_yolo_custom.py｜后续：week-16 b_ex_unet.py
运行：python b_ex_map_eval.py
观察：分阈值/分尺度 mAP 输出
"""
from ultralytics import YOLO

def analyze_by_size(model, data_yaml):
    # TODO 1: model.val() 拿 results
    # TODO 2: 打印 mAP@0.5 与 mAP@0.5:0.95
    # TODO 3: 若结果含分尺度指标，指出 small/medium/large 哪个最低
    raise NotImplementedError

def nms_sweep(preds, thresholds=(0.3,0.45,0.6)):
    # TODO 4: 对不同 NMS IoU 阈值重新后处理，比较密集场景框数量与 mAP 变化
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 5: 用 week-14 训好的模型跑分析，写一段诊断结论
    raise NotImplementedError
''',
)

WEEKS[16]=dict(
 num=16, stage='P2 · 图像分割（上）', title='语义分割与 U-Net',
 sub='从"框"到"逐像素"：语义分割给每个像素分类。U-Net 的编解码+跳连是分割的经典骨架，也是 DBNet 文字检测的底座。',
 prereq='第 15 周（检测概念齐）',
 milestone='用 U-Net 跑通一个语义分割任务，理解像素级分类',
 position='P2 下半学分割。语义分割 = 每个像素都属于某类。U-Net 先下采样提取上下文、再上采样恢复位置，跳连把浅层细节补回来——这正是文字分割需要的能力。',
 badcase='反光让文字边缘糊掉 → 分割时边缘像素分类错。U-Net 跳连把浅层细节带回来，正是为了精确定位边缘——理解这点，P4 DBNet 就水到渠成。',
 goal='理解语义分割与 U-Net，跑通一个分割任务（优先文本行分割）。',
 order_table='| 1 | `a_unet_viz.py` | 模块 A · Day 1 | 脚手架：分割数据/掩码可视化 |\n| 2 | `b_ex_unet.py` | 模块 B-C · Day 2-周末 | 练习：TODO 搭 U-Net + 训练 |\n| — | `data_utils.py` | 共享 | 脚手架：掩码/评估 |',
 days=[('Day 1','1.5h','语义 vs 实例分割区别；看分割掩码数据'),('Day 2','1.5h','U-Net 结构：编码器/解码器/跳连'),('Day 3','1.5h','写 U-Net（下采样+上采样+concat）'),('Day 4','1.5h','训练 + 像素级 loss（交叉熵/Dice）'),('Day 5','1h','评估 IoU（分割版）+ 可视化掩码'),('周末','4-6h','文本行分割任务 + bad case 回看')],
 mods_md=[
  '### 模块 A · 分割是什么（Day 1）\n**概念**：语义分割=每像素一个类别（不区分同类个体）；实例分割=区分同类不同个体（Mask R-CNN）。标签是同尺寸的掩码图。\n**产出**：可视化图像+掩码对。',
  '### 模块 B · U-Net 结构（Day 2-3）\n**概念**：编码器（下采样，抓上下文）→ 瓶颈 → 解码器（上采样，恢复空间）→ 跳连（把编码器浅层特征拼回来，补细节）。\n**产出**：手写 U-Net 前向。',
  '### 模块 C · 训练与评估（Day 4-周末）\n**概念**：像素级交叉熵 / Dice loss（治类别不均衡）。评估用分割 IoU = 预测掩码与真实掩码交并比。\n**产出**：训练跑通，掩码 IoU，可视化结果。',
 ],
 resources=[('U-Net 论文','https://arxiv.org/abs/1505.04597'),('segmentation_models_pytorch','https://github.com/qubvel/segmentation_models.pytorch'),('d2l 语义分割','https://zh.d2l.ai/chapter_computer-vision/semantic-segmentation.html')],
 checklist=['语义 vs 实例分割说得出','U-Net 编解码+跳连搭出来','像素级 loss 用上','分割 IoU 会算','掩码可视化','文本行分割任务跑通'],
 pitfalls=['分割标签是逐像素掩码，不是 bbox','上采样用转置卷积或 interpolate+conv','跳连需通道对齐（concat 或相加）','前景背景不均衡 → Dice loss 或加权','文本行分割比通用分割更贴 P4，优先选'],
 notes_body='''## 一句话总结
语义分割=每像素分类。U-Net 用编码器抓上下文、解码器恢复位置、跳连补细节。文字检测的 DBNet 就是分割思路。

## 语义 vs 实例分割
- 语义分割：每个像素一个类别，同类个体不区分。
- 实例分割：同类不同个体也分开（Mask R-CNN）。

## U-Net
- 编码器：卷积+池化下采样，抓语义上下文，但丢失位置。
- 解码器：上采样恢复分辨率。
- 跳连（skip connection）：把编码器对应层拼到解码器，补回浅层细节（边缘/位置）——分割定位准的关键。

## 损失与评估
- 像素交叉熵：逐像素分类。前景少背景多时用 Dice loss 或加权，避免全预测背景。
- 分割 IoU：预测掩码与 GT 的交集/并集。

## 为什么优先文本行分割
DBNet 文字检测本质是"文字区域分割 + 可微二值化"。先练文本行分割，P4 直接复用。

## bad case 回看
反光糊边缘 → 边缘像素分类错。U-Net 跳连补细节有助于精确定位边缘，但输入信息若已丢失，仍救不回 → 还是数据增强。''',
 sections=[
  ('map','U-Net 结构图', '<div class="figure">'+flow_svg([
    ('编码器（下采样）','卷积+池化，抓上下文，分辨率降','accent'),
    ('瓶颈','最深、语义最强、位置最弱','plain'),
    ('解码器（上采样）','恢复分辨率与位置','ok'),
    ('跳连（concat）','浅层细节补回 → 边缘定位准','warn'),
    ('逐像素输出掩码','每像素一个类别 → IoU 评估','accent'),
   ])+'<div class="cap">图 1 · U-Net 编解码与跳连</div></div>'),
  ('unet','U-Net 关键点', concept_cards([
    ('为什么要跳连？','下采样丢了浅层的边缘/位置细节，上采样 alone 补不回。跳连把编码器对应层拼回来，定位才准。'),
    ('为什么要 Dice loss？','文字/前景像素少、背景多，普通交叉熵会倾向全预测背景。Dice 直接优化掩码重叠，缓解不均衡。'),
    ('语义和实例分割区别？','语义不区分同类个体；实例区分（如两个人各有独立掩码）。'),
    ('和 DBNet 什么关系？','DBNet 先分割出文字区域概率图，再可微二值化转成框——本质是分割任务。'),
   ])),
  ('quiz','自测题', quiz_html([
    ('1. U-Net 跳连作用？','把编码器浅层细节拼到解码器，补回边缘/位置信息，分割更准。'),
    ('2. 分割任务为什么常用 Dice loss？','前景像素少、背景多，交叉熵易全预测背景；Dice 优化重叠度，缓解不均衡。'),
    ('3. 语义 vs 实例分割？','语义每像素分类不区分个体；实例区分同类不同个体。'),
    ('4. 分割 IoU 怎么算？','预测掩码与真实掩码的交集面积/并集面积。'),
   ])),
  ('next','通向 week-17', '<div class="note ok">U-Net 会搭了。下周聚焦文本行分割——直接为 P4 DBNet 铺路：把分割能力用在"文字区域"这个目标上。</div>'),
 ],
 exercise='''"""
【导读】week-16 练习 · 模块 B-C（Day 2-周末）· 核心练习：TODO 自己填
先修：week-15 b_ex_map_eval.py｜后续：week-17 b_ex_text_seg.py
运行：python b_ex_unet.py
观察：分割 IoU + 掩码可视化
"""
import torch, torch.nn as nn
from data_utils import get_seg_loader, plot_mask

class UNet(nn.Module):
    def __init__(self, in_ch=3, out_ch=1):
        super().__init__()
        # TODO 1: 编码器 3 层（Conv+ReLU+Pool），通道逐层翻倍
        # TODO 2: 瓶颈
        # TODO 3: 解码器 3 层（上采样+Conv），通道减半
        raise NotImplementedError
    def forward(self, x):
        # TODO 4: 编码保存浅层 → 瓶颈 → 解码时 concat 对应浅层 → 输出
        raise NotImplementedError

def dice_loss(pred, target):
    # TODO 5: Dice = 2|交|/(|pred|+|target|)，loss=1-Dice
    raise NotImplementedError

if __name__ == '__main__':
    loader = get_seg_loader()
    device='cuda' if torch.cuda.is_available() else 'cpu'
    # TODO 6: 训练 + 分割 IoU + plot_mask 可视化
    raise NotImplementedError
''',
)

WEEKS[17]=dict(
 num=17, stage='P2 · 图像分割（中）', title='文本行分割实战',
 sub='把 U-Net 用在文字上：文本行/文字区域分割，直接为 P4 的 DBNet 检测头打样。',
 prereq='第 16 周（会搭 U-Net）',
 milestone='文本行分割跑通，理解文字区域概率图',
 position='这是 P2 里最贴 OCR 的一周。文本行分割的目标就是 P4 DBNet 的第一步——先把"哪里有文字"做成像素级概率图，再想怎么转成框。',
 badcase='反光/模糊样本的分割概率图会碎（边缘不清、断裂）。看概率图而不是只看最终框，你能更早定位问题出在哪。',
 goal='用 U-Net 做文本行分割，输出文字区域概率图并可视化。',
 order_table='| 1 | `a_text_mask.py` | 模块 A · Day 1 | 脚手架：文本行掩码生成/可视化 |\n| 2 | `b_ex_text_seg.py` | 模块 B · Day 2-周末 | 练习：TODO 文本分割训练 |\n| — | `data_utils.py` | 共享 | 脚手架：掩码/概率图 |',
 days=[('Day 1','1.5h','文本行标注转掩码；看概率图长啥样'),('Day 2','1.5h','用 U-Net 训文本行分割'),('Day 3','1.5h','阈值化概率图 → 连通域 → 文本行框'),('Day 4','1.5h','评估：检测框 IoU / 文本行召回'),('Day 5','1h','低质量样本测试，看概率图碎不碎'),('周末','4-6h','对比阈值影响 + bad case 回看')],
 mods_md=[
  '### 模块 A · 文本行掩码（Day 1）\n**概念**：把文本行框转成像素掩码（框内=1），作为分割标签。概率图 = 模型输出的"每像素是文字的概率"。\n**产出**：可视化图 + 掩码 + 概率图。',
  '### 模块 B · 分割到框（Day 2-4）\n**概念**：概率图阈值化 → 二值图 → 连通域分析 → 外接框 = 文本行框。这是 DBNet 的前身思路（DBNet 把阈值化做成可微）。\n**产出**：从概率图提取文本行框。',
 ],
 resources=[('DBNet 论文（预览 P4）','https://arxiv.org/abs/1911.08947'),('ICDAR 文本检测数据集','https://rrc.cvc.uab.es/')],
 checklist=['文本行掩码生成并可视化','U-Net 训练出概率图','阈值化+连通域提取文本框','文本行 IoU/召回评估','低质量样本观察概率图','bad case 回看'],
 pitfalls=['文本行框转掩码注意坐标取整','概率图阈值太高丢细字、太低连成一片','连通域后要过滤太小的区域','DBNet 的可微二值化正是为解决阈值不可导（P4 学）','低质量样本概率图会碎，是输入信息丢失'],
 notes_body='''## 一句话总结
文本行分割 = 用 U-Net 输出"每像素是文字的概率图"，再阈值化+连通域转成框。这就是 DBNet 的雏形。

## 从框到掩码到概率图
文本行框 → 填成掩码（框内=1）作标签 → U-Net 学出概率图（每像素 0-1）。

## 从概率图到文本行框
阈值化概率图（>阈值=文字）→ 连通域分析 → 每个连通域的外接框 = 文本行框。阈值影响大：高丢细字、低连成片。

## 与 DBNet 的关系
这里的阈值化是硬操作（不可导），所以分割和后续不能端到端训。DBNet 的贡献就是把二值化做成可微（Differentiable Binarization），让整个检测头端到端训练——P4 详学。

## bad case 回看
反光/模糊 → 概率图碎/断裂 → 连通域断开 → 文本行漏检或框断。看概率图能比看最终框更早定位问题。''',
 sections=[
  ('map','文本分割到检测框', '<div class="figure">'+flow_svg([
    ('文本行框 → 掩码','框内像素=1 作分割标签','plain'),
    ('U-Net → 概率图','每像素是文字的概率','accent'),
    ('阈值化 → 二值图','>阈值判为文字（硬操作，不可导）','warn'),
    ('连通域 → 文本行框','外接矩形/多边形','ok'),
    ('P4: DBNet 可微二值化','让阈值化可导 → 端到端训练','accent'),
   ])+'<div class="cap">图 1 · 文本分割流水线（直通 P4 DBNet）</div></div>'),
  ('why','关键理解', concept_cards([
    ('为什么要看概率图而不是只看框？','概率图是模型的原始输出，能更早暴露问题（碎裂、断裂、误响应），框是后处理结果，已丢失这些信息。'),
    ('硬阈值有什么问题？','阈值化不可导，分割网络和后面的框回归不能一起端到端训练。DBNet 的可微二值化解决这个。'),
    ('阈值怎么选？','高阈值丢细字/浅字，低阈值把相邻行连成一片。要根据字号/行距调，或用自适应阈值。'),
   ])),
  ('quiz','自测题', quiz_html([
    ('1. 文本行分割的输出是什么？','每像素是文字的概率图，再阈值化+连通域转成框。'),
    ('2. 硬阈值化的问题？','不可导，无法端到端训练；DBNet 用可微二值化解决。'),
    ('3. 为什么低质量样本概率图会碎？','反光/模糊破坏了输入对比度，文字边缘特征弱，模型给的 probability 不稳。'),
    ('4. 这周和 P4 DBNet 的关系？','文本行分割是 DBNet 的第一步（概率图），DBNet 加了可微二值化实现端到端。'),
   ])),
  ('next','通向 week-18', '<div class="note ok">P2 收官周：把检测或分割做成一个完整项目（训练+评估+可视化+报告），巩固通用 CV 能力，为 P3 序列建模做准备。</div>'),
 ],
 exercise='''"""
【导读】week-17 练习 · 模块 B（Day 2-周末）· 核心练习：TODO 自己填
先修：week-16 b_ex_unet.py｜后续：week-18 b_ex_seg_project.py
运行：python b_ex_text_seg.py
观察：文字区域概率图 + 提取的文本行框
"""
import torch, numpy as np, cv2
from week16_bridge import UNet  # 或复制 week-16 的 U-Net

def prob_to_boxes(prob, thresh=0.5, min_area=20):
    # TODO 1: prob 阈值化 → uint8 二值图
    # TODO 2: cv2.connectedComponents 找连通域，过滤小区域，返回外接框
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 3: 用 U-Net 在文本行数据上训练，输出概率图
    # TODO 4: prob_to_boxes 提框，与 GT 比 IoU/召回
    # TODO 5: 对反光/模糊样本，可视化概率图是否碎裂
    raise NotImplementedError
''',
)

WEEKS[18]=dict(
 num=18, stage='P2 · 通用 CV 收官', title='分割项目实战与 P2 验收',
 sub='把 P2 的检测或分割做成一个完整项目：数据→模型→训练→评估→可视化→报告，巩固通用 CV 能力。',
 prereq='第 17 周（会文本行分割）',
 milestone='独立完成一个检测/分割项目 + P2 验收',
 position='P2 收官。前面学了检测（YOLO）和分割（U-Net/文本行），本周选一个方向做完整项目，形成"能拿出手的小项目"——这是计划铁律。',
 badcase='用项目回看 bad case 库：现在你能系统归因（漏检/框歪/概率图碎/后处理错）吗？把 P0 攒的素材用起来，这是 P2 的意义。',
 goal='独立完成一个检测或分割项目，通过 P2 验收，能讲清每处技术选择。',
 order_table='| 1 | `a_p2_checkpoint.py` | 模块 A · Day 1 | 脚手架：P2 验收自检 |\n| 2 | `b_ex_seg_project.py` | 模块 B · Day 2-周末 | 练习：完整分割/检测项目 |\n| — | `data_utils.py` | 共享 | 脚手架：数据/可视化/评估 |',
 days=[('Day 1','1.5h','选项目方向（检测 or 分割），定数据集'),('Day 2','1.5h','数据准备 + 基线模型'),('Day 3','1.5h','训练 + 早停 + 保存最佳'),('Day 4','1.5h','评估（mAP 或分割 IoU）+ 可视化'),('Day 5','1h','写项目报告，记录技术选择'),('周末','4-6h','bad case 系统归因 + P2 验收')],
 mods_md=[
  '### 模块 A · P2 验收标准（Day 1）\n**标准**：独立用 YOLO 训练评估一个检测项目，或用 U-Net 跑通一个分割项目；看得懂 mAP/分割 IoU；理解文字检测=检测特例、DBNet=分割。\n**产出**：填自检表。',
  '### 模块 B · 完整项目（Day 2-周末）\n走完整 pipeline：数据（标注/增强/拆分）→ 模型（YOLO / U-Net）→ 训练（早停/保存）→ 评估（mAP / IoU）→ 可视化 → 报告。\n**产出**：可运行项目 + 报告 + bad case 归因文档。',
 ],
 resources=[('ultralytics 文档','https://docs.ultralytics.com/'),('segmentation_models_pytorch','https://github.com/qubvel/segmentation_models.pytorch')],
 checklist=['检测或分割项目跑通','mAP 或分割 IoU 评估','可视化结果','项目报告写清技术选择','bad case 系统归因','P2 验收自检全勾'],
 pitfalls=['项目不在于大，在于能讲清每个选择','标注质量决定上限，先查标注','评估指标要和任务匹配（检测用 mAP、分割用 IoU）','报告写"为什么"比"做了什么"重要','bad case 归因要落到具体环节'],
 notes_body='''## P2 验收标准
独立用 YOLO 训练+评估一个检测项目，或用 U-Net 跑通一个分割项目；看得懂 mAP / 分割 IoU；理解文字检测是检测特例、DBNet 是分割。

## P2 回顾
week-13/14/15：检测概念（bbox/IoU/NMS/mAP）+ YOLO 训练 + 评估深入 → week-16/17/18：分割（语义/实例、U-Net、文本行分割）+ 项目。

一句话：从"会分类"到"会定位（框/像素）"，而且每一步都在为 OCR 的文字检测铺路。

## 项目报告要点
任务定义、数据集与标注、模型选择理由、训练配置、评估结果（含失败分析）、每个技术选择的"为什么"。

## bad case 系统归因（P2 版）
- 漏检：召回低，查数据/阈值/小目标。
- 框歪/边缘错：定位精度，查 IoU / 概率图。
- 重复框：NMS 阈值。
- 概率图碎：输入质量（反光/模糊）。

## 通向 P3
检测/分割解决了"在哪里"。P3 学序列建模（RNN/LSTM/Attention/Transformer），为"把文字图转成有序字符串"做准备——识别离不开序列。''',
 sections=[
  ('map','P2 回顾', '<div class="figure">'+flow_svg([
    ('week-13/14/15 · 检测','bbox/IoU/NMS/mAP + YOLO 训练评估','plain'),
    ('week-16/17 · 分割','U-Net + 文本行分割 + 概率图','accent'),
    ('week-18 · 项目','检测或分割完整项目 + 报告','ok'),
    ('bad case 系统归因','漏检/框歪/重复/碎裂 → 具体环节','warn'),
    ('通向 P3 序列建模','识别需要把图转成有序字符串','accent'),
   ])+'<div class="cap">图 1 · P2 回顾与去向</div></div>'),
  ('gate','验收自检', concept_cards([
    ('P2 通关要看什么？','独立训评估检测项目或跑通分割项目；看懂 mAP/分割 IoU；理解文字检测=检测特例、DBNet=分割。'),
    ('项目报告写什么？','任务、数据/标注、模型选择的理由、训练配置、评估结果+失败分析、每处技术选择的"为什么"。'),
    ('bad case 怎么系统归因？','漏检查召回/数据/阈值；框歪查 IoU；重复查 NMS；概率图碎查输入质量。'),
   ])),
  ('quiz','P2 结业自测', quiz_html([
    ('1. 检测与分割的区别？','检测输出 bbox（框），分割输出逐像素掩码。文字检测两者都可（框 or DBNet 分割）。'),
    ('2. 为什么 P2 都在为 OCR 铺路？','文字检测是目标检测特例，DBNet 文字检测本质是分割——概念完全复用。'),
    ('3. 为什么先学通用 CV 再学 OCR？','知识复用率高，文字检测/识别建立在通用检测/分割/序列建模之上。'),
    ('4. P3 学什么、为什么？','序列建模（RNN/LSTM/Attention），因为文字识别要把图转成有序字符串，顺序不能乱。'),
   ])),
  ('next','通向 week-19', '<div class="note ok">P2 收官！P3 进入序列建模：为什么"cat"≠"tac"？RNN 用隐藏状态处理序列，LSTM 用门控解决梯度消失——文字识别的核心前置。</div>'),
 ],
 exercise='''"""
【导读】week-18 练习 · 模块 B（Day 2-周末）· P2 毕业项目 · TODO 自己填
先修：week-17 b_ex_text_seg.py｜后续：week-19 P3 序列建模
运行：python b_ex_seg_project.py
观察：完整项目跑通 + 报告 + bad case 归因
"""
from data_utils import get_data, plot_curves, save_best, load_best, eval_metric

def run_project(task='segmentation'):
    # TODO 1: 数据（加载→增强→拆分→loaders）
    # TODO 2: 模型（YOLO 或 U-Net，写清选择理由）
    # TODO 3: 训练（早停 + 保存最佳）
    # TODO 4: 评估（mAP 或分割 IoU）+ 可视化
    # TODO 5: bad case 归因（对 P0 素材逐样本分类：漏检/框歪/重复/碎裂/后处理）
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 6: 跑通并写项目报告（每个技术选择写"为什么"）
    raise NotImplementedError
''',
)
