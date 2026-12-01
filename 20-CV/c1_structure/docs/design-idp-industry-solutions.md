# 文档抽取的行业方案、架构定位与当前阶段边界

> 状态：探索方案，尚未实施。  
> 更新日期：2026-12-01。  
> 关联记录：[目标表综合评分硬编码问题与重构记录](design-table-scoring-refactor.md)。  
> 本文把前面针对财务表格、营业执照两个案例的行业方案研究合并成独立设计参考。

---

## 第一部分：先用大白话说明结论

### 1. 用户问题的本质

现在的系统并不是单纯在做“表格识别”，而是在做：

> 面对版式、内容和业务目标都不确定的文档，让 Agent 根据自然语言需求判断应该提取什么，并生成一套能够重复执行、能够定位原文证据的抽取方案。

两个典型任务分别是：

| 案例 | 文档形态 | 真正难点 | 容易被误判成的问题 |
|---|---|---|---|
| 合并股东权益变动表 | 多页、复杂表头、跨页表格 | 找对表、识别表格逻辑结构、保留全部行 | 被简化成“表名相似度评分不够” |
| 营业执照扫描 PDF | 图片页、证照表单 | OCR、版面定位、标签与值的关联 | 被误当成普通表格逐行抽取 |

两个案例表面上都叫“抽取”，实际任务形态不同：

```text
权益变动表：表格记录抽取
营业执照：表单字段抽取
```

因此，继续给所有文档套同一个“表格提取计划器”，会导致营业执照明明已有 `key_value`、`kv`、`region_text` 等底层能力，却无法从自然语言路由到正确执行方式。

---

### 2. 行业中的成熟共识

成熟智能文档处理（IDP）方案通常不是：

```text
LLM 直接阅读整份文档并给出最终答案
```

也不是：

```text
每遇到一个新样本，就让 Agent 写一个专属脚本
```

而是：

```text
解析层负责“文档里有什么、在哪里”
规划层负责“这次应该取哪部分”
执行层负责“按确定方法重复提取”
证据层负责“结果从哪里来”
校验层负责“结果是否符合业务事实”
```

这里最重要的边界是：

> LLM 可以决定“应该看哪块、如何组合”；实际值必须由 OCR/版面层提供可定位的证据锚点。

也就是说，模型可以参与判断文档类型、目标表格、字段语义和提取计划，但每个最终业务值都应能够回溯到：

- 第几页；
- 哪个版面块；
- 哪个表格；
- 哪个单元格或文字区域；
- 原始 OCR 文本；
- 坐标范围；
- 经过哪些转换。

---

### 3. 当前项目已经具备的优势

现有架构不是偏离行业方向，反而已经拥有几个关键生产要素：

- 自然语言先形成结构化计划，再驱动规则生成；
- 提取规则不是只保存最终结果，而是保存可执行定义；
- 执行过程可以记录页面、表格、单元格和 bbox 血缘；
- 历史规则结果以快照方式保留；
- 底层已经支持表格、键值、区域文本、整页文本等通用算子。

当前问题不是推翻这条路线，而是把过窄的“表格规划器”扩展为多个任务形态规划器。

---

## 第二部分：现阶段探索范围

### 1. 本阶段只重点解决两个部分

当前只优先研究：

```text
分类器 + 提取器
```

但这里的“分类器”不是只判断 PDF、Word 或图片文件类型，而是回答：

> 这次需求对应哪一种文档理解与抽取任务？

建议至少区分：

| 任务形态 | 典型问题 | 提取目标 |
|---|---|---|
| `table_records` | “提取所有数据”“逐行输出”“权益变动表” | 多条表格记录 |
| `field_form` | “提取企业名称和统一社会信用代码” | 一张文档中的若干字段 |
| `repeated_forms` | “每页一份证照，分别提取字段” | 多份重复表单 |
| `free_text` | “总结”“查找某段描述” | 非固定记录 |

提取器只负责把已确定的任务形态转换成结构化记录，例如：

```text
table_records → row/table lineage
field_form    → kv/region/page_text
repeated_forms → page unit + field_form
free_text     → text span/region
```

---

### 2. 本阶段暂不重点建设的内容

以下内容已经确认属于后续议题，不应在探索阶段同时铺开：

- 通用规范层；
- 标准业务校验；
- 金额勾稽；
- 统一社会信用代码校验；
- 日期范围校验；
- 枚举和字段字典；
- 置信度计算；
- 人工复核队列；
- 异常隔离；
- 质量看板；
- 模型训练闭环。

