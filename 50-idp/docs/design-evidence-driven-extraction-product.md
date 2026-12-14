# 证据驱动的文档抽取：产品设计 + 技术契约

> 状态：设计稿，尚未实施。更新日期：2026-12-01。
> 本轮复审：补充生成结果的逐条证据契约；资源 ID、记录序号和算子列号统一 1 基；取消历史数据兼容，只验证最新链路。
>
> 本文把分类器、提取器、证据定位和入库接口收敛为一套可实施契约。当前阶段只重点解决“分类器 + 提取器”；规范、业务校验、置信度、人工复核和异常隔离后置。
>
> 关联文档：
> - [文档抽取的行业方案、架构定位与当前阶段边界](design-idp-industry-solutions.md)
> - [自然语言驱动的自动结构化处理方案](design-agentic-extraction.md)
> - [抽取规则与入库配置解耦设计](design-decoupled-extraction-loading.md)
> - [通用自然语言抽取方案：选表、选行与智能匹配](design-semantic-table-row-extraction.md)
> - [目标表综合评分硬编码问题与重构记录](design-table-scoring-refactor.md)

---

## 第一部分：先用大白话把产品讲清楚

### 1. 产品最终只输出两种形状

不管文档里面是表格、证照、重复表单还是一段文字，最终抽取结果都归一为：

| 输出形状 | 含义 | 例子 | 入库时的记录形式 |
|---|---|---|---|
| `form` | 一条记录，多个 KV 字段 | 企业名称、统一社会信用代码 | 一条记录通常对应目标表的一行 |
| `list` | 多条同结构记录 | 多行交易明细、多份营业执照 | 每条记录通常对应目标表的一行 |

数据库仍统一保存记录数组。`form` 在记录数组中只有一条记录，不另建一套存储模型。

```text
表格逐行抽取     → list[table_row]
单份表单抽取     → form
重复表单抽取     → list[form]
文本片段抽取     → form 中的一个文本字段，或 list 中的文本字段
```

因此：

- **重复表单不是第三种输出形状**，它是“表单记录列表”。
- **自由文本不是第三种输出形状**，它是字段值来源或字段类型。
- “总结”“改写”“生成结论”不是直接抽取，应标记为生成结果，不能伪装成原文抽取值；但生成结果必须记录每条结论依据的原文证据。
- 一份文档需要同时输出一张明细表和一个表单时，使用两条规则、两个抽取结果，不把两种记录结构塞进同一个结果。

### 2. 四个问题的明确结论

#### 2.1 重复表单、自由文本如何进入表单或列表

| 用户需求 | 路由任务形态 | 标准输出 | 后续入库方式 |
|---|---|---|---|
| 提取这家公司的企业名称和统一社会信用代码 | `field_form` | `form` | 两个 KV 映射到目标表两列 |
| 提取每页营业执照的企业名称和统一社会信用代码 | `repeated_forms` | `list[form]` | 每个表单映射为目标表一行 |
| 提取表格全部数据 | `table_records` | `list[table_row]` | 每条表格记录映射为目标表一行 |
| 提取合同中的违约条款原文 | `text_selection` | `form`，字段为长文本 | 映射到目标表的 `TEXT` 列 |
| 提取每份合同中的甲方、乙方和违约条款 | `repeated_forms` 或 `list[form]` | `list[form]` | 每份合同映射为目标表一行 |
| 总结这份合同的风险 | 生成任务，不属于直接抽取 | 单独的生成结果，逐条结论绑定证据 | 本期不承诺自动入库 |

生成结果使用独立的 `GeneratedResult` 契约：总结文本是生成值，`claims[].evidence_refs` 指向原文证据，`basis` 保存解析后的完整锚点。这样既知道“这是模型生成的”，也知道“每句话依据哪几段原文”。没有证据支撑的结论必须删除或标记为无依据，不能混入 RecordSet。

“自由文本”可以继续作为路由候选，因为它能提醒规划器不要强行套表格；但进入执行和入库层之前，必须落成一个明确字段，例如“违约条款”“备注”“异常描述”。

执行层增加通用的 `form_instances` 记录迭代策略：`field_form` 选择一个文档或区域实例，`repeated_forms` 选择多个页面或区域实例。它只是记录切分方式，不是第三种输出形状。新版本只保留 `row/key_value/group_by/form_instances` 的明确语义，不为旧规则增加兼容分支；原有的 `one_per_page`（按页切分）已移除，按页正文改由 `page_text` 算子写在表单字段内表达。

入库层不关心原文开始是表格还是自由文本，只关心三件事：

1. 这条记录对应一个什么业务对象；
2. 每个字段映射到目标表的哪一列；
3. 目标列类型是否兼容。

长文本应映射到 `TEXT` 列。若内容很长、需要独立检索或独立授权，应显式配置独立内容表；系统不自动拆表，也不自动建表。

#### 2.2 `p1:t1:r3:c2` 从哪里来，有什么用，旧格式又是什么

它不是某个商业产品的专有格式，而是常见的“资源层级地址”设计：用路径表达父子资源，类似页面 → 表格 → 行 → 单元格。

**旧格式当前长这样：**

`agent/semantic.py:83` 的 `_table_id()` 生成两种点号 ID：

```text
p2.t1          页面表中的表格引用
stitched.t0    跨页合并表引用
```

旧格式有两个容易误解的地方：

1. 它只定位到表格，不定位到单元格；
2. 它的数字来自候选表的 **0 基全局序号**，不是页面内的 1 基序号。`p2.t1` 应理解为“第 2 页来源的、候选列表中第 2 张表”，不能直观理解成“第 2 页第 2 张表”。

旧血缘也没有单元格 ID，而是把位置拆成多个字段：

```json
{
  "page": 2,
  "table_index": 1,
  "table_scope": "page",
  "cell_bbox": [80, 220, 600, 260],
  "raw_text": "上年年末余额"
}
```

**新版本统一改成冒号格式，所有数字统一从 1 开始：**

```text
p1             第 1 页
p1:b3          第 1 页的第 3 个版面块
p1:t1          第 1 页的第 1 张表
p1:t1:r3:c2    第 1 页第 1 张表的第 3 行第 2 列
p1:l1          第 1 页的第 1 个文本行
s1             第 1 张跨页合并表
s1:r3:c2       跨页合并表的第 3 行第 2 列，实际页码由单元格 page 决定
p1:g4          第 1 页的第 4 个文本区域
```

新格式中，页码、块号、表号、行号、列号、行 ID、区域号、合并表号和记录序号全部采用 **1 基**。执行算子参数中的 `column.index`、`row_filter.column.index` 也统一使用 1 基，不再出现“ID 从 1 开始、算子下标从 0 开始”的双轨规则。

这个 ID 的作用是：

- 规划器可以明确说“我要这一块”；
- 执行器可以重复找到同一来源；
- 前端可以高亮原文；
- 审计可以分清两个同名表格、两个相似字段。

它不是业务主键，也不是跨解析永久稳定的 ID。真正稳定的证据键是：

```text
(parse_fingerprint, source_id)
```

重新解析后，即使 local ID 相同，只要解析指纹变化，旧证据也不能静默绑定到新解析结果。按照探索阶段“轻装上阵”的决定，新版本不兼容旧点号 ID，也不做旧格式映射；新版本直接重新解析、重新规划和重新抽取。

#### 2.3 资料 34 的“彻底解决”如何定义

资料 34 的原始需求是：

> 抽取 合并股东权益变动表 25年上半年的所有数据

“彻底解决”不是让这一次结果碰巧正确，而是同时满足：

1. 生产代码没有资料号、文件名、固定页码、表序号、行号、样本 OCR 字符串或样本参考值特判；
2. 可复用规则不保存“合井”“第 2 页”“第 2 张表”等本次文档专属信息；
3. 单文档执行计划可以保存具体的 `p2:t1`、行筛选条件和字段映射，因为那是本次计划快照，不是通用规则；
4. 最终确认依赖选择器唯一命中、字段映射、行范围诊断和证据完整性，不依赖某个魔法分数单独放行；
5. OCR 把“合并”识别成“合井”、标题缺失、增加相似报表时，仍能通过多证据判断或进入澄清；
6. 本次执行的规则、计划和结果快照保持同一解析指纹，重跑时不混用旧计划；
7. 用自动化审计和扰动回归证明样本特征没有重新溜进生产逻辑。

