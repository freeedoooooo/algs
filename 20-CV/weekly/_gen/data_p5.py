# -*- coding: utf-8 -*-
"""week 31-36 · P5 工程化与落地：微调+数据工程 / ONNX+TensorRT / API+Docker"""
from common import flow_svg, concept_cards, quiz_html, steps_html

WEEKS={}

WEEKS[31]=dict(
 num=31, stage='P5 · 工程化（上）', title='业务微调与数据工程',
 sub='发挥工程优势的第一站：用业务数据微调检测/识别头，把数据做成护城河——清洗、去重、标注质量评估。',
 prereq='P4 完成（L2 会调 OCR）',
 milestone='业务数据微调流程跑通，建立数据质量评估方法',
 position='P5 是差异化护城河——发挥你的 Java/工程背景。第一站是数据与微调：模型架构改不动太多时，数据质量往往决定效果上限。',
 badcase='系统攻坚 bad case 库：哪些能通过微调救、哪些要补数据、哪些是标注错的。数据工程就是把这些变成可复用的资产。',
 goal='用业务数据微调 PaddleOCR 检测/识别头，建立数据清洗/去重/标注评估流程。',
 order_table='| 1 | `a_data_audit.py` | 模块 A · Day 1 | 脚手架：数据质量审计 |\n| 2 | `b_ex_finetune_data.py` | 模块 B · Day 2-周末 | 练习：TODO 微调+调阈值后处理 |\n| — | `data_utils.py` | 共享 | 脚手架：数据工具 |',
 days=[('Day 1','1.5h','数据审计：分布/重复/标注错误'),('Day 2','1.5h','标注工具与规范（X-AnyLabeling/CVAT）'),('Day 3','1.5h','业务数据微调检测头'),('Day 4','1.5h','业务数据微调识别头+字典'),('Day 5','1h','调阈值/后处理系统攻坚 bad case'),('周末','4-6h','数据资产沉淀 + 微调报告')],
 mods_md=[
  '### 模块 A · 数据工程（Day 1-2）\n**概念**：数据即护城河。清洗（去模糊/废图）、去重（相似图）、标注质量评估（抽查/一致性）。标注工具：X-AnyLabeling / CVAT。\n**产出**：数据审计报告。',
  '### 模块 B · 业务微调（Day 3-周末）\n**概念**：用业务数据微调检测头/识别头（含自定义字典）。bad case 攻坚：调阈值、后处理、补数据。\n**产出**：微调后模型 + 攻坚报告。',
 ],
 resources=[('X-AnyLabeling','https://github.com/CVHub520/X-AnyLabeling'),('CVAT','https://github.com/cvat-ai/cvat'),('PaddleOCR 微调文档','https://github.com/PaddlePaddle/PaddleOCR/blob/release/2.7/doc/doc_ch/finetune.md')],
 checklist=['数据审计（分布/重复/标注）','标注规范建立','检测头业务微调','识别头微调+字典','阈值/后处理攻坚','数据资产沉淀'],
 pitfalls=['标注质量是上限，先审标注再调模型','重复样本会误导训练，务必去重','自定义字典要覆盖业务字符','小样本微调防过拟合','bad case 攻坚要记录每次改动的效果'],
 notes_body='''## 一句话总结
P5 发挥工程优势：数据质量决定上限。数据工程（清洗/去重/标注评估）+ 业务微调（检测头/识别头/字典）+ bad case 攻坚。

## 数据即护城河
- 清洗：去废图/严重模糊/无文字图。
- 去重：相似图去重，避免训练偏向重复样本。
- 标注质量评估：抽查、多人一致性，错标注是效果杀手。
- 标注工具：X-AnyLabeling / CVAT / Labelme，按任务选。

## 业务微调
- 检测头：用业务文字框标注微调，适配字体/背景/版式。
- 识别头 + 自定义字典：覆盖业务字符（生僻字/符号），字典要全。
- 小样本防过拟合：增强、少 epoch、早停。

## bad case 系统攻坚
调阈值与后处理（week-25 经验）+ 补对应数据 + 微调试代。每次改动记录效果，可回溯。

## 工程优势
这是 Java/工程背景的护城河：数据规范、流程自动化、可追溯——算法同学模型调得好，但数据和工程你更强。''',
 sections=[
  ('map','数据工程闭环', '<div class="figure">'+flow_svg([
    ('数据采集','业务真实图','plain'),
    ('清洗 + 去重','去废图/相似图，评估标注质量','accent'),
    ('规范标注','X-AnyLabeling/CVAT + 标注规范','ok'),
    ('业务微调','检测头/识别头/自定义字典','warn'),
    ('bad case 攻坚','调阈值/后处理/补数据，记录效果','accent'),
   ])+'<div class="cap">图 1 · 数据与微调闭环</div></div>'),
  ('why','数据为何是护城河', concept_cards([
    ('为什么先审数据再调模型？','标注错误和重复样本会直接拉低上限，模型再好也学错。数据质量是天花板。'),
    ('自定义字典要注意什么？','必须覆盖业务所有字符（含生僻字/符号），否则识别不出来。字典之外等于不存在。'),
    ('bad case 攻坚怎么可追溯？','每次改动（阈值/后处理/补数据）都记录前后效果，能回溯哪次有效。'),
   ])),
  ('quiz','自测题', quiz_html([
    ('1. 为什么数据即护城河？','标注质量/去重/清洗决定效果上限，别人难复制你的高质量域数据。'),
    ('2. 业务微调包括什么？','检测头、识别头 + 自定义字典，适配业务字体/字符/版式。'),
    ('3. 为什么标注质量是上限？','错标注教模型学错，模型再强也被错误数据限制。'),
    ('4. 工程优势体现在哪？','数据规范、流程自动化、可追溯——Java/工程背景的差异化护城河。'),
   ])),
  ('next','通向 week-32', '<div class="note ok">数据与微调就绪。下周进入部署：PaddleOCR → ONNX 模型交换格式 + ONNXRuntime 推理，理解"模型交换格式"与跨平台部署。</div>'),
 ],
 exercise='''"""
【导读】week-31 练习 · 模块 B（Day 2-周末）· 核心练习：TODO 自己填
先修：week-30 b_ex_robust.py｜后续：week-32 b_ex_onnx.py
运行：python b_ex_finetune_data.py
观察：微调前后效果 + bad case 攻坚报告
"""
from data_utils import audit_data, dedup, load_badcases

def audit_and_clean(data_dir):
    # TODO 1: 分布统计 + 重复检测 + 标注错误抽查
    report = audit_data(data_dir)
    # TODO 2: 去重 + 去废图
    clean = dedup(data_dir)
    return report, clean

def finetune_business(config):
    # TODO 3: 检测头微调（业务数据）
    # TODO 4: 识别头微调 + 自定义字典
    raise NotImplementedError

def attack_badcases(model, badcases):
    # TODO 5: 按类型攻坚（阈值/后处理/补数据），每次记录效果
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 6: 跑完整流程，写微调 + 攻坚报告
    raise NotImplementedError
''',
)