因此本文只讨论：

1. 怎样正确判断“这是哪类提取任务”；
2. 怎样让不同任务进入不同提取规划器；
3. 怎样继续保留原文证据；
4. 哪些行业能力未来可以接入。

校验和行业规则先保留架构位置，不要求本阶段全部实现。

---

## 第三部分：行业方案分类

## 一、商业托管 IDP 平台

### 1. Azure AI Document Intelligence

Azure 的方案将能力拆成：

- Read：印刷体和手写文本；
- Layout：段落、表格、选中标记、文本区域；
- Prebuilt：发票、收据、证件、合同等常见业务文档；
- Custom Template：固定版式；
- Custom Neural：变化版式；
- Custom Classifier：先分类，再提取；
- Query Fields：按目标字段查询；
- Key-Value Pairs：表单标签和值；
- 强类型字段：字符串、数字、日期、货币、地址等。

其生产模式是：

```text
文档分类
→ 版面/OCR
→ 预构建或自定义 Schema
→ 结构化字段
→ 位置与置信度
→ 业务校验和人工流程
```

对本项目的启示：

- 财务报表和证照不应共用一个模板；
- 自定义 Schema 与文档类型路由是核心；
- 字段结果需要绑定页面区域；
- 国外预构建证件模板不能直接替代中国营业执照规则。

---

### 2. Amazon Textract

Textract 不只做 OCR，还会输出：

- Tables；
- Forms/key-value pairs；
- Layout；
- Queries/Custom Queries；
- Signatures；
- 费用、证件、贷款等专项分析；
- 置信度和边界区域；
- 自定义 Blueprint 和文档拆分。

其 Query 能力与本项目“自然语言指定字段”的方向接近，但需要注意：

```text
OCR/版面能力与 Query 能力不是同一个支持矩阵
```

中文能够被识别，不代表所有中文自然语言查询能力都达到同等支持水平。

对本项目的启示：

- 表格、键值、版面可视为独立能力；
- 结果必须同时带值和位置；
- LLM 或产品 UI 可以使用自然语言定义目标字段，但最终记录仍需程序解释和回放。

---

### 3. Google Document AI

Google 的 Layout Parser 将传统 OCR 与生成式模型结合，关注：

- 页面层级；
- 标题；
- 段落；
- 表格；
- 列表；
- 图表描述；
- 多页文档；
- 带祖先标题和表头上下文的分块。

其文档强调，纯 LLM 文档解析容易生成原文中不存在的内容，而以 OCR 结果为基础能降低幻觉。

对本项目的启示：

- 解析器应输出结构化文档树，而不是只输出扁平字符串；
- 跨页表格需要知道与哪些标题、段落相关；
- 多页表格可能在解析阶段被切成两段，需要后续合并逻辑；
- LLM 不应脱离 OCR 证据自由补值。

---

## 二、企业自动化平台

UiPath、ABBYY、Rossum 等平台提供的不是单个模型，而是一整套流程：

```text
导入
→ 图像增强
→ 分页
→ 文档分类
→ 提取
→ 规范化
→ 校验
→ 人工复核
→ 修正结果回流
```

其共同规律：

- 文档分类独立存在；
- 不同文档调用不同提取方法；
- 字段结果带置信度；
- 低置信字段进入人工队列；
- 审核员同时看原文区域和结构化值；
- 修正样本用于改进模板或模型。

对本项目的价值不在于直接采购平台，而在于确认：

```text
单一评分公式不可能长期覆盖所有文档
```

稳定系统必须有：

```text
任务分类层 + 多提取器 + 可审计证据
```

当前阶段只先实现前两项。

---

## 三、开源解析与文档理解栈

### 1. PaddleOCR PP-StructureV3

这是当前项目最值得优先验证的开源路线之一，因为环境已经使用 Paddle，而且其能力覆盖：

- 文档预处理；
- 版面检测；
- OCR；
- 表格结构识别；
- 印章识别；
- 公式；
- 图表；
- Markdown/JSON 输出。

对于中国财务报表和营业执照，它比国外通用预构建模板更贴近输入分布。

建议把它定位成解析层：

```text
PP-StructureV3：PDF/图片 → 带坐标的文本块、表格、版面结构
现有规则引擎：自然语言 → 确定性提取规则 → 记录和血缘
```

不要让 PP-StructureV3 直接成为最终业务数据库写入者。

---

### 2. Docling

Docling 将 PDF 转成统一的文档表示，使用：

