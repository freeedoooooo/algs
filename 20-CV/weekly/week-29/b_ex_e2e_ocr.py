"""
【导读】week-29 练习 · 模块 B（Day 2-周末）· 核心练习：TODO 自己填
先修：week-28 b_ex_svtr.py｜后续：week-30 b_ex_robust.py
运行：python b_ex_e2e_ocr.py
观察：端到端结果 + 分步中间结果 + bad case 归因报告
"""
from data_utils import run_det, crop_by_boxes, run_rec, postprocess

def e2e_ocr(img):
    # TODO 1: 预处理
    # TODO 2: 检测 → boxes
    # TODO 3: 按 boxes 裁剪文字行
    # TODO 4: 每行识别 → 文本
    # TODO 5: 后处理拼接
    raise NotImplementedError

def attribute_failure(img, intermediates, gt_text):
    # TODO 6: 逐步检查：预处理图/检测框/裁剪/识别结果/后处理，定位是哪步错
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 7: 跑真实场景，对 P0 bad case 库逐个归因，写报告
    raise NotImplementedError
