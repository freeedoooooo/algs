"""
【导读】week-28 练习 · 模块 B（Day 2-周末）· 了解级实验 · TODO 自己填
先修：week-27 b_ex_ctc.py｜后续：week-29 b_ex_e2e_ocr.py
运行：python b_ex_svtr.py
观察：SVTR vs CRNN 对比结论
"""
from data_utils import load_rec_models, eval_rec

def compare_recognizers(test_data):
    # TODO 1: PaddleOCR 分别加载 CRNN 与 SVTR 识别模型
    models = load_rec_models()
    # TODO 2: 同一测试集评估准确率/速度
    # TODO 3: 按 bad case 类型（规则/弯曲/艺术字）分别统计
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 4: 跑对比，写结论：我的任务该用哪个？（多数情况 CRNN 够）
    raise NotImplementedError