WEEKS[32]=dict(
 num=32, stage='P5 · 工程化（中上）', title='ONNX 导出与推理',
 sub='把 PaddleOCR 导出成 ONNX 标准格式，用 ONNXRuntime 推理——理解"模型交换格式"和跨平台部署。',
 prereq='第 31 周（业务模型就绪）',
 milestone='PaddleOCR 导出 ONNX，ONNXRuntime 跑通推理并对比精度',
 position='部署第一站。ONNX 是模型交换格式（框架无关），导出后可用 ONNXRuntime 在多种平台推理。这是从"训练环境"走向"生产环境"的第一步。',
 badcase='导出后精度掉了吗？量化/算子不支持可能有精度损失——学会 benchmark 对比，别部署了还不知道效果变差。',
 goal='导出 ONNX、用 ONNXRuntime 推理、对比精度与速度。',
 order_table='| 1 | `a_onnx_export.py` | 模块 A · Day 1 | 脚手架：ONNX 导出脚本 |\n| 2 | `b_ex_onnx.py` | 模块 B · Day 2-周末 | 练习：TODO ONNXRuntime 推理+benchmark |\n| — | `data_utils.py` | 共享 | 脚手架：精度对比 |',
 days=[('Day 1','1.5h','ONNX 是什么；PaddleOCR 导出 ONNX'),('Day 2','1.5h','ONNXRuntime 加载与推理'),('Day 3','1.5h','前后处理对齐（关键！）'),('Day 4','1.5h','精度对比：ONNX vs 原模型'),('Day 5','1h','速度 benchmark'),('周末','4-6h','批量推理 + 报告')],
 mods_md=[
  '### 模块 A · ONNX 导出（Day 1）\n**概念**：ONNX = 开放神经网络交换格式，框架无关。PaddleOCR 提供导出脚本，把检测/识别模型导出成 `.onnx`。\n**产出**：导出成功。',
  '### 模块 B · 推理与对齐（Day 2-周末）\n**概念**：ONNXRuntime 加载 `.onnx` 推理。**关键**：前后处理要和原框架一致（归一化、布局、解码），否则结果对不上。对比精度（输出是否一致）和速度。\n**产出**：ONNXRuntime 推理 + benchmark 报告。',
 ],
 resources=[('ONNX 官网','https://onnx.ai/'),('ONNXRuntime 文档','https://onnxruntime.ai/docs/'),('PaddleOCR ONNX 导出','https://github.com/PaddlePaddle/PaddleOCR/blob/release/2.7/doc/doc_ch/paddle2onnx.md')],
 checklist=['ONNX 导出成功','ONNXRuntime 推理跑通','前后处理对齐','精度对比（与原模型一致）','速度 benchmark','批量推理报告'],
 pitfalls=['前后处理不一致是结果对不上的头号原因','输入 shape 动态/静态要匹配','算子不支持会导致导出失败','导出后一定要对比精度，别假设一致','ONNX 只是格式，不含前后处理'],
 notes_body='''## 一句话总结
ONNX = 框架无关的模型交换格式。导出后 ONNXRuntime 可跨平台推理。关键是前后处理对齐 + 精度对比。

## 为什么 ONNX
训练用 Paddle/PyTorch，生产要跨语言跨平台。ONNX 把模型转成统一格式，推理引擎（ONNXRuntime）各处可用。

## 导出与推理
- PaddleOCR 提供导出脚本 → 检测/识别 `.onnx`。
- ONNXRuntime：`ort.InferenceSession("model.onnx").run(...)`。

## 前后处理对齐（头号坑）
ONNX 只含模型前向，**不含归一化和解码**。输入怎么归一化、输出怎么解码（CTC/DB 后处理）必须和原框架一致，否则结果对不上。

## 精度与速度 benchmark
- 精度：同一批图，ONNX 输出 vs 原模型输出，看是否一致（量化前应该几乎一致）。
- 速度：延迟、吞吐对比。这是部署决策依据。

## 工程视角
模型交换格式解耦了"训练框架"和"部署运行时"——你的工程优势在这里体现：搭流水线、做 benchmark、保证一致性。''',
 sections=[
  ('map','部署链路', '<div class="figure">'+flow_svg([
    ('训练模型 (PaddleOCR)','检测+识别','plain'),
    ('导出 ONNX','框架无关交换格式','accent'),
    ('ONNXRuntime 推理','跨平台运行时','ok'),
    ('前后处理对齐','归一化/解码一致（关键）','warn'),
    ('精度+速度 benchmark','部署决策依据','accent'),
   ])+'<div class="cap">图 1 · ONNX 部署链路</div></div>'),
  ('key','关键坑', concept_cards([
    ('为什么结果对不上？','九成是前后处理不一致：归一化均值方差、输入布局 NHWC/NCHW、输出解码方式。'),
    ('ONNX 含前后处理吗？','不含。它只有模型前向。归一化在后处理前、解码在后处理后，要自己对齐。'),
    ('为什么要 benchmark？','导出可能有精度损失（尤其量化后）、速度变化。不对比就部署，效果未知。'),
    ('动态/静态 shape？','导出时确定输入维度策略；动态 shape 灵活但可能慢，静态快但固定尺寸。'),
   ])),
  ('quiz','自测题', quiz_html([
    ('1. ONNX 是什么？','框架无关的模型交换格式，便于跨平台部署。'),
    ('2. 导出后结果对不上首先查什么？','前后处理是否对齐（归一化、布局、解码）。'),
    ('3. ONNX 含归一化/解码吗？','不含，只有模型前向；前后处理要自己保持一致。'),
    ('4. 为什么要做精度 benchmark？','导出/量化可能有精度损失，要确认再部署。'),
   ])),
  ('next','通向 week-33', '<div class="note ok">ONNX 跑通了。下周攻 TensorRT 部署 + FP16/INT8 量化——给足 2 周，量化坑多。理解量化数值、精度-速度权衡。</div>'),
 ],
 exercise='''"""
【导读】week-32 练习 · 模块 B（Day 2-周末）· 核心练习：TODO 自己填
先修：week-31 b_ex_finetune_data.py｜后续：week-33 b_ex_tensorrt.py
运行：python b_ex_onnx.py
观察：ONNXRuntime 推理结果与原模型一致 + benchmark
"""
import numpy as np, onnxruntime as ort
from data_utils import preprocess, postprocess, load_images

def run_onnx(model_path, images):
    # TODO 1: sess = ort.InferenceSession(model_path)
    # TODO 2: 预处理 → 推理 → 后处理
    raise NotImplementedError

def compare_precision(onnx_out, paddle_out):
    # TODO 3: 逐样本对比输出差异（max/mean abs error）
    raise NotImplementedError

def benchmark(sess, dummy_input, n=100):
    # TODO 4: 测延迟/吞吐
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 5: 导出 ONNX → 推理 → 精度对比 → benchmark 报告
    raise NotImplementedError
''',
)

