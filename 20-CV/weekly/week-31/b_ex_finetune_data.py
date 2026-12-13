"""
【导读】week-31 练习 · 模块 B（Day 2-周末）· 核心练习：TODO 自己填
先修：week-30 b_ex_robust.py｜后续：week-32 b_ex_onnx.py
运行：python b_ex_finetune_data.py
观察：微调前后效果 + bad case 攻坚报告
"""
from data_utils import audit_data, dedup, load_badcases

def audit_and_clean(data_dir):
    # TODO 1: 分布统计 + 重复检测 + 标注错误抽查
    report = audit_data(data_dir)
    # TODO 2: 去重 + 去废图
    clean = dedup(data_dir)
    return report, clean

def finetune_business(config):
    # TODO 3: 检测头微调（业务数据）
    # TODO 4: 识别头微调 + 自定义字典
    raise NotImplementedError

def attack_badcases(model, badcases):
    # TODO 5: 按类型攻坚（阈值/后处理/补数据），每次记录效果
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 6: 跑完整流程，写微调 + 攻坚报告
    raise NotImplementedError
