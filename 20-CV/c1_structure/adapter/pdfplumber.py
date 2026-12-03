"""
adapter/pdfplumber.py — 文本层 PDF 路线适配。

该路线文字投影与表格均来自文本层直读（带 bbox，零识别误差）；
无版面语义（blocks 空）。原始 find_tables 快照只落 raw/pdfplumber.json。
"""
from . import base


def page(pg):
    out = base._page_shell(pg)
    out['texts'] = base._texts(pg)
    out['blocks'] = []
    out['tables'] = [base._table(t) for t in pg.get('structured_tables') or []]
    return out