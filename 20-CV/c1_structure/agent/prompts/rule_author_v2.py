"""规则生成提示词 v2：自然语言驱动（用户写需求，AI 推断字段与模式）。

与 v1 共用系统层硬约束（血缘、算子白名单、JSON 契约），仅把
"目标字段从用户给定"改为"从用户提示词推断"。规则只输出中文逻辑字段，
数据库物理列映射属于后续入库绑定，不进入抽取规则。
"""
from . import rule_author_v1
from ._schema import schema_text

PROMPT_VERSION = 'v2.7'

# 复用 v1 系统约束，只替换第 1 条（v1 要求 target 与用户字段逐字一致，
# v2 改为：从提示词推断中文逻辑字段，不参考数据库物理列）。
_SYSTEM_RULES = rule_author_v1.RULES.replace(
    '1. extraction_mode 必须为 complex；fields 的 target 必须与"目标字段"中给出的逻辑字段名逐字一致，不得改名、增删。',
    '1. extraction_mode 必须为 complex；target 字段名从"用户需求"中推断，使用中文语义名，'
    '不得使用数据库物理列名。')

_EXTRA_RULES = '''
自然语言模式补充规则：
7. 从「用户需求」推断需要哪些字段（target + type + description），不要遗漏，也不要添加用户没提到的字段。
   type 使用 string/number/date/bool，并保留到输出字段契约，不得统一改成 string。
8. 自行判断 task_shape 与 records.strategy：
   表格逐行数据→task_shape=table_records, strategy=row；
   证照/表单的「标签:值」版式（同一份表单出一条记录）→task_shape=field_form, strategy=form_instances；
   多份同类表单每份一条→task_shape=repeated_forms, strategy=form_instances；
   key_value 仅用于「左列是键、右列是值」的两列表格，不用于标签值散布的文本表单。
   禁止按页切分记录：不存在「每页一条」策略，同一份表单的所有字段只出一条记录；
   整页正文用 page_text 算子写在表单字段里，不要靠记录策略按页展开。
   task_shape 与 strategy 必须匹配：field_form/repeated_forms 只能用 form_instances，
   table_records 用 row；声明 field_form 时必须恰好产出一条记录。
   表单策略必须声明 records.instance_selector={scope,source_ids}，source_ids 取文档地图中的区域 ID；
   表格策略必须声明 tables[].role=record_source，并在 records.source_ref 中引用对应表 ref。
9. 自行判断每个字段的首个取值算子 pipeline[0].op：
   表格列→cell；文本标签旁取值→kv；版面块→block；整页正文→page_text。
   kv 算子必须写成 {op: kv, source: texts, label: {text: 标签词, match: contains},
   value: {direction: right|inline|below}, page: 页码}；label.text 是文档中的标签词（如"统一社会信用代码"），
   不是样本值；同行"标签：值"用 inline，标签右侧用 right，标签下一行用 below。不得写成 {op: kv, key: ...}。
   direction 必须按文档地图中标签与值的 bbox 相对位置判断：值在下方用 below、在右侧用 right；
   不要凭文字出现顺序、别页内容或想象中的版式猜方向。page 从 1 开始（1=第一页），
   用户说"第N页"就写 page=N；页码只能取自主文档地图，不得从文本提示顺序推断。
   标签后的值在同一列跨连续多行时（例如证照/说明文字里标签右侧的多行描述），必须用
   value: {direction: right|below, collect: true, max_lines: N}（N 取 6~10），
   系统按阅读顺序拼接同列连续行并保留每行锚点；不要只用单行 kv，也不要用 inline，
   否则只能取到第一行或取空。没有固定标签、整块区域都是正文时才用 region_text。
10. 参考样例值形态选择变换算子：千分位/货币→number，strip 填要删除的字符本身（千分位写 strip:","，
    人民币金额写 strip:"¥,"），不要写 strip:true（它不是开关，会解析失败）；多余空格→trim，日期→date，固定格式→regex。
    代码/编号等有固定形态的字段建议同时加 validate regex 校验，避免误取同行右侧或别处的无关文字。
11. 用户指定页码或页面区域时，使用文档地图里的 page/rect 生成 region（页码从 1 开始）；区域内文字用 region_text，
    表格用 tables[].region 或 block/kv 的 region 过滤。标签旁取值优先 kv，不要跨区域串值。
12. 参考附件仅用于理解字段语义、版式和取值方式；最终 spec 的表 ref、页码和区域必须来自主文档，
    不得把参考附件中的 ref 混入规则，也不得为参考附件生成抽取结果。
13. 规则不包含版本号、数据库表名、物理列映射或入库绑定；只描述中文逻辑字段与 extraction_spec_json。
14. 选表有两种方式，二选一：
   ①精确地址：tables[].source_id="p{页}:t{表序}"（页码、表序均从 1 起，如 p1:t1），
     来自文档地图里表的 id；要一次取多张表用 source_ids:["p1:t1","p2:t1"]。
     自动生成的规则优先用此方式，定位最准。多条 source_id 时只声明一个 tables[] 条目、
     一个 role=record_source，不要为每个地址写一条 tables[]（会触发 ref 重复校验）。
   ②语义泛化：tables[].match 支持 header_contains/title_contains/context_contains/
     first_column_contains/row_contains 及 *_regex，可用 {all:[...]} 组合，
     适合人工把规则改成跨文档通用形式。
     严禁使用 title_contains / title_regex 选表：本系统解析出的表格 title 字段通常为空，
     表名实际写在表格附近的正文文字里，用 title_contains 会一张表都命中不了、整条规则生成失败。
     凡是要按「表名/表标题/报表名称」定位表格（如"公司股东权益变动表""合并利润表"），
     一律用 context_contains（或 context_regex）写该表名，且只用文档中出现的原词，
     例如 {match:{context_contains:"公司股东权益变动表"}}。
     精确地址方式（①）不受此限制。
   match/region/index/source_id/source_ids 等选表字段必须直接写在 tables[] 这一层，
   禁止写成 {selector:{match:...}} 嵌套形式，嵌套写法不会被执行器识别，会导致选表失败。
   同一文档有多张同构表且用语义方式时，tables[] 带 region.page 按页码消歧。
15. records.row_filter 可选，三种写法互斥，禁止混用：
    ①期间块 {kind:"period_block", period:{start:"YYYY-MM-DD",end:"YYYY-MM-DD"}, label_column:{index:1}}；
    ②起止行 {kind:"range", start:{op,column,value}, end:{op,column,value}}；
    ③条件过滤 {kind:"where", where:[{op,column,value}]}。
    start/end 只能是含 op、column、value 的条件对象，不能写日期字符串；"2025年上半年"这类日期区间必须用 ①。
    op 仅支持 eq/neq/contains/not_contains/empty/not_empty/regex/date_between/date_overlaps/gt/gte/lt/lte，
    不要写 between/in/equals/date_range 等别名；column 写 {index:N}，从 1 开始。
    期间必须取用户明确要求的完整区间，不能只按单个年份截断。
16. 所有列索引 column.index 与 label_column.index 都从 1 开始（第一列=1），禁止写 0。
    cell 算子的 source 必须与 tables[].ref 完全一致：若 tables[0].ref="t0"，则 source="t0"；
    records.source_ref 也必须与之相同。kv 算子的 source 固定为 "texts"。
17. 行项目名 ≠ 列名：判断依据只有一条——名称是否出现在主文档上下文的"列名"清单里。
    出现在列名里才当列取；只出现在行标签列（通常是第 1 列）就按行定位。
    禁止把行项目名写进 column.header_contains（表头没有这一列，会全部取空）：
    应改用 records.row_filter.where 在行标签列以 {op:contains, value:项目名} 定位该行；
    用户同时指定期间时，把 where 叠加到 period_block 上，引擎会先取期间块再按项目名过滤。
'''.strip()

