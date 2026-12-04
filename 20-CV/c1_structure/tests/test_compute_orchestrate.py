"""编排层单测（不连 DB）：元数据链、极简复核、路由注册、结果表无冗余字段。"""
import os
import sys
import importlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(ROOT))
PKG = os.path.basename(ROOT)

def _load(name):
    return importlib.import_module(PKG + '.' + name)

orch = _load('compute.orchestrate')
errors = _load('store.errors')

ok = 0

def check(name, cond, detail=''):
    global ok
    if cond:
        ok += 1
        print('  PASS ' + name)
    else:
        raise AssertionError('FAIL ' + name + ' :: ' + str(detail))

# --- 结果表列：只有 id + def_id + 前缀_value + computed_at ---
for mod, cols_name, value_col in [
    (_load('store.index_repo'), '_VALUE_COLS', 'index_value'),
    (_load('store.rule_repo'), '_VALUE_COLS', 'rule_value'),
    (_load('store.frame_repo'), '_VALUE_COLS', 'frame_value')]:
    cols = getattr(mod, cols_name)
    check(mod.__name__.split('.')[-1] + ' 结果列极简',
          set(cols) == {'id', 'computed_at', value_col,
                        cols[1]}, cols)
    check(mod.__name__.split('.')[-1] + ' 无输入/依赖/锚点字段',
          not any(k in cols for k in ('input_rows_json', 'detail_json',
                                      '_ids_json', 'outcome', 'score_text')),
          cols)

# --- 元数据链（打桩）---
class FakeRepo:
    def __init__(self, rows, defs=None):
        self.rows, self.defs = rows, defs or {}
    def get_value(self, vid):
        return self.rows.get(vid)
    def get_def(self, **kw):
        key = list(kw.values())[0]
        return self.defs.get(key)
    def list_values(self, **kw):
        field = getattr(self, 'field', 'value')
        return ([{field: '24'}] if self.rows else [])

index_repo = _load('store.index_repo')
rule_repo = _load('store.rule_repo')
frame_repo = _load('store.frame_repo')

i_def = {'id': 1, 'name': '金额合计', 'source_table': 't',
         'source_column': 'amt', 'aggregate': 'count', 'filter_json': []}
r_def = {'id': 2, 'name': '超阈值', 'conditions_json': [
             {'alias': 'm1', 'op': 'gt', 'threshold': 10}],
         'combine': 'all', 'index_refs_json': [{'index_id': 1, 'alias': 'm1'}]}
f_def = {'id': 3, 'name': '综合', 'combine': 'weighted', 'threshold': '0.8',
         'rule_refs_json': [{'rule_id': 2, 'weight': 1, 'veto': False}]}

orig = (orch.index_repo, orch.rule_repo, orch.frame_repo)
fi = FakeRepo({}, {1: i_def}); fi.field = 'index_value'
fr = FakeRepo({}, {2: r_def}); fr.field = 'rule_value'
ff = FakeRepo({}, {3: f_def}); ff.field = 'frame_value'
orch.index_repo, orch.rule_repo, orch.frame_repo = fi, fr, ff
try:
    # 给 frame 结果行
    ff.rows = {1: {'id': 1, 'frame_id': 3, 'frame_value': 'pass（1）'}}
    out = orch.parse_lineage('frame', 1)
    check('框架 lineage 顶层 scope', out['definition']['scope'] == 'frame')
    check('框架 lineage 引用规则数组',
          len(out['definition']['refs']) == 1
          and out['definition']['refs'][0]['scope'] == 'rule')
    check('规则 lineage 引用指标数组',
          out['definition']['refs'][0]['refs'][0]['scope'] == 'index')
    check('元数据链无行锚点',
          all(k not in str(out) for k in ('record_id', 'cell_bbox')))
finally:
    orch.index_repo, orch.rule_repo, orch.frame_repo = orig

# --- 复核字段名 ---
engine_mod = _load('compute.engine')
orig_ci = engine_mod.compute_index
engine_mod.compute_index = lambda d: '24'
try:
    orch.index_repo = FakeRepo({1: {'id': 1, 'index_id': 1, 'index_value': '24'}})
    orch.index_repo.defs = {1: i_def}
    r = orch.replay_value('index', 1)
    check('replay 用 index_value 字段', 'index_value' in r['checks'])
    check('replay 一致', r['consistent'])
    orch.index_repo = FakeRepo({2: {'id': 2, 'index_id': 1, 'index_value': '999'}})
    orch.index_repo.defs = {1: i_def}
    r2 = orch.replay_value('index', 2)
    check('replay 检测值篡改', not r2['consistent'])
