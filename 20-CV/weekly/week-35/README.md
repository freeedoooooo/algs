# 第 35 周 · Docker 容器化（P5 · 工程化（下下））

> **阶段**：P5 · 工程化（下下）　|　**参考投入**：10-15h　|　**前置**：第 34 周（API 服务就绪）
> **本周产出**：Docker 镜像构建成功，容器一键启动 OCR 服务

---

## 本周定位
部署最后一环。容器解决"在我机器上能跑"的问题：环境、依赖、模型打包在一起，任何地方一键启动。

> 🔗 **本周 bad case 回看锚点（1h）**：容器里 GPU 用不了？CUDA 镜像、nvidia-docker 运行时——部署层的 bad case，和模型无关。

## 本周目标
写 Dockerfile 打包 OCR 服务，构建镜像并运行容器。

## 动手顺序表
| 1 | `a_docker_basic.py` | 模块 A · Day 1 | 脚手架：Docker 环境检查 |
| 2 | `b_ex_docker.py` | 模块 B · Day 2-周末 | 练习：TODO Dockerfile/编排 |
| — | `data_utils.py` | 共享 | 脚手架：启动脚本 |

## 逐日安排
| 天 | 时长 | 任务 |
|---|---|---|
| Day 1 | 1.5h | Docker 概念 + 环境检查 |
| Day 2 | 1.5h | 写 Dockerfile（基础镜像/依赖/模型/启动） |
| Day 3 | 1.5h | 构建镜像 + 运行容器 |
| Day 4 | 1.5h | 数据卷挂载模型 + GPU 支持（可选） |
| Day 5 | 1h | docker-compose 编排 |
| 周末 | 4-6h | 一键部署验证 + 文档 |

## 学什么 & 怎么学
### 模块 A · Docker 基础（Day 1-2）
**概念**：镜像（只读模板）→ 容器（运行实例）。Dockerfile 描述构建步骤：基础镜像、装依赖、拷代码/模型、启动命令。分层缓存加速构建。
**产出**：环境检查 + Dockerfile 草稿。
### 模块 B · 构建与部署（Day 3-周末）
**概念**：`docker build` 构建、`docker run` 启动。模型用数据卷挂载（别打进镜像，太大）。GPU 用 nvidia 基础镜像 + `--gpus`。docker-compose 编排多服务。
**产出**：镜像 + 一键启动 + 部署文档。

## 本周资源清单
| 用途 | 链接 |
|---|---|
| Docker 官方文档 | https://docs.docker.com/ |
| NVIDIA Container Toolkit | https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/ |
| docker-compose | https://docs.docker.com/compose/ |

## 验收清单（周末打勾）
- [ ] Docker 环境可用
- [ ] Dockerfile 写好
- [ ] 镜像构建成功
- [ ] 容器启动服务可用
- [ ] 模型挂载/GPU 支持
- [ ] 一键部署文档

## 常见坑 & 卡住怎么办
- 模型文件别打进镜像（太大），用卷挂载
- 基础镜像选对（CPU/GPU、CUDA 版本）
- GPU 容器需 nvidia-docker 运行时
- 分层顺序优化缓存（依赖放前面）
- .dockerignore 排除无关文件

## 进度日志（本周日填）
```
第 35 周（日期 ____）｜阶段 P5 · 工程化（下下）
· 本周跑通了什么：____________________（一定要有能运行的东西）
· 肉眼看到了什么：____________________
· 卡在哪、怎么解决的：________________
· 下周第一件事：____________
```
