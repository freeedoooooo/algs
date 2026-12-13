"""
【导读】week-09 练习 · 模块 B-C（Day 2-4）· 核心练习：TODO 自己填
先修：week-08 b_ex_cnn.py｜后续：week-10 b_ex_eval.py
运行：python b_ex_resnet.py（week-09 目录；首次下载 CIFAR-10 到 data/）
观察：CIFAR-10 测试准确率 ≥90%；消融去掉残差/BN 看退化
"""
import torch, torch.nn as nn
from data_utils import get_cifar10, plot_curves

train_loader, test_loader = get_cifar10()

class ResidualBlock(nn.Module):
    def __init__(self, cin, cout, stride=1):
        super().__init__()
        # TODO 1: 主路径 F(x)：Conv3x3(cin,cout,stride) → BN → ReLU → Conv3x3 → BN
        self.conv1 = self.bn1 = self.relu = self.conv2 = self.bn2 = None
        # TODO 2: shortcut：stride!=1 或通道不等时用 1x1 卷积投影（含 BN）
        self.shortcut = None
    def forward(self, x):
        # TODO 3: y = F(x) + shortcut(x)，最后过 ReLU
        raise NotImplementedError

class SmallResNet(nn.Module):
    def __init__(self):
        super().__init__()
        # TODO 4: stem Conv(3→16) + BN + ReLU，接若干 ResidualBlock，全局池化 + FC(→10)
        raise NotImplementedError
    def forward(self, x):
        raise NotImplementedError

if __name__ == '__main__':
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    model = SmallResNet().to(device)
    loss_fn = nn.CrossEntropyLoss()
    opt = torch.optim.SGD(model.parameters(), lr=0.1, weight_decay=1e-4)
    # TODO 5: 训练循环（同 week-06），20 epoch，画曲线，测 test acc ≥90%
    # TODO 6（选做）: 去掉 shortcut / BN 各训一次，对比退化与收敛
    raise NotImplementedError
