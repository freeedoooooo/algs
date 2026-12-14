# 目标表综合评分硬编码问题与重构记录

> 状态：评分问题已确认；2026-12-01 追加全链路硬编码审计。尚未实施重构。
> 记录日期：2026-11-30，最近更新：2026-12-01。
> 关联代码：`agent/semantic.py`。
> 关联方案：`docs/design-semantic-table-row-extraction.md`。
> 目的：记录当前选表评分机制的真实边界，避免把“未针对单个 bad case 写死”误认为“评分模型已经通用”。

---

## 1. 问题概述

当前目标表匹配依赖人工编写的加权公式：

```python
def _score(requirement, profile):
    target = requirement.get('target') or ''
    terms = _terms(target)
    if not terms:
        return 0.0
    title = ' '.join([profile.get('title') or '', ' '.join(profile.get('context') or [])])
    headers = ' '.join(profile.get('headers') or [])
    first = ' '.join(profile.get('first_column') or [])
    score = (0.50 * _coverage(terms, title) + 0.20 * _coverage(terms, headers)
             + 0.15 * _coverage(terms, first) + 0.15 * _coverage(terms, target))
    if _normalize(target) and _normalize(target) in _normalize(title):
        score += 0.20
    scope = requirement.get('scope')
    label = profile.get('scope_label') or ''
    if scope == 'consolidated':
        score += 0.18 if label == '合并报表' else -0.22
    elif scope == 'parent':
        score += 0.18 if label in ('公司单体报表', '母公司单体报表') else -0.22
    return round(max(0.0, min(1.0, score)), 4)
```

这段代码没有针对资料 34、PDF 文件名、页码、表序号或行号写死特例，因此不是典型的 bad case 补丁。

但以下内容确实是人工硬编码：

- 特征权重：`0.50 / 0.20 / 0.15 / 0.15`；
- 完整目标名命中奖励：`+0.20`；
- 合并口径奖励：`+0.18`；
- 单体口径奖励：`+0.18`；
- 口径不匹配惩罚：`-0.22`；
- 最低可信分：`0.24`；
- 歧义分差：`0.06`。

这些参数没有通过标注集校准，不能视为通用模型。当前公式能解决已有 bad case，只能证明该样本可被规则覆盖，不能证明跨文档、跨业务类型稳定。

---

## 2. 当前真实样本的表现

资料 34 的需求：

```text
抽取 合并股东权益变动表 25年上半年的所有数据
```

当前评分结果：

| 表 | 分数 | 说明 |
|---|---:|---|
| 第 2 页 `p2.t1` | 0.855 | 合并股东权益变动表，选中 |
| 第 1 页 `p1.t0` | 0.455 | 相关但不匹配目标表 |
| 第 3 页 `p3.t2` | 0.455 | 单体口径，范围不匹配 |
| 第 4 页 `p4.t3` | 0 | 无关表 |

结果 60 最终正确抽取第 2 页的 15 行、10 列，并生成 150 个血缘锚点。

需要保留的结论：

- 当前实现不是按资料号或页码硬编码；
- 确定性公式在现有样本上工作正常；
- 但分数是启发式输出，不是概率，不能解释为“85.5% 正确”；
- 现有样本通过不等于评分机制已经足够通用。

---

## 3. 具体缺陷

### 3.1 对所有候选恒定的项参与了绝对阈值

```python
0.15 * _coverage(terms, target)
```

`target` 来自用户需求，同一轮匹配中对所有候选表都相同，因此该项：

- 不影响候选表之间的排名；
- 会给所有候选统一加分；
- 可能让原本低于 `0.24` 的候选也通过绝对阈值。

该项对排序没有贡献，却影响“是否继续处理”的判断，设计上不合理。

### 3.2 标题和邻近上下文被合并计分

```python
title = ' '.join([profile.get('title') or '', ' '.join(profile.get('context') or [])])
```

表格附近的文字可能包含多个表名或章节标题。将标题和上下文拼接后统一给予 `0.50` 权重，可能导致：

- 无关表因邻近文字包含目标词而得分虚高；
- 真正的表标题被附近长文本稀释；
- 难以解释分数究竟来自表标题还是周边正文。

### 3.3 范围规则过度偏向财务报表

当前范围识别围绕：

- 合并报表；
- 母公司单体报表；
- 公司单体报表。

