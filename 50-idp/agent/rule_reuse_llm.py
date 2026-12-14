"""LLM 驱动的规则复用判定：确定性召回候选，LLM 做最终语义判断。

不访问数据库；候选规则由调用方传入（已含 description / output_schema / spec）。
Stub 模式保守返回不复用，避免占位模型误判导致错误复用。
"""
import json
import re

from . import llm
from .rule_reuse import similarity

DECISION_SCHEMA = 'c1-rule-reuse-decision/1'


def _candidate_view(rule):
    """压缩规则为 LLM 判定所需的摘要，不含资料号/页码/样本值。"""
    rule = rule or {}
    schema = rule.get('output_schema_json') or rule.get('output_schema') or {}
    if isinstance(schema, str):
        try:
            schema = json.loads(schema)
        except ValueError:
            schema = {}
    fields = []
    for item in (schema.get('fields') or []) if isinstance(schema, dict) else []:
        if isinstance(item, dict) and item.get('name'):
            fields.append(str(item['name']))
    spec = rule.get('extraction_spec_json') or rule.get('extraction_spec') or {}
    if isinstance(spec, str):
        try:
            spec = json.loads(spec)
        except ValueError:
            spec = {}
    shape = spec.get('task_shape') if isinstance(spec, dict) else None
    row_filter = ((spec.get('records') or {}).get('row_filter')
                  if isinstance(spec, dict) else None)
    return {
        'rule_id': rule.get('id'),
        'name': rule.get('name'),
        'description': rule.get('description'),
        'task_shape': shape,
        'output_fields': fields,
        'row_filter': row_filter,
    }


def recall(description, rules, output_fields=None, *, threshold=0.35, limit=5):
    """确定性粗召回：描述相似度或输出字段集合命中即入选，不判定复用。"""
    wanted = {str(f).strip() for f in (output_fields or []) if str(f).strip()}
    ranked = []
    for rule in rules or []:
        view = _candidate_view(rule)
        score = similarity(str(description or ''), view.get('description') or '')
        overlap = len(wanted & set(view['output_fields'])) / float(len(wanted)) \
            if wanted else 0.0
        if score >= threshold or overlap >= 0.6:
            ranked.append((max(score, overlap), view))
    ranked.sort(key=lambda item: (-item[0], str(item[1].get('rule_id'))))
    return [view for _score, view in ranked[:limit]]


def _render_prompt(description, doc_summary, candidates):
    lines = [
        '你是抽取规则复用判定器。判断现有规则能否直接用于当前文档与需求。',
        '规则可复用的条件：任务形状一致、目标来源语义一致、输出字段语义一致；',
        '期间等参数可以覆盖，但表口径/字段语义不能改变。',
        '只输出 JSON，不要解释。',
        '',
        '当前需求：' + str(description or ''),
        '当前文档画像：' + json.dumps(doc_summary or {}, ensure_ascii=False)[:2500],
        '候选规则：' + json.dumps(candidates, ensure_ascii=False)[:3500],
        '',
        'JSON 契约：',
        '{"reuse": true/false, "rule_id": 命中的规则ID或null,',
        ' "reason": "简短理由",',
        ' "parameter_overrides": {"records.row_filter.period": {"start":"YYYY-MM-DD","end":"YYYY-MM-DD"}}}',
    ]
    return '\n'.join(lines)


def _stub_decision(prompt):
    return {'reuse': False, 'rule_id': None,
            'reason': 'stub 模式保守不复用', 'parameter_overrides': {}}


def decide_reuse(description, doc_summary, candidates, *, llm_fn=None):
    """LLM 语义判定。返回决策 dict 或 None（无候选）。"""
    if not candidates:
        return None
    prompt = _render_prompt(description, doc_summary, candidates)
    if llm_fn is not None:
        result = llm_fn(prompt)
    else:
        schema = {'schema': DECISION_SCHEMA}
        result, _meta = llm.call_json(
            prompt, schema, spec={'prompt_version': 'rule-reuse-v1'},
            stub=_stub_decision)
    if not isinstance(result, dict):
        return None
    decision = {
        'schema': DECISION_SCHEMA,
        'reuse': bool(result.get('reuse')),
        'rule_id': result.get('rule_id'),
        'reason': str(result.get('reason') or ''),
        'parameter_overrides': result.get('parameter_overrides') or {},
    }
    if not decision['reuse'] or not decision['rule_id']:
        decision['reuse'] = False
        decision['parameter_overrides'] = {}
    return decision
