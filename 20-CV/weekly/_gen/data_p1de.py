# -*- coding: utf-8 -*-
"""week 09-12 · P1-D 图像分类实战 + P1-E 迁移学习"""
from common import flow_svg, table_html, concept_cards, quiz_html, slider_formula, steps_html

WEEKS = {}

WEEKS[9] = dict(
 num=9, stage='P1-D · 图像分类实战（上）', title='经典网络与 ResNet',
 sub='从"会搭 CNN"走向"会搭好网络"：批量归一化稳定训练，残差连接让深层网络可训练，ResNet 上 CIFAR-10。',
 prereq='第 8 周（会用 PyTorch 搭 LeNet、懂卷积/池化/感受野）',
 milestone='ResNet 在 CIFAR-10 上达 90%+，讲清残差连接解决什么问题',
 position='P1-C 你能搭 CNN 了。P1-D 进入实战：为什么不直接把网络堆深？深层网络的退化问题怎么用残差连接解决？批量归一化为什么能让训练更稳？',
 badcase='为什么"更深"不一定更好？回想你的 bad case：现在模型容量够了，但深了反而难训——退化不是过拟合，是优化本身变难。残差连接让梯度有"高速通道"直传，深层才训得动。',
 goal='用 PyTorch 搭一个 ResNet 风格残差块，在 CIFAR-10 上训练达 90%+，能解释 BN 与 residual 的作用。',
 order_table='| 1 | `a_data_aug.py` | 模块 A · Day 1 | 脚手架：CIFAR-10 下载 + 数据增强 |\n| 2 | `b_ex_resnet.py` | 模块 B-C · Day 2-4 | 练习：TODO 搭残差块 + BN + 训练 |\n| — | `data_utils.py` | 共享 | 脚手架：数据/画图/数参数 |',
 days=[('Day 1','1.5h','CIFAR-10 数据 + 数据增强（翻转/裁剪），看懂 32×32×3'),('Day 2','1.5h','批量归一化 BN 原理 + 在残差块里加 BN'),('Day 3','1.5h','写残差块（shortcut + F(x)+x），堆出小 ResNet'),('Day 4','1.5h','训练循环，先小数据跑通再全量'),('Day 5','1h','调参冲 90%，画 loss/acc 曲线'),('周末','4-6h','达标记 + 消融对比（去残差/去 BN）+ bad case 回看')],
 mods_md=[
  '### 模块 A · CIFAR-10 与数据增强（Day 1）\n**概念**：CIFAR-10 = 6 万张 32×32 彩色图、10 类。图像是 `(B,3,32,32)`。数据增强（随机水平翻转、随机裁剪）相当于免费扩充数据、抗过拟合。\n**产出**：数据加载跑通，增强前后各看几张图。',
  '### 模块 B · 批量归一化 BN（Day 2）\n**概念**：BN 对每个 batch 的特征做标准化（减均值除方差），再学一个缩放/平移。作用：让每层输入分布稳定 → 可用更大学习率、训练更快更稳、减少对初始化敏感。\n**易错**：训练用 batch 统计、测试用 running 统计；`model.train()/eval()` 切换。BN 一般放在卷积/线性之后、激活之前。\n**产出**：能在残差块里正确插入 `nn.BatchNorm2d`。',
  '### 模块 C · 残差连接 ResNet（Day 3-4）⭐核心\n**概念**：直接堆深会退化（训练误差反而变大）。残差块把输入恒等加到输出：`y = F(x) + x`。梯度可沿 shortcut 直接回传（高速通道），深层才训得动。\n**两种块**：基础块（两个 3×3）、瓶颈块（1×1 降维→3×3→1×1 升维，省参数）。\n**产出**：小 ResNet 在 CIFAR-10 上训练，达 90%+。',
 ],
 resources=[('d2l 第 7 章 ResNet','https://zh.d2l.ai/chapter_convolutional-modern/resnet.html'),('d2l 批量归一化','https://zh.d2l.ai/chapter_convolutional-modern/batch-norm.html'),('CIFAR-10 数据集','https://www.cs.toronto.edu/~kriz/cifar.html'),('ResNet 论文','https://arxiv.org/abs/1512.03385')],
 checklist=['CIFAR-10 + 数据增强跑通','残差块 `y=F(x)+x` 自己写成','正确插入 BN，能解释 train/eval 差异','CIFAR-10 测试集 **90%+**','消融：去掉残差/BN 看退化','画 loss/acc 曲线','bad case 回看记录'],
 pitfalls=['去掉残差后深层训练误差反而升 = 退化，不是过拟合','BN 忘了 model.eval() → 测试用 batch 统计，结果不稳','256 batch 太小 BN 统计噪声大，适当加大','CIFAR-10 图像小（32×32），别照搬 ImageNet 的大网络直接过拟合','卡住 >2h：d2l 第 7 章 + 论文图 2 退化曲线'],
 notes_body='''## 一句话总结
深层网络难训（退化）→ 残差连接给梯度开高速通道；BN 稳定每层分布 → 更大学习率、更快收敛。ResNet = 两者结合。

## 批量归一化（BN）
- 对 batch 内每个特征通道做标准化：减 batch 均值、除 batch 标准差，再乘可学的 γ、加可学的 β。
- **为什么有用**：每层输入分布稳定，梯度更平滑，可用更大学习率；对初始化不那么敏感。
- **train vs test**：训练用当前 batch 的均值/方差，同时用滑动平均累积 running 统计；测试用 running 统计（稳定）。所以必须 `model.train()` / `model.eval()` 正确切换。
- 位置：卷积 → BN → 激活（常见）。

## 残差连接（ResNet 核心）
- **问题**：网络堆到一定深度，训练误差反而上升（退化），不是过拟合（过拟合是测试误差升）。根因是深层优化难、梯度传不回来。
- **解法**：残差块 `y = F(x) + x`。F 是几层卷积，x 是恒等 shortcut 直接加回来。
- **为什么有效**：梯度对 x 求导时，shortcut 那条路导数是 1，梯度可无损直传回浅层（高速通道），深层训得动。
- **瓶颈块**：1×1 降维 → 3×3 → 1×1 升维，同样效果参数更少（因为 3×3 在低维上算）。

## 经典网络演进逻辑（记结论即可，不用每个手写）
AlexNet（ReLU+GPU）→ VGG（小核堆深、结构规整）→ ResNet（残差解决退化）。共同主题：更深 + 更规整 + 更好优化。

## 消融对照（本周最值钱的实验）
去掉残差、去掉 BN 各训一次：你会亲眼看到深层无残差退化、无 BN 收敛慢且对学习率敏感。动手看到 > 看书十遍。

## bad case 回看
容量够了以后，瓶颈从"模型太简单"变成"优化器训不动深网络"——残差/BN 是优化层面的工具。这跟 OCR 里"换更大 backbone 未必更好，要看能否训稳"是同一个道理。''',
 sections=[
  ('map','全局地图：从 CNN 到 ResNet', '<div class="figure">'+flow_svg([
    ('为什么不加层就够？','深层网络退化：训练误差反而升（非过拟合）','warn'),
    ('批量归一化 BN','标准化每层输入 → 分布稳定 → 可用大 lr、收敛快','accent'),
    ('残差连接 y=F(x)+x','shortcut 给梯度开高速通道 → 深层可训练','ok'),
    ('小 ResNet 上 CIFAR-10','残差块堆叠 + BN，冲 90%+','accent'),
    ('消融对照','去残差/去 BN → 亲眼看到退化与收敛变慢','warn'),
   ])+'<div class="cap">图 1 · P1-D 本周主线</div></div>'),
  ('bn','批量归一化：它到底稳了什么', concept_cards([
    ('BN 在做什么？','对每个 batch、每个通道做标准化（减均值除方差），再乘可学 γ、加可学 β。让每层输入分布稳定。'),
    ('为什么能用更大学习率？','分布稳定 → 梯度尺度稳定 → 不会因某层输入突然变大而梯度爆炸，所以可用更大 lr 加速。'),
    ('为什么必须 train/eval 切换？','训练用 batch 统计；测试要用累积的 running 统计（否则每张图结果依赖同批其他图，不稳定）。'),
    ('BN 放哪？','常见顺序：卷积/线性 → BN → 激活。'),
   ])),
  ('res','残差连接：退化与高速通道', concept_cards([
    ('什么是退化？（和过拟合区别）','退化 = 网络深了训练误差反而变大（连训练集都拟合不好），是优化问题；过拟合 = 训练误差低但测试误差高，是泛化问题。两者不同。'),
    ('残差块为什么写成 y=F(x)+x？','让网络只学"残差" F(x)=y−x，比直接学 y 容易；恒等映射只要 F=0，容易达到。'),
    ('梯度高速通道是什么？','反向时 ∂y/∂x 包含 shortcut 的 1，梯度可沿这条恒等路无损回传浅层，解决深层梯度难传。'),
    ('瓶颈块省在哪？','1×1 先降通道数，3×3 在低维算，再 1×1 升回——3×3 的计算量大头被压低。'),
   ])),
  ('quiz','自测题', quiz_html([
    ('1. 退化是过拟合吗？','不是。退化是训练误差升高（优化难），过拟合是测试误差升高（泛化差）。残差解决的是退化。'),
    ('2. BN 为什么 train/eval 行为不同？','train 用当前 batch 统计并累积 running；eval 用固定的 running 统计，保证单样本预测稳定。'),
    ('3. 残差块 y=F(x)+x 的梯度为什么好？','∂y/∂x 里有恒等项 1，梯度可沿 shortcut 直传，不需逐层乘小导数而消失。'),
    ('4. 瓶颈块为什么省参数？','1×1 降维后再做 3×3，3×3 作用在少通道上，参数与计算都下降。'),
   ])),
  ('next','通向 week-10', '<div class="note ok">本周会搭"好网络"。下周把评估做扎实：混淆矩阵、precision/recall、过拟合诊断（train/val gap）、更系统的增强——从"达标记"走向"会诊断"。</div>'),
 ],
 exercise='''"""
【导读】week-09 练习 · 模块 B-C（Day 2-4）· 核心练习：TODO 自己填
先修：week-08 b_ex_cnn.py｜后续：week-10 b_ex_eval.py
运行：python b_ex_resnet.py（week-09 目录；首次下载 CIFAR-10 到 data/）
观察：CIFAR-10 测试准确率 ≥90%；消融去掉残差/BN 看退化
"""
import torch, torch.nn as nn
from data_utils import get_cifar10, plot_curves

train_loader, test_loader = get_cifar10()

class ResidualBlock(nn.Module):
    def __init__(self, cin, cout, stride=1):
        super().__init__()
        # TODO 1: 主路径 F(x)：Conv3x3(cin,cout,stride) → BN → ReLU → Conv3x3 → BN
        self.conv1 = self.bn1 = self.relu = self.conv2 = self.bn2 = None
        # TODO 2: shortcut：stride!=1 或通道不等时用 1x1 卷积投影（含 BN）
        self.shortcut = None
    def forward(self, x):
        # TODO 3: y = F(x) + shortcut(x)，最后过 ReLU
        raise NotImplementedError

class SmallResNet(nn.Module):
    def __init__(self):
        super().__init__()
        # TODO 4: stem Conv(3→16) + BN + ReLU，接若干 ResidualBlock，全局池化 + FC(→10)
        raise NotImplementedError
    def forward(self, x):
        raise NotImplementedError

if __name__ == '__main__':
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    model = SmallResNet().to(device)
    loss_fn = nn.CrossEntropyLoss()
    opt = torch.optim.SGD(model.parameters(), lr=0.1, weight_decay=1e-4)
    # TODO 5: 训练循环（同 week-06），20 epoch，画曲线，测 test acc ≥90%
    # TODO 6（选做）: 去掉 shortcut / BN 各训一次，对比退化与收敛
    raise NotImplementedError
''',
)