因此，资料 34 的具体表 ID 可以出现在 **ExtractionPlan 和测试夹具** 中，但不能出现在 **RuleTemplate、评分公式、路由规则或执行器分支** 中。

#### 2.4 Paddle 解析层本期冻结

本期保留：

- 当前 PaddleOCR / PP-StructureV3 解析路线；
- 当前 `c1-structure/1` 解析契约；
- 当前页面、文本块、表格、单元格和坐标输出；
- 当前扫描件、文本层和 CSV 分流。

不引入 Docling、云 IDP 或其他解析引擎，不重做 OCR 和表格还原，不创建 `c1-structure/2`。

新方案只在现有解析产物上增加一个可派生的 **DocumentMap 投影**，用于稳定 ID、结构摘要和候选定位。投影不是新事实源，不能覆盖原始 `parse.json`。

---

## 第二部分：产品页面与交互设计

### 3. 用户看到的主流程

```mermaid
flowchart TD
    A[上传资料 + 自然语言需求] --> B[Paddle 解析]
    B --> C[DocumentMap：文档里有什么、在哪里]
    C --> D[路由：这次取哪部分、属于哪种任务]
    D --> E{是否需要用户选择或澄清}
    E -->|是| F[展示候选区域、候选表和原因]
    F --> D
    E -->|否| G[生成 ExtractionPlan]
    G --> H[干跑 + 结构门禁]
    H -->|不通过| F
    H -->|通过| I[保存可复用规则]
    I --> J[保存本次计划快照并执行]
    J --> K[展示表单或列表 + 原文证据]
    K --> L{用户是否要求入库}
    L -->|否| M[停在抽取结果]
    L -->|是| N[目标表推荐与字段映射]
    N --> O[用户确认后写入业务表]
```

### 4. 三个核心页面状态

#### 4.1 路由预览

用户输入需求后，先展示：

- 文档类型候选，例如财务报表、营业执照、合同；
- 任务形态，例如表格记录、表单字段、重复表单；
- 目标区域或目标表候选；
- 选择依据和排除理由；
- 是否需要澄清。

文档类型和任务形态必须分开展示。营业执照是文档类型，表单字段是任务形态，不能把两者放在同一个下拉框里互相替代。

#### 4.2 计划预览

展示：

- 输出形状：一个表单还是记录列表；
- 记录粒度：每页一份、每张表一行、每份证照一条；
- 输出字段及来源；
- 行范围或区域选择条件；
- 干跑样例；
- 结构门禁结果。

用户确认的是“这次取哪里、取什么”，不是直接编辑模型生成的 Python 代码。

#### 4.3 结果与证据

结果页按标准形状展示：

- `form`：KV 表单；
- `list`：表格或记录列表。

每个非空业务值都可以查看：

- 原文；
- 页码；
- 文本块、表格、单元格或区域 ID；
- bbox；
- 原图或矫正图坐标空间；
- 转换链；
- 派生值的输入来源。

证据完整只说明“值来自哪里”，不代表 OCR 一定识别正确，也不代表业务一定成立。业务正确性由后续校验和人工复核负责。

如果用户要求生成总结，结果页使用独立的“结论—证据”视图：每条结论展示引用的原文块、单元格或文本区域。生成值不进入表单/列表的业务字段，也不自动入库。

### 5. 当前阶段明确不做

- 不执行模型生成的任意 Python 或 Shell；
- 不替换 Paddle；
- 不建设通用工作流引擎；
- 不自动建业务表；
- 不自动拆分为多个入库目标；
- 不实现统一社会信用代码、金额勾稽等业务校验；
- 不建设人工复核队列、异常隔离和质量看板；
- 本期不实现总结生成，只保留 `GeneratedResult` 的证据契约。

---

## 第三部分：技术架构与核心契约

### 6. 分层职责

| 层 | 职责 | 不负责 |
|---|---|---|
| 解析层 | 文档里有什么、在哪里；输出文本、块、表格、坐标 | 判断本次业务目标 |
| 路由层 | 判断目标片段、文档类型和任务形态 | 直接生成最终业务值 |
| 规划层 | 把任务变成受限的来源、字段、记录粒度和算子计划 | 执行任意模型代码 |
| 执行层 | 按确定计划重复提取，产出值、原值和证据 | 依赖 LLM 临时发挥 |
| 证据层 | 保存来源 ID、原文、坐标、转换链和解析指纹 | 判断业务是否正确 |
| 结构门禁 | 检查计划可执行、来源可定位、输出形状正确 | 替代业务校验 |
| 入库层 | 推荐目标表、映射字段、确认后写入 | 改变抽取事实 |

核心原则保持不变：

> LLM 可以决定“应该看哪块、如何组合”；实际值必须由 OCR/版面层提供可定位的证据锚点。

模型可以提出字段语义、目标区域、候选表和提取计划，但执行器必须从 DocumentMap 解析出实际来源，并读取 OCR/版面层中的值。模型给出的字符串只能作为候选，不能绕过证据直接成为最终业务值。

### 7. 五个核心对象

| 对象 | 回答的问题 | 是否包含文档专属 ID | 生命周期 |
|---|---|---|---|
| `DocumentMap` | 文档里有什么、在哪里 | 是 | 由当前解析产物派生 |
| `RouteDecision` | 这次应该取哪部分、按什么任务处理 | 是，目标片段和候选 | 一次路由决策 |
| `RuleTemplate` | 同类任务通常怎么找、怎么抽 | 否 | 可复用规则 |
| `ExtractionPlan` | 本次具体取哪个块、哪张表、哪些字段 | 是 | 绑定解析指纹和规则快照 |
| `RecordSet` | 最终实际抽到了什么 | 值来自计划，证据指向来源 | 当前抽取结果 |

```text
parse.json
   └─ DocumentMap
        └─ RouteDecision
             └─ RuleTemplate + 文档实例化
                  └─ ExtractionPlan
                       └─ 确定性执行
                            └─ RecordSet + Evidence
```

### 8. `DocumentMap` 契约

`DocumentMap` 是 `c1-structure/1` 的只读投影，不写入新表，也不替换 `parse.json`。

```json
{
  "schema": "c1-document-map/1",
  "parse_fingerprint": "sha256:...",
  "source_schema": "c1-structure/1",
  "pages": [
    {
      "id": "p1",
      "index": 1,
      "size": [2480, 3508],
      "space": "source",
      "text_count": 86,
      "block_count": 12,
      "table_ids": ["p1:t1", "p1:t2"]
    }
  ],
  "blocks": [
    {
      "id": "p1:b3",
      "page": 1,
      "role": "text",
      "bbox": [120, 80, 900, 140],
      "text": "合并股东权益变动表"
    }
  ],
  "lines": [
    {
      "id": "p1:l1",
      "page": 1,
      "bbox": [120, 80, 900, 140],
      "box": [[120, 80], [900, 80], [900, 140], [120, 140]],
      "text": "合并股东权益变动表"
    }
  ],
  "tables": [
    {
      "id": "p1:t1",
      "page": 1,
      "scope": "page",
      "title": "合并股东权益变动表",
      "bbox": [80, 180, 2380, 1600],
      "row_count": 30,
      "col_count": 2,
      "header_paths": [["项目"], ["2025年1月1日余额"]],
      "cell_id_pattern": "p1:t1:r{row}:c{col}"
    }
  ],
  "regions": [
    {
      "id": "p1:g4",
      "page": 1,
      "bbox": [1100, 160, 2380, 900],
      "text": "企业名称：示例公司"
    }
  ]
}
```

约束：

- 上述 JSON 为节省篇幅只展示部分页、块和表，实际响应包含当前解析的全部资源；
- 所有资源 ID 的数字段统一使用 1 基索引；
- `parse_fingerprint` 由原件 SHA-256、解析器版本、解析参数和规范化后的结构内容共同计算；
- 指纹计算排除耗时、运行时间等易变字段；
- ID 只在同一解析指纹内有效；
- 块、表、区域都保留 `page`、`space` 和 `bbox`；
- 文本行保留原始四点 `box`，同时提供由其计算的轴对齐 `bbox`；
- 区域可以是页、块、表或相邻文本的确定性组合；几何区域的 ID 由页码和量化 bbox 生成，区域定义随计划快照保存；
- 跨页合并表使用 `s1`，其单元格实际页码来自单元格 `page`；
- 摘要只放标题、表头、少量样例和计数，不把整份文档无界塞给模型；
- DocumentMap 可由 parse.json 随时重建，不增加 `c1_parse_run`。

