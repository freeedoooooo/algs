# -*- coding: utf-8 -*-
"""week 19-22 · P3 序列建模 + Transformer"""
from common import flow_svg, concept_cards, quiz_html, steps_html

WEEKS={}

WEEKS[19]=dict(
 num=19, stage='P3 · 序列建模（上）', title='RNN 与序列直觉',
 sub='为什么需要序列建模：文字是有序的（"cat"≠"tac"）。RNN 用隐藏状态携带历史信息，逐个时间步处理。',
 prereq='P2 完成（懂 CNN/检测/分割）',
 milestone='讲清 RNN 如何处理的序列、梯度消失是什么',
 position='P3 是完整版 OCR 区别于"载具版"的关键章——识别离不开序列建模。文字、语音都是有序数据，全连接/CNN 假设输入固定、无顺序，处理不了变长序列。',
 badcase='你的 OCR 识别错字里，有没有"顺序错"（字对但次序乱）？序列建模正是保证输出顺序正确的机制——CNN 只看空间，不管先后。',
 goal='理解 RNN 的隐藏状态与时间步，跑通 PyTorch RNN 教程，理解梯度消失。',
 order_table='| 1 | `a_rnn_viz.py` | 模块 A · Day 1 | 脚手架：序列数据/时间步可视化 |\n| 2 | `b_ex_rnn.py` | 模块 B · Day 2-周末 | 练习：TODO 手写/调用 RNN |\n| — | `data_utils.py` | 共享 | 脚手架：序列数据 |',
 days=[('Day 1','1.5h','序列数据长啥样；为什么 CNN/MLP 不够'),('Day 2','1.5h','RNN 隐藏状态 + 时间步展开'),('Day 3','1.5h','手写简单 RNN 前向'),('Day 4','1.5h','梯度消失：为什么长序列训不动'),('Day 5','1h','PyTorch nn.RNN 跑通'),('周末','4-6h','序列分类/生成小实验 + bad case 回看')],
 mods_md=[
  '### 模块 A · 为什么需要序列（Day 1）\n**概念**：序列数据的元素有顺序、长度可变（一句话、一段文字）。MLP/CNN 输入固定、无顺序概念。RNN 逐个时间步处理，隐藏状态 h_t 携带"到目前为止的信息"。\n**产出**：看懂序列 batch 的 shape `(batch, seq_len, feature)`。',
  '### 模块 B · RNN 前向与梯度消失（Day 2-4）\n**概念**：`h_t = tanh(W_x x_t + W_h h_{t-1} + b)`，隐藏状态是"记忆"。反向传播沿时间展开，长序列里梯度连乘小手矩阵 → 梯度消失，记不住远期信息。\n**产出**：手写 RNN 前向，观察长序列梯度消失。',
 ],
 resources=[('PyTorch RNN 教程','https://pytorch.org/tutorials/beginner/nn_tutorial.html'),('3B1B/PyTorch 序列','https://pytorch.org/tutorials/intermediate/seq2seq_translation_tutorial.html'),('d2l 循环神经网络','https://zh.d2l.ai/chapter_recurrent-neural-networks/index.html')],
 checklist=['序列数据 shape 清楚','RNN 隐藏状态/时间步讲得出','手写 RNN 前向','梯度消失原因说得出','nn.RNN 跑通','bad case 回看（顺序错）'],
 pitfalls=['RNN 输入 shape 是 (seq,batch,feature) 或 (batch,seq,feature)，注意 batch_first','隐藏状态初始化常被忽略','长序列梯度消失是 RNN  inherent 缺陷，LSTM 解决','别把"序列长度"当 batch 维','输出是每步一个还是最后一个，看任务'],
 notes_body='''## 一句话总结
序列有顺序、长度可变，CNN/MLP 处理不了。RNN 用隐藏状态 h_t 携带历史，逐时间步处理；但长序列会梯度消失。

## 为什么需要序列建模
"cat" ≠ "tac"：同样字符、不同顺序、不同含义。文字识别要输出有序字符串，必须用能处理顺序的模型。

## RNN 机制
- 逐步处理：第 t 步读 x_t，结合上一步隐藏状态 h_{t-1}，算出 h_t。
- `h_t = tanh(W_x·x_t + W_h·h_{t-1} + b)`；h_t 是"到目前的记忆"。
- 参数 W_x/W_h 在所有时间步共享（类似 CNN 权值共享）。
- 输出：每步一个 y_t，或只看最后 h_T（看任务）。

## 梯度消失
- 反向沿时间展开（BPTT），梯度要连乘很多次 W_h。
- 若 W_h 的谱半径<1，梯度指数衰减 → 远处时间步的梯度几乎为 0 → 记不住长期依赖。
- LSTM/GRU 用门控机制解决（week-20）。

## 与 OCR 的关系
CRNN = CNN（提特征）+ RNN（序列建模）+ CTC（对齐）。RNN 这段负责"按顺序理解特征序列"。

## bad case 回看
识别结果字对但顺序乱 → 模型没建模好顺序 → 序列建模的职责。CNN 特征图本身不含顺序保证。''',
 sections=[
  ('map','序列建模动机', '<div class="figure">'+flow_svg([
    ('序列数据：有顺序、变长','"cat"≠"tac"，文字/语音都是','plain'),
    ('CNN/MLP 不够','输入固定、无顺序概念','warn'),
    ('RNN：隐藏状态 h_t','逐步读 x_t，携带历史记忆','accent'),
    ('BPTT 梯度消失','长序列记不住远期 → 需 LSTM','warn'),
    ('CRNN 的 RNN 段','CNN 特征 → RNN 序列理解 → CTC','ok'),
   ])+'<div class="cap">图 1 · 序列建模的来龙去脉</div></div>'),
  ('rnn','RNN 机制要点', concept_cards([
    ('隐藏状态是什么？','h_t 汇总了"到目前为止看到的所有信息"，是网络的记忆。下一步用它 + 新输入算新状态。'),
    ('RNN 和 CNN 的共享有什么类似？','RNN 的 W_x/W_h 在所有时间步共享，就像 CNN 的核在全图共享——参数不随时间步/位置增长。'),
    ('梯度消失为什么会发生在 RNN？','BPTT 反向要连乘多次 W_h；若其特征值<1，梯度指数衰减，远处时间步学不到。'),
    ('RNN 输出怎么看？','每步一个输出（序列标注）或只看最后状态（分类）。OCR 识别通常每步一个字符分布。'),
   ])),
  ('quiz','自测题', quiz_html([
    ('1. 为什么 "cat"≠"tac" 说明需要序列模型？','顺序不同含义不同，MLP/CNN 不建模顺序，RNN 逐步处理保序。'),
    ('2. RNN 隐藏状态的作用？','携带历史信息（记忆），让当前步能利用之前所有步的信息。'),
    ('3. 梯度消失在 RNN 里怎么产生？','BPTT 连乘时间转移矩阵，特征值<1 时梯度指数衰减。'),
    ('4. CRNN 里 RNN 负责什么？','对 CNN 提取的特征序列做序列建模，理解字符先后关系。'),
   ])),
  ('next','通向 week-20', '<div class="note ok">RNN 有梯度消失的硬伤。下周学 LSTM：用"门控"机制（遗忘门/输入门/输出门）控制信息的存与忘，解决长期依赖问题。</div>'),
 ],
 exercise='''"""
【导读】week-19 练习 · 模块 B（Day 2-周末）· 核心练习：TODO 自己填
先修：week-18 P2 项目｜后续：week-20 b_ex_lstm.py
运行：python b_ex_rnn.py
观察：手写 RNN 前向与 nn.RNN 输出对齐
"""
import torch, torch.nn as nn, numpy as np

def rnn_step(x_t, h_prev, Wx, Wh, b):
    # TODO 1: h_t = tanh(x_t@Wx + h_prev@Wh + b)
    raise NotImplementedError

def rnn_forward_seq(X, h0, Wx, Wh, b):
    """X: (seq_len, input_dim) → H: (seq_len, hidden_dim)"""
    # TODO 2: 逐个时间步调用 rnn_step，收集所有 h_t
    raise NotImplementedError

class SimpleRNN(nn.Module):
    def __init__(self, in_dim, hid_dim, out_dim):
        super().__init__()
        # TODO 3: 用 nn.RNN + 输出层
        raise NotImplementedError
    def forward(self, x):
        raise NotImplementedError

if __name__ == '__main__':
    # TODO 4: 验证手写 rnn_forward_seq 与 nn.RNN 在同样权重下输出一致
    # TODO 5: 长序列实验，观察梯度范数随步数衰减（梯度消失）
    raise NotImplementedError
''',
)