- DocLayNet 版面识别；
- TableFormer 表格结构恢复；
- Markdown/JSON/分块输出。

适合用来比较：

- 版面块粒度；
- 表格行列恢复；
- 标题层级；
- 跨页表格处理；
- 文本块 bbox；
- 与现有 `parse.json` 的兼容性。

它同样只是解析器，不是自然语言抽取规划器。

---

### 3. TableFormer

TableFormer 专注表格逻辑结构：

- 单元格；
- 行；
- 列；
- 表头；
- 合并单元格；
- 层级表头。

权益变动表的主要难点正好在这里：

```text
多级表头 + 跨页 + 合并列 + 本期/上期分组
```

因此后续可以将当前“从页面文本拼表格”的方式升级为：

```text
表格检测
→ TableFormer/PP-Structure 结构识别
→ 表格画像
→ 候选表选择
→ 行记录提取
```

---

### 4. LayoutLMv3

LayoutLMv3 是文档理解基础模型，联合利用：

- 文本；
- 图像；
- 坐标；
- 版面关系。

适合表单字段和文档实体任务，例如：

```text
“名称”右侧的值是不是企业名称？
“统一社会信用代码”附近的18位字符串是不是目标字段？
```

但它需要标注、训练和部署，不是产品化替代方案。当前项目应优先使用已有规则算子，而不是直接引入模型训练工程。

---

## 四、LLM + Schema 约束抽取

主流方式是通过 JSON Schema 或结构化输出限制模型格式，例如：

```json
{
  "task_shape": "field_form",
  "fields": [
    {
      "target": "企业名称",
      "source_block_id": "page-1-block-8",
      "value": "……",
      "confidence": 0.96
    }
  ]
}
```

Schema 能保证：

- 字段齐全；
- 类型符合；
- 枚举合法；
- 输出可解析；
- 结构可验证。

Schema不能保证：

- 值真实存在于原文；
- OCR 没有把 `O` 识别成 `0`；
- 金额没有串行；
- 多页表格没有漏行；
- 合计没有错误；
- 期间没有错配；
- 模型没有自行补全。

因此行业生产链路必须是：

```text
Evidence
→ Schema-constrained extraction
→ Application validation
→ Human review
```

当前项目先做到第一项和第二项即可。

---

## 五、Agent 自动生成提取脚本

CodeAct、PAL、Program-of-Thoughts 等研究支持一个方向：

> 对计算、筛选、聚合和跨表推理任务，让模型生成代码并利用解释器执行，可能比直接生成最终答案更稳定。

因此“Agent 为样本规划提取代码”并非无根据，而是学界已经验证过的动作范式。

但生产 IDP 通常不会让每个样本自由生成脚本并直接写库，因为会造成：

- 历史结果无法复现；
- 每份文档只有孤立代码，无法泛化；
- 执行权限难以审计；
- 无法确认代码是否访问了无关区域；
- 无法证明字段血缘；
- 无法稳定重放；
- 样本修复不能沉淀为通用能力。

较合理的定位是：

```text
Agent 可以写分析代码帮助理解文档
Agent 不能把每份样本的临时脚本直接当成生产规则
```

如果未来确实执行 Agent 代码，也应该先具备沙箱、只读输入、受限 API、超时、资源限制、证据契约和人工晋级机制。当前项目明确避免 `exec` 字符串，所以现阶段不需要改变这一原则。

---

## 第四部分：映射到当前两个 Badcase

## 一、合并股东权益变动表

### 行业归类

```text
Financial table / multi-page table / complex header extraction
```

### 标准链路

```text
文档解析
→ 检测所有表格
→ 恢复逻辑结构
→ 识别跨页关联
→ 建立候选表画像
→ 根据用户目标选择表
→ 按行提取记录
→ 保存表格与单元格血缘
```

### 当前阶段应解决

1. 区分：
   - 用户要“记录行”；
   - 还是只要某个合计单元格。
2. 将“候选召回”和“最终选择”分离。
3. 让评分器返回：
   - 候选表；
   - 命中证据；
   - 落选原因；
   - 是否歧义。
4. 对跨页表格，使用解析层的标题、表格结构和相邻上下文，而不是只依赖标题字符串。
5. 用户要求“所有数据”时，计划应表达全行集合，不应在早期用固定列选择器截断。

### 当前阶段先不解决

- 权益变动表内部借贷平衡；
- 本期与上期全部合计重算；
- 会计科目标准字典；
- 财报期间业务规则。