WEEKS[33]=dict(
 num=33, stage='P5 · 工程化（中下）', title='TensorRT 与量化',
 sub='TensorRT 推理加速 + FP16/INT8 量化。给足两周中的第一周：理解量化数值、精度-速度权衡，量化坑多。',
 prereq='第 32 周（ONNX 就绪）',
 milestone='TensorRT 跑通推理，理解 FP16/INT8 量化的精度-速度权衡',
 position='部署的深水区。TensorRT 是 NVIDIA 的推理优化引擎，量化（FP16/INT8）能大幅加速但引入精度损失。计划给足 2 周，因为量化坑多。',
 badcase='INT8 量化后小字识别掉点明显？量化对数值范围敏感——学会逐层分析精度损失，决定哪些层不量化。',
 goal='TensorRT 部署 ONNX，做 FP16/INT8 量化，量化前后精度-速度对比。',
 order_table='| 1 | `a_trt_basic.py` | 模块 A · Day 1 | 脚手架：TensorRT 环境检查 |\n| 2 | `b_ex_tensorrt.py` | 模块 B · Day 2-周末 | 练习：TODO FP16/INT8 量化+对比 |\n| — | `data_utils.py` | 共享 | 脚手架：精度分析 |',
 days=[('Day 1','1.5h','TensorRT 概念 + 环境检查（无 GPU 可只学概念）'),('Day 2','1.5h','ONNX → TensorRT engine 构建'),('Day 3','1.5h','FP16 推理 + 精度对比'),('Day 4','1.5h','INT8 量化 + 校准集'),('Day 5','1h','精度-速度综合对比'),('周末','4-6h','量化精度损失分析 + 报告')],
 mods_md=[
  '### 模块 A · TensorRT 基础（Day 1-2）\n**概念**：TensorRT 对模型做算子融合、精度校准等优化，针对 NVIDIA GPU 加速推理。ONNX → engine（构建期）→ 推理。\n**产出**：环境检查（无 GPU 可学概念、看文档）。',
  '### 模块 B · 量化（Day 3-周末）\n**概念**：FP32 → FP16（半精度，几乎无损）→ INT8（8 位整数，需校准，损失更大但更快）。量化数值范围要校准（用代表性数据定 scale）。\n**产出**：不同精度下精度-速度对比表。',
 ],
 resources=[('NVIDIA TensorRT 文档','https://docs.nvidia.com/deeplearning/tensorrt/'),('TensorRT ONNX 解析','https://docs.nvidia.com/deeplearning/tensorrt/api/python_api/')],
 checklist=['TensorRT 概念理解','engine 构建跑通（或学概念）','FP16 推理+精度对比','INT8 量化+校准','精度-速度综合对比','量化损失分析报告'],
 pitfalls=['无 GPU 也能学概念，实操可借 Colab/AutoDL','INT8 需要校准集定 scale，直接用会掉点','不是所有层都适合量化，敏感层可保留 FP32','FP16 通常几乎无损，INT8 才会有明显损失','量化加速比和精度损失要权衡，不是越低越好'],
 notes_body='''## 一句话总结
TensorRT 算子融合+精度优化加速推理；量化 FP16（近乎无损）/INT8（需校准、损失大但更快）要权衡精度-速度。

## TensorRT
针对 NVIDIA GPU 的推理优化引擎：算子融合、内核自动选择、精度校准。流程：ONNX → 构建 engine（一次）→ 推理（多次）。构建期可能较慢，推理快。

## 量化数值
- FP32：训练默认，4 字节。
- FP16：2 字节，动态范围小但多数模型几乎无损。
- INT8：1 字节，需校准（用代表性数据定 scale/zero-point），损失更大但更快更省显存。

## 校准
INT8 把浮点映射到 8 位整数，需确定数值范围（scale）。用校准集统计分布。校准集要代表真实数据，否则掉点。

## 精度-速度权衡
- FP16：速度快近 2 倍，精度基本不变——性价比最高。
- INT8：更快，但小目标/细节可能掉点（量化噪声）。
- 敏感层（如检测头）可保留高精度，其余量化。

## 工程视角
量化不是越低越好，要看业务精度要求。benchmark 出精度-速度曲线，按需求选。这是工程决策。''',
 sections=[
  ('map','量化光谱', '<div class="figure">'+flow_svg([
    ('FP32 基线','训练精度，4 字节','plain'),
    ('FP16','2 字节，近乎无损，速度×2','ok'),
    ('INT8 + 校准','1 字节，需校准，更快但掉点','warn'),
    ('逐层分析','敏感层保高精度，其余量化','accent'),
    ('精度-速度决策','按业务需求选，不是越低越好','accent'),
   ])+'<div class="cap">图 1 · 量化精度-速度光谱</div></div>'),
  ('quant','量化要点', concept_cards([
    ('FP16 和 INT8 区别？','FP16 半精度几乎无损、速度快近2倍；INT8 需校准、损失更大但更快。'),
    ('INT8 为什么需要校准？','要把浮点数值映射到 8 位整数，需用代表性数据定数值范围（scale），否则掉点严重。'),
    ('量化是不是越低越好？','不是。要在精度和速度间权衡，敏感层可保留高精度。用 benchmark 决策。'),
   ])),
  ('quiz','自测题', quiz_html([
    ('1. FP16 vs INT8？','FP16 近乎无损、×2 速度；INT8 需校准、损失大但更快。'),
    ('2. INT8 为什么需要校准集？','确定浮点到 8 位的映射范围（scale），要代表真实数据分布。'),
    ('3. 量化后小字掉点怎么办？','分析哪些层敏感、保留高精度；或改用 FP16；校准集加代表性小字样本。'),
    ('4. TensorRT 的作用？','算子融合+精度优化，针对 GPU 加速推理。'),
   ])),
  ('next','通向 week-34', '<div class="note ok">模型优化完成。下周用 FastAPI/Spring Boot 把推理封装成 REST 服务——这是 Java 优势区，接口设计、并发是你的强项。</div>'),
 ],
 exercise='''"""
【导读】week-33 练习 · 模块 B（Day 2-周末）· 核心练习：TODO 自己填
先修：week-32 b_ex_onnx.py｜后续：week-34 b_ex_api.py
运行：python b_ex_tensorrt.py
观察：FP16/INT8 精度-速度对比（无 GPU 学概念+读文档）
"""
from data_utils import load_onnx, calib_data, eval_precision_speed

def build_engine(onnx_path, precision='fp16'):
    # TODO 1: 按 precision (fp32/fp16/int8) 构建 TensorRT engine
    #   int8 需要 calib_data 做校准
    raise NotImplementedError

def benchmark_precision(engine, test_data):
    # TODO 2: 精度（vs FP32 基线）+ 速度（延迟/吞吐）
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 3: 三种精度各跑一遍，出精度-速度对比表与结论
    raise NotImplementedError
''',
)