### 9. `RouteDecision` 契约

```json
{
  "schema": "c1-route-decision/1",
  "parse_fingerprint": "sha256:...",
  "status": "tentative",
  "document_types": [
    {"code": "financial_statement", "label": "财务报表", "evidence": ["p2:b1"]}
  ],
  "task_shape": "table_records",
  "output": {
    "shape": "list",
    "item_kind": "table_row",
    "record_unit": "table_row"
  },
  "targets": [
    {"source_id": "p2:t1", "kind": "table", "role": "record_source"}
  ],
  "candidates": [
    {
      "task_shape": "table_records",
      "targets": ["p2:t1"],
      "reasons": ["标题匹配", "表头包含期间列", "上下文说明合并口径"],
      "rejected": []
    }
  ],
  "needs_clarification": false,
  "question": null,
  "decision_source": ["deterministic_features", "llm_semantic_rerank"]
}
```

路由状态：

| 状态 | 含义 |
|---|---|
| `tentative` | 初始假设，等待提取器验证 |
| `confirmed` | 干跑和结构门禁通过 |
| `rejected` | 提取路径失败，需要尝试其他候选 |
| `ambiguous` | 多个候选无法区分，需要用户澄清 |

本期不把分数解释为概率。路由诊断可以输出特征命中、候选顺序和证据，但最终放行由结构门禁负责。

### 10. `RuleTemplate` 与 `ExtractionPlan` 的分离

#### 10.1 可复用规则

规则保存通用方法，不保存本次文档的具体位置。

```json
{
  "task_shape": "table_records",
  "selector_policy": {
    "mode": "semantic_multi_evidence",
    "require_unique": true,
    "on_missing": "clarify",
    "on_ambiguous": "clarify"
  },
  "output_schema": {
    "shape": "list",
    "item_kind": "table_row",
    "record_unit": "table_row",
    "fields": [
      {"name": "项目", "type": "text", "required": false}
    ]
  },
  "fields": [
    {
      "target": "项目",
      "pipeline": [{"op": "cell", "source": "main", "column": {"index": 1}}]
    }
  ],
  "records": {
    "strategy": "row",
    "source_ref": "main"
  }
}
```

规则中可以保留业务字段语义、记录粒度和通用选择策略，但不能包含：

- 资料 ID；
- 文件名；
- 固定页码；
- 固定表序号；
- 固定行号；
- 本次 OCR 的错字字符串；
- 样本参考值。

#### 10.2 单文档执行计划

计划绑定具体文档和解析指纹。

```json
{
  "schema": "c1-extraction-plan/1",
  "parse_fingerprint": "sha256:...",
  "rule_id": 12,
  "rule_snapshot": {"name": "财务报表明细抽取", "task_shape": "table_records"},
  "route": {
    "task_shape": "table_records",
    "target_source_ids": ["p2:t1"]
  },
  "sources": [
    {
      "ref": "main",
      "source_kind": "table",
      "source_id": "p2:t1",
      "selector": {"kind": "source_id", "value": "p2:t1"}
    }
  ],
  "record_unit": "table_row",
  "fields": [
    {
      "target": "项目",
      "pipeline": [{"op": "cell", "source": "main", "column": {"index": 1}}]
    }
  ],
  "row_filter": {
    "where": [
      {"column": {"index": 1}, "op": "date_between", "start": "2025-01-01", "end": "2025-06-30"}
    ]
  },
  "gate": {"status": "passed", "blocking_errors": []}
}
```

规则回答“怎么找”，计划回答“这次找到哪里”。复用到新文档时，必须重新路由、重新生成计划，不能把旧文档的 `p2:t1` 当成通用规则。

### 11. `RecordSet` 标准输出契约

新版本使用 `c1-structure-records/2`。本阶段不兼容旧 records 契约，统一采用 1 基记录序号、标准输出形状和完整证据字段。

```json
{
  "schema": "c1-structure-records/2",
  "extract_result_id": 60,
  "parse_fingerprint": "sha256:...",
  "output": {
    "shape": "list",
    "item_kind": "form",
    "record_unit": "form_instance"
  },
  "route_snapshot": {
    "task_shape": "repeated_forms",
    "status": "confirmed"
  },
  "records": [
    {
      "index": 1,
      "record_kind": "form",
      "values": {
        "企业名称": "示例公司",
        "统一社会信用代码": "913XXXXXXXXXXXXXX"
      },
      "original": {
        "企业名称": "示例公司",
        "统一社会信用代码": "913XXXXXXXXXXXXXX"
      },
      "lineage": {
        "企业名称": [
          {
            "source_kind": "region",
            "source_id": "p1:g4",
            "anchor_role": "value",
            "parse_fingerprint": "sha256:...",
            "page": 1,
            "space": "source",
            "bbox": [1100, 180, 2300, 230],
            "raw_text": "示例公司",
            "input_refs": [],
            "transforms": [{"op": "trim", "args": {}}]
          }
        ],
        "统一社会信用代码": [
          {
            "source_kind": "region",
            "source_id": "p1:g5",
            "anchor_role": "value",
            "parse_fingerprint": "sha256:...",
            "page": 1,
            "space": "source",
            "bbox": [1100, 260, 2300, 310],
            "raw_text": "913XXXXXXXXXXXXXX",
            "input_refs": [],
            "transforms": [{"op": "trim", "args": {}}]
          }
        ]
      },
      "derivation": {
        "企业名称": {
          "inputs": ["p1:g4"],
          "transforms": [{"op": "trim", "args": {}}]
        },
        "统一社会信用代码": {
          "inputs": ["p1:g5"],
          "transforms": [{"op": "trim", "args": {}}]
        }
      },
      "review": {"state": "pending", "at": null}
    }
  ],
  "files": [
    {
      "file_id": 34,
      "name": "示例资料.pdf",
      "records": [
        {
          "index": 1,
          "record_kind": "form",
          "values": {
            "企业名称": "示例公司",
            "统一社会信用代码": "913XXXXXXXXXXXXXX"
          },
          "original": {
            "企业名称": "示例公司",
            "统一社会信用代码": "913XXXXXXXXXXXXXX"
          },
          "lineage": {
            "企业名称": [
              {
                "source_kind": "region",
                "source_id": "p1:g4",
                "anchor_role": "value",
                "parse_fingerprint": "sha256:...",
                "page": 1,
                "space": "source",
                "bbox": [1100, 180, 2300, 230],
                "raw_text": "示例公司",
                "input_refs": [],
                "transforms": [{"op": "trim", "args": {}}]
              }
            ],
            "统一社会信用代码": [
              {
                "source_kind": "region",
                "source_id": "p1:g5",
                "anchor_role": "value",
                "parse_fingerprint": "sha256:...",
                "page": 1,
                "space": "source",
                "bbox": [1100, 260, 2300, 310],
                "raw_text": "913XXXXXXXXXXXXXX",
                "input_refs": [],
                "transforms": [{"op": "trim", "args": {}}]
              }
            ]
          },
          "derivation": {
            "企业名称": {
              "inputs": ["p1:g4"],
              "transforms": [{"op": "trim", "args": {}}]
            },
            "统一社会信用代码": {
              "inputs": ["p1:g5"],
              "transforms": [{"op": "trim", "args": {}}]
            }
          },
          "review": {"state": "pending", "at": null}
        }
      ]
    }
  ]
}
```

说明：

- 示例中的企业名称和信用代码只是格式演示，不是真实业务数据；
- `form` 仍然保存在 `records` 数组中，只是数组长度固定为 1；
- `list[form]` 的每条记录 `record_kind=form`；
- `list[table_row]` 的每条记录 `record_kind=table_row`；
- `original` 永远保留抽取原值，人工编辑只改 `values`；
- `lineage` 指向原始证据，不因人工编辑而改变；
- `derivation` 记录字段级输入和转换链，多源聚合、计算字段必须填写；
- 空值字段由规则明确允许为空；非空字段没有证据时不能通过结构门禁。

### 12. EvidenceAnchor 最小契约