---

## 二、营业执照扫描 PDF

### 行业归类

```text
Identity/Business license form extraction
```

### 标准链路

```text
扫描图像
→ 图像增强
→ OCR
→ 版面块检测
→ 标签检测
→ 标签与值建立空间关系
→ 字段输出
→ 保存字段区域证据
```

### 当前阶段应解决

1. 自然语言出现具体证照字段时，不强制进入表格记录计划。
2. 正确识别为：
   - `field_form`；
   - 或 `repeated_forms`。
3. 提取计划使用：
   - `kv`；
   - `region_text`；
   - `block`；
   - `page_text`。
4. 每个字段至少保存：
   - 页面；
   - 文本块；
   - bbox；
   - 原始文本；
   - 标签锚点；
   - 值锚点。
5. 一份文档有多个版面表或图像块时，不假定一定存在传统行列表格。

### 当前阶段先不解决

- 18 位统一社会信用代码标准校验；
- 字符集修正；
- OCR 混淆候选；
- 企业名和注册号交叉核验；
- 证照真伪；
- 低置信复核页面。

---

## 第五部分：推荐的目标架构

### 1. 总体分层

```mermaid
flowchart TD
    A["原始文档"] --> B["解析层"]
    B --> C["文档结构证据\n页 / 块 / 表 / bbox / 原文"]

    N["自然语言需求"] --> D["任务形态分类器"]
    C --> D

    D --> E1["table_records"]
    D --> E2["field_form"]
    D --> E3["repeated_forms"]
    D --> E4["free_text"]

    E1 --> F1["表格提取规划器"]
    E2 --> F2["表单字段规划器"]
    E3 --> F3["分页/重复表单规划器"]
    E4 --> F4["文本片段规划器"]

    F1 --> G["受限规则/算子计划"]
    F2 --> G
    F3 --> G
    F4 --> G

    C --> H["确定性执行器"]
    G --> H
    H --> I["结构化记录 + lineage"]
```

虚线之外的校验、规范化和复核以后再接入：

```text
记录 → 规范化 → 校验 → 复核 → 入库
```

---

### 2. 分类器要输出什么

分类器不能只返回一个标签，建议至少输出：

```json
{
  "task_shape": "field_form",
  "record_unit": "document",
  "reasons": [
    {
      "source": "user_requirement",
      "evidence": "要求提取具体证照字段"
    }
  ],
  "alternatives": [
    {
      "task_shape": "table_records",
      "rejected_reason": "用户没有要求逐行表格记录"
    }
  ],
  "ambiguous": false
}
```

当前阶段不需要实现置信度算法，但需要保留输出结构，避免未来又改契约。

---

### 3. 分类器的信号

可以从三个来源综合判断。

#### 用户语言

强信号：

```text
每行、所有数据、明细、记录
→ table_records

字段、名称、代码、证照、提取某项
→ field_form

每页一份、分别提取、多份
→ repeated_forms
```

弱信号和冲突信号应保留为诊断，而不是立即写死规则。

#### 文档结构

例如：

- 是否存在完整行列表格；
- 是否出现标签—值空间关系；
- 是否存在重复页面结构；
- 是否以段落和标题为主；
- OCR 页面是否主要是图片块。

#### 目标字段数量

```text
字段少、字段明确
→ 更偏 field_form

字段来自表头、要求输出多条记录
→ 更偏 table_records
```

这三类信号应共同产生候选任务形态，而不是让某一类直接决定。

---

### 4. 提取器的职责边界

提取器只负责：

- 根据任务形态选择合适算子；
- 生成记录集合；
- 绑定原文证据；
- 保持规则可重放。

提取器不负责：

- 判断营业执照代码是否合法；
- 判断报表是否平衡；
- 决定最终入库；
- 自动纠正模型无法确认的业务事实。

---

## 第六部分：建议的实施顺序

### 阶段 1：把现有表格计划器改造成显式 `table_records`

当前先不改变行为，只是把隐含假设显式化：

```text
表格逐行抽取 → table_records
```

增加诊断字段，知道为什么选择了这个任务形态。

### 阶段 2：新增 `field_form` 规划器

第一阶段可以只处理最简单的情况：

```text
用户要求若干明确字段
文档中存在标签或候选区域
```

优先使用现有：

- `kv`；
- `block`；
- `region_text`；
- `page_text`。

目标不是一次做到完美，而是先让营业执照案例不再被迫进入表格记录路径。

### 阶段 3：建立任务形态测试集

测试维度：