WEEKS[34]=dict(
 num=34, stage='P5 · 工程化（下上）', title='API 封装（REST 服务）',
 sub='用 FastAPI（或 Spring Boot）把推理封装成 REST 服务——接口设计、并发、错误处理是你的 Java 优势区。',
 prereq='第 33 周（优化模型就绪）',
 milestone='OCR 推理封装成可用 REST API，能处理并发请求',
 position='护城河核心。算法同学模型调得好，但部署、并发、系统集成是你的强项。一个稳定好用的 API 把模型变成生产力。',
 badcase='API 层的 bad case：超时、并发下结果串了、大图 OOM。这些是工程问题，不是模型问题——诊断维度又多了一层。',
 goal='用 FastAPI 封装 OCR 推理，支持并发、错误处理、健康检查。',
 order_table='| 1 | `a_fastapi_basic.py` | 模块 A · Day 1 | 脚手架：FastAPI 最小服务 |\n| 2 | `b_ex_api.py` | 模块 B · Day 2-周末 | 练习：TODO OCR 推理服务 |\n| — | `data_utils.py` | 共享 | 脚手架：模型加载/预处理 |',
 days=[('Day 1','1.5h','FastAPI 基础 + 最小 hello 服务'),('Day 2','1.5h','设计 OCR 接口（入参/出参/错误码）'),('Day 3','1.5h','接入模型推理，单例加载'),('Day 4','1.5h','并发/异步 + 批量接口'),('Day 5','1h','错误处理/日志/健康检查'),('周末','4-6h','压测 + 文档（Swagger）')],
 mods_md=[
  '### 模块 A · FastAPI 基础（Day 1-2）\n**概念**：FastAPI 异步框架，自动 Swagger 文档。`@app.post("/ocr")` 定义接口，Pydantic 校验入参。设计好出入参（图片/URL/base64 → 文本+框+置信度）。\n**产出**：hello 服务 + 接口设计文档。',
  '### 模块 B · 推理服务化（Day 3-周末）\n**概念**：模型单例加载（别每请求加载）、异步推理、并发控制、大图限制、超时、日志、健康检查 `/health`。\n**产出**：可用 OCR API + 压测报告。',
 ],
 resources=[('FastAPI 文档','https://fastapi.tiangolo.com/'),('Pydantic','https://docs.pydantic.dev/'),('uvicorn','https://www.uvicorn.org/')],
 checklist=['FastAPI hello 服务','接口设计（入参/出参/错误码）','模型单例加载','异步/并发支持','错误处理+日志+健康检查','压测 + Swagger 文档'],
 pitfalls=['模型别每请求加载，用单例/启动加载','异步推理别阻塞事件循环（CPU 密集用线程池）','大图要限制尺寸防 OOM','并发下注意线程安全（模型状态）','接口要版本化，错误码要清晰'],
 notes_body='''## 一句话总结
用 FastAPI/Spring Boot 把推理封装成 REST 服务。接口设计、并发、错误处理是工程优势区——把模型变成稳定生产力。

## 接口设计
- 入参：图片（文件/base64/URL）、可选参数（语言、阈值）。
- 出参：识别文本 + 文字框位置 + 置信度。
- 错误码：清晰（参数错/图片过大/推理失败），版本化接口。

## 服务化要点
- **模型单例**：启动时加载一次，别每请求加载（极慢）。
- **并发**：异步接口 + CPU 密集推理放线程池，别阻塞事件循环。
- **健壮性**：大图尺寸限制、超时、日志、健康检查 `/health`。
- **Swagger**：FastAPI 自动生成 API 文档，方便对接。

## 工程优势
算法同学常忽略这些：接口规范、并发、可观测性、错误处理。你的 Java 背景在这里领先——这就是 P5 的护城河。

## API 层 bad case
超时、并发结果串、大图 OOM——都是工程问题。诊断维度从"模型"扩展到"服务"。''',
 sections=[
  ('map','推理服务架构', '<div class="figure">'+flow_svg([
    ('客户端请求','图片 + 参数','plain'),
    ('API 层 (FastAPI)','校验/路由/并发控制','accent'),
    ('推理服务（单例模型）','线程池/异步推理','ok'),
    ('后处理 → 响应','文本+框+置信度+错误码','warn'),
    ('可观测性','日志/健康检查/Swagger','accent'),
   ])+'<div class="cap">图 1 · OCR 推理服务架构</div></div>'),
  ('key','服务化要点', concept_cards([
    ('为什么模型要单例？','加载模型很慢，每次请求加载会拖垮服务。启动时加载一次，全局复用。'),
    ('CPU 密集推理怎么处理？','放线程池/进程池，别在 async 事件循环里直接跑，否则阻塞其他请求。'),
    ('为什么要健康检查？','`/health` 让负载均衡/编排知道服务是否存活，是生产必备。'),
    ('工程优势体现在哪？','接口规范、并发、可观测性、错误处理——Java 背景的强项，算法同学常忽略。'),
   ])),
  ('quiz','自测题', quiz_html([
    ('1. 为什么模型单例加载？','加载慢，每请求加载会拖垮服务；启动时加载一次复用。'),
    ('2. 异步接口里跑 CPU 密集推理要注意什么？','放线程池/进程池，别阻塞事件循环。'),
    ('3. 健康检查接口作用？','让编排/负载均衡判断服务存活，生产必备。'),
    ('4. P5 为什么是工程优势区？','接口/并发/可观测性是工程问题，Java 背景领先。'),
   ])),
  ('next','通向 week-35', '<div class="note ok">API 就绪。下周用 Docker 打包服务——环境一致性、一键部署，你比科班算法同学快人一步。</div>'),
 ],
 exercise='''"""
【导读】week-34 练习 · 模块 B（Day 2-周末）· 核心练习：TODO 自己填
先修：week-33 b_ex_tensorrt.py｜后续：week-35 b_ex_docker.py
运行：uvicorn b_ex_api:app --reload
观察：POST /ocr 返回识别结果，/health 正常
"""
from fastapi import FastAPI, File, UploadFile, HTTPException
from data_utils import ModelSingleton, preprocess, postprocess

app = FastAPI(title="OCR Service")
model = None  # TODO 1: 启动时单例加载模型

@app.get("/health")
def health():
    # TODO 2: 返回服务健康状态
    raise NotImplementedError

@app.post("/ocr")
async def ocr(file: UploadFile = File(...)):
    # TODO 3: 读图 → 尺寸检查 → 推理（线程池）→ 后处理 → 返回
    #   CPU 密集推理放线程池，别阻塞事件循环
    raise NotImplementedError

if __name__ == '__main__':
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
''',
)