WEEKS[10] = dict(
 num=10, stage='P1-D · 图像分类实战（下）', title='数据增强与严谨评估',
 sub='模型会搭了，还要会"诊断"：混淆矩阵告诉你哪些类易混，P/R 告诉你类别是否均衡，train/val gap 告诉你是过拟合还是欠拟合。',
 prereq='第 9 周（会搭 ResNet、懂 BN 与残差）',
 milestone='能独立看混淆矩阵/P-R 诊断模型，数据增强后泛化提升',
 position='P1-D 的下半场从"训出来"转向"看明白"。一个 accuracy 数字不够——你要能从混淆矩阵、P/R 曲线、train/val gap 里读出模型哪里不行，再对症下药（增强/正则/调阈值）。',
 badcase='你的 OCR bad case 里，某类字符总被认成另一类（如 8↔B）？混淆矩阵正是把这种"类间混淆"显式画出来的工具——分类阶段的诊断能力直接迁移到 P4 的识别错误归因。',
 goal='做数据增强、算混淆矩阵与 P/R、看过拟合 gap，形成"诊断→改进"闭环。',
 order_table='| 1 | `a_augment_viz.py` | 模块 A · Day 1 | 脚手架：增强效果可视化 |\n| 2 | `b_ex_eval.py` | 模块 B-C · Day 2-4 | 练习：TODO 混淆矩阵 + P/R + 诊断 |\n| — | `data_utils.py` | 共享 | 脚手架：数据/画图 |',
 days=[('Day 1','1.5h','系统的数据增强： flips/crop/color jitter，看增强后图'),('Day 2','1.5h','混淆矩阵：怎么读、哪类易混'),('Day 3','1.5h','precision/recall/F1：类别不均衡时 acc 的陷阱'),('Day 4','1.5h','train/val gap 诊断过拟合/欠拟合 + 早停'),('Day 5','1h','综合改进并重训，对比改进前后'),('周末','4-6h','诊断报告 + bad case 回看')],
 mods_md=[
  '### 模块 A · 数据增强（Day 1）\n**概念**：随机翻转/裁剪/旋转/颜色扰动，扩大数据多样性 = 免费正则。`torchvision.transforms` 或 `albumentations`。\n**注意**：增强只用于 train，测试集不增强；增强要符合任务语义（数字 6↔9 翻转会变标签，不能乱翻）。\n**产出**：增强前后对比图。',
  '### 模块 B · 混淆矩阵（Day 2）\n**概念**：行=真实类、列=预测类，对角线=判对，非对角=混淆。一眼看出哪两类最常混。\n**产出**：CIFAR-10 混淆矩阵热力图，指出最易混的两类。',
  '### 模块 C · P/R/F1 与过拟合诊断（Day 3-4）\n**概念**：precision（ predicted 里多少对）、recall（真实里多少被找到）、F1 平衡两者。类别不均衡时单看 acc 会骗人。train/val gap 大 = 过拟合，两者都低 = 欠拟合。\n**产出**：每类 P/R/F1 表 + gap 判断 + 早停。',
 ],
 resources=[('d2l 数据增强','https://zh.d2l.ai/chapter_computer-vision/augmentation.html'),('torchvision transforms','https://pytorch.org/vision/stable/transforms.html'),('sklearn 分类报告','https://scikit-learn.org/stable/modules/generated/sklearn.metrics.classification_report.html'),('albumentations','https://albumentations.ai/')],
 checklist=['系统数据增强并可视化','混淆矩阵热力图，指出易混类','算每类 P/R/F1','train/val gap 判断过拟合/欠拟合','改进前后对比','bad case 回看记录'],
 pitfalls=['数字/字符任务别乱用水平翻转（6↔9）','测试集绝不能做随机增强','类别不均衡时 acc 高不代表好，看 P/R','混淆矩阵归一化后更易读（按行）','gap 大先加数据/正则，别急着加深网络'],
 notes_body='''## 一句话总结
accuracy 只是一个数；混淆矩阵看"谁混谁"、P/R 看"类别均衡否"、train/val gap 看"过拟合还是欠拟合"。诊断清楚再改。

## 混淆矩阵
- 行 = 真实类，列 = 预测类。对角线判对，非对角是混淆。
- 按行归一化后看每类被错判成什么，最容易混的两类一眼可见。

## Precision / Recall / F1
- Precision = TP/(TP+FP)：我判为正的里面有多少真对（误报少）。
- Recall = TP/(TP+FN)：真实为正的里面我找到多少（漏报少）。
- F1 = 两者调和平均。类别不均衡时，acc 会被大类主导，必须看每类 P/R。

## train/val gap 诊断
- train 高 val 低、gap 大 → 过拟合：加数据/增强/正则/早停。
- train 低 val 也低 → 欠拟合：加大模型/训更久/调 lr。
- 两者都高且接近 → 健康。

## 数据增强
- 随机翻转/裁剪/颜色扰动扩大数据多样性 = 免费正则，抗过拟合。
- **只增 train 不增 test**；增强要符合语义（数字别乱翻转）。

## bad case 回看
特定两类总混 → 看混淆矩阵确认是不是系统性混淆 → 可能是数据里这类样本少/相似度高。这直接迁移到 P4 识别错误归因。''',
 sections=[
  ('map','诊断闭环', '<div class="figure">'+flow_svg([
    ('先训一个基线模型','ResNet 上 CIFAR-10','plain'),
    ('看混淆矩阵','谁和谁最常混？','accent'),
    ('看 P/R/F1','是不是被大类主导？','warn'),
    ('看 train/val gap','过拟合 / 欠拟合？','ok'),
    ('对症改进','增强/正则/早停 → 重训对比','accent'),
   ])+'<div class="cap">图 1 · 诊断→改进闭环</div></div>'),
  ('cm','混淆矩阵：谁混谁', concept_cards([
    ('怎么读混淆矩阵？','行=真实类，列=预测类。对角线是判对的；非对角 (i,j) 表示真实 i 被判成 j 的次数。'),
    ('为什么要按行归一化？','各类样本数不同，计数不可比。按行归一化后每行和=1，看每类被错判的比例更清楚。'),
    ('它和 accuracy 有什么不同？','accuracy 把错误压成一个数；混淆矩阵保留"错成哪一类"的结构信息，能定位系统性的类间混淆。'),
   ])),
  ('pr','P/R/F1 与过拟合诊断', concept_cards([
    ('Precision 和 Recall 的区别？','Precision：我判为正的里面多少真对（管误报）；Recall：真实为正的里面我找到多少（管漏报）。'),
    ('为什么类别不均衡要看 F1？','大类会主导 accuracy。少数类可能 recall 极低但 acc 看起来还行，F1 能暴露它。'),
    ('train/val gap 怎么判断？','gap 大=过拟合（加数据/正则/早停）；两者都低=欠拟合（加大模型/训久/调 lr）。'),
    ('早停在哪停？','val loss 最低点。别用 test 决定停在哪。'),
   ])),
  ('quiz','自测题', quiz_html([
    ('1. 混淆矩阵对角线和非对角各是什么？','对角线判对，非对角是真实类被误判成另一类。'),
    ('2. 数字识别能随便用水平翻转增强吗？','不能。6 翻转会变成 9，标签变了，增强必须保持语义。'),
    ('3. train 98% / val 80% 是什么问题？怎么治？','过拟合（gap 大）。加数据增强、正则、dropout、早停。'),
    ('4. 某类 recall 很低说明什么？','该类很多真实样本没被找到（漏报多），可能在混淆矩阵里被判成了某个相似类。'),
   ])),
  ('next','通向 week-11', '<div class="note ok">P1-D 你会诊断模型了。P1-E 进入迁移学习：用别人在大数据上训好的模型，少量数据就能适配你的任务——这正是"预训练/微调为何对域数据有用"的答案。</div>'),
 ],
 exercise='''"""
【导读】week-10 练习 · 模块 B-C（Day 2-4）· 核心练习：TODO 自己填
先修：week-09 b_ex_resnet.py｜后续：week-11 b_ex_transfer.py
运行：python b_ex_eval.py
观察：混淆矩阵热力图、每类 P/R/F1、train/val gap 判断
"""
import numpy as np, torch
from sklearn.metrics import confusion_matrix, classification_report

def predict_all(model, loader, device):
    model.eval(); ys=[]; ps=[]
    with torch.no_grad():
        for xb,yb in loader:
            # TODO 1: 前向拿 logits，argmax 得预测，收集 y 和 pred
            raise NotImplementedError
    return np.array(ys), np.array(ps)

def diagnose(y_true, y_pred, classes, train_hist, val_hist):
    # TODO 2: 算混淆矩阵并找最易混的一对（非对角最大）
    cm = confusion_matrix(y_true, y_pred)
    print(classification_report(y_true, y_pred, target_names=classes))
    # TODO 3: 打印每类 P/R/F1 最低的类
    # TODO 4: 看 train_hist/val_hist 末段 gap，判断过拟合/欠拟合/健康
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 5: 加载 week-09 训好的模型（或快速训一个），跑 predict_all → diagnose
    raise NotImplementedError
''',
)

