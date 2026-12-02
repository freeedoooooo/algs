"""生成目标 JSON Schema：单一真相源，同时供 prompt 文本与 validate_spec 参考。

与 agent/validate.py 的静态校验分工：本 schema 描述"模型该返回什么"，
validate_spec 做"实际返回是否合法"的硬校验（op 词表来自 OPS，不在此重复）。
"""
import json

FIELD_SCHEMA = {
    'target': '逻辑字段名（使用中文语义名，不使用数据库物理列名）',
    'type': 'string | number | date | bool',
    'description': '可选：字段语义说明，不包含数据库列映射',
    'pipeline': [
        {'op': 'cell', 'source': '必须与 tables[].ref 一致（tables[0].ref=t0 则填 t0），必填',
         'column': '列选择器：{index: 1}（索引从 1 开始，1=第一列，禁止 0）或 {name/header_contains/header_regex}；'
                   '值必须是真实表头列名，禁止写行项目名（如"股东投入资本"这类第1列的行标签）；'
                   '要取某行项目的数据请用 records.row_filter.where 定位该行'},
        {'op': 'kv', 'source': 'texts',
         'label': '{text: 标签语义词, match: contains}，text 必须是文档中出现的标签词，不得写样本值',
         'value': '{direction: right|inline|below}；方向必须按文档地图里标签与值的 bbox 相对位置判断：'
                  '值在标签下方用 below，在右侧用 right，同行含冒号用 inline；'
                  '不要凭文字出现顺序或别页内容猜方向；'
                  '值在同一列跨连续多行时加 collect: true 与 max_lines: N（可选 sep、line_gap），不要用 inline',
         'page': '可选：正整数页码，从 1 开始（1=第一页）；用户指定页码时按该页码填写，'
                 '必须来自主文档地图，不得按文本提示顺序推断'},
        {'op': 'row | block | page_text | region_text',
         'source': '表 ref 或 texts',
         'region': '可选：{page: 1, rect: [x0,y0,x1,y1], space: source|rectified}，坐标为归一化值'},
        {'op': 'trim | cut | replace | regex | number | date | concat | '
               'template | coalesce | lookup | if | switch | sum | count | '
               'join | link', '参数': '见算子定义'},
    ],
    'validate': '可选：[{op: required|regex|enum|range|cross_field, ...}]；'
                '固定格式字段（代码/编号/日期等）建议加 regex 校验，'
                '避免误取同行右侧或别处的无关文字',
}


def generation_schema(multiple_rules=False):
    """模型输出契约（供 prompt 展示；实际校验在 agent.validate.validate_spec）。"""
    spec = {
        'extraction_mode': 'complex',
        'tables': [{'ref': 't0', 'role': 'record_source',
                    'unique': '可选：true 时选择器必须唯一命中一张表',
                    'match': '选表条件，必须直接写在 tables[] 这一层（不要嵌套进 selector）：'
                             '支持 header_contains/title_contains/context_contains/'
                             'first_column_contains/row_contains 及 *_regex，可用 {all:[...]}/{any:[...]} 组合',
                    'region': '可选：{page: 页码, rect: [x0,y0,x1,y1], space: source|rectified}；'
                              '同文档存在多张同构表时必须带 page 消歧，页码从 1 开始',
                    '注意': 'match/region/index 等选表字段一律写在 tables[] 顶层；'
                            '禁止写成 {selector: {match: ...}}，嵌套写法不会被执行器识别'}],
        'task_shape': 'table_records | field_form | repeated_forms',
        'records': {'strategy': 'row（表格逐行）| form_instances（证照/表单标签值、每张表单一条）'
                                ' | key_value（左键右值的两列表格）| group_by',
                    'source_ref': '记录驱动表 ref，表格策略必须指向 role=record_source',
                    'instance_selector': '表单策略必填：{scope: document|page, source_ids: [文档地图的区域ID]}',
                    'row_filter': '可选，三种写法互斥，禁止混用：'
                                  '①期间块 {kind:"period_block", period:{start:"YYYY-MM-DD",end:"YYYY-MM-DD"}, label_column:{index:1}}；'
                                  '②起止行 {kind:"range", start:{op,column,value}, end:{op,column,value}}；'
                                  '③条件过滤 {kind:"where", where:[{op,column,value}]}。'
                                  'start/end 只能是含 op 的条件对象，不能写日期字符串；表示日期区间必须用 ①。'
                                  'op 仅支持 eq/neq/contains/not_contains/empty/not_empty/regex/date_between/date_overlaps/gt/gte/lt/lte；'
                                  'column 用 {index:N}，index 从 1 开始，禁止 0'},
        'fields': [FIELD_SCHEMA],
    }
    if not multiple_rules:
        return spec
    return {'rules': [{
        'name': '规则名称（中文，不含版本号）',
        'description': '可选：规则用途说明',
        'spec': spec,
        'schema': '可选：字段契约；最终以 spec 推导的逻辑字段 schema 为准',
    }]}


def schema_text(multiple_rules=False):
    return json.dumps(generation_schema(multiple_rules), ensure_ascii=False, indent=2)