| 维度 | 例子 |
|---|---|
| 财务多列表 | “提取权益变动表所有数据” |
| 单字段 | “提取注册资本” |
| 多字段表单 | “提取企业名称、统一社会信用代码” |
| 多页重复表单 | “每页提取公司名称和代码” |
| 混合文档 | 既有报表正文又有证照页 |
| 歧义请求 | “提取里面的名称” |

验收重点：

- 是否选择了正确任务形态；
- 是否能说明选择理由；
- 是否保留候选与拒绝原因；
- 是否避免仅凭单个关键词直接分类。

### 阶段 4：比较不同解析层

建议用同一批文档比较：

1. 当前 Paddle 解析结果；
2. PP-StructureV3；
3. Docling；
4. 可选云 IDP Layout API。

只比较解析质量：

- 表格行列；
- 合并单元格；
- 跨页连续性；
- 文本块；
- bbox；
- 标签和值定位。

暂时不同时修改提取规则，避免无法判断错误来自哪一层。

### 阶段 5：再考虑校验与复核

在分类器和提取器稳定后，才接入：

```text
validator
confidence
review
```

这时可以加入通用标准校验器，例如 `uscc_checksum`，而不是把样本逻辑写进规则生成器。

---

## 第七部分：明确不做的事项

本阶段不建议做：

1. 不为“资料-34”或某个营业执照文件添加 case 分支。
2. 不把文件名、页码、表格序号、参考值写进生产逻辑。
3. 不让 Agent 每样本生成自由 Python 脚本并长期执行。
4. 不让多模态模型在没有证据锚点时直接决定最终业务值。
5. 不把国外预构建证件 Schema 当成中国营业执照标准答案。
6. 不把 JSON Schema 正确性当成业务事实正确性。
7. 不在本阶段同时实现分类、提取、校验、规范化和复核，避免范围失控。

---

## 第八部分：最终判断

从行业实践看，本项目最合理的位置不是重新选择另一个方向，而是继续推进：

```text
自然语言理解
→ 任务形态路由
→ 专用提取规划
→ 受限规则执行
→ 原文证据血缘
```

当前最重要的两个能力是：

1. **分类器**：先判断这是表格记录、表单字段、重复表单还是自由文本任务；
2. **提取器**：再为不同任务形态选择正确的算子组合，并保留每个值的位置证据。

规范、校验和复核是生产系统中不可缺少的后续层，但不必现在全部设计完。当前探索阶段只要把“分类”和“提取”的边界打正，后续校验层才有稳定输入。

---

## 参考来源

### 商业 IDP

- [Azure AI Document Intelligence overview](https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/overview?view=doc-intel-4.0.0)
- [Azure Document Intelligence layout](https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/concept-layout)
- [Amazon Textract features](https://aws.amazon.com/textract/features/)
- [Amazon Textract document analysis](https://docs.aws.amazon.com/zh_cn/textract/latest/dg/how-it-works-analyzing.html)
- [Google Document AI overview](https://cloud.google.com/document-ai/docs/overview)
- [Google Document AI layout parsing and chunking](https://docs.cloud.google.com/document-ai/docs/layout-parse-chunk)
- [Google Document AI Form Parser](https://cloud.google.com/document-ai/docs/form-parser)
- [UiPath Document Understanding](https://docs.uipath.com/activities/other/latest/document-understanding/duml-activities)
- [ABBYY FlexiCapture](https://www.abbyy.com/flexicapture/)
- [Rossum](https://rossum.ai/)

### 开源解析与文档理解

- [PaddleOCR PP-StructureV3](https://www.paddleocr.ai/latest/en/version3.x/pipeline_usage/PP-StructureV3.html)
- [Docling paper](https://arxiv.org/abs/2408.09869)
- [Docling GitHub](https://github.com/docling-project/docling)
- [TableFormer paper](https://arxiv.org/abs/2203.01017)
- [LayoutLMv3 paper](https://arxiv.org/abs/2204.08387)

### LLM、代码 Agent 与结构化输出

- [CodeAct paper](https://arxiv.org/abs/2402.01030)
- [PAL paper](https://arxiv.org/abs/2211.10435)
- [Program-of-Thoughts paper](https://arxiv.org/abs/2211.12588)
- [Claude structured outputs on Google Cloud](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/partner-models/claude/structured-outputs)
- [Azure Databricks structured outputs](https://learn.microsoft.com/zh-cn/azure/databricks/machine-learning/model-serving/structured-outputs)