WEEKS[20]=dict(
 num=20, stage='P3 · 序列建模（中）', title='LSTM 与门控机制',
 sub='LSTM 用三个门（遗忘/输入/输出）控制信息的存与忘，让网络能记住长期依赖——文字识别序列建模的主力。',
 prereq='第 19 周（懂 RNN 与梯度消失）',
 milestone='讲清 LSTM 三个门的直觉，跑通 PyTorch LSTM',
 position='LSTM 门控公式多，但计划明确：不需手推，理解"门"的直觉即可。你要能说清三个门各自管什么、为什么能缓解梯度消失。',
 badcase='长文本行识别里，行首的字影响行尾的判断吗？LSTM 的长期记忆让模型能利用远距离上下文——这正是长文本行识别需要的。',
 goal='理解 LSTM 门控直觉，用 nn.LSTM 跑通序列任务，对比 RNN。',
 order_table='| 1 | `a_lstm_gate_viz.py` | 模块 A · Day 1 | 脚手架：门控开关演示 |\n| 2 | `b_ex_lstm.py` | 模块 B · Day 2-周末 | 练习：TODO LSTM 前向/调用 |\n| — | `data_utils.py` | 共享 | 脚手架：序列数据 |',
 days=[('Day 1','1.5h','LSTM 要解决的问题：长期依赖'),('Day 2','1.5h','三个门的直觉（遗忘/输入/输出）'),('Day 3','1.5h','记忆细胞 C_t：信息的高速路'),('Day 4','1.5h','nn.LSTM 跑通序列分类'),('Day 5','1h','RNN vs LSTM 长序列对比'),('周末','4-6h','门控消融观察 + bad case 回看')],
 mods_md=[
  '### 模块 A · 长期依赖问题（Day 1）\n**概念**：RNN 梯度消失 → 记不住远处的字。LSTM 加一条"记忆高速路"C_t，让信息能长距离流动。\n**产出**：理解为什么需要门控。',
  '### 模块 B · 三个门（Day 2-4）\n**概念**：遗忘门决定旧记忆留多少；输入门决定新信息存多少；输出门决定当前输出暴露多少记忆。每个门是一个 sigmoid（0-1 开关）学出来的。\n**产出**：nn.LSTM 跑通，对比 RNN 长序列表现。',
 ],
 resources=[('Understanding LSTM（Colah 经典）','https://colah.github.io/posts/2015-08-Understanding-LSTMs/'),('PyTorch LSTM 文档','https://pytorch.org/docs/stable/generated/torch.nn.LSTM.html'),('d2l LSTM','https://zh.d2l.ai/chapter_recurrent-modern/lstm.html')],
 checklist=['长期依赖问题说得出','三个门各自作用讲得清','记忆细胞 C_t 的作用','nn.LSTM 跑通','RNN vs LSTM 长序列对比','bad case 回看'],
 pitfalls=['门控公式多但不需手推，理解直觉即可','LSTM 有两个隐藏状态 h 和 c，别混','sigmoid 输出 0-1 当开关，tanh 输出候选值','PyTorch LSTM 输出 (output, (h_n, c_n))','长序列优势要够长才明显'],
 notes_body='''## 一句话总结
LSTM 用三个门控制信息存忘，加一条记忆高速路 C_t，解决 RNN 的长期依赖。公式不用手推，理解门的直觉即可。

## 三个门（直觉版）
- **遗忘门 f_t**：旧记忆 C_{t-1} 留多少（0 全忘、1 全留）。
- **输入门 i_t**：新候选信息 Ẋ_t 存多少。
- **输出门 o_t**：当前隐藏状态 h_t 暴露多少记忆。
- 每个门 = sigmoid(学到的线性组合)，输出 0-1，像可调开关。

## 记忆细胞 C_t（高速路）
`C_t = f_t·C_{t-1} + i_t·Ẋ_t`——旧记忆按遗忘门衰减 + 新信息按输入门加入。这条加法路径让梯度能长距离流动（不像 RNN 纯连乘），缓解梯度消失。

## 为什么能记住长期
关键在 C_t 的加法更新（而非 RNN 的覆盖式 tanh）。遗忘门接近 1 时，旧记忆几乎无损传下去。

## PyTorch nn.LSTM
`out, (h_n, c_n) = lstm(x, (h_0, c_0))`；x shape `(seq,batch,input)`（batch_first 可调）。两个状态 h（短记忆/输出）与 c（长记忆）。

## 与 OCR 关系
CRNN 的 RNN 段常用 LSTM/双向 LSTM，读 CNN 特征序列、建模字符先后。

## bad case 回看
长文本行首尾关联 → LSTM 长期记忆。若识别丢远处上下文，检查序列长度/是否用了双向。''',
 sections=[
  ('map','LSTM 结构', '<div class="figure">'+flow_svg([
    ('旧记忆 C_{t-1}','来自上一步的长期记忆','plain'),
    ('遗忘门 f_t × 旧记忆','决定旧信息留多少','warn'),
    ('输入门 i_t × 候选','决定新信息存多少','accent'),
    ('C_t = 遗忘 + 输入','加法高速路 → 梯度易传','ok'),
    ('输出门 o_t → h_t','决定暴露多少记忆','accent'),
   ])+'<div class="cap">图 1 · LSTM 记忆流（三个门）</div></div>'),
  ('gates','三个门直觉', concept_cards([
    ('遗忘门管什么？','旧记忆 C_{t-1} 保留多少。接近 1 记住、接近 0 忘掉。'),
    ('输入门管什么？','当前新信息（候选值）有多少写进记忆。'),
    ('输出门管什么？','当前时刻对外暴露多少记忆作为 h_t。'),
    ('为什么 C_t 用加法？','加法路径让梯度能近乎无损地长距离流动，不像 RNN 反复乘矩阵导致消失。'),
   ])),
  ('quiz','自测题', quiz_html([
    ('1. LSTM 三个门各管什么？','遗忘门留旧记忆、输入门存新信息、输出门控制暴露。'),
    ('2. 为什么 LSTM 缓解梯度消失？','C_t 的加法更新提供近乎无损的梯度通路，不像 RNN 纯连乘。'),
    ('3. h_t 和 C_t 区别？','h_t 是短期输出/隐藏状态，C_t 是长期记忆细胞状态。'),
    ('4. 门控公式要手推吗？','不用。计划要求理解门的直觉，不需手推前向-后向。'),
   ])),
  ('next','通向 week-21', '<div class="note ok">LSTM 能建模序列了。下周学注意力：不是所有输入都同等重要，让模型学会"关注哪里"——这是 Transformer 和现代识别器的核心。</div>'),
 ],
 exercise='''"""
【导读】week-20 练习 · 模块 B（Day 2-周末）· 核心练习：TODO 自己填
先修：week-19 b_ex_rnn.py｜后续：week-21 b_ex_attention.py
运行：python b_ex_lstm.py
观察：LSTM 在长序列上优于 RNN
"""
import torch, torch.nn as nn

class LSTMCellManual(nn.Module):
    """手动实现一步 LSTM（理解门控，公式查 d2l，不手推）。"""
    def __init__(self, in_dim, hid_dim):
        super().__init__()
        # TODO 1: 定义四个线性层（f/i/o/g）
        raise NotImplementedError
    def forward(self, x_t, state):
        h_prev, c_prev = state
        # TODO 2: f=sigmoid, i=sigmoid, o=sigmoid, g=tanh
        # TODO 3: c = f*c_prev + i*g ; h = o*tanh(c)
        raise NotImplementedError
        return h, c

class SeqClassifier(nn.Module):
    def __init__(self, in_dim, hid_dim, n_cls):
        super().__init__()
        # TODO 4: nn.LSTM + 取最后状态接分类层
        raise NotImplementedError

if __name__ == '__main__':
    # TODO 5: 长序列任务，对比 RNN(week-19) 与 LSTM 准确率
    raise NotImplementedError
''',
)