| 字段 | 必填 | 说明 |
|---|---|---|
| `parse_fingerprint` | 是 | 解析快照指纹 |
| `source_kind` | 是 | `cell/row/block/text_line/region/page/derived` |
| `source_id` | 是 | DocumentMap 中的资源 ID |
| `anchor_role` | 是 | `value/label/input` |
| `page` | 是 | 实际来源页码 |
| `space` | 是 | `source/rectified` |
| `bbox` | 是 | 当前坐标空间中的 `[x0,y0,x1,y1]` |
| `raw_text` | 是 | OCR 或文本层原文 |
| `input_refs` | 派生值必填 | 输入证据 ID 列表 |
| `transforms` | 派生值必填 | 按执行顺序记录的转换算子及参数 |

KV 抽取通常保留两个锚点：

```json
{
  "企业名称": [
    {"anchor_role": "label", "source_id": "p1:g3", "raw_text": "企业名称"},
    {"anchor_role": "value", "source_id": "p1:g4", "raw_text": "示例公司"}
  ]
}
```

前端可以同时高亮标签和值，但业务值必须来自 `value` 锚点。

#### 12.1 `GeneratedResult`：生成结果也必须有依据

总结、改写和风险分析使用独立契约，不写入 RecordSet 的 `values`。每条结论必须引用至少一条原文证据；无法找到依据的结论不进入最终生成结果。

```json
{
  "schema": "c1-generated-result/1",
  "kind": "risk_summary",
  "value": "合同约定的违约责任不够明确，建议补充具体赔偿计算方式。",
  "claims": [
    {
      "claim_id": "c1",
      "text": "违约责任约定不明确",
      "status": "supported",
      "evidence_refs": ["p2:b5", "p2:t1:r3:c2"]
    },
    {
      "claim_id": "c2",
      "text": "建议补充赔偿计算方式",
      "status": "supported",
      "evidence_refs": ["p2:b5"]
    }
  ],
  "basis": {
    "p2:b5": {
      "source_kind": "block",
      "source_id": "p2:b5",
      "parse_fingerprint": "sha256:...",
      "page": 2,
      "space": "source",
      "bbox": [100, 300, 900, 520],
      "raw_text": "违约方应承担相应责任。"
    },
    "p2:t1:r3:c2": {
      "source_kind": "cell",
      "source_id": "p2:t1:r3:c2",
      "parse_fingerprint": "sha256:...",
      "page": 2,
      "space": "source",
      "bbox": [80, 220, 600, 260],
      "raw_text": "违约责任"
    }
  },
  "generation": {
    "model": "configured-model",
    "prompt_version": "risk-summary-v1",
    "created_at": "2026-12-01T08:00:00Z"
  },
  "warnings": []
}
```

约束：

- `claims[].evidence_refs` 只能引用当前解析指纹下可解析的证据；
- `basis` 保存完整锚点，避免只有 ID、没有原文；
- 生成值不能伪装成抽取值，也不能自动写入业务表；
- 聊天场景可暂存到现有 `c1_chat_message.payload_json`，本期不新增生成结果表；
- 本期只保留契约，不实现总结模型或生成 API。

### 13. `GateResult` 结构门禁契约

结构门禁不是业务校验，不检查金额是否勾稽、统一社会信用代码是否合法，只检查“这次抽取是否被正确执行并且可回溯”。

```json
{
  "schema": "c1-extraction-gate/1",
  "status": "passed",
  "checks": [
    {"code": "route_resolved", "status": "passed", "message": ""},
    {"code": "selector_unique", "status": "passed", "message": ""},
    {"code": "output_shape_valid", "status": "passed", "message": ""},
    {"code": "field_contract_valid", "status": "passed", "message": ""},
    {"code": "record_cardinality_valid", "status": "passed", "message": ""},
    {"code": "evidence_complete", "status": "passed", "message": ""},
    {"code": "fingerprint_match", "status": "passed", "message": ""},
    {"code": "derivation_complete", "status": "passed", "message": ""}
  ],
  "blocking_errors": [],
  "warnings": [],
  "metrics": {
    "record_count": 1,
    "field_count": 2,
    "nonempty_value_count": 2,
    "anchored_value_count": 2,
    "anchor_coverage": 1.0
  }
}
```

门禁状态：

| 状态 | 行为 |
|---|---|
| `passed` | 可保存为可执行结果 |
| `warning` | 可继续，但必须展示警告；不允许掩盖缺字段或来源异常 |
| `clarification_required` | 停止自动执行，展示候选并询问用户 |
| `blocked` | 停止执行，返回明确错误 |

最低阻断条件：

- 路由未确认或目标不唯一；
- 计划中的 source ID 不存在；
- 解析指纹不一致；
- 输出形状与规则声明不一致；
- 出现未注册算子或越界字段；
- 非空字段没有证据；
- 证据页码、空间或 bbox 无效；
- 派生字段缺少输入或转换链；
- 记录数量与声明的记录粒度明显冲突；
- 依赖未批准的兜底路径补出了业务值。

---

## 第四部分：数据库 JSON 字段设计

### 14. 总体原则

新版本直接使用最终表结构，不建设历史兼容层、双读双写或旧数据迁移：

- 不增加 `c1_extract_plan`；
- 不增加 `c1_parse_run`；
- 不增加规则版本表；
- 不增加独立 RecordSet 表；
- 不改变“同一文档同一规则只保留一个当前结果”；
- 不改变“一个抽取结果最多绑定一个入库目标”。

数据库继续是唯一事实源。本次执行的 `rule_snapshot_json`、`route_snapshot_json`、`plan_snapshot_json`、`values_json`、`original_json` 和血缘必须保持同一解析指纹。

### 15. `c1_extract_rule`

现有 `output_schema_json` 和 `extraction_spec_json` 已足够承载规则扩展，不新增规则列。

| JSON 字段 | 新增内容 | 约束 |
|---|---|---|
| `output_schema_json` | `shape`、`item_kind`、`record_unit`、字段契约 | 描述输出形状和字段，不含文档专属 ID |
| `extraction_spec_json` | `task_shape`、`selector_policy`、`records`、`fields` | 描述通用抽取方法，不含固定页码和表序号 |
| `validation_report_json` | 路由诊断、干跑摘要、结构门禁摘要 | 是参考文档上的诊断，不是其他文档的执行结果 |
| `reference_doc_ids_json` | 保持现状 | 只记录参考文档，不把参考文档 ID 当执行条件 |

规则 JSON 示例：

```json
{
  "output_schema_json": {
    "shape": "form",
    "item_kind": "form",
    "record_unit": "document_form",
    "fields": [
      {"name": "企业名称", "type": "text", "required": false},
      {"name": "统一社会信用代码", "type": "text", "required": false}
    ]
  },
  "extraction_spec_json": {
    "extraction_mode": "complex",
    "task_shape": "field_form",
    "selector_policy": {
      "mode": "semantic_multi_evidence",
      "require_unique": true,
      "on_missing": "clarify",
      "on_ambiguous": "clarify"
    },
    "records": {
      "strategy": "form_instances",
      "instance_selector": {"scope": "document"}
    },
    "fields": [
      {
        "target": "企业名称",
        "pipeline": [{"op": "kv", "source": "texts", "label": "企业名称", "direction": "right"}]
      },
      {
        "target": "统一社会信用代码",
        "pipeline": [{"op": "kv", "source": "texts", "label": "统一社会信用代码", "direction": "right"}]
      }
    ]
  }
}
```

### 16. `c1_extract_result`

新版本 `c1_extract_result` 直接包含以下快照字段：

| 列 | 类型 | 说明 |
|---|---|---|
| `route_snapshot_json` | JSON | 本次路由决策快照 |
| `plan_snapshot_json` | JSON | 本次 ExtractionPlan 快照 |
| `parse_fingerprint` | `varchar(80)` | 计划绑定的解析指纹，带 `sha256:` 前缀 |
| `gate_result_json` | JSON | 本次结构门禁结果 |

现有字段继续使用：

| 列 | 说明 |
|---|---|
| `rule_snapshot_json` | 执行时完整规则快照，本次执行不再修改 |
| `status` | `pending/running/ready/failed`，门禁未通过不进入 `ready` |
| `record_count` | 当前记录数 |
| `error` | 执行或门禁失败原因 |

执行顺序：

1. 创建运行中结果；
2. 校验解析指纹；
3. 保存 `route_snapshot_json`、`plan_snapshot_json` 和 `parse_fingerprint`；
4. 干跑并保存 `gate_result_json`；
5. 门禁通过后执行；
6. 原子替换该结果的记录、字段、血缘、绑定和回执；
7. 更新结果状态和记录数。