WEEKS[35]=dict(
 num=35, stage='P5 · 工程化（下下）', title='Docker 容器化',
 sub='用 Docker 把服务+环境打包，一键部署、环境一致——Java/工程优势的延续。',
 prereq='第 34 周（API 服务就绪）',
 milestone='Docker 镜像构建成功，容器一键启动 OCR 服务',
 position='部署最后一环。容器解决"在我机器上能跑"的问题：环境、依赖、模型打包在一起，任何地方一键启动。',
 badcase='容器里 GPU 用不了？CUDA 镜像、nvidia-docker 运行时——部署层的 bad case，和模型无关。',
 goal='写 Dockerfile 打包 OCR 服务，构建镜像并运行容器。',
 order_table='| 1 | `a_docker_basic.py` | 模块 A · Day 1 | 脚手架：Docker 环境检查 |\n| 2 | `b_ex_docker.py` | 模块 B · Day 2-周末 | 练习：TODO Dockerfile/编排 |\n| — | `data_utils.py` | 共享 | 脚手架：启动脚本 |',
 days=[('Day 1','1.5h','Docker 概念 + 环境检查'),('Day 2','1.5h','写 Dockerfile（基础镜像/依赖/模型/启动）'),('Day 3','1.5h','构建镜像 + 运行容器'),('Day 4','1.5h','数据卷挂载模型 + GPU 支持（可选）'),('Day 5','1h','docker-compose 编排'),('周末','4-6h','一键部署验证 + 文档')],
 mods_md=[
  '### 模块 A · Docker 基础（Day 1-2）\n**概念**：镜像（只读模板）→ 容器（运行实例）。Dockerfile 描述构建步骤：基础镜像、装依赖、拷代码/模型、启动命令。分层缓存加速构建。\n**产出**：环境检查 + Dockerfile 草稿。',
  '### 模块 B · 构建与部署（Day 3-周末）\n**概念**：`docker build` 构建、`docker run` 启动。模型用数据卷挂载（别打进镜像，太大）。GPU 用 nvidia 基础镜像 + `--gpus`。docker-compose 编排多服务。\n**产出**：镜像 + 一键启动 + 部署文档。',
 ],
 resources=[('Docker 官方文档','https://docs.docker.com/'),('NVIDIA Container Toolkit','https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/'),('docker-compose','https://docs.docker.com/compose/')],
 checklist=['Docker 环境可用','Dockerfile 写好','镜像构建成功','容器启动服务可用','模型挂载/GPU 支持','一键部署文档'],
 pitfalls=['模型文件别打进镜像（太大），用卷挂载','基础镜像选对（CPU/GPU、CUDA 版本）','GPU 容器需 nvidia-docker 运行时','分层顺序优化缓存（依赖放前面）','.dockerignore 排除无关文件'],
 notes_body='''## 一句话总结
Docker 把服务+环境打包成镜像，一键部署、环境一致。工程优势的最后一环。

## 核心概念
- 镜像：只读模板，分层构建（每层缓存）。
- 容器：镜像的运行实例。
- Dockerfile：构建脚本——基础镜像 → 装依赖 → 拷代码 → 启动命令。

## 部署要点
- 模型文件用数据卷挂载，别打进镜像（模型大、更新频繁）。
- GPU 用 NVIDIA 基础镜像 + nvidia-container-toolkit + `--gpus all`。
- 分层优化：依赖安装放前面（变化少、命中缓存）。
- `.dockerignore` 排除无关文件，减小上下文。

## 工程优势
环境一致性、一键部署、可复现——这正是工程背景强于纯算法的环节。配合前面的 API、benchmark，形成完整交付能力。

## 容器层 bad case
GPU 不可用（镜像/runtime 没配）、模型路径错（挂载没对上）、OOM（内存限制）——都是工程问题。''',
 sections=[
  ('map','容器化部署', '<div class="figure">'+flow_svg([
    ('Dockerfile','基础镜像/依赖/代码/启动','plain'),
    ('docker build → 镜像','分层缓存构建','accent'),
    ('docker run → 容器','挂载模型/端口映射','ok'),
    ('GPU 支持（可选）','NVIDIA 镜像 + --gpus','warn'),
    ('一键部署','compose 编排 + 文档','accent'),
   ])+'<div class="cap">图 1 · 容器化部署流程</div></div>'),
  ('key','要点', concept_cards([
    ('模型为什么用卷挂载？','模型文件大、更新频繁，打进镜像会让镜像巨大且改模型要重建。挂载解耦。'),
    ('GPU 容器怎么配？','NVIDIA 基础镜像 + nvidia-container-toolkit + docker run --gpus all。'),
    ('Dockerfile 分层为什么重要？','变化少的层（装依赖）放前面，改代码时只重建后面的层，构建快。'),
   ])),
  ('quiz','自测题', quiz_html([
    ('1. 镜像和容器关系？','镜像是只读模板，容器是镜像的运行实例。'),
    ('2. 模型为什么用卷挂载不打进镜像？','模型大、更新频繁，挂载解耦、避免镜像臃肿。'),
    ('3. GPU 容器需要什么？','NVIDIA 基础镜像 + nvidia-container-toolkit + --gpus。'),
    ('4. Dockerfile 分层优化的意义？','变化少的层放前面命中缓存，加快重建。'),
   ])),
  ('next','通向 week-36', '<div class="note ok">最后一周：把所有东西整理成 GitHub 项目（README/方法/每个技术选择的理由/demo），达到 L2-L3，完成整条 OCR 学习计划。</div>'),
 ],
 exercise='''"""
【导读】week-35 练习 · 模块 B（Day 2-周末）· 核心练习：TODO 自己填
先修：week-34 b_ex_api.py｜后续：week-36 b_ex_final_project.py
运行：按生成的 Dockerfile 构建+启动（见 README）
观察：docker run 后 API 可用
"""
import os

def gen_dockerfile(gpu=False):
    # TODO 1: 生成 Dockerfile（基础镜像 CPU/GPU、依赖、代码、启动命令）
    #   模型用卷挂载，别 COPY 进镜像；依赖层放前面；加 .dockerignore
    raise NotImplementedError

def gen_compose():
    # TODO 2: docker-compose.yml（端口、卷挂载模型、可选 GPU）
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 3: 生成文件 → docker build → docker run → 验证 /ocr 与 /health
    raise NotImplementedError
''',
)

