"""抽取模式解析与历史规格兼容。"""

EXTRACTION_MODES = ('simple', 'complex', 'intelligent')


def extraction_mode(spec):
    if not isinstance(spec, dict):
        return 'simple'
    mode = spec.get('extraction_mode')
    if mode in EXTRACTION_MODES:
        return mode
    if spec.get('spec_version') == 3:
        return 'intelligent'
    if spec.get('spec_version') == 2:
        return 'simple' if spec.get('origin') == 'simple' else 'complex'
    return 'simple'


def uses_logic_engine(spec):
    if not isinstance(spec, dict):
        return False
    if 'extraction_mode' in spec:
        return extraction_mode(spec) in ('simple', 'complex')
    return spec.get('spec_version') == 2