### 17. `c1_extract_record`

建议增加一个 JSON payload 列：

| 列 | 类型 | 说明 |
|---|---|---|
| `derivation_json` | JSON | 字段级输入证据和转换链 |

`values_json`、`original_json`、`review_reason_json` 继续承担当前值、原值和审核原因；`record_index` 从 1 开始，与 API 中的 `records[].index` 一致。

```json
{
  "实收资本合计": {
    "inputs": ["p2:t1:r8:c1", "p2:t1:r9:c1"],
    "transforms": [
      {"op": "number", "args": {}},
      {"op": "sum", "args": {}}
    ]
  }
}
```

人工编辑只更新 `values_json` 和字段投影，不更新 `original_json`、`derivation_json` 或血缘。

### 18. `c1_extract_record_lineage`

新版本直接使用统一证据结构，不再保留 `table_index/table_scope/cell_bbox` 等旧定位字段：

| 列 | 类型 | 说明 |
|---|---|---|
| `record_id` | bigint | 所属抽取记录 |
| `field_name` | varchar(128) | 中文字段名 |
| `region_seq` | int | 证据顺序，从 1 开始 |
| `source_kind` | varchar(16) | `cell/row/block/text_line/region/page/derived` |
| `source_id` | varchar(160) | DocumentMap 资源 ID |
| `anchor_role` | varchar(16) | `value/label/input` |
| `parse_fingerprint` | varchar(80) | 该证据对应的解析指纹 |
| `page` | int | 实际来源页码，从 1 开始 |
| `space` | varchar(16) | `source/rectified` |
| `bbox` | varchar(128) | `[x0,y0,x1,y1]` JSON 字符串 |
| `raw_text` | text | OCR 或文本层原文 |
| `input_refs_json` | JSON | 派生值输入 ID |
| `transforms_json` | JSON | 转换链 |

唯一键为 `(record_id, field_name, region_seq)`，`region_seq` 从 1 开始。

### 19. 新版本切换原则

本期不兼容历史数据，也不设计旧格式映射、默认值推断或双读层：

- 旧点号 ID 不转换，直接重新解析；
- 旧规则不自动升级，直接按新契约重新生成；
- 旧抽取结果不混入新结果，直接重新抽取；
- 旧血缘不回填，直接由新执行器生成；
- 新环境以最新表结构和最新契约为准，验证通过后再逐步替换旧环境。

这样可以把实现范围收敛到一条最新链路，避免为探索阶段付出长期兼容成本。

---

## 第五部分：API 请求与响应

### 20. 现有 API 与新增 API

| API | 状态 | 用途 |
|---|---|---|
| `POST /api/agent/generate-rule` | 改造 | 自然语言生成规则，内部先路由再规划 |
| `POST /api/sources/{file_id}/route-preview` | 新增 | 预览文档类型、任务形态和目标候选 |
| `POST /api/sources/{file_id}/extraction-plan/preview` | 新增 | 预览计划、干跑样例和结构门禁 |
| `POST /api/extract-rules` | 扩展 | 保存包含任务形态和输出形状的规则 |
| `POST /api/sources/{file_id}/extract` | 改造 | 执行前生成并保存本次计划快照和门禁 |
| `POST /api/extract-results/{extract_result_id}/rerun` | 改造 | 校验指纹后按计划重跑 |
| `GET /api/extract-results/{extract_result_id}` | 扩展 | 返回标准输出、证据、路由和计划快照 |
| `POST /api/extract-results/{extract_result_id}/load-plan` | 保持 | 只读业务库并生成映射建议 |
| `POST /api/extract-results/{extract_result_id}/load-plan/apply` | 保持 | 按现有确认边界应用入库计划 |

### 21. 路由预览

请求：

```http
POST /api/sources/34/route-preview
Content-Type: application/json
```

```json
{
  "prompt": "抽取合并股东权益变动表25年上半年的所有数据",
  "doc_type_hint": null,
  "region_hints": []
}
```

响应：

```json
{
  "ok": true,
  "parse_fingerprint": "sha256:...",
  "decision": {
    "status": "tentative",
    "document_types": [{"code": "financial_statement", "label": "财务报表"}],
    "task_shape": "table_records",
    "output": {"shape": "list", "item_kind": "table_row", "record_unit": "table_row"},
    "targets": [{"source_id": "p2:t1", "kind": "table", "role": "record_source"}],
    "needs_clarification": false,
    "question": null,
    "candidates": [
      {
        "task_shape": "table_records",
        "targets": ["p2:t1"],
        "reasons": ["标题匹配", "表头包含2025年期间", "上下文说明合并口径"]
      }
    ]
  },
  "document_map_summary": {
    "page_count": 4,
    "block_count": 35,
    "table_count": 4
  }
}
```

### 22. 抽取计划预览

请求：

```http
POST /api/sources/34/extraction-plan/preview
Content-Type: application/json
```

```json
{
  "prompt": "抽取合并股东权益变动表25年上半年的所有数据",
  "route_decision": {
    "task_shape": "table_records",
    "target_source_ids": ["p2:t1"]
  },
  "dry_run": true
}
```

响应（为压缩篇幅，`fields` 仅展示一个字段；实际响应包含全部 10 个字段）：

```json
{
  "ok": true,
  "parse_fingerprint": "sha256:...",
  "plan": {
    "schema": "c1-extraction-plan/1",
    "sources": [{"ref": "main", "source_kind": "table", "source_id": "p2:t1"}],
    "record_unit": "table_row",
    "fields": [
      {"target": "项目", "pipeline": [{"op": "cell", "source": "main", "column": {"index": 1}}]}
    ],
    "row_filter": {
      "where": [{"column": {"index": 1}, "op": "date_between", "start": "2025-01-01", "end": "2025-06-30"}]
    }
  },
  "gate": {
    "status": "passed",
    "blocking_errors": [],
    "warnings": [],
    "metrics": {"record_count": 15, "field_count": 10, "anchor_coverage": 1.0}
  },
  "sample_records": [
    {
      "index": 1,
      "values": {"项目": "上年年末余额"},
      "lineage": {
        "项目": [{"source_id": "p2:t1:r1:c1", "page": 2, "bbox": [80, 220, 600, 260], "raw_text": "上年年末余额"}]
      }
    }
  ]
}
```

预览接口不写规则、不写抽取结果、不写业务库。

### 23. 保存规则

继续使用：

```http
POST /api/extract-rules
```

请求在现有字段上增加规则级信息：

```json
{
  "name": "财务报表明细抽取",
  "description": "按目标表名、期间和口径抽取明细",
  "output_schema_json": {
    "shape": "list",
    "item_kind": "table_row",
    "record_unit": "table_row",
    "fields": [{"name": "项目", "type": "text"}]
  },
  "extraction_spec_json": {
    "extraction_mode": "complex",
    "task_shape": "table_records",
    "selector_policy": {"mode": "semantic_multi_evidence", "require_unique": true},
    "records": {"strategy": "row", "source_ref": "main"},
    "fields": [{"target": "项目", "pipeline": [{"op": "cell", "source": "main", "column": {"index": 1}}]}]
  },
  "reference_doc_ids_json": [34],
  "validation_report_json": {"dry_run": {"record_count": 15}, "gate": {"status": "passed"}}
}
```

保存规则时不保存 `p2:t1` 等文档专属来源 ID。

### 24. 执行抽取

继续使用：

```http
POST /api/sources/34/extract
```

```json
{
  "rule_id": 12,
  "force": false
}
```

执行结果：

```json
{
  "ok": true,
  "extract_result_id": 60,
  "status": "ready",
  "record_count": 15,
  "output": {"shape": "list", "item_kind": "table_row", "record_unit": "table_row"},
  "gate": {"status": "passed", "blocking_errors": []}
}
```

执行服务内部完成：

```text
读取当前 parse.json
→ 计算/校验 parse_fingerprint
→ 按规则重新路由
→ 实例化 ExtractionPlan
→ 保存计划和路由快照
→ 干跑 + 结构门禁
→ 确定性执行
→ 原子保存 RecordSet 和 Evidence
```

### 25. 查询抽取结果

`GET /api/extract-results/{extract_result_id}` 在现有 `result` 和 `load_binding` 之外返回路由、计划、门禁和标准记录集。以下响应省略 `record_set.records` 的明细：

