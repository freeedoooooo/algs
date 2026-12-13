# -*- coding: utf-8 -*-
"""生成 week-NN 的 README.md / notes.md / 练习脚本 / weekly-notes/week-NN/index.html
用法：python build.py [数据模块名 ...]  如 python build.py data_p1de data_p2
不传参数则生成所有已导入数据模块中的周。
"""
import os, sys, importlib, re
from common import build_html, build_notes_md, build_readme, build_exercise

def build_scaffold(n, fname, w):
    """为 README 引用到的脚手架文件生成可运行骨架（非核心学习，直接给可用的模板）。"""
    title=w['title']
    if fname.startswith('data_utils'):
        return f'''"""week-{n:02d} 共享脚手架 · {title}（数据加载/画图/保存，非学习重点，可直接改）。"""
import os, numpy as np, torch
from torch.utils.data import DataLoader, TensorDataset

def plot_curves(train, val, save='output/curve.png', labels=('train','val')):
    import matplotlib.pyplot as plt
    os.makedirs(os.path.dirname(save) or '.', exist_ok=True)
    plt.figure(figsize=(8,4))
    plt.plot(train, label=labels[0]); plt.plot(val, label=labels[1])
    plt.xlabel('epoch'); plt.legend(); plt.savefig(save); print('曲线已存', save)

def save_best(model, path='output/best.pt'):
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    torch.save(model.state_dict(), path)

def load_best(model, path='output/best.pt'):
    model.load_state_dict(torch.load(path, weights_only=True)); return model

def num_params(model):
    return sum(p.numel() for p in model.parameters())

# 具体数据集加载按本周 README 模块 A 的说明补充（torchvision.datasets / 自定义 Dataset）
'''
    tag=fname.replace('.py','')
    return f'''"""
【导读】week-{n:02d} 脚手架 · {tag} · {title}
角色：脚手架（可直接运行/照改，不是核心学习）——敲它学不到本周核心，替你省时间。
先修：见 README 模块顺序表｜运行：python {fname}
"""
import os, numpy as np, torch

def main():
    # TODO（脚手架，按 README 对应模块补充）：
    #   1. 数据加载 / 预处理
    #   2. 打印 shape 或中间结果确认正确
    #   3. 保存到 output/ 供后续练习脚本使用
    os.makedirs('output', exist_ok=True)
    print('week-{n:02d} scaffold: {tag} — 按 README 模块要求补充具体逻辑')

if __name__ == '__main__':
    main()
'''


ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
WEEKLY = os.path.join(ROOT, 'weekly')
NOTES = os.path.join(ROOT, 'weekly-notes')

ALL_WEEKS = {}
DATA_MODULES = ['data_p1de','data_p2','data_p3','data_p4','data_p5']
EX_NAME = {
 9:'resnet',10:'eval',11:'transfer',12:'transfer_project',
 13:'yolo_basics',14:'yolo_custom',15:'map_eval',16:'unet',17:'text_seg',18:'seg_project',
 19:'rnn',20:'lstm',21:'attention',22:'transformer',
 23:'text_det',24:'dbnet',25:'dbnet_finetune',26:'crnn',27:'ctc',28:'svtr',
 29:'e2e_ocr',30:'robust',31:'finetune_data',32:'onnx',33:'tensorrt',34:'api',35:'docker',36:'final_project',
}

def load(mods):
    for m in mods:
        try:
            mod = importlib.import_module(m)
        except ImportError as e:
            print(f'[skip] {m}: {e}')
            continue
        for k,v in getattr(mod,'WEEKS',{}).items():
            ALL_WEEKS[k]=v
        print(f'[load] {m}: weeks {sorted(getattr(mod,"WEEKS",{}).keys())}')

def write(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path,'w',encoding='utf-8') as f:
        f.write(content)

def build_one(w):
    n=w['num']
    wd=os.path.join(WEEKLY,f'week-{n:02d}')
    # README
    write(os.path.join(wd,'README.md'), build_readme(w))
    # notes 真相源
    write(os.path.join(wd,'notes.md'), build_notes_md(w))
    # 练习脚本：从 exercise 文件名推导
    exname=f"b_ex_{EX_NAME[n]}.py" if n in EX_NAME else f"b_ex_week{n:02d}.py"
    write(os.path.join(wd,exname), build_exercise(w))
    # 脚手架：从 order_table 提取 a_*.py / data_utils.py / *_viz.py 等（排除练习与主脚本）
    scaffolds=[]
    for m in re.findall(r'`([A-Za-z0-9_]+\.py)`', w.get('order_table','')):
        if m.startswith('b_ex_') or m==exname: continue
        if m.startswith('a_') or m=='data_utils.py' or m.endswith('_viz.py') or m.endswith('_check.py'):
            if m not in scaffolds:
                write(os.path.join(wd,m), build_scaffold(n,m,w)); scaffolds.append(m)
    # 派生 HTML
    write(os.path.join(NOTES,f'week-{n:02d}','index.html'), build_html(w))
    print(f'[ok] week-{n:02d}: README + notes.md + {exname} + {len(scaffolds)} 脚手架 + weekly-notes/week-{n:02d}/index.html')

if __name__ == '__main__':
    mods = sys.argv[1:] if len(sys.argv)>1 else DATA_MODULES
    load(mods)
    for n in sorted(ALL_WEEKS):
        build_one(ALL_WEEKS[n])
    print(f'DONE: built {len(ALL_WEEKS)} weeks')