WEEKS[11] = dict(
 num=11, stage='P1-E · 迁移学习（上）', title='预训练模型与微调原理',
 sub='站在巨人肩上：torchvision 预训练模型在 ImageNet 上学到的特征，迁移到你的小数据集上，少量数据也能出好结果。',
 prereq='第 10 周（会诊断模型、懂过拟合）',
 milestone='用预训练 ResNet 做特征提取，讲清冻结/解冻与微调的区别',
 position='P1 前面都从零训。迁移学习换思路：别人在百万张图上学到的"边缘→纹理→物体"特征大概率通用，拿来当你任务的起点，只需少量数据微调最后几层。这是真实项目里最常用的提分手段。',
 badcase='这正回答了反复出现的疑问：为什么预训练/正则对域数据有用？因为底层特征（边缘、纹理）通用，你只需让高层适配你的域——比从零训省数据、更稳。',
 goal='加载 torchvision 预训练 ResNet，分别做"特征提取"和"微调"，对比效果。',
 order_table='| 1 | `a_pretrained_probe.py` | 模块 A · Day 1 | 脚手架：加载预训练模型、看结构 |\n| 2 | `b_ex_transfer.py` | 模块 B-C · Day 2-4 | 练习：TODO 冻结/换头/微调 |\n| — | `data_utils.py` | 共享 | 脚手架：小数据集/画图 |',
 days=[('Day 1','1.5h','加载预训练 ResNet，看 layers 与 classifier'),('Day 2','1.5h','特征提取：冻结 backbone，只训新分类头'),('Day 3','1.5h','微调：解冻部分层，小学习率训练'),('Day 4','1.5h','对比从零训练 / 特征提取 / 微调'),('Day 5','1h','可视化：特征 vs 微调生效在哪'),('周末','4-6h','真实小数据集任务 + bad case 回看')],
 mods_md=[
  '### 模块 A · 预训练模型是什么（Day 1）\n**概念**：`torchvision.models.resnet18(weights=...)` 下载在 ImageNet（120 万图/1000 类）上训好的权重。底层卷积核已经是边缘/纹理检测器，通用性强。\n**产出**：加载成功，打印模型结构和参数量。',
  '### 模块 B · 特征提取（Day 2）\n**做法**：冻结所有 backbone 参数（`requires_grad=False`），只把最后 FC 换成你类别数的新头，只训这个头。\n**适用**：数据少、和 ImageNet 相似。快、不易过拟合。\n**产出**：新头训练，测试准确率。',
  '### 模块 C · 微调 Fine-tune（Day 3-4）\n**做法**：先特征提取热身，再解冻后面几层（或全部），用**更小学习率**（如 1e-4）端到端训练。\n**为什么小 lr**：预训练权重已经不错，大 lr 会破坏它。\n**产出**：微调后准确率通常高于纯特征提取。',
 ],
 resources=[('torchvision 预训练模型','https://pytorch.org/vision/stable/models.html'),('迁移学习官方教程','https://pytorch.org/tutorials/beginner/transfer_learning_tutorial.html'),('d2l 微调','https://zh.d2l.ai/chapter_convolutional-modern/fine-tuning.html')],
 checklist=['加载预训练 ResNet 成功','特征提取：冻结 backbone 只训头','微调：解冻+小 lr','对比从零/特征/微调三者','能讲清何时用哪种','bad case 回看'],
 pitfalls=['换了分类头忘记改输出类别数','微调用大 lr 破坏预训练权重（要小 10-100 倍）','冻结层忘了 requires_grad=False，白训','输入预处理要和预训练时一致（归一化均值方差、尺寸）','数据太少时全量微调会过拟合，先只训头'],
 notes_body='''## 一句话总结
预训练模型把通用底层特征"免费"给你。数据少 → 特征提取（冻结 backbone 只训头）；数据多/域差异大 → 微调（解冻、小 lr 端到端）。

## 两种用法
- **特征提取**：冻结 backbone（requires_grad=False），换分类头，只训头。快、抗过拟合，适数据少。
- **微调**：先特征热身，再解冻后几层或全部，用小 lr 端到端训。效果更好但需更多数据、更小心过拟合。

## 为什么微调用更小学习率
预训练权重已在好位置，只需小幅调整适配新任务。大 lr 会把学到的通用特征冲掉，反而变差。通常比从零训练小 10-100 倍。

## 关键细节
- 分类头输出数 = 你的类别数（ImageNet 是 1000，你的任务可能 10）。
- 输入预处理要和预训练一致（归一化 mean/std、resize 到模型要求尺寸）。
- 冻结务必 `requires_grad=False` 且优化器只传需训练的参数。

## 三种方式对比（经验）
从零训：需大量数据；特征提取：数据少、快速基线；微调：数据中等、效果最好。

## bad case 回看
底层特征通用 → 你的域数据只需让高层适配。这解释"为什么预训练对域数据有用"，也预告 P5 用业务数据微调 PaddleOCR。''',
 sections=[
  ('map','迁移学习光谱', '<div class="figure">'+flow_svg([
    ('预训练模型（ImageNet 1000类）','底层特征通用：边缘/纹理/形状','plain'),
    ('特征提取','冻结 backbone，只训新头 → 快、抗过拟合','accent'),
    ('微调 Fine-tune','解冻后层 + 小 lr 端到端 → 效果更好','ok'),
    ('从零训练','需大量数据，这里是基线对照','warn'),
    ('对比三者','按数据量和域差异选方法','accent'),
   ])+'<div class="cap">图 1 · 从冻结到微调的光谱</div></div>'),
  ('why','冻结 / 解冻 / 小 lr', concept_cards([
    ('为什么底层特征通用？','边缘、纹理、颜色斑块这些低层模式在自然图像里普遍存在，ImageNet 学到的检测器可直接复用；只有高层语义（类别）需要为新任务调整。'),
    ('特征提取适合什么场景？','数据少、任务和 ImageNet 相似。冻结 backbone 当固定特征提取器，只训线性头，几乎不会过拟合。'),
    ('微调为什么学习率要小？','预训练权重已在较优点，只需小幅适配。大 lr 会破坏通用特征，导致灾难性遗忘。通常小 10-100 倍。'),
    ('什么时候全量微调？','数据较多、域和 ImageNet 差异大时。先从特征提取热身，再解冻，避免一开始乱更新。'),
   ])),
  ('quiz','自测题', quiz_html([
    ('1. 特征提取和微调的区别？','前者冻结 backbone 只训头；后者解冻部分/全部层用小 lr 端到端训。'),
    ('2. 为什么微调 lr 要小？','预训练权重已好，只需小幅适配；大 lr 破坏通用特征。'),
    ('3. 数据很少该用哪种？','先特征提取（冻结 backbone 只训头），最抗过拟合。'),
    ('4. 换分类头要注意什么？','输出维度改成你的类别数；输入预处理要和预训练一致。'),
   ])),
  ('next','通向 week-12', '<div class="note ok">下周做迁移学习实战 + **P1 总验收**：独立完成一个真实分类任务微调，并对照 P1 通关标准自查——能不依赖教程搭完整 pipeline 并讲清每一步，才算 P1 毕业。</div>'),
 ],
 exercise='''"""
【导读】week-11 练习 · 模块 B-C（Day 2-4）· 核心练习：TODO 自己填
先修：week-10 b_ex_eval.py｜后续：week-12 b_ex_transfer_project.py
运行：python b_ex_transfer.py
观察：特征提取 / 微调两种模式的准确率对比
"""
import torch, torch.nn as nn
from torchvision import models
from data_utils import get_small_dataset

def build_feature_extractor(num_classes):
    # TODO 1: 加载预训练 resnet18(weights=DEFAULT)，冻结所有参数
    model = None
    # TODO 2: 把 fc 换成 num_classes 的新 Linear
    return model

def build_finetune(num_classes, unfreeze_last_block=True):
    model = models.resnet18(weights=models.ResNet18_Weights.DEFAULT)
    # TODO 3: 先冻结全部，再解冻 layer4（最后一块）
    # TODO 4: 换 fc，且优化器只传 requires_grad=True 的参数
    return model

if __name__ == '__main__':
    train_ld, test_ld, n_cls = get_small_dataset()
    device='cuda' if torch.cuda.is_available() else 'cpu'
    # TODO 5: 分别用特征提取 / 微调训练，对比准确率
    #   微调 lr 用 1e-4 量级（比从零小 10-100 倍）
    raise NotImplementedError
''',
)