```json
{
  "ok": true,
  "result": {
    "id": 60,
    "doc_id": 34,
    "rule_id": 12,
    "status": "ready",
    "parse_fingerprint": "sha256:...",
    "route_snapshot": {"task_shape": "repeated_forms", "status": "confirmed"},
    "plan_snapshot": {"sources": [{"ref": "main", "source_id": "p1:t1"}]},
    "gate_result": {"status": "passed", "blocking_errors": []}
  },
  "record_set": {
    "schema": "c1-structure-records/2",
    "output": {"shape": "list", "item_kind": "form", "record_unit": "form_instance"},
    "records": []
  },
  "load_binding": null
}
```

### 26. 重跑与错误语义

`POST /api/extract-results/{extract_result_id}/rerun` 增加指纹校验：

| HTTP 状态 | 错误码 | 场景 |
|---|---|---|
| `400` | `invalid_request` | 请求字段或类型非法 |
| `404` | `not_found` | 文档、规则或结果不存在 |
| `409` | `parse_fingerprint_mismatch` | 当前解析与计划快照不一致 |
| `409` | `selector_not_unique` | 目标表或目标区域不再唯一 |
| `422` | `gate_blocked` | 结构门禁阻断 |
| `422` | `clarification_required` | 需要用户选择候选 |
| `503` | `dependency_unavailable` | 数据库或必要模型服务不可用 |

不允许在指纹不一致时静默把旧 ID 绑定到新解析结果，也不允许通过“随便找第一张表”保证重跑成功。

---

## 第六部分：模块改造清单

### 27. 解析层：本期不改

| 模块 | 本期动作 |
|---|---|
| `pipeline/engines.py` | 不改，继续使用 Paddle / PP-StructureV3 |
| `pipeline/ppstruct.py` | 不改解析算法 |
| `pipeline/structure.py` | 不改表格还原逻辑 |
| `adapter/base.py` | 保留 `c1-structure/1`；如确需补充派生投影，放在独立 DocumentMap 模块 |

### 28. 新增模块

| 模块 | 职责 | 优先级 |
|---|---|---|
| `agent/document_map.py` | 从 parse.json 派生页、块、表、区域、单元格 ID 和解析指纹 | P0 |
| `agent/router.py` | 确定性候选 + 语义消歧，输出 RouteDecision | P0 |
| `agent/planners.py` | 按 `table_records/field_form/repeated_forms/text_selection` 生成计划 | P0 |
| `agent/gate.py` | 计划、干跑结果和证据结构门禁 | P0 |

`planners.py` 先保持单模块，只有任务形态明显增长后再拆分，不提前建设插件系统。

### 29. 改造现有模块

| 模块 | 改造内容 |
|---|---|
| `agent/semantic.py` | 保留表格画像、期间解析和通用匹配；移除规划器对 `row` 的强制；旧 `_table_id` 由 DocumentMap 的 1 基冒号 ID 替代 |
| `agent/rule_author.py` | 改为 `route → plan → materialize rule → dry-run/gate`；不再先让模型自由生成完整规则 |
| `agent/validate.py` | 复用现有 `dry_run` 和锚点覆盖率，升级为 GateResult；区分结构问题和业务问题 |
| `agent/rule_reuse.py` | 复用前检查任务形态、输出形状、选择策略和文档匹配；不复用文档专属计划 |
| `collect.py` | 重写 `_anchor`，统一写入 source ID、指纹、角色、空间和 bbox，不保留旧定位字段 |
| `collect_logic/_common.py` | 统一 EvidenceAnchor 构造和去重 |
| `collect_logic/engine.py` | 记录增加 `record_kind`、`derivation`；增加 `form_instances` 实例迭代，允许表单和列表标准输出 |
| `collect_logic/ops/source.py` | `block/region_text/page_text/row/cell` 产生通用证据 |
| `collect_logic/ops/kv.py` | KV 同时保留 label/value 锚点；值锚点用于业务值 |
| `collect_logic/ops/transform.py` | 记录转换步骤和输入引用，支持派生值回溯 |
| `auto_service.py` | 自动处理插入路由、计划、门禁；禁止未确认的逐行兜底悄悄补值 |
| `store/catalog` | 规则 JSON 校验、结果快照字段读写、指纹冲突处理 |
| `store/content_db.py` | 保存和读取新证据列、`derivation_json`、路由/计划/门禁快照 |
| `app.py` | 新增预览 API，扩展生成、执行、重跑和结果详情 |
| `web/extract.js` | 增加任务形态、输出形状、路由候选和计划预览 |
| `web/preview.js` | 支持块、区域、KV 双锚点和转换链高亮 |
| 聊天阶段卡片 | 展示路由、计划、门禁和标准输出形状 |

### 30. 测试清单

| 测试层 | 必测内容 |
|---|---|
| DocumentMap 单测 | ID 唯一、1 基索引、跨页表、指纹稳定性 |
| 路由单测 | 文档类型与任务形态分离、候选澄清、无标题文档 |
| 规划器单测 | 表格、表单、重复表单、文本字段四类计划 |
| 执行器单测 | 1 基列号、KV 双锚点、派生输入、空值规则 |
| 门禁单测 | 无证据、错指纹、重复选择器、形状不符、未注册算子 |
| 存储单测 | 新结构往返、原子替换、人工编辑不改原值和证据 |
| API 测试 | 预览不写库、执行保存快照、重跑指纹冲突、错误码 |
| UI 测试 | 表单/列表展示、原文高亮、矫正图切换、澄清流程 |
| 硬编码审计 | 生产代码和可复用规则不含样本 ID、OCR 字符串、固定位置 |
| 生成结果契约测试 | 每条结论至少一个证据，basis 可解析，无依据结论不输出 |
| 扰动回归 | 标题变化、OCR 错字、相似表、跨页表、无标题、版式变化 |

---

## 第七部分：两个目标 case 的方案复查

### 31. 资料 34：抽取 2024 年上半年所有数据

原始需求：

> 抽取 合并股东权益变动表 2024年上半年的所有数据

**复查结论：目标方案在契约层面可以满足，但当前尚未实现，不能宣称已经实测通过。** 关键不是把 2025 改成 2024，而是期间必须作为通用参数进入路由、规划和门禁。

实现逻辑：

1. Paddle 解析后生成 DocumentMap，所有资源使用 1 基冒号 ID，并计算解析指纹。
2. 需求解析把“2024年上半年”转为 `2024-01-01` 至 `2024-06-30`，不把年份写进代码。
3. 路由综合表标题、表头、上下文、报表口径和期间特征生成候选；“合并”与“合井”只作为当前 OCR 证据，不写成固定选择器。
4. 只有唯一目标表通过时才确认；如果合并表和单体表都有 2024 年数据，必须利用口径证据区分，证据不足则澄清。
5. 规划器检查实际布局并编译具体行/列策略：
   - 期间作为行标签：定位 `2024年1月1日` 与 `2024年6月30日`，保留两者及中间全部行；
   - 期间作为列：选择 2024 年上半年对应列；
   - 每行有业务日期：使用 `date_between(2024-01-01, 2024-06-30)`。
6. “所有数据”展开为目标期间内的全部业务字段。多层表头保留完整路径，辅助空列和序号列按字段契约排除。
7. 干跑检查首行、末行、中间行、字段数和样例；记录数由文档决定，不把 15 行写死。
8. 结构门禁检查目标唯一、期间边界、输出形状、字段映射和每个值的单元格证据。
9. 执行器生成 `list[table_row]`，计划快照保存本次具体 source ID 和期间条件。

如果文档中不存在 2024 年期间证据，门禁必须阻断并提示“目标期间不存在或无法定位”，不能静默返回 2025 年数据。

假设目标表恰好是第 2 页第 1 张表，计划片段可示意为：

```json
{
  "task_shape": "table_records",
  "output": {"shape": "list", "item_kind": "table_row", "record_unit": "table_row"},
  "sources": [{"ref": "main", "source_kind": "table", "source_id": "p2:t1"}],
  "period": {"start": "2024-01-01", "end": "2024-06-30"},
  "row_filter": {
    "kind": "period_block",
    "period": {"start": "2024-01-01", "end": "2024-06-30"},
    "label_column": {"index": 1}
  }
}
```

