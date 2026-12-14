"""通用日期与会计期间解析，供语义规划和行筛选共同使用。"""
import datetime as _dt
import re


def _date(year, month, day):
    try:
        return _dt.date(int(year), int(month), int(day))
    except (TypeError, ValueError):
        return None


def _iso(value):
    return value.isoformat() if isinstance(value, _dt.date) else None


def _shift_months(value, months):
    index = value.year * 12 + value.month - 1 + months
    return _dt.date(index // 12, index % 12 + 1, 1)


def _year_number(value):
    year = int(value)
    if year < 100:
        return 2000 + year if year < 70 else 1900 + year
    return year


_YEAR_TOKEN = r'(?:(?:19|20)\d{2}|(?<!\d)\d{2})'
_FULL_DATE = re.compile(
    r'(?P<year>' + _YEAR_TOKEN + r')\s*[年./-]\s*'
    r'(?P<month>\d{1,2})\s*[月./-]\s*(?P<day>\d{1,2})\s*日?')
_RANGE = re.compile(
    r'(?P<y1>' + _YEAR_TOKEN + r')\s*[年./-]\s*(?P<m1>\d{1,2})\s*[月./-]\s*(?P<d1>\d{1,2})\s*日?'
    r'\s*(?:至|到|~|～|—|–|-)\s*'
    r'(?:(?P<y2>' + _YEAR_TOKEN + r')\s*[年./-]\s*)?'
    r'(?P<m2>\d{1,2})\s*[月./-]\s*(?P<d2>\d{1,2})\s*日?')
_HALF = re.compile(
    r'(?P<year>' + _YEAR_TOKEN + r')\s*年?\s*(?P<half>[上下一])半\s*年?'
    r'|(?P<year2>' + _YEAR_TOKEN + r')\s*[\s-]*(?P<half2>H[12])', re.I)
_QUARTER = re.compile(
    r'(?P<year>' + _YEAR_TOKEN + r')\s*年?\s*(?:第\s*)?'
    r'(?P<quarter>[一二三四1-4])\s*季度', re.I)
_YEAR = re.compile(r'(?P<year>' + _YEAR_TOKEN + r')\s*年(?!\s*\d{1,2}\s*月)')


def _period(start, end, kind, raw):
    return {'start': _iso(start), 'end': _iso(end),
            'kind': kind, 'raw': raw}


def parse_period(text):
    """解析明确期间；无法可靠解释时返回 None，不猜相对期间。"""
    text = str(text or '').strip()
    if not text:
        return None
    match = _RANGE.search(text)
    if match:
        start = _date(_year_number(match.group('y1')), match.group('m1'), match.group('d1'))
        end = _date(_year_number(match.group('y2') or match.group('y1')),
                    match.group('m2'), match.group('d2'))
        if start and end and start <= end:
            return _period(start, end, 'range', match.group(0))
    match = _HALF.search(text)
    if match:
        year = _year_number(match.group('year') or match.group('year2'))
        half = (match.group('half') or match.group('half2')).lower()
        start = _dt.date(year, 1 if half in ('上', 'h1') else 7, 1)
        end = _dt.date(year, 6, 30) if start.month == 1 else _dt.date(year, 12, 31)
        return _period(start, end, 'half_year', match.group(0))
    match = _QUARTER.search(text)
    if match:
        year = _year_number(match.group('year'))
        quarter = '一二三四1234'.index(match.group('quarter')) % 4 + 1
        start = _dt.date(year, (quarter - 1) * 3 + 1, 1)
        end = _shift_months(start, 3) - _dt.timedelta(days=1)
        return _period(start, end, 'quarter', match.group(0))
    match = _YEAR.search(text)
    if match:
        year = _year_number(match.group('year'))
        return _period(_dt.date(year, 1, 1), _dt.date(year, 12, 31),
                       'year', match.group(0))
    matches = list(_FULL_DATE.finditer(text))
    if len(matches) == 1:
        match = matches[0]
        value = _date(_year_number(match.group('year')), match.group('month'), match.group('day'))
        if value:
            return _period(value, value, 'date', match.group(0))
    return None


def extract_temporal_markers(text):
    """提取文本中的期间/日期标记，保留原文与位置，供行边界定位。"""
    text = str(text or '')
    found = []
    occupied = []
    for match in _RANGE.finditer(text):
        start = _date(_year_number(match.group('y1')), match.group('m1'), match.group('d1'))
        end = _date(_year_number(match.group('y2') or match.group('y1')),
                    match.group('m2'), match.group('d2'))
        if start and end and start <= end:
            found.append(dict(_period(start, end, 'range', match.group(0)),
                              span=match.span()))
            occupied.append(match.span())
    for regex, kind in ((_HALF, 'half_year'), (_QUARTER, 'quarter')):
        for match in regex.finditer(text):
            if any(a <= match.start() < b for a, b in occupied):
                continue
            period = parse_period(match.group(0))
            if period:
                found.append(dict(period, span=match.span()))
                occupied.append(match.span())
    for match in _FULL_DATE.finditer(text):
        if any(a <= match.start() < b for a, b in occupied):
            continue
        value = _date(_year_number(match.group('year')), match.group('month'), match.group('day'))
        if value:
            found.append(dict(_period(value, value, 'date', match.group(0)),
                              span=match.span()))
    found.sort(key=lambda item: (item['span'][0], item['span'][1]))
    return found
