"""两阶段生成·阶段1（plan）：先定选表/行口径/字段清单，不碰 pipeline。

设计：LLM 只看需求原文 + 召回表的精简视图（id/页码/表头/邻域正文），
先输出一份轻量规划；阶段2 再把 plan 交给完整生成提示词做列映射。
这样把"选哪张表、按什么期间过滤、要哪些字段"从一次性生成里剥离，
避免模型在样例值和列索引的干扰下把这三件事做错。
"""
import json

PROMPT_VERSION = 'plan-v2.1'
PLAN_SCHEMA = 'c1-rule-plan/1'

_PLAN_RULES = '''你是抽取规则规划器。根据需求和候选表，先规划"抽哪张表、按什么口径、要哪些字段"。
只输出 JSON，不要解释。你现在不生成取值 pipeline，也不要写列索引——那是下一步的事。

候选表清单（id / 页码 / 表头 / 附近文字）：
{tables}

需求：
{query}

规划要求：
1. source_tables：从候选表里选出需求要抽的全部表，填它们的 id 数组（形如 ["p60:t1"]）。
   - 单张表时数组只放一个 id。
   - 同一张表跨页分成首页+续表、或需求要"所有行/所有列/全部数据"且候选里有多张
     同表同构表时，必须把全部这些表都放进数组，不能只选第一张。判断同构看表头
     是否相同或相近（如"合并所有者权益变动表"与"（续）"），不要靠页码猜。
   - 按表名定位时只选与需求语义一致的表；需求明确排除的表（如"不是合并表"、
     "不是公司所有者"）不得选。不同表（如母公司与合并）不得混进同一数组。
   - 兼容字段 source_table（单个 id）：仅在只能确定一张表时填写；source_tables
     非空时以 source_tables 为准。
2. task_shape 与 strategy：表格逐行数据用 table_records + row；
   "标签:值"版式、一份表单一条记录用 field_form + form_instances；
   多份同类表单每份一条用 repeated_forms + form_instances。禁止按页切分记录。
3. row_filter：先看期间写在哪里，不要见期间就加 period_block。
   - 期间写在表头或附近正文（如表头含"2025年半年度"，整张表只讲一个期间）：
     row_filter 填 null。期间已由 source_tables 选表表达；行标签列通常是
     "一、上年期末余额"这类项目名称而非日期，强行按期间过滤会把所有行裁掉。
   - 期间写在行标签列、同一张表内按行堆叠多个期间（该列能读到日期/期间标记）：
     用期间块 {kind:"period_block", period:{start:"YYYY-MM-DD",end:"YYYY-MM-DD"}, label_column:{index:1}}；
     上半年=01-01~06-30，全年=01-01~12-31，不能用 not_contains 之类条件代替期间。
     "只要本年不要去年"指同一个期间块内取本年列，row_filter 仍按该期间写。
   用户指定某个行项目（如某项目名称）时，叠加 where 条件：
   {kind:"where", where:[{op:"contains", column:{index:1}, value:"项目名"}]}。
   没有期间/行项目要求时 row_filter 填 null。
4. fields：只列字段名（target）与语义说明，不要 pipeline、不要列索引、不要类型以外的细节。
   用户要"所有列/整表数据"时，按候选表的实际表头列逐列列出（行标签列也要列）；
   用户只要某些字段时按需求列，不得增删。
5. 不要把整张表塞进一个字段；一个字段对应一列或一个语义值。

JSON 契约：
{
  "source_tables": ["p60:t1"],
  "task_shape": "table_records",
  "strategy": "row",
  "row_filter": null 或 {"kind":..., ...},
  "fields": [{"target": "股本", "description": "本年股本金额"}, ...]
}
'''


def render(ctx, user_prompt, refs=None):
    """用 P0 召回后的表视图渲染阶段1提示词。

    只带精简列表面（id/页/表头/邻域正文），刻意不带样例行——
    阶段1 的目标是定结构与口径，不该被具体数值牵着走。
    """
    tables = []
    for t in (ctx.get('tables') or []):
        view = {'id': t.get('id') or t.get('ref'),
                'page': t.get('page'),
                'headers': t.get('headers') or []}
        # 表名常在正文（table.title 为空），邻域正文是阶段1 定位表的关键证据。
        if t.get('context_text'):
            view['nearby_text'] = t['context_text']
        tables.append(view)
    table_text = json.dumps(tables, ensure_ascii=False, indent=1)[:6000]
    ref_line = ''
    if refs:
        ref_line = '\n参考来源：{}\n'.format(
            '; '.join('{}={}'.format(k, v) for k, v in refs.items() if v))
    # 用 replace 而非 str.format：契约示例里含大量 { } 字面量。
    return _PLAN_RULES.replace('{tables}', table_text).replace(
        '{query}', str(user_prompt or '').strip() + ref_line)


def parse_plan(raw):
    """把阶段1原始输出规整为契约 dict；非法则返回 None。"""
    if not isinstance(raw, dict):
        return None
    # 新契约 source_tables 为列表；兼容旧 source_table 单值。以新字段为准，
    # 丢弃空值/非字符串并按首次出现顺序去重，避免下游多表选择器重复命中。
    raw_tables = raw.get('source_tables')
    if not isinstance(raw_tables, list):
        raw_tables = [raw.get('source_table')]
    tables = []
    for item in raw_tables:
        sid = str(item).strip() if isinstance(item, str) else ''
        if sid and sid not in tables:
            tables.append(sid)
    source = tables[0] if tables else ''
    shape = str(raw.get('task_shape') or '').strip()
    strategy = str(raw.get('strategy') or '').strip()
    fields = []
    for item in (raw.get('fields') or []):
        if isinstance(item, dict):
            target = str(item.get('target') or '').strip()
        else:
            target = str(item).strip()
        if target:
            fields.append({'target': target,
                           'description': str(item.get('description') or '')
                           if isinstance(item, dict) else ''})
    if not source or not shape or not strategy or not fields:
        return None
    if shape not in ('table_records', 'field_form', 'repeated_forms'):
        return None
    return {'schema': PLAN_SCHEMA,
            'prompt_version': PROMPT_VERSION,
            'source_table': source,
            'source_tables': tables,
            'task_shape': shape,
            'strategy': strategy,
            'row_filter': raw.get('row_filter'),
            'fields': fields}


def stub_plan(prompt):
    """联调占位：给一个结构合法但不指定真实表的 plan。"""
    return {'source_table': '', 'source_tables': [],
            'task_shape': 'table_records',
            'strategy': 'row', 'row_filter': None,
            'fields': [{'target': '占位字段', 'description': ''}]}
