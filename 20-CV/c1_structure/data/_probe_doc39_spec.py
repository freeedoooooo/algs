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
    res = rule_author.generate_rule(
        doc, user_prompt='抽取合并所有者权益变动表的所有数据，所有行 + 列',
        llm_fn=spy)
    print('RESULT: success (unexpected)')
    spec = getattr(res, 'spec', None)
    print(json.dumps(spec, ensure_ascii=False, indent=2)[:3000] if spec else 'no spec')
except Exception as exc:
    print('EXC', type(exc).__name__, str(exc)[:200])
print('=== CAPTURED RAW ===')
obj = captured.get('obj')
if obj is not None:
    print(json.dumps(obj, ensure_ascii=False, indent=2)[:12000])
else:
    print('NO CAPTURE')
