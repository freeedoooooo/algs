"""
【导读】week-35 练习 · 模块 B（Day 2-周末）· 核心练习：TODO 自己填
先修：week-34 b_ex_api.py｜后续：week-36 b_ex_final_project.py
运行：按生成的 Dockerfile 构建+启动（见 README）
观察：docker run 后 API 可用
"""
import os

def gen_dockerfile(gpu=False):
    # TODO 1: 生成 Dockerfile（基础镜像 CPU/GPU、依赖、代码、启动命令）
    #   模型用卷挂载，别 COPY 进镜像；依赖层放前面；加 .dockerignore
    raise NotImplementedError

def gen_compose():
    # TODO 2: docker-compose.yml（端口、卷挂载模型、可选 GPU）
    raise NotImplementedError

if __name__ == '__main__':
    # TODO 3: 生成文件 → docker build → docker run → 验证 /ocr 与 /health
    raise NotImplementedError
