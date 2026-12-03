import sys, json, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, 'D:/PROJECT/Project_HU/freeedoooooo/algs/20-CV')
from c1_structure.agent import llm, rule_author

doc = json.load(open(r'D:/PROJECT/Project_HU/freeedoooooo/algs/20-CV/c1_structure/data/doc39_parse_raw.json', encoding='utf-8'))
captured = {}
def spy(prompt, spec):
    obj = llm.raw_call(prompt, spec)
    captured['obj'] = obj
    return obj
try:
    rule_author.generate_rule(doc, user_prompt='抽取合并所有者权益变动表的所有数据，所有行 + 列', llm_fn=spy)
except Exception as exc:
    pass
obj = captured.get('obj')
if obj is not None:
    with open(r'D:/PROJECT/Project_HU/freeedoooooo/algs/20-CV/c1_structure/data/_doc39_captured_spec.json','w',encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    print('SAVED')
    for i,t in enumerate(obj.get('tables') or []):
        print('TABLE', i, json.dumps(t, ensure_ascii=False)[:600])
    print('RECORDS', json.dumps(obj.get('records'), ensure_ascii=False))
    print('FIELDS_COUNT', len(obj.get('fields') or []))
else:
    print('NO CAPTURE')
