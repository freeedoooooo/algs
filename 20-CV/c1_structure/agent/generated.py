"""生成结果的证据契约；不生成文本，只校验结论与原文依据的绑定关系。"""
from .document_map import build_document_map


def build_generated_result(document_map, kind, value, claims, *, doc=None):
    if not str(kind or '').strip():
        raise ValueError('生成结果类型不能为空')
    if not str(value or '').strip():
        raise ValueError('生成结果内容不能为空')
    if not isinstance(claims, list) or not claims:
        raise ValueError('生成结果至少需要一条有依据的结论')
    document_map = document_map or build_document_map(doc or {})
    basis, checked = {}, []
    for index, claim in enumerate(claims, 1):
        if not isinstance(claim, dict):
            raise ValueError('结论须为对象')
        text = str(claim.get('text') or '').strip()
        refs = claim.get('evidence_refs') or []
        if not text or not isinstance(refs, list) or not refs:
            raise ValueError('结论缺少文本或证据引用')
        anchors, seen = [], set()
        for source_id in refs:
            if source_id in seen:
                continue
            seen.add(source_id)
            try:
                anchor = document_map.anchor(source_id, anchor_role='input')
            except ValueError as exc:
                raise ValueError('结论证据不存在：{}'.format(source_id)) from exc
            anchors.append(anchor)
            basis[source_id] = anchor
        checked.append({
            'claim_id': str(claim.get('claim_id') or 'c{}'.format(index)),
            'text': text, 'status': 'supported', 'evidence_refs': list(seen),
        })
    return {
        'schema': 'c1-generated-result/1', 'kind': str(kind).strip(),
        'value': str(value).strip(), 'claims': checked, 'basis': basis,
        'parse_fingerprint': document_map.fingerprint,
    }