这是明确的财务领域先验，不是通用文档语义。换成合同、简历、研究报告、医疗记录或设备台账时，规则会退化为无效加分或错误惩罚。

### 3.4 已采集的画像特征没有充分使用

`profile_tables()` 已生成：

- `header_paths`；
- `samples`；
- `temporal_features`；
- `row_count`；
- 表格位置和续表关系。

但 `_score()` 基本只使用标题、上下文、表头和第一列。期间特征、多层表头、样例行等对区分相似表很重要的证据没有进入评分。

### 3.5 OCR 错字会直接影响最终选择器

当前结果 60 的规则中包含：

```json
{"context_contains": "合井"}
```

“合井”来自当前 OCR 解析产物。该证据当前有效，但依赖具体 OCR 输出：

- 重新解析后可能变成“合并”；
- 旧规则复用时可能选不到表；
- 评分阶段和规则选择器阶段都依赖脆弱的精确文本证据。

### 3.6 固定权重和阈值缺少校准依据

当前数值来自人工经验：

- `0.24` 最低分；
- `0.06` 歧义分差；
- `0.50` 标题与上下文权重；
- `0.18 / 0.22` 范围奖惩。

没有标注集、混淆矩阵或误判统计分析，无法判断：

- 哪些权重真正提升选表准确率；
- 哪些只是恰好适配当前样本；
- 不同文档类型是否需要不同阈值；
- 何时应该澄清而不是自动选择。

---

## 4. 影响

### 4.1 当前可复现的风险

- 相似表较多时，固定分差可能错误自动选表或错误澄清；
- 无标题、多表同页、上下文复杂的文档容易误选；
- 财务范围规则不能自然迁移到其他文档类型；
- OCR 文本变化可能让规则失效；
- 新增规则只能继续调权重，长期会变成难以维护的启发式集合。

### 4.2 不应过度反应

不需要推翻整个抽取链路。当前以下部分仍然合理：

- 需求结构化解析；
- 表格画像；
- 确定性选表候选召回；
- 语义计划约束；
- 算子执行；
- 行筛选；
- 血缘；
- 规则快照；
- 干跑校验。

问题主要集中在“候选表如何排序、何时自动确认、何时澄清”，不需要重写整个系统。

---

## 5. 重构目标

1. 保留确定性链路的可解释性和可复现性。
2. 减少手工权重对最终排序的绝对控制。
3. 充分利用已有表格画像特征。
4. 将“召回候选”和“最终决策”分开。
5. 用执行校验作为最终门禁，而不是只信分数。
6. 支持跨文档类型扩展，不再把财务范围写成全局唯一规则。
7. 保留 bad case 作为回归样本，但不按样本写特例。

---

## 6. 候选方案

### 方案 A：继续调整人工评分公式

做法：

- 删除恒定项；
- 拆分标题和上下文；
- 加入期间、表头路径、样例行特征；
- 重新调整阈值。

优点：

- 改动最小；
- 完全确定性；
- 容易解释。

缺点：

- 仍然是人工启发式；
- 每遇到新文档类型可能需要继续加规则；
- 权重校准成本高。

结论：可作为短期止血，不建议作为长期方向。

### 方案 B：Embedding 重排

做法：

1. 确定性算法召回 Top-K 候选表；
2. 将需求和表格画像转换为向量；
3. 计算语义相似度并重排；
4. 结合唯一选表和干跑结果决定是否接受。

优点：

- 比纯关键词更宽容同义表达；
- 不依赖大模型逐次生成；
- 可批量评估和校准。

缺点：

- 需要额外模型或服务；
- 相似表仍可能难以区分；
-  embedding 分数同样需要阈值和验证。

### 方案 C：LLM 候选重排

做法：

1. 确定性算法召回 Top-K；
2. 将候选表的标题、表头、上下文、样例行和期间特征交给 LLM；
3. 要求返回选择、证据和弃选理由；
4. 程序校验唯一选表、期间、字段和干跑结果。

优点：

- 能理解更复杂的业务语义；
- 不需要手工穷举所有文档类型；
- 输出可解释。

缺点：

- 非确定性；
- 增加延迟和成本；
- 仍可能幻觉，必须由确定性门禁兜底。

### 方案 D：混合召回 + 重排 + 确定性门禁

推荐方向：