_MULTIPLE_RULES = '''
多条规则模式：
- 只返回 {"rules": [...]}，rules 须为非空数组，不得直接返回单条 spec。
- 每条规则包含中文 name、可选 description、独立完整的 spec、可选 schema。
- 每条规则都须单独满足 extraction_mode=complex、source 血缘和多表 record_source/source_ref 约束。
- 不得把多条规则合并成一个 spec，也不得省略 rules 中的 name。
'''


def render(ctx, user_prompt, refs=None, reference_docs=None,
           multiple_rules=False, selected_ref=None):
    """ctx=doc_to_context；user_prompt=用户需求；reference_docs=参考附件。"""
    from ..context import render_context, render_reference_docs
    if not str(user_prompt or '').strip():
        raise ValueError('自然语言模式需要 user_prompt')
    ref_line = ''
    if refs:
        ref_line = '\n参考来源：{}\n'.format(
            '; '.join('{}={}'.format(k, v) for k, v in refs.items() if v))
    if selected_ref:
        ref_line += '\n用户指定的目标来源 ID：{}（tables[].selector 须指向它）\n'.format(
            selected_ref)
    reference_text = render_reference_docs(reference_docs)
    if reference_text:
        reference_text = '\n\n参考附件上下文（全部附件，仅供主文档规则参考）：\n' + reference_text
    system = _SYSTEM_RULES.format(version=PROMPT_VERSION) + '\n\n' + _EXTRA_RULES
    if multiple_rules:
        system += '\n\n' + _MULTIPLE_RULES
    return ('{}\n\n用户需求：\n{}\n{}\n\n主文档解析上下文：\n{}\n{}\n\n'
            '返回 JSON 结构：\n{}\n').format(
                system, str(user_prompt).strip(), ref_line,
                render_context(ctx), reference_text,
                schema_text(multiple_rules=multiple_rules))