WEEKS[12] = dict(
 num=12, stage='P1-E · 迁移学习实战 + P1 通关', title='迁移学习实战与 P1 总验收',
 sub='把 P1 全部本领合成一个项目：数据加载→模型→训练→评估→可视化→保存，用迁移学习做一个真实分类任务，并逐条对照 P1 通关标准。',
 prereq='第 11 周（懂预训练/微调原理）',
 milestone='独立完成微调项目 + P1 通关验收全部达标',
 position='这是 P1 的收官周。前面十周从 numpy 手写神经网络走到迁移学习，本周用一个真实分类任务把整条 pipeline 串起来，并诚实对照通关标准自查——达到才进 P2。',
 badcase='把 bad case 库翻出来：现在你能用混淆矩阵 + 特征图 + 微调视角，系统说明每个失败样本"是数据问题、特征问题还是后处理问题"吗？这是从"会用"走向"会诊"的标志。',
 goal='独立微调一个预训练模型做真实分类，走完整 pipeline，通过 P1 通关验收。',
 order_table='| 1 | `a_checkpoint.py` | 模块 A · Day 1 | 脚手架：P1 通关自检表 |\n| 2 | `b_ex_transfer_project.py` | 模块 B-C · Day 2-周末 | 练习：完整迁移学习项目 |\n| — | `data_utils.py` | 共享 | 脚手架：数据/画图/保存 |',
 days=[('Day 1','1.5h','选一个真实小数据集（猫狗/植物/Kaggle 入门），跑通数据'),('Day 2','1.5h','搭迁移学习模型（特征提取→微调）'),('Day 3','1.5h','完整训练 + val 早停 + 最佳模型保存'),('Day 4','1.5h','混淆矩阵/P-R 诊断 + 可视化'),('Day 5','1h','整理项目 README，记录每个技术选择'),('周末','4-6h','对照 P1 通关标准逐条验收 + bad case 归因')],
 mods_md=[
  '### 模块 A · P1 通关标准（Day 1）\n**标准**：不依赖逐步教程，独立搭出 PyTorch pipeline（数据加载→模型→训练→评估→可视化→保存），并口头解释每一步。达不到再花 1-2 周补。\n**产出**：填 `a_checkpoint.py` 的自检表，标出薄弱项。',
  '### 模块 B · 完整迁移学习项目（Day 2-4）\n把前面所有组件串起来：数据（增强+拆分）→ 预训练模型（微调）→ 训练（早停+保存最佳）→ 评估（混淆矩阵+P/R）→ 可视化（曲线）→ 保存（state_dict）。\n**产出**：一个能跑通、有报告的真实分类项目。',
  '### 模块 C · 项目整理与验收（Day 5-周末）\n写 README：任务、数据、方法、每个技术选择的理由、结果、失败分析。这是 OCR 计划"命根子"（能讲清每个技术选择的完整项目）的第一次演练。\n**产出**：GitHub 风格项目 + 验收表全勾。',
 ],
 resources=[('d2l 微调','https://zh.d2l.ai/chapter_convolutional-modern/fine-tuning.html'),('torchvision 迁移学习教程','https://pytorch.org/tutorials/beginner/transfer_learning_tutorial.html'),('Kaggle 入门赛','https://www.kaggle.com/competitions')],
 checklist=['选定真实数据集并跑通','迁移学习模型（特征+微调）','完整 pipeline：加载/模型/训练/评估/可视化/保存','混淆矩阵 + P/R 诊断','项目 README 写清每个技术选择','P1 通关自检表全勾','bad case 系统归因'],
 pitfalls=['别只调包：每个组件都要能讲清为什么','test 只最后看一次','项目 README 的"为什么"比"做了什么"更重要','自检有薄弱项就补，别带着洞进 P2','卡住 >2h：回看对应周的 notes 而非硬耗'],
 notes_body='''## P1 通关标准（原文）
能不依赖逐步教程，独立搭出一个 PyTorch 训练 pipeline（数据加载→模型→训练→评估→可视化→保存），并口头解释每一步。达到才进 P2；达不到再花 1-2 周补。

## P1 全程回顾（你现在拥有的能力）
week-03/04：numpy 手写线性回归/softmax/两层网络，真懂前向反向 → week-05/06：PyTorch 自动化 + 完整 pipeline + 正则 → week-07/08：CNN 原理 + LeNet → week-09/10：ResNet/BN + 诊断 → week-11/12：迁移学习 + 项目。

一句话：从"只会 sklearn 表格 ML"到"能独立训深度模型并诊断"。

## 完整 pipeline 清单（闭卷能列出来算过关）
1. 数据：加载、拆分 train/val/test、增强、ToTensor/归一化
2. 模型：选架构（CNN/ResNet/预训练）、改输出头、BN/dropout
3. 训练：loss、优化器、lr 调度、早停、最佳模型保存
4. 评估：accuracy、混淆矩阵、P/R/F1、train/val gap
5. 可视化：loss/acc 曲线、特征图/卷积核
6. 保存：state_dict + 完整配置

## 诚实自查
每个环节问自己"不看教程我能写出来、讲清为什么吗"。有洞就回对应周补——P1 是地基，虚了后面 P2/P4 到处卡。

## bad case 系统归因（P1 收官练习）
对 bad case 库里每个样本判断：数据问题（少/噪声/未增强）？特征问题（模型容量/浅层丢信息）？优化问题（退化/过拟合）？后处理问题？——这套归因框架直接带到 P4。''',
 sections=[
  ('map','P1 全程路线回顾', '<div class="figure">'+flow_svg([
    ('week-03/04 · numpy 手写','线性回归→softmax→两层网络，真懂反向传播','plain'),
    ('week-05/06 · PyTorch','autograd/nn.Module + 完整 pipeline + 正则','accent'),
    ('week-07/08 · CNN','卷积原理 → LeNet，空间结构 + 权值共享','ok'),
    ('week-09/10 · 实战','ResNet/BN + 混淆矩阵诊断','warn'),
    ('week-11/12 · 迁移学习','预训练微调 → 真实项目 → P1 验收','accent'),
   ])+'<div class="cap">图 1 · P1 十周回顾</div></div>'),
  ('gate','P1 通关自检', concept_cards([
    ('通关标准是什么？','不依赖逐步教程，独立搭出完整 pipeline（加载/模型/训练/评估/可视化/保存）并口头解释每一步。'),
    ('怎么算"每一步"都懂？','闭卷列出 6 大环节，对每个组件说出"是什么+为什么这么选+换一种会怎样"。'),
    ('有薄弱项怎么办？','回对应周补，别带着洞进 P2。地基虚了后面处处卡。'),
    ('项目 README 写什么？','任务、数据、方法、每个技术选择的理由、结果、失败分析。理由比流水账重要。'),
   ])),
  ('attr','bad case 系统归因框架', concept_cards([
    ('数据问题','样本少、噪声大、未增强、未归一化 → 补数据/增强/预处理。'),
    ('特征问题','模型容量不足或浅层丢信息 → 换架构/用预训练/看特征图。'),
    ('优化问题','退化、过拟合、lr 不当 → 残差/正则/早停/调 lr。'),
    ('后处理问题','阈值、NMS、解码策略 → 这部分 P4 会深入。'),
   ])),
  ('quiz','P1 结业自测', quiz_html([
    ('1. 闭卷列出完整 pipeline 六大环节。','数据加载、模型、训练、评估、可视化、保存。'),
    ('2. 迁移学习什么时候用特征提取、什么时候微调？','数据少用特征提取；数据多/域差异大用微调（先热身再解冻）。'),
    ('3. 一个样本总被认成某类，怎么系统归因？','看混淆矩阵确认→查该类数据量/相似度→看特征图→查是否过拟合→最后看后处理。'),
    ('4. P1 没达标能进 P2 吗？','不建议。应再花 1-2 周补薄弱项，地基虚了 P2/P4 会处处卡。'),
   ])),
  ('next','通向 week-13（P2 检测）', '<div class="note ok">P1 毕业！P2 进入通用 CV：目标检测（bbox/anchor/IoU/NMS/mAP、YOLO）与图像分割（U-Net）。文字检测是目标检测的特例、DBNet 是分割的特例——每一步都在为 OCR 铺路。</div>'),
 ],
 exercise='''"""
【导读】week-12 练习 · 模块 B-C（Day 2-周末）· P1 毕业项目 · TODO 自己填
先修：week-11 b_ex_transfer.py｜后续：week-13 P2 目标检测
运行：python b_ex_transfer_project.py
观察：完整 pipeline 跑通 + 项目 README + P1 验收表全勾
"""
import torch, torch.nn as nn
from data_utils import get_dataset, split_loaders, plot_curves, save_best, load_best

class Pipeline:
    def __init__(self, model, loss_fn, opt, device):
        self.model, self.loss_fn, self.opt, self.device = model, loss_fn, opt, device
    # TODO 1: train_one_epoch（train 模式，累计 loss/acc）
    def train_one_epoch(self, loader): raise NotImplementedError
    # TODO 2: evaluate（eval 模式 no_grad，返回 loss/acc）
    @torch.no_grad()
    def evaluate(self, loader): raise NotImplementedError

if __name__ == '__main__':
    # TODO 3: 数据（加载→拆分→增强→loaders）
    # TODO 4: 模型（预训练 + 换头）
    # TODO 5: 训练（早停 + 保存最佳）
    # TODO 6: 评估（混淆矩阵 + P/R）
    # TODO 7: 可视化曲线 + 写项目 README（每个技术选择写理由）
    raise NotImplementedError
''',
)
