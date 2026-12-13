"""
【导读】week-18 练习 · 模块 B（Day 2-周末）· P2 毕业项目 · TODO 自己填
先修：week-17 b_ex_text_seg.py｜后续：week-19 P3 序列建模
运行：python b_ex_seg_project.py
观察：完整项目跑通 + 报告 + bad case 归因
"""
from data_utils import get_data, plot_curves, save_best, load_best, eval_metric

def run_project(task='segmentation'):
    # TODO 1: 数据（加载→增强→拆分→loaders）
    # TODO 2: 模型（YOLO 或 U-Net，写清选择理由）
    # TODO 3: 训练（早停 + 保存最佳）
    # TODO 4: 评估（mAP 或分割 IoU）+ 可视化
    # TODO 5: bad case 归因（对 P0 素材逐样本分类：漏检/框歪/重复/碎裂/后处理）
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 6: 跑通并写项目报告（每个技术选择写"为什么"）
    raise NotImplementedError