```text
需求结构化
    ↓
确定性特征召回 Top-K
    ↓
Embedding 或 LLM 重排
    ↓
生成选择证据
    ↓
唯一选表 + 期间校验 + 字段校验 + dry-run
    ↓
通过则执行，否则澄清
```

优点：

- 保留确定性链路的稳定性；
- 减少人工权重负担；
- 比纯公式更通用；
- 比纯 LLM 更可控。

缺点：

- 实现复杂度高于当前方案；
- 需要明确候选召回和重排的边界；
- 需要一批真实样本做回归。

---

## 7. 推荐实施顺序

### 第一阶段：修正当前公式的明确问题

- [ ] 删除对所有候选恒定的 `0.15 * _coverage(terms, target)`。
- [ ] 将表标题与邻近上下文拆成独立特征。
- [ ] 评分诊断输出每项特征贡献，而不是只输出总分。
- [ ] 增加 Top-1/Top-2 分差、命中证据和风险提示。
- [ ] 确认绝对阈值不再被无排序贡献的常量项抬高。

### 第二阶段：建立评测样本集

至少覆盖：

- 同页多张相似表；
- 跨页续表；
- 无标题表；
- 合并与单体表；
- 多年数据按行排列；
- 多年数据按列排列；
- OCR 错字；
- 目标表名称同义改写；
- 非财务文档，用于检验领域迁移能力。

每个样本记录：

- 用户需求；
- 正确表 ID；
- 可接受候选；
- 必须澄清的场景；
- 当前是否选对；
- 误选时的原因。

### 第三阶段：实现 Top-K 重排

- [ ] 确定性算法只负责召回，不直接做最终决策。
- [ ] 先实现诊断接口，输出候选证据。
- [ ] 再选择 Embedding 或 LLM 作为重排器。
- [ ] 重排结果必须经过当前 `validate` 和 `dry_run`。
- [ ] 分数不足、证据冲突或干跑异常时进入澄清流程。

### 第四阶段：规则选择器去脆弱化

- [ ] 减少对单个 OCR 原文片段的精确依赖。
- [ ] 优先组合表头、期间、范围等多重证据。
- [ ] 规则复用失败时明确报告失效证据。
- [ ] 不允许通过放宽到任意表来“保证成功”。

---

## 8. 验证与验收标准

### 8.1 功能验收

- 资料 34 仍能选中第 2 页合并股东权益变动表；
- 2025 年上半年仍筛选为 15 行；
- 10 个字段仍全部生成；
- 血缘仍全部指向正确页面；
- 不引入资料号、页码、表序号、行号或特定引用值特判。

### 8.2 泛化验收

- 无标题表不会直接失败；
- 同页相似表能通过额外证据区分；
- OCR 将“合并”识别成“合井”时仍能正确判断范围；
- 非财务文档不会因缺少“合并/单体”标签而被错误惩罚；
- 证据不足时能澄清，而不是强行选表。

### 8.3 可解释性验收

每次选表至少输出：

- 候选表列表；
- Top-1 与 Top-2 分差；
- 每个候选的命中证据；
- 排除理由；
- 最终选择来源；
- dry-run 结果；
- 是否触发澄清及原因。

---

## 9. 明早继续时的起点

建议先做最小、确定性、低风险的改造：

1. 阅读当前 `agent/semantic.py` 和对应测试。
2. 删除无排序贡献的恒定项。
3. 为评分增加逐项诊断输出。
4. 补充一个测试，证明恒定项不再影响绝对阈值。
5. 补充相似表、无标题表、范围冲突表的测试。
6. 再决定是否进入 Top-K 重排阶段。

不要在未建立评测样本前继续堆更多权重和关键词规则。

---

## 10. 待确认决策

- 选表重构是否只服务于当前财务文档，还是面向通用文档平台？
- 是否允许引入 Embedding 服务？
- 是否允许 LLM 参与候选表重排？
- 可接受的额外延迟和成本是多少？
- 是否需要保存历史评分解释用于审计？

---

## 11. 追加审计：除评分外还有哪些硬编码逻辑

> 审计范围：资料 34“抽取 合并股东权益变动表 25年上半年的所有数据”从聊天入口、语义计划、规则生成、校验复用、确定性执行到逐行兜底的完整链路。
> 审计方式：只读代码核查，不修改生产逻辑。

### 11.1 总结论

生产抽取代码没有发现以下形式的直接特判：