finally:
    engine_mod.compute_index = orig_ci
    orch.index_repo = index_repo

# --- 来源文档改走入库回执，不再逐指标查业务表 ---
class SourceIndexRepo:
    def list_defs(self):
        return [{'id': 1, 'datasource_id': 1, 'source_table': 'orders'},
                {'id': 2, 'datasource_id': 1, 'source_table': 'orders'}]


class SourceLoader:
    def table_comments(self, ds, tables):
        return {table: '销售订单' for table in tables}


class SourceCatalogLoad:
    def get_datasource(self, ds_id):
        return {'id': ds_id}
    def list_loaded_results(self):
        return [
            {'datasource_id': 1, 'target_table': 'orders',
             'doc_id': 6, 'name': '四月.pdf', 'extract_result_id': 61,
             'load_binding_id': 601, 'row_count': 2},
            {'datasource_id': 1, 'target_table': 'orders',
             'doc_id': 6, 'name': '四月.pdf', 'extract_result_id': 62,
             'load_binding_id': 602, 'row_count': 3},
            {'datasource_id': 1, 'target_table': 'orders',
             'doc_id': 7, 'name': '五月.pdf', 'extract_result_id': 71,
             'load_binding_id': 701, 'row_count': 1},
        ]


appmod = _load('app')
source_modules = {
    'store.index_repo': SourceIndexRepo(),
    'store.loader': SourceLoader(),
    'store.catalog.load': SourceCatalogLoad(),
}
orig_load = appmod._load
appmod._load = lambda name: source_modules[name]
try:
    source_out = appmod.api_compute_source_documents()
    check('同资料多个结果按回执独立展开', len(source_out['items']) == 6)
    check('来源文档保留指标关联',
          {x['index_id'] for x in source_out['items']} == {1, 2})
    check('来源文档按结果回执汇总行数',
          sorted((x['doc_id'], x['row_count']) for x in source_out['items']) ==
          [(6, 2), (6, 2), (6, 3), (6, 3), (7, 1), (7, 1)])
    check('来源文档统一 doc_id 契约，不输出 file_id',
          all('doc_id' in x and 'file_id' not in x
              for x in source_out['items']))
    check('来源文档表注释只读一次',
          len(source_out['tables']) == 1
          and source_out['tables'][0]['table_comment'] == '销售订单')
finally:
    appmod._load = orig_load


# --- 路由注册 ---
paths = {}
for route in appmod.app.routes:
    for m in getattr(route, 'methods', []) or []:
        paths.setdefault((m, route.path), True)
required = [
    ('GET', '/api/compute/layout'), ('PUT', '/api/compute/layout'),
    ('GET', '/api/compute/source-documents'),
    ('GET', '/api/index'), ('POST', '/api/index'),
    ('GET', '/api/index/{index_id}'), ('DELETE', '/api/index/{index_id}'),
    ('POST', '/api/index/{index_id}/run'),
    ('GET', '/api/index/{index_id}/values'),
    ('GET', '/api/index/{index_id}/source-preview'),
    ('GET', '/api/index/value/{value_id}/lineage'),
    ('GET', '/api/index/value/{value_id}/replay'),
    ('GET', '/api/rule'), ('POST', '/api/rule'),
    ('GET', '/api/rule/{rule_id}'), ('DELETE', '/api/rule/{rule_id}'),
    ('POST', '/api/rule/{rule_id}/run'),
    ('GET', '/api/rule/{rule_id}/values'),
    ('GET', '/api/rule/value/{value_id}/lineage'),
    ('GET', '/api/rule/value/{value_id}/replay'),
    ('GET', '/api/frame'), ('POST', '/api/frame'),
    ('GET', '/api/frame/{frame_id}'), ('DELETE', '/api/frame/{frame_id}'),
    ('POST', '/api/frame/{frame_id}/run'),
    ('GET', '/api/frame/{frame_id}/values'),
    ('GET', '/api/frame/value/{value_id}/lineage'),
    ('GET', '/api/frame/value/{value_id}/replay'),
]
missing = [k for k in required if k not in paths]
check('计算 API 路由全注册', not missing, missing)
check('抽取规则 API 保留', ('GET', '/api/extract-rules') in paths)

print('orchestrate logic: {} checks passed'.format(ok))