WEEKS[21]=dict(
 num=21, stage='P3 · 序列建模（下）', title='Attention 注意力机制',
 sub='不是所有输入都同等重要。Attention 让模型学会"关注哪里"，核心就是可学的加权求和——现代识别器的灵魂。',
 prereq='第 20 周（懂 LSTM 门控）',
 milestone='讲清 Attention 的加权求和机制，看懂 Seq2Seq+Attention',
 position='Attention 是 Transformer 的核心，也是 OCR 现代识别器（SVTR/注意力解码）的基础。计划要求理解"加权求和"直觉，不必陷入每个数学细节。',
 badcase='识别一个字时，应该看它周围的上下文而不是整行所有字平均——Attention 让模型按需聚焦，解决长行里"该看哪里"的问题。',
 goal='理解 Attention 的 Q/K/V 与加权求和，跑通一个简单注意力 demo。',
 order_table='| 1 | `a_attention_viz.py` | 模块 A · Day 1 | 脚手架：注意力权重热力图 |\n| 2 | `b_ex_attention.py` | 模块 B · Day 2-周末 | 练习：TODO 手写注意力加权和 |\n| — | `data_utils.py` | 共享 | 脚手架：可视化 |',
 days=[('Day 1','1.5h','为什么需要 Attention：信息瓶颈'),('Day 2','1.5h','Query/Key/Value 的直觉'),('Day 3','1.5h','加权求和：注意力怎么算'),('Day 4','1.5h','Seq2Seq + Attention'),('Day 5','1h','注意力权重可视化'),('周末','4-6h','小实验 + bad case 回看')],
 mods_md=[
  '### 模块 A · 为什么需要 Attention（Day 1）\n**概念**：Seq2Seq 把整个输入压成一个固定向量（信息瓶颈），长序列装不下。Attention 让解码每一步都能"回看"输入的所有位置，按需取信息。\n**产出**：理解信息瓶颈问题。',
  '### 模块 B · Q/K/V 与加权求和（Day 2-4）\n**概念**：Query = 我现在想找什么；Key = 每个输入的标签；Value = 输入内容。用 Q·K 算匹配度 → softmax 得权重 → 对 V 加权求和。\n**产出**：手写注意力，画权重热力图。',
 ],
 resources=[('The Illustrated Transformer（Attention 部分）','https://jalammar.github.io/illustrated-transformer/'),('d2l Attention','https://zh.d2l.ai/chapter_attention-mechanisms/index.html'),('Attention is All You Need','https://arxiv.org/abs/1706.03762')],
 checklist=['信息瓶颈问题说得出','Q/K/V 直觉讲得清','手写加权求和注意力','注意力权重可视化','Seq2Seq+Attention 理解','bad case 回看'],
 pitfalls=['Q/K/V 都是从输入线性变换来的，别当三个不同东西','softmax 让权重和为 1（归一化）','缩放点积注意力除以 sqrt(d) 防 softmax 饱和','注意力权重可以可视化，是"可解释"的窗口','别陷入数学细节，理解加权求和即可'],
 notes_body='''## 一句话总结
Attention = 可学的加权求和。Q 问"我要找什么"，K 说"我是什么"，V 是"我的内容"，用 Q·K 的相似度做权重，对 V 加权求和。

## 信息瓶颈
Seq2Seq 把整个输入序列压成一个固定向量，长序列信息丢失。Attention 让解码每步直接从输入所有位置取信息，绕过瓶颈。

## Q/K/V 直觉
- Query：当前查询（"我现在想要什么信息"）。
- Key：每个输入位置的"索引/标签"（"我这儿有什么"）。
- Value：每个位置的实际内容。
- 算 Q 与所有 K 的匹配度 → softmax 归一化成权重 → 用权重对 V 加权求和 = 输出。

## 加权求和是核心
注意力输出 = Σ(权重_i × V_i)。权重大的位置贡献大——这就是"关注"。权重可学、可视化。

## 缩放点积
`Attention = softmax(QKᵀ/√d) V`。除以 √d 是防止点积过大让 softmax 饱和（梯度消失）。

## Seq2Seq + Attention
解码器每步用自己的状态作 Q，编码器所有位置作 K/V，动态聚焦不同输入位置——翻译/识别都受益。

## bad case 回看
长文本行识别：Attention 让模型聚焦当前字附近的上下文，不被无关远处干扰。权重热力图能看它"看哪"，是诊断窗口。''',
 sections=[
  ('map','Attention 机制', '<div class="figure">'+flow_svg([
    ('Query：我想找什么','当前解码状态变换而来','accent'),
    ('Key：每个输入的标签','输入位置变换而来','plain'),
    ('Q·K → 匹配分数','相似度打分','warn'),
    ('softmax → 权重','归一化，和为1','ok'),
    ('权重 × Value 求和','关注的地方贡献大 → 输出','accent'),
   ])+'<div class="cap">图 1 · 注意力 = 可学加权求和</div></div>'),
  ('qkv','Q/K/V 直觉', concept_cards([
    ('Q/K/V 是三个不同的输入吗？','不是。它们都由同一输入经不同线性变换得到，只是角色不同：查询、索引、内容。'),
    ('为什么要 softmax 权重？','让所有位置的权重非负且和为 1，成为合法的概率分布，便于加权平均。'),
    ('为什么要除以 √d？','点积随维度 d 变大而变大，softmax 会饱和、梯度变小。除以 √d 稳定训练。'),
    ('注意力为什么可解释？','权重矩阵可视化后能看出"输出每个位置关注输入的哪里"，是诊断模型行为的窗口。'),
   ])),
  ('quiz','自测题', quiz_html([
    ('1. Attention 的核心运算是什么？','可学的加权求和：softmax(QKᵀ/√d)·V。'),
    ('2. Q/K/V 各代表什么？','查询（想找什么）、键（输入的索引）、值（输入内容）。'),
    ('3. Attention 如何解决信息瓶颈？','解码每步直接从所有输入位置加权取信息，不必压成单一固定向量。'),
    ('4. 为什么权重能可视化？','注意力权重显式反映每个输出对输入的关注程度，可直接画热力图。'),
   ])),
  ('next','通向 week-22', '<div class="note ok">Attention 理解了，Transformer 就是"只用注意力、去掉 RNN"。下周学 Transformer 与 ViT——把图像切 patch 当序列处理，现代识别器（SVTR）的基础。</div>'),
 ],
 exercise='''"""
【导读】week-21 练习 · 模块 B（Day 2-周末）· 核心练习：TODO 自己填
先修：week-20 b_ex_lstm.py｜后续：week-22 b_ex_transformer.py
运行：python b_ex_attention.py
观察：注意力权重热力图，输出 = 加权求和
"""
import torch, torch.nn as nn, torch.nn.functional as F

def scaled_dot_attention(Q, K, V):
    """Q:(B,nq,d) K:(B,nk,d) V:(B,nk,dv) → out:(B,nq,dv), weights:(B,nq,nk)"""
    # TODO 1: scores = Q@Kᵀ / sqrt(d)
    # TODO 2: weights = softmax(scores, dim=-1)
    # TODO 3: out = weights @ V
    raise NotImplementedError

class SimpleAttention(nn.Module):
    def __init__(self, dim):
        super().__init__()
        # TODO 4: 定义 Q/K/V 的线性变换
        raise NotImplementedError
    def forward(self, x):
        # TODO 5: 生成 Q/K/V，调用 scaled_dot_attention
        raise NotImplementedError

if __name__ == '__main__':
    # TODO 6: 造序列跑注意力，画权重热力图（a_attention_viz.py）
    raise NotImplementedError
''',
)

