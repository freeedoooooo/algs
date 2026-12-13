"""
【导读】week-25 练习 · 模块 B（Day 2-周末）· 核心练习：TODO 自己填
先修：week-24 b_ex_dbnet.py｜后续：week-26 b_ex_crnn.py
运行：python b_ex_dbnet_finetune.py
观察：微调前后 mAP/召回对比
"""
from data_utils import eval_det, sweep_postprocess

def finetune_and_eval(config):
    # TODO 1: 用 PaddleOCR 微调检测头（配置数据路径/epoch）
    # TODO 2: 基线评估 eval_det（mAP/召回）
    raise NotImplementedError

def tune_postprocess(results):
    # TODO 3: sweep 阈值/膨胀核/NMS，控制变量，记录 mAP/召回
    # TODO 4: 对漏检/误检/框断/重复四类 bad case 各调对应参数
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 5: 跑微调+调参，写前后对比报告
    raise NotImplementedError