WEEKS[36]=dict(
 num=36, stage='P5 · 收官', title='完整项目整理与 L2-L3 验收',
 sub='把整条路线的产出整理成一个能拿出手的端到端 OCR 项目：数据→微调→API→Docker→前端，讲清每处技术选择。',
 prereq='第 35 周（容器化完成）',
 milestone='完整 OCR 项目（GitHub 风格）+ 达到 L2-L3 验收',
 position='整条 36 周计划的收官。把前面所有产出串成一个能展示的项目，并诚实做 L1-L4 分层自评。达到 L2-L3——从"会用"到"会调、会改"。',
 badcase='最终检验：拿出 P0 攒的 bad case 库，端到端跑一遍，系统归因每个失败并说明能救/救不回——这份报告就是你整条学习路的答卷。',
 goal='整理完整项目 + 讲清每处技术选择 + L2-L3 验收 + PaddleOCR 掌握分层自评。',
 order_table='| 1 | `a_selfcheck.py` | 模块 A · Day 1 | 脚手架：L1-L4 自评清单 |\n| 2 | `b_ex_final_project.py` | 模块 B · Day 2-周末 | 练习：TODO 项目整理与验收 |\n| — | `data_utils.py` | 共享 | 脚手架：报告生成 |',
 days=[('Day 1','1.5h','整理项目结构 + L1-L4 自评'),('Day 2','1.5h','写 README：方法 + 每个技术选择的理由'),('Day 3','1.5h','端到端 demo + 可视化展示'),('Day 4','1.5h','bad case 终极归因报告'),('Day 5','1h','整理技能栈自查清单'),('周末','4-6h','最终验收 + 回顾整条学习路')],
 mods_md=[
  '### 模块 A · 分层自评（Day 1）\n**概念**：L1 会用 / L2 会调 / L3 会改 / L4 会造。P4 结束达 L2，P5 项目后 L2-L3。诚实自评每项能力。\n**产出**：L1-L4 自评表。',
  '### 模块 B · 项目整理与验收（Day 2-周末）\n**概念**：GitHub 风格项目——README（任务/方法/每处选择理由/结果/demo）、代码、配置、可视化、bad case 报告。这是"命根子"：能讲清每处技术选择的完整项目。\n**产出**：完整项目 + L2-L3 验收。',
 ],
 resources=[('PaddleOCR GitHub','https://github.com/PaddlePaddle/PaddleOCR'),('项目 README 最佳实践','https://github.com/PaddlePaddle/PaddleOCR/blob/release/2.7/README.md')],
 checklist=['项目结构整理','README 写清每处技术选择理由','端到端 demo + 可视化','bad case 终极归因报告','技能栈自查清单','L2-L3 验收自评'],
 pitfalls=['README 的"为什么这么选"比"做了什么"重要','项目不在大，在于能讲清每处选择','诚实自评，别骗自己 L4（会造需研究积累）','整理技能栈清单，看还有哪些 Tier 没勾','这不是终点——L4 和工业缺陷方向可继续'],
 notes_body='''## 一句话总结
把整条路线整理成一个能讲清每处技术选择的端到端 OCR 项目，达到 L2-L3。这是"命根子"。

## L1-L4 分层自评
- L1 会用：跑通工具（P0 达到）。
- L2 会调：效果不好知道救哪（P4 达到）。
- L3 会改：能替换 backbone、改后处理、定制字典、裁剪部署（P5 项目后）。
- L4 会造：从零设计新结构/发论文（需更多研究积累，不必强求）。

## 完整项目要素
README（任务、数据、方法、**每个技术选择的理由**、结果、失败分析、demo）+ 代码 + 配置 + 可视化 + bad case 报告 + 部署（API/Docker）。

## 为什么"讲清每处选择"是命根子
能讲清 = 真懂。技术选择的理由（为什么用 DBNet 不用 EAST、为什么 FP16 不 INT8、为什么这个阈值）暴露你的理解深度。

## 技能栈自查
回顾 OCR-PLAN-A 的 Tier 0-3 清单，看哪些已勾、哪些还虚。P1-P5 覆盖了大部分，剩下的按工作需要在补。

## 整条路线回顾（36 周）
P0 用 OCR → P1 深度学习地基（numpy手写→PyTorch→CNN→ResNet→迁移）→ P2 检测分割 → P3 序列/注意力 → P4 OCR 核心（检测DBNet/识别CRNN-CTC）→ P5 工程化（微调/ONNX/TensorRT/API/Docker）。

起点：只会 sklearn 表格 ML。终点：能独立跑通、微调、部署完整 OCR 系统，讲清每处选择。

## bad case 终极归因（最终答卷）
P0 bad case 库逐个端到端跑：归因到预处理/检测/识别/后处理，说明能救（怎么救）/救不回（信息丢了）。这份报告证明你从 L1 走到 L2-L3。''',
 sections=[
  ('map','36 周全景', '<div class="figure">'+flow_svg([
    ('P0 (week1-2)','用 PaddleOCR，建 bad case 库','plain'),
    ('P1 (week3-12)','DL 地基：手写→PyTorch→CNN→迁移','accent'),
    ('P2 (week13-18)','检测 + 分割（文字检测前置）','ok'),
    ('P3 (week19-22)','序列建模 + 注意力（识别前置）','warn'),
    ('P4 (week23-30)','OCR 核心：DBNet + CRNN/CTC + 端到端','accent'),
    ('P5 (week31-36)','工程化：微调/ONNX/TensorRT/API/Docker','ok'),
   ])+'<div class="cap">图 1 · 完整学习路线</div></div>'),
  ('level','L1-L4 自评', concept_cards([
    ('L2 和 L3 的区别？','L2 会调（知道效果差救哪）；L3 会改（能换 backbone、改后处理、定制字典、裁剪部署）。'),
    ('为什么不必强求 L4？','L4 会造（从零设计结构/发论文）需更多研究积累，不是这 36 周的目标。'),
    ('项目的"命根子"是什么？','能讲清每处技术选择的理由——而不是堆功能。理由暴露理解深度。'),
    ('技能栈清单怎么用？','对照 Tier 0-3 查漏，看哪些已掌握、哪些按工作需要补。'),
   ])),
  ('quiz','结业自测', quiz_html([
    ('1. L1-L4 各是什么？','会用/会调/会改/会造。P4 达 L2，P5 项目后 L2-L3。'),
    ('2. 完整项目最看重什么？','讲清每个技术选择的理由，而非功能堆砌。'),
    ('3. 36 周路线各阶段？','P0 用OCR→P1地基→P2检测分割→P3序列→P4 OCR核心→P5工程化。'),
    ('4. 最终 bad case 报告说明什么？','证明你能端到端归因、知道能救/救不回——L1→L2-L3 的答卷。'),
   ])),
  ('end','结语', '<div class="note ok">36 周走完，你从"只会表格 ML"到"能独立跑通、微调、部署完整 OCR 系统"。若工作中需要手写/艺术字等 L4 方向，或转工业缺陷检测，可接姊妹篇《工业缺陷检测学习计划》——那份复用本计划的检测/分割/部署地基。祝落地顺利。</div>'),
 ],
 exercise='''"""
【导读】week-36 练习 · 模块 B（Day 2-周末）· 整条路线收官 · TODO 自己填
先修：week-35 b_ex_docker.py｜终点项目
运行：按 README 一键跑通完整项目
观察：端到端 demo + bad case 终极归因报告 + L2-L3 验收
"""
from data_utils import load_badcases, run_e2e, gen_report, skill_checklist

def final_project():
    # TODO 1: 端到端 demo（数据→微调模型→API→Docker 一键跑通）
    # TODO 2: 可视化展示（检测框/识别结果/特征图/曲线）
    raise NotImplementedError

def ultimate_badcase_report():
    # TODO 3: P0 bad case 库逐个端到端跑 + 归因（预处理/检测/识别/后处理）
    # TODO 4: 每个样本标注能救（怎么救）/救不回（信息丢了）
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 5: 写项目 README（每处技术选择写"为什么"）+ 技能栈自查 + L2-L3 自评
    raise NotImplementedError
''',
)
