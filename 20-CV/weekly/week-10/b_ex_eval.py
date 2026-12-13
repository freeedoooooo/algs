"""
【导读】week-10 练习 · 模块 B-C（Day 2-4）· 核心练习：TODO 自己填
先修：week-09 b_ex_resnet.py｜后续：week-11 b_ex_transfer.py
运行：python b_ex_eval.py
观察：混淆矩阵热力图、每类 P/R/F1、train/val gap 判断
"""
import numpy as np, torch
from sklearn.metrics import confusion_matrix, classification_report

def predict_all(model, loader, device):
    model.eval(); ys=[]; ps=[]
    with torch.no_grad():
        for xb,yb in loader:
            # TODO 1: 前向拿 logits，argmax 得预测，收集 y 和 pred
            raise NotImplementedError
    return np.array(ys), np.array(ps)

def diagnose(y_true, y_pred, classes, train_hist, val_hist):
    # TODO 2: 算混淆矩阵并找最易混的一对（非对角最大）
    cm = confusion_matrix(y_true, y_pred)
    print(classification_report(y_true, y_pred, target_names=classes))
    # TODO 3: 打印每类 P/R/F1 最低的类
    # TODO 4: 看 train_hist/val_hist 末段 gap，判断过拟合/欠拟合/健康
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 5: 加载 week-09 训好的模型（或快速训一个），跑 predict_all → diagnose
    raise NotImplementedError