WEEKS[22]=dict(
 num=22, stage='P3 · Transformer 与 P3 收官', title='Transformer 与 ViT',
 sub='用自注意力替代 RNN，可并行计算。ViT 把图像切成 patch 当序列处理——现代 OCR 识别器 SVTR 的思想源头。',
 prereq='第 21 周（懂 Attention）',
 milestone='看懂 Transformer 结构，理解 ViT 把图当序列，能读 CRNN 结构图',
 position='P3 收官。Transformer 用自注意力和位置编码替代 RNN，成为主流架构。计划要求：懂原理、能读结构图，不必深入每个数学细节。',
 badcase='看 CRNN 的"CNN+RNN+CTC"结构图能说出每部分作用吗？再加 SVTR（Transformer 识别器）你知道区别吗？这是 P3 的验收点。',
 goal='理解 Transformer 自注意力/位置编码/多头，了解 ViT，读懂 CRNN 结构。',
 order_table='| 1 | `a_vit_patch_viz.py` | 模块 A · Day 1 | 脚手架：图像切 patch 可视化 |\n| 2 | `b_ex_transformer.py` | 模块 B · Day 2-周末 | 练习：TODO 多头注意力/读 CRNN |\n| — | `data_utils.py` | 共享 | 脚手架：可视化 |',
 days=[('Day 1','1.5h','自注意力 vs RNN：为什么能并行'),('Day 2','1.5h','位置编码：attention 本身无顺序'),('Day 3','1.5h','多头注意力 + 前馈层'),('Day 4','1.5h','ViT：图像切 patch 当序列'),('Day 5','1h','读 CRNN/SVTR 结构图'),('周末','4-6h','小实验 + P3 验收 + bad case 回看')],
 mods_md=[
  '### 模块 A · 自注意力与位置编码（Day 1-2）\n**概念**：自注意力 = Q/K/V 都来自同一序列，让每个位置与其他所有位置交互。Transformer 去掉 RNN，可并行。但注意力本身无顺序概念 → 加位置编码注入顺序信息。\n**产出**：理解为什么需要位置编码。',
  '### 模块 B · 多头 + ViT + P3 验收（Day 3-周末）\n**概念**：多头注意力 = 多组 Q/K/V 并行，学不同关系。ViT 把图切成 patch，展平成序列喂 Transformer。CRNN = CNN+RNN+CTC；SVTR 用 Transformer 替代 RNN。\n**产出**：读懂 CRNN 结构图，P3 验收。',
 ],
 resources=[('The Illustrated Transformer','https://jalammar.github.io/illustrated-transformer/'),('ViT 论文','https://arxiv.org/abs/2010.11929'),('d2l Transformer','https://zh.d2l.ai/chapter_attention-mechanisms/transformer.html'),('CRNN 论文','https://arxiv.org/abs/1507.05717')],
 checklist=['自注意力 vs RNN 并行性说得出','位置编码作用讲得清','多头注意力理解','ViT 把图当序列理解','读懂 CRNN 三段结构','P3 验收 + bad case 回看'],
 pitfalls=['自注意力 Q/K/V 同源（同一序列）','没有位置编码 Transformer 不知道顺序','多头是不同子空间学不同关系','ViT Patch 大小影响序列长度与计算','不必手推 Transformer 全部数学，懂结构即可'],
 notes_body='''## 一句话总结
Transformer = 自注意力 + 位置编码 + 多头 + 前馈，去掉 RNN 可并行。ViT 把图切 patch 当序列——SVTR 识别器的思想源头。

## 自注意力
Q/K/V 都来自同一序列，每个位置直接和所有位置交互（一步到位），不像 RNN 要逐步传。好处：并行、长距离依赖直接建模。

## 位置编码
注意力本身对顺序不敏感（打乱输入位置结果一样）。要显式加位置编码（正弦或可学），把顺序信息注入。

## 多头注意力
用多组不同的 Q/K/V 投影并行算注意力，每组学不同关系（如语法、位置）。拼接后再线性变换。

## ViT（Vision Transformer）
把图像切成固定大小的 patch（如 16×16），每个 patch 展平成一个 token，组成序列喂 Transformer。相当于"用注意力处理图像序列"。

## CRNN 与 SVTR
- CRNN = CNN（提特征）+ RNN（序列建模）+ CTC（对齐）。经典 OCR baseline。
- SVTR = 用 Transformer/ViT 思路替代 RNN 的识别器，SOTA。
- 看懂 CRNN 三段作用 = P3 验收点。

## 计划的分寸
本章学"序列建模 + 注意力"（OCR 识别必需）；不必深入 Transformer 每个数学细节，懂原理、能读结构图即可。

## bad case 回看
识别要保序 → 序列建模。现代识别器用注意力聚焦关键字符区域，权重可视化能诊断"模型看哪"。''',
 sections=[
  ('map',' Transformer 与 OCR 识别', '<div class="figure">'+flow_svg([
    ('自注意力（Q/K/V 同源）','每位置与所有位置交互，可并行','accent'),
    ('位置编码','注入顺序（注意力本身无序）','warn'),
    ('多头注意力 + FFN','多组关系 + 逐位置前馈','ok'),
    ('ViT：图像切 patch','patch 展平成序列','accent'),
    ('CRNN→SVTR','CNN+RNN+CTC → Transformer 识别器','plain'),
   ])+'<div class="cap">图 1 · 从 Transformer 到 OCR 识别</div></div>'),
  ('trans','关键点', concept_cards([
    ('自注意力为什么能并行？','每个位置的输出只依赖整个输入（一次矩阵运算），不像 RNN 必须等前一步算完。'),
    ('为什么需要位置编码？','注意力对输入顺序不敏感；不加位置信息，模型分不清词的先后。'),
    ('多头注意力在学什么？','不同头在不同子空间关注不同关系（如邻近、长距、语法），增强表达。'),
    ('ViT 和 CNN 处理图像的区别？','CNN 用局部卷积核逐层提特征；ViT 把图切成 patch 序列，用注意力全局交互。'),
   ])),
  ('crnn','读懂 CRNN / SVTR', concept_cards([
    ('CRNN 三段各干什么？','CNN 提取图像特征序列；RNN 建模字符先后；CTC 解决特征序列与文字序列长度不对齐。'),
    ('SVTR 和 CRNN 区别？','SVTR 用 Transformer（ViT 思路）替代 RNN 段，更强的全局建模，SOTA。'),
    ('P3 要求掌握到什么程度？','能讲清序列建模与注意力的直觉、能读 CRNN/SVTR 结构图；不必手推 Transformer 全部数学。'),
   ])),
  ('quiz','P3 结业自测', quiz_html([
    ('1. 自注意力和 RNN 最大的区别？','自注意力一次让所有位置交互、可并行；RNN 逐步处理、串行。'),
    ('2. 位置编码为什么必要？','注意力本身无顺序概念，需显式注入位置信息。'),
    ('3. CRNN 三段结构？','CNN 特征 + RNN 序列 + CTC 对齐。'),
    ('4. ViT 怎么处理图像？','切成 patch 展平成序列，用 Transformer 处理。'),
   ])),
  ('next','通向 week-23', '<div class="note ok">P3 收官！序列建模 + 注意力齐了。P4 进入 OCR 核心技术：文字检测（EAST/DBNet）→ 文字识别（CRNN/CTC/SVTR）→ 端到端 → 低质量鲁棒性。终于要拼完整 OCR 了。</div>'),
 ],
 exercise='''"""
【导读】week-22 练习 · 模块 B（Day 2-周末）· P3 收官 · TODO 自己填
先修：week-21 b_ex_attention.py｜后续：week-23 P4 文字检测
运行：python b_ex_transformer.py
观察：多头注意力 forward + 读懂 CRNN 结构
"""
import torch, torch.nn as nn

class MultiHeadAttention(nn.Module):
    def __init__(self, dim, n_heads):
        super().__init__()
        # TODO 1: 定义 Q/K/V 投影（dim→dim）+ 输出投影
        raise NotImplementedError
    def forward(self, x):
        # TODO 2: 投影 → reshape 成多头 → 每头算注意力 → 拼接 → 输出投影
        raise NotImplementedError

def describe_crnn():
    # TODO 3: 用文字写出 CRNN 三段（CNN/RNN/CTC）各自作用与数据流
    # TODO 4: 对比 SVTR 用 Transformer 替代 RNN 的动机
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 5: 小序列跑多头注意力，检查输出 shape
    raise NotImplementedError
''',
)