这里的 `p2:t1` 只是示例，实际 ID 必须由 DocumentMap 得出。

验收重点：

| 项目 | 要求 |
|---|---|
| 目标表 | 选中合并股东权益变动表，不混入单体或无关表 |
| 期间 | 只包含 2024-01-01 至 2024-06-30 |
| 记录数 | 由实际期间块决定，不硬编码 15 行 |
| 字段 | 覆盖目标期间全部业务列；版式不变时预期仍为 10 个字段 |
| 首尾边界 | 首行和末行与 2024 年期间标签一致 |
| 中间行 | 全部保留，无截断、无其他期间混入 |
| 血缘 | 全部指向正确页面、表格、1 基行号列号和 bbox |
| 规则 | 不含资料号、文件名、固定页码、表号、行号和样本 OCR 字符串 |
| 计划快照 | 可以包含本次具体 source ID 和期间条件 |

原来的 2025 年上半年需求继续作为回归样本，但生产逻辑不能区分 2024 和 2025。

### 32. 营业执照：抽取企业名称和社会信用代码

原始样本：`C:\Users\Administrator\Desktop\bad_case\营业执照 - 扫描图.pdf`。已确认该 PDF 为 5 页图片页，没有可提取文本层。

需求示例：

> 提取企业名称和统一社会信用代码。

**复查结论：目标方案可以满足字段抽取；但必须先解决“5 页是 1 份证照还是 5 份证照”的实例歧义。** 如果每页是不同营业执照而用户只问单数，系统应澄清，不能静默取第一页。

实现逻辑：

1. 继续由 Paddle 解析 5 个图片页，得到文本行、版面块、区域和坐标。
2. 路由根据证照版式、标签文本和值区域判断为表单任务，而不是因为看到表格容器就强制走 `table_records`。
3. 实例规划：
   - 1 份证照分布在多页：`field_form → form`；
   - 每页 1 份证照：`repeated_forms → list[form]`；
   - 检测到多份证照但用户意图不明确：`clarification_required`。
4. 字段规划使用 OCR 标签候选和几何关系寻找值：
   - “企业名称”通过标签语义匹配，不匹配样本中的具体公司名；
   - “社会信用代码”允许匹配“统一社会信用代码”等语义表达，不写死样本值；
   - 优先取标签右侧或下方区域，区域不唯一时进入澄清。
5. 执行器通过 `kv`、`region_text` 或文本块读取 OCR 原文，不接受模型凭空给出的企业名称或信用代码。
6. 每个字段保留标签锚点和值锚点，值锚点必须包含页码、1 基 source ID、space、bbox 和 raw_text。
7. 结构门禁检查实例数量、字段非空、来源唯一和证据完整。
8. 输出：
   - 单份：一条 `form` 记录；
   - 多份：`list[form]`，每份证照一条记录。

目标路由示例：

```json
{
  "document_types": [{"code": "business_license", "label": "营业执照"}],
  "task_shape": "repeated_forms",
  "output": {"shape": "list", "item_kind": "form", "record_unit": "form_instance"},
  "needs_clarification": false,
  "targets": [
    {"source_id": "p1:g1", "kind": "region", "role": "form_instance"},
    {"source_id": "p2:g1", "kind": "region", "role": "form_instance"}
  ]
}
```

验收重点：

| 项目 | 要求 |
|---|---|
| 解析 | 继续使用 Paddle，不更换解析层 |
| 实例 | 正确识别单份或多份，多份歧义时澄清 |
| 路由 | 营业执照进入表单规划器，不强制逐行表格 |
| 字段 | 企业名称、统一社会信用代码均从 OCR 原文取值 |
| 证据 | 标签和值都能高亮，值锚点完整 |
| 输出 | 单份为 `form`，多份为 `list[form]` |
| 泛化 | 不依赖样本公司名、样本信用代码或固定页码 |
| 边界 | 统一社会信用代码合法性校验属于后续 validator，本期只保证抽取与证据 |

### 33. 去硬编码的自动化审计

以下内容只允许出现在测试夹具、测试期望和单文档计划快照中：

- 资料 ID `34`；
- 样本文件名；
- 样本固定页码和表序号；
- “合井”等样本 OCR 字符串；
- 样本行标签和参考值；
- 营业执照样本中的具体字段值。

以下内容可以出现在生产代码中：

- 通用资源寻址规则；
- 通用任务形态；
- 注册算子；
- 通用时间解析；
- 通用字段契约校验；
- 通用证据完整性检查；
- 可配置的候选召回和澄清策略。

固定权重如果仍用于候选召回，必须满足：

1. 不含样本业务词或样本值；
2. 不作为唯一自动放行依据；
3. 输出逐项诊断；
4. 最终由选择器唯一性、干跑和结构门禁确认；
5. 在扰动回归中证明不是只对资料 34 有效。

---

## 第八部分：新版本初始化、实施顺序与验收

### 34. 新版本初始化步骤

1. 直接建立最新表结构，包含结果快照、解析指纹、门禁和统一证据列；
2. 直接使用 `c1-structure-records/2` 和 1 基冒号 ID；
3. 新规则显式声明任务形态和输出形状；
4. 新文档重新解析、重新生成 DocumentMap、重新规划和重新抽取；
5. 不转换旧点号 ID，不回填旧血缘，不推断旧规则；
6. 验证环境只跑最新链路，确认通过后再替换旧环境。

### 35. 实施顺序

| 阶段 | 内容 | 完成标准 |
|---|---|---|
| 1 | DocumentMap、1 基稳定 ID、解析指纹 | 新解析产物可投影，所有资源 ID 唯一且从 1 开始 |
| 2 | 标准输出形状和 EvidenceAnchor | `c1-structure-records/2` 的 form/list 可执行 |
| 3 | 路由与四类规划器 | 表格、表单、重复表单、文本字段均可生成计划 |
| 4 | 结构门禁和预览 API | 预览不写库，阻断项可解释 |
| 5 | 数据库快照和结果 API | 新结果可查到路由、计划、门禁、转换链 |
| 6 | 自动处理和聊天接入 | 交互与批量共用同一路由、规划和门禁 |
| 7 | 前端证据展示 | 表单/列表、块/区域/KV 锚点可查看 |
| 8 | bad case 与扰动回归 | 2024 年上半年、营业执照、OCR 变化和相似表全部通过 |

### 36. 最终验收标准

#### 产品验收

- 用户输入需求后，能看到文档类型、任务形态和目标候选；
- 营业执照不会被迫走表格逐行规划；
- 重复表单输出为记录列表，每份表单一条；
- 自由文本可以成为明确字段；
- 结果页能区分一个表单和记录列表；
- 每个非空字段都能定位原文；
- 生成结果逐条展示结论及其证据依据；
- 需要澄清时停止自动执行，不静默选择。

#### 技术验收

- 执行器不依赖 LLM，给定同一解析指纹和计划可重复得到同一结果；
- 所有资源 ID、记录序号和算子列号统一使用 1 基；
- 规则不含文档专属位置，计划含文档专属位置；
- 新结果具备路由、计划、门禁和解析指纹快照；
- 派生值具备输入和转换链；
- 重跑指纹不一致时明确失败；
- 不新增本方案声明不做的表和工作流系统；
- 不实现旧数据兼容、旧 ID 映射或旧规则升级。

#### 资料 34 专项验收

- 通用规则 + 新计划选中目标表；
- 2024 年上半年期间边界正确，中间行完整，不混入其他期间；
- 字段覆盖目标期间全部业务列；
- 血缘全部使用 1 基 source ID 并指向正确 bbox；
- 标题改写、OCR 错字、相似表增加时不靠样本特判；
- 生产代码和可复用规则通过硬编码审计；
- 保留原始需求、上下文、路由、计划和验证层级的回归报告。

#### 营业执照专项验收

- Paddle 解析路线不变；
- 单份和多份证照能正确路由为 `form` 或 `list[form]`；
- 多份实例意图不明确时能澄清；
- 企业名称和统一社会信用代码来自 OCR 原文；
- 标签和值锚点完整，可定位高亮；
- 不依赖样本公司名、样本信用代码或固定页码。

#### 明确保留的边界

- 结构门禁通过不等于业务正确；
- OCR 原文错误仍需后续校验或人工复核；
- 本期不保证任意未知文档首次自动抽取成功；
- 证据不足时，正确的产品行为是澄清，而不是编造或强行成功。

