"""行项目名≠列名：期间块 + where 定位表格行项目并取该行全部数值列。"""
import copy
import unittest

from c1_structure.agent import validate
from c1_structure.agent.prompts import _schema, rule_author_v2


def _equity_doc():
    """模拟公司股东权益变动表：含2024/2025两段、'股东投入资本'行项目。"""
    headers = ['项目', '附注', '股本', '资本公积', '盈余公积', '股东权益合计']
    def row(*vals):
        return list(vals)
    rows = [
        row('2024年1月1日至6月30日止期间增减变动额', ''),
        row('股东投入资本', '', '222,437.00', '15,276,596.26', '', '15,499,033.26'),
        row('2025年1月1日至6月30日止期间增减变动额', ''),
        row('股东投入资本', '', '389,970.00', '21,586,605.15', '', '21,976,575.15'),
        row('2025年6月30日余额', '', '3,708,361,809.00', '32,486,001,866.67',
            '1,931,158,581.45', '2,012,925,643.61'),
    ]
    table = {'headers': headers, 'rows': rows,
             'cells': [[[100, 200 + c * 80, 150, 230 + c * 80]
                        for c in range(len(headers))]],
             'coord': {'space': 'source'}}
    return {'pages': [{'index': 3, 'space': 'source', 'size': [1000, 1000],
                       'texts': [], 'tables': [table]}],
            'stitched_tables': []}


def _spec(project_filter=True):
    headers = ['项目', '附注', '股本', '资本公积', '盈余公积', '股东权益合计']
    fields = []
    for target in headers:
        col = {'index': 1} if target == '项目' else {'header_contains': target}
        fields.append({'target': target,
                       'pipeline': [{'op': 'cell', 'source': 'main', 'column': col}]})
    rf = {'kind': 'period_block',
          'period': {'start': '2025-01-01', 'end': '2025-06-30'},
          'label_column': {'index': 1}}
    if project_filter:
        rf['where'] = [{'op': 'contains', 'column': {'index': 1},
                        'value': '股东投入资本'}]
    return {'extraction_mode': 'complex', 'task_shape': 'table_records',
            'tables': [{'ref': 'main', 'role': 'record_source', 'unique': True,
                        'index': 1}],
            'records': {'strategy': 'row', 'source_ref': 'main',
                        'row_filter': rf},
            'fields': fields}


class RowItemLocationTest(unittest.TestCase):

    def setUp(self):
        self.doc = _equity_doc()

    def test_wrong_column_writeup_yields_empty(self):
        """把项目名当列名：全部取空，正是线上报错的成因。"""
        spec = copy.deepcopy(_spec(project_filter=False))
        spec['fields'] = [{'target': '股东投入资本', 'pipeline': [
            {'op': 'cell', 'source': 'main',
             'column': {'header_contains': '股东投入资本'}}]}]
        diag = validate.dry_run(spec, self.doc)
        self.assertFalse(diag.get('error'))
        self.assertEqual(diag['field_hits']['股东投入资本'], 0)

    def test_period_plus_where_picks_single_row(self):
        diag = validate.dry_run(_spec(), self.doc)
        self.assertFalse(diag.get('error'))
        self.assertEqual(diag['records_n'], 1)

    def test_all_populated_columns_of_row_captured(self):
        diag = validate.dry_run(_spec(), self.doc)
        row = diag['records'][0]['values']
        self.assertEqual(row['项目'], '股东投入资本')
        self.assertEqual(row['股本'], '389,970.00')
        self.assertEqual(row['资本公积'], '21,586,605.15')
        self.assertEqual(row['股东权益合计'], '21,976,575.15')
        self.assertEqual(row['盈余公积'], '')  # 源表为空，如实保留

    def test_number_transform_bool_strip_keeps_value(self):
        """线上真实形态：cell 取到带千分位金额后接 number(strip:true)，值不得被吃掉。"""
        spec = copy.deepcopy(_spec())
        spec['fields'][-1]['pipeline'].append({'op': 'number', 'strip': True})
        diag = validate.dry_run(spec, self.doc)
        self.assertFalse(diag.get('error'))
        self.assertEqual(diag['field_hits']['股东权益合计'], 1)
        self.assertEqual(diag['records'][0]['values']['股东权益合计'],
                         21976575.15)

    def test_end_to_end_prompt_contract(self):
        self.assertTrue(rule_author_v2.PROMPT_VERSION.startswith('v2.'))
        text = rule_author_v2._EXTRA_RULES
        self.assertIn('行项目名 ≠ 列名', text)
        self.assertIn('where', text)
        # 通用的语义判断与定位写法保留
        self.assertIn('列名', text)
        self.assertIn('period_block', text)
        # 定制化的口径与具体案例名已回收：提示词不替用户决定取几列，也不拿单份文档举例
        self.assertNotIn('必须把该行涉及的所有数值列都声明出来', text)
        for case_name in ('股东投入资本', '净利润', '营业收入',
                          '合并/公司股东权益变动表'):
            self.assertNotIn(case_name, text)
        schema_text = _schema.schema_text()
        self.assertIn('禁止写行项目名', schema_text)
        for case_name in ('股东投入资本', '净利润', '营业收入'):
            self.assertNotIn(case_name, schema_text)


if __name__ == '__main__':
    unittest.main()