- 判断资料 ID 是否为 34；
- 判断 PDF 文件名；
- 判断必须选择第 2 页；
- 判断表序号必须为 `p2.t1`；
- 判断必须抽取第 15～29 行；
- 判断结果必须为 15 行或 10 列。

但整个链路存在大量“没有写死资料号，却写死了经验假设”的逻辑，主要分三类：

1. **领域词典硬编码**：财务报表、合并/单体、中文表头和日期说法。
2. **启发式阈值硬编码**：评分、置信度、相似度、预算、采样数量。
3. **资料级证据硬编码**：生成的规则快照本身包含当前 OCR 原文和列下标。

因此，当前方案是“确定性算法生成的一条可执行规则”，但不是经过校准的通用语义匹配模型。

---

### 11.2 自然语言理解层

| 位置 | 硬编码内容 | 对资料 34 的作用 | 泛化风险 |
|---|---|---|---|
| [agent/semantic.py:11](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/semantic.py#L11) | `表、报表、清单、明细、台账、记录` | 识别目标短语像表名 | 其他领域对象可能不含这些词 |
| [agent/semantic.py:12-13](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/semantic.py#L12) | `合[併并井]`、`母公司`、`单体` | 识别合并口径 | 财务领域先验；`井` 是为 OCR“合井”准备的容错 |
| [agent/semantic.py:14-18](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/semantic.py#L14) | `所有数据、全部数据、所有字段` 等固定停用词 | “所有数据”不成为字段，转为全列抽取 | 换成“完整明细、全部项目、金额都取出来”可能误识别成字段 |
| [agent/semantic.py:53-62](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/semantic.py#L53) | 通过“字段、列、只需要、保留”以及“表后的内容”判断字段 | 提取表名并排除“所有数据” | 正则覆盖有限，且依赖中文标点、连词和“表”字位置 |
| [agent/semantic.py:71](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/semantic.py#L71) | 固定删除“请、帮我、我要、提取、抽取”等前缀 | 得到干净表名 | 只覆盖常见中文指令，其他同义指令可能留在 target 中 |
| [agent/semantic.py:74-77](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/semantic.py#L74) | 同时出现“合并/母公司”时优先合并 | 当前需求正确进入合并口径 | 用户明确要求两个口径对比时，单值 scope 无法表达 |

最接近 badcase 特判的是 `_SCOPE_CONSOLIDATED` 中的 `井`。它使“合并、合併、合井”共享同一语义，当前能容忍 OCR 错字，但属于样本驱动的精确词典扩展，不是通用 OCR 纠错。

---

### 11.3 表格画像与上下文层

| 位置 | 硬编码内容 | 风险 |
|---|---|---|
| [collect_logic/selection.py:29](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/collect_logic/selection.py#L29) | 邻近上下文最大距离固定为页高 18%、最多 8 条 | 标题远离表格时丢失证据；无关正文过近时会污染证据 |
| [collect_logic/selection.py:44](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/collect_logic/selection.py#L44) | 只扫描页面 `texts`，不扫描 `blocks` | 不同解析路线只生成 blocks 或标题位于块中时，上下文可能为空 |
| [agent/semantic.py:133](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/semantic.py#L133) | 行样本固定取首行、中位行、末行，另加时间行 | 期间行恰好在中间段时容易被采样，但复杂表可能只采到不具代表性的行 |
| [agent/semantic.py:147-149](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/semantic.py#L147) | 首列最多 60、样例最多 12、时间特征最多 40 | 大表后部证据可能被截掉 |
| [agent/semantic.py:107-115](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/semantic.py#L107) | 范围标签围绕“权益、资产负债、利润、现金流、变动”等财务表 | 非财务文档几乎都变成“范围未注明” |

这些限制不一定导致当前资料 34 失败，但意味着系统并不是在理解完整文档，而是在理解经过固定窗口压缩后的表格画像。

---

### 11.4 选表评分与选择器层

除已知的权重和阈值外，还有：

1. **候选只展示前 5 张表**  
   [agent/semantic.py:179-181](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/semantic.py#L179)。正确表如果排第 6，澄清界面也看不到。

2. **最低分、歧义分差固定**  
   [agent/semantic.py:182-187](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/semantic.py#L182)。

3. **“最长表头”被当作最具区分度表头**  
   [agent/semantic.py:201-205](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/semantic.py#L201)。  
   资料 34 中恰好选中“股东权益合计”，但长表头不一定稀有，短表头也可能更具业务区分度。

4. **选择器直接保存 OCR 命中的精确文本**  
   [agent/semantic.py:217-231](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/semantic.py#L217)。  
   当前生成：
   ```json
   {"context_contains": "合井"}
   ```
   这是“文档级证据硬编码”。代码不是针对资料 34 写死，但规则内容依赖该次 OCR 输出。

5. **范围条件写死财务报表措辞**  
   [agent/semantic.py:221-228](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/semantic.py#L221)。

6. **标题优先于语义证据，但只使用扁平标题**  
   没有使用已经生成的 `header_paths`，多级表头可能被压平后误匹配。

---

### 11.5 日期与期间层

[collect_logic/temporal.py](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/collect_logic/temporal.py) 支持：

- `2025年6月30日`；
- `2025年1月1日 至 2025年6月30日`；
- `25年上半年`；
- `H1/H2`；
- 第一至第四季度；
- 单个年份。

仍存在明显边界：

| 位置 | 硬编码 | 风险 |
|---|---|---|
| [collect_logic/temporal.py:22-26](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/collect_logic/temporal.py#L22) | 两位年份 `<70` 归 20xx，否则归 19xx | 2060 以后或历史档案可能错误推断 |
| [collect_logic/temporal.py:29-44](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/collect_logic/temporal.py#L29) | 只支持固定日期/半年/季度/年份正则 | 不支持“最近半年、上年同期、财年、1-6月、年初至6月末”等 |
| [agent/semantic.py:262-268](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/semantic.py#L262) | 日期列需至少 3 行、非空行密度至少 80%、至少 2 个唯一日期 | 小表和稀疏期间表会退回 `period_block` |
| [collect_logic/selection.py:241-258](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/collect_logic/selection.py#L241) | 起始边界排除 range，终止边界要求 date；找不到后续日期时直接到表尾 | 某些表会把后续年度或脚注一并抽进来 |

资料 34 当前能抽到 15 行，是因为表格恰好同时包含明确的：

```text
2025年1月1日余额
2025年6月30日余额
```

这不等于所有财务期间表都能自动识别边界。

---

### 11.6 字段推断层

[agent/semantic.py:294-344](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/semantic.py#L294) 存在以下固定规则：

1. 用户字段命中阈值固定为 `0.2`。
2. 完整包含字段名额外加 `0.5`。
3. 多个用户字段命中同一列时去重，只保留一个列。
4. “所有数据”等词被过滤后，默认选择所有非空表头。
5. 第一列只有匹配 `项目、名称、科目、日期、期间、行` 才保留原名，否则命名为 `行标签`。
6. 所有语义计划字段固定写成：
   ```json
   {"type": "text"}
   ```
7. 字段只使用 `column.index`，不是表头名。

第 7 点尤其关键：当前规则虽然不保存行号，却保存了列下标：

```json
{"op": "cell", "column": {"index": 2}}
```

这属于“生成结果中的位置型硬编码”。一旦表格列顺序改变，规则仍会机械取第 3 列。引擎本身支持 `column.header_contains`，但语义规划器没有生成这种更具语义稳定性的选择器。

---

### 11.7 计划强制落规则层

[agent/semantic.py:421-458](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/semantic.py#L421) 会：

- 强制 `extraction_mode=complex`；
- 强制 `records.strategy=row`；
- 强制来源表 ref 为 `main`；
- 用计划选择器替换模型选择器；
- 用计划期间替换模型行筛选；
- 将模型针对主表生成的字段整体替换为计划字段。

这是为了防止模型绕开确定性计划，属于合理的安全约束，但代价明显：

- LLM 可能生成的 `number(strip)`、`date`、`trim` 等清洗算子会被丢弃；
- 主表上的特殊计算字段会被替换；
- 表格布局不适合 `row` 时，计划仍可能强制该策略；
- [agent/rule_author.py:334-336](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/rule_author.py#L334) 多条规则模式下，只有第一条规则应用语义计划。

因此资料 34 最终规则主要由确定性计划决定，而不是由 LLM 自由决定。

---

### 11.8 规则校验和复用门禁层

| 位置 | 硬编码 | 影响 |
|---|---|---|
| [agent/rule_reuse.py:18-19](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/rule_reuse.py#L18) | 描述相似度至少 `0.86` | 同义改写可能无法复用 |
| [agent/rule_reuse.py:18-19](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/rule_reuse.py#L18) | 锚点覆盖至少 `0.95` | 对合法空单元格偏严格；复用门禁比新生成门禁更严格 |
| [agent/rule_reuse.py:236-262](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/rule_reuse.py#L236) | 字段集合、期间、范围必须精确一致 | “所有数据”没有显式字段名时直接无法复用 |
| [agent/rule_reuse.py:253-261](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/rule_reuse.py#L253) | 期间和范围按当前解析结果精确比较 | OCR 文本变化可能导致旧规则不复用 |
| [agent/rule_author.py:414-431](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/rule_author.py#L414) | ReAct 模式才使用 `0.95` 达标函数 | 当前自然语言普通生成路径主要依赖静态校验和干跑，不使用同一强度门禁 |
| [agent/validate.py:179-206](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/validate.py#L179) | 干跑只把异常视为 error | 零记录、全空字段可能作为警告继续返回 |
| [agent/rule_author.py:116-144](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/rule_author.py#L116) | 字段 target 必须含中文 | 英文文档或英文业务字段会被拒绝 |
| [collect_logic/selection.py:136-143](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/collect_logic/selection.py#L136) | `scope=page|stitched` 没有独立过滤分支 | 单独使用 scope 的旧选择器可能退回全部候选表，属于潜在缺陷而非当前资料 34 主路径问题 |

当前资料 34 实际上没有完成规则复用：用户需求只说“所有数据”，无法从描述中确定字段集合，复用门禁直接拒绝，随后进入新规则生成。

---

### 11.9 提示词和模型调用层

[agent/prompts/rule_author_v2.py](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/prompts/rule_author_v2.py) 中有大量文本级硬约束：

- 必须输出 `complex`；
- 字段必须使用中文逻辑名；
- 表匹配只能用固定选择词；
- 行筛选只能用 `period_block/start/end/where`；
- 千分位、货币、日期等样例形态触发特定变换建议；
- “期间必须完整，不能只按单个年份截断”。

最后一条明显针对此前“只按 2025 年截断”的问题。它比按资料号写死通用，但仍属于 badcase 后补的行为约束。

更脆弱的是 [agent/prompts/rule_author_v2.py:14-17](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/prompts/rule_author_v2.py#L14)：v2 通过对 v1 原文执行精确字符串替换来修改第 1 条规则。只要 v1 文案稍作调整，v2 可能静默失去覆盖效果。

其他固定值：

- [agent/context.py:8-9](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/context.py#L8)：上下文预算 `12000`、每表样本行 `3`；
- [agent/context.py:218-221](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/context.py#L218)：文本提示上限 `1200`；
- [agent/llm.py:496-588](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/llm.py#L496)：JSON 修复最多 `2` 次；
- [config.py:112-124](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/config.py#L112)：默认 `stub`，只有显式 `live` 才调用模型。

---

### 11.10 自动编排层

[auto_service.py](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/auto_service.py) 的固定策略包括：

1. 聊天中出现 `抽取|提取` 就路由到自然语言抽取：  
   [agent/chat_commands.py:148-149](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/agent/chat_commands.py#L148)。

2. 规则复用发生任何异常时直接转为生成新规则：  
   [auto_service.py:92-111](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/auto_service.py#L92)。  
   这能避免阻塞，但会把真实复用校验错误吞掉。

3. 自动模式固定开启多规则：  
   [auto_service.py:237-243](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/auto_service.py#L237)。

4. 规则描述固定截断到 200 字符：  
   [auto_service.py:124-150](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/auto_service.py#L124)。  
   长需求后续做相似度复用时可能失真。

5. 规则只要不是空且没有 `_stub` 标记就会保存：  
   [auto_service.py:270-285](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/auto_service.py#L270)。  
   存在警告不代表禁止保存。

6. 逻辑引擎抽取后固定执行逐行兜底：  
   [service.py:404-412](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/service.py#L404)、[auto_service.py:163-166](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/auto_service.py#L163)。

---

### 11.11 逐行智能兜底层

[smart_extract.py](file:///D:/PROJECT_HU/github/freeedoooooo/algs/20-CV/c1_structure/smart_extract.py) 也有固定限制：

- 最多 `1200` 个候选片段；
- 最多 `24000` 个提示字符；
- 证据归一化后长度至少 `3`；
- 精确匹配失败后使用包含关系，命中第一个即返回；
- 单次最多兜底 `50` 行；
- 只补空字段，不修正已有非空字段；
- 只扫描页面表格和文本，`_candidates()` 不直接读取跨页 stitched 表。

所以主链路虽然“确定性”，实际结果仍可能混入一次非确定性的 LLM 兜底。资料 34 若存在空值或缺血缘字段，也可能逐行访问模型。

---

### 11.12 当前结果 60 的规则快照里有哪些资料级硬编码

这是最容易混淆的一层：代码通用，不代表生成出来的规则通用。

结果 60 快照中包含：

```json
{
  "context_contains": "合井",
  "header_contains": "股东权益合计",
  "label_column": {"index": 0},
  "fields": [
    {"target": "股本", "pipeline": [{"op": "cell", "column": {"index": 2}}]}
  ]
}
```

其中：

- `合井`：当前 OCR 证据，重新解析可能变化；
- `股东权益合计`：当前业务表头，同义改名后失效；
- `label_column.index=0`：第一列位置假设；
- `column.index`：列顺序假设；
- 没有保存资料 ID、页码或行号，这部分是合理的。

因此该规则适合“当前这一族文档”的快照执行，不应被理解为跨文档、跨解析器的通用语义规则。

---

### 11.13 影响优先级

#### 高影响：最可能限制泛化

1. 财务范围词典和 `合并/合井` 精确证据；
2. “所有数据”依赖固定停用词，而不是全量字段意图；
3. 日期解析只覆盖当前常见中文会计期间；
4. `period_block` 依赖表格恰好存在起止日期；
5. 字段全部按列下标取值，不按表头语义取值；
6. 计划会丢弃 LLM 生成的字段清洗算子；
7. 新生成规则与规则复用采用不同强度门禁；
8. 文档上下文固定预算、首中末采样可能导致关键表被截掉。

#### 中影响：可维护性和校准风险

1. 评分权重和阈值全部人工设定；
2. 相似度 `0.86`、覆盖率 `0.95` 没有真实误判率支撑；
3. v2 提示词通过精确替换 v1 文案实现；
4. 多条规则仅第一条应用语义计划；
5. 智能兜底固定 50 行、1200 片段、24000 字符；
6. 字段类型在计划层统一成 `text`。

#### 合理且建议保留的确定性约束

1. 算子白名单；
2. 每个 source 算子必须能生成血缘；
3. 唯一选择器必须唯一命中；
4. 用户没有明确字段时不凭空编造；
5. 模型不能绕过已确认的选表、期间和字段计划；
6. 智能兜底没有证据时必须留空；
7. 历史抽取结果依赖自己的规则快照；
8. 入库前显式确认。

---

### 11.14 建议的后续改造顺序

1. **先做证据可解释化**：评分、选列、期间边界都输出命中依据，而不只输出结果。
2. **把领域词典变成领域包**：财务报表词、中文指令词、通用文档词分层配置。
3. **把“所有数据”改成结构化意图**：`scope=all_columns`，不是停用词枚举。
4. **列选择优先使用表头证据**：允许同时保存 header 与 index，执行时优先按 header 校验。
5. **统一生成、复用和最终保存门禁**：避免新规则可保存、同样规则不能复用。
6. **合并/合并 OCR 错字使用规范化匹配**，不要把 `合井` 原样固化进选择器。
7. **计划保留模型生成的变换算子**：只强制选表、期间、字段集合，不强制丢弃清洗链。
8. **建立文档类型评测集**：财务、设备巡检、合同、表单和无标题表格分别评估。

---

### 11.15 明早建议首先验证的 5 个反例

不继续修改评分公式之前，应先用以下样本验证泛化边界：

1. 用户说“提取这张表全部数据”，没有“所有数据”关键词；
2. 表名改为“集团合并权益变动表”，没有精确“合并股东权益变动表”；
3. 合并表与单体表表头完全一致，只有远端标题不同；
4. 期间边界只有“2025年1月”和“2025年6月”，没有完整日；
5. 同一规则重新解析后“合井”恢复成“合并”，验证旧快照是否仍能复用。

这些反例能区分：

- 真正通用的语义规划；
- 当前资料 34 的样本友好假设；
- 仅为历史 badcase 添加的容错。