---

## 第九部分：规则驱动的抽取架构（LLM 复用判定与 Python 启发式退役）

本部分确立一条硬原则：**针对具体文档形态的定制逻辑一律写在抽取规则 JSON 里，Python 代码只保留与文档无关的确定性算子、证据校验和通用门禁。** 禁止在 Python 中出现 `if 文档名/表名/样本值 == ...` 的定制分支。

### 37. 规则 JSON 的完整表达能力

规则（`spec_version=2`，存于 `c1_extract_rule.extraction_spec_json`）必须能独立表达一次抽取的全部决策，不再依赖 Python 从需求文本现场推断：

| 决策点 | 规则 JSON 字段 | 执行语义 |
|---|---|---|
| 记录粒度 | `records.strategy` | `row` / `form_instances` / `key_value` / `group_by` |
| 目标表 | `tables[].selector` | `source_id` / `header_contains` / `header_regex` / `match`（and/or 组合） |
| 期间/行范围 | `records.row_filter` | `date_between` / `period_block` / `where`（eq/contains/regex/…） |
| 字段取值 | `fields[].pipeline` | `cell` / `kv` / `row` / `block` / `region_text` 等来源算子 + 转换链 |
| 表单实例 | `records.instance_selector` | `scope`（page/document）+ `source_ids` |
| 输出契约 | `output_schema_json.fields` | 逻辑字段名、类型、是否必填 |

规则中禁止出现：资料 ID、文件名、固定页码/表序号/行号、本次 OCR 的错字字符串、样本参考值。允许出现的是业务语义：`header_contains: "统一社会信用代码"`、`date_between: 2024-01-01~2024-06-30`、`label.text: "企业名称"`。

### 38. LLM 复用判定

生成规则前先查询规则库，由 LLM 做最终语义复用判断，确定性逻辑只做候选召回与兜底：

1. **召回**：按需求描述与输出字段集合，从规则库召回候选（确定性相似度 + 字段集合匹配）。
2. **判定**：LLM 解析当前文档内容画像与候选规则的适用语义，输出复用决策：
   ```json
   {
     "schema": "c1-rule-reuse-decision/1",
     "reuse": true,
     "rule_id": 12,
     "reason": "同一份合并权益变动表，仅期间由 2025H1 变为 2024H1",
     "parameter_overrides": {
       "records.row_filter.period": {"start": "2024-01-01", "end": "2024-06-30"}
     }
   }
   ```
3. **复用路径**：命中则取该规则 + `parameter_overrides`，对新文档重新解析 selector/row_filter，**不继承旧文档的页码/表序号/样本值**。
4. **新建路径**：未命中则 LLM 针对当前 case 生成新规则（沿用 §6.9 自然语言生成链路）。
5. **澄清路径**：候选与目标语义冲突、或文档形态无法唯一确定时返回澄清，不猜。

复用决策必须记录到 `_agent_meta`：`reuse` / `rule_id` / `reason` / `input_sha256`，保证可审计。

### 39. Python 启发式退役清单

下列逻辑本质是针对营业执照（表单/信用代码）和期间报表（合并/母公司/某年某半年）的定制推理，退役后由规则 JSON 的显式字段替代：

| 位置 | 退役内容 | 规则 JSON 替代 |
|---|---|---|
| `semantic._scope_label` / `_score` | 合并/母公司打分、OCR 错字映射 `井→并` | `tables[].selector.match.context_contains` 显式声明口径 |
| `semantic._period_filter` | 自动识别期间列/期间块 | `records.row_filter` = `date_between` / `period_block` |
| `semantic.infer_fields` | 多层表头/期间列推断 | `fields[].pipeline[].column` 显式声明列路径 |
| `semantic.build_plan` | 整套现场推理计划 | 由规则 JSON 直接生成执行计划 |
| `router._match_label` | 信用代码模糊标签匹配 | `fields[].pipeline` 的 `kv.label.text` 显式声明标签语义 |
| `planners._kv_fields` 方向推导 | 右邻/下方取值几何推断 | `kv.value.direction` 显式声明 `right`/`inline`/`below` |

### 40. 保留的通用能力与自检

以下逻辑与具体文档形态无关，属于引擎的通用确定性能力，予以保留：

- `collect_logic.selection.select_candidates` / `select_row_indexes`：按规则 selector/filter 执行选表选行；
- `cell` / `kv` / `row` 等来源算子的证据锚点生成与 bbox 归一化；
- `agent.gate.evaluate_gate`：解析指纹一致性、证据完整性、派生链完整性、字段非空、输出形状校验；
- `agent.validate.dry_run`：规则静态校验与内存干跑。

### 41. 执行链路改造

```
规则 JSON ──→ build_extraction_plan_from_rule(rule, document_map)
                ├─ 从 tables[].selector 解析 source_id（通用 select_candidates）
                ├─ 从 fields[].pipeline 直接生成字段计划
                └─ 从 records.row_filter 直接生成行范围
          ──→ execute_plan ──→ dry_run（确定性算子）──→ evaluate_gate（通用自检）
```

`build_extraction_plan` 不再调用 `semantic.build_plan` / `router.route_document` 做形态推理；形态（`table_records` / `repeated_forms` / `field_form`）由规则 JSON 的 `records.strategy` + `output_schema_json` 直接给出。

### 42. 会话8 / 会话9 验收口径

- **会话8（营业执照抽统一社会信用代码）**：规则显式声明 `kv.label.text="统一社会信用代码"`、`kv.value.direction`，生成结果值来自 OCR 原文、标签与值双锚点完整、不依赖样本公司名/信用代码/固定页码。
- **会话9（权益变动表期间抽取）**：规则显式声明 `selector.match.context_contains="合并股东权益变动表"`、`row_filter.period=2024H1`、`fields[].column` 列路径；结果只含 2024 期间、首尾行与期间标签一致、字段数由规则列路径决定、期间缺失时门禁阻断。
- 两次会话均由 LLM 真实生成规则驱动，失败时只在规则/提示词层修正，不新增 Python 资料分支。

---

## 附录 A：与现有实现的对应关系

| 现有能力 | 本文中的位置 | 处理方式 |
|---|---|---|
| `c1-structure/1` | 解析层 | 保留 |
| `agent/semantic.py` 的表格画像 | DocumentMap + 表格路由 | 复用 |
| `agent/semantic.py` 的 `_table_id` | 稳定 ID | 由 DocumentMap 的 1 基冒号 ID 替代，不做旧格式映射 |
| `collect_logic` 的 `row/key_value/group_by` | 执行层 | 保留语义，增加 `form_instances`、标准输出和统一证据；移除 `one_per_page` |
| `cell/row/block/region_text/page_text/kv` | 来源算子 | 复用并补齐通用锚点 |
| `trim/cut/replace/regex/number/date` 等 | 转换链 | 记录输入和步骤 |
| `sum/count/join/link/concat/template/coalesce/lookup` | 派生值 | 必须记录输入证据 |
| `agent/validate.py` 的 `dry_run` | 结构门禁 | 升级诊断，不替代业务校验 |
| `rule_snapshot_json` | 规则快照 | 本次执行保持完整 |
| `values/original/lineage/review` | RecordSet | 升级为 `c1-structure-records/2` |
| `web/preview.js` 的血缘框 | 证据展示 | 扩展块、区域和 KV 双锚点 |
| `POST /api/extract-results/{id}/load-plan` | 入库阶段 | 保持现有边界 |

## 附录 B：本期不实施的替代方案

| 方案 | 不采用原因 |
|---|---|
| LLM 直接输出最终 JSON 值 | 无法保证实际值来自 OCR/版面证据 |
| 每个样本生成专属 Python 脚本 | 难以复用、审计和确定性回放；脚本安全边界复杂 |
| 用脚本替代结构化算子 | 当前算子已覆盖主要来源和转换，无需引入任意代码执行 |
| 替换 Paddle | 用户明确要求本期冻结解析层 |
| 新建抽取计划表 | 现有结果快照足以承载，避免过度设计 |
| 新建规则版本表 | 当前只有规则当前版本 + 结果快照，已满足复现需求 |
| 自动拆分为多张目标表 | 与“一个抽取结果最多一个入库目标”冲突，需用户显式配置 |
| 把总结当抽取 | 总结是生成结果，必须逐条绑定证据，但不能冒充原文直接业务值 |
