# 观澜 09 · 中文抓拍图片离线检索（SAIG 赛题 #09）

面向「平安街区」场景的中文抓拍图片本地离线检索工具。输入自然中文描述（如「下午三点后穿红色外套背黑色双肩包的人」），查看按相似度排序的候选图片与时间点；支持按日期、时段、摄像头与复核状态筛选，人工复核后一键导出 JPEG 与 CSV 压缩包。程序在 Windows 本机回环地址运行，**不需要云端推理或大语言模型**。

---

## 一、核心功能与验收对照（SAIG #09）

| 验收项 | 本项目实现 |
| --- | --- |
| 中文描述搜图与时间点返回 | **Chinese-CLIP ViT-B/16** 跨模态检索 + **YOLOX-Tiny** 局部区域重排 + **PP-OCRv4** 四级时间解析（人工 → 文件名 → EXIF → 画面 OCR） |
| 时间段与摄像头筛选 | 支持日期、跨午夜时段（如 `22:00–06:00`）、摄像头机位与人工复核状态组合筛选；自动解析中文查询中的时间条件 |
| 一键导出结果 | 人工复核「保留/排除」并持久化写入 SQLite，勾选后一键导出去除 EXIF 的 JPEG 与 `CSV` 清单 ZIP |
| 真实数据库与交互体验 | **SQLite (`程序/library.db`, WAL 模式)** 持久化图库、特征向量、候选框与复核状态；支持**明暗主题一键切换**与**手机端响应式适配** |
| 排序加权微调 | 60 条中文检索词库 + 本地拟合 17 项多标签岭回归权重（`prompt_ranker.npz`），22 张留出图 12 条查询首位命中 `9/12 → 10/12`，前五命中 `12/12` |

---

## 二、前后端分离架构与数据库结构

系统采用 **FastAPI 后端 + 独立静态前端 + SQLite 本地持久化** 架构，**前端界面不直连数据库，所有检索、导入、复核与导出均通过 FastAPI REST API 完成**：

```text
guanlan-saig09/
├── 一键启动.cmd                      # Windows 一键启动脚本
├── launcher.py                       # 本地端口探测与 Uvicorn/浏览器启动器（默认 18039）
├── README.md                         # 项目、模型引用、部署与 AI 声明文档
├── TRAINING.md                       # 完整训练与检索优化记录
└── 程序/
    ├── static/                       # 前端目录（完全独立于后端逻辑与数据库）
    │   ├── index.html                # 主检索界面（含明暗主题切换 & 移动端适配）
    │   ├── backend.html              # 后台运行状态与只读接口健康检查页
    │   ├── style.css                 # 响应式样式与明暗主题 CSS 变量
    │   ├── ui.js / backend.js        # 前端 API 调用与交互逻辑
    │   └── prompts.json              # 60 条中文检索词库
    ├── app.py                        # 后端：FastAPI 路由、SQLite WAL 连接与 ZIP 导出
    ├── engine.py                     # 后端：Chinese-CLIP + YOLOX-Tiny 跨模态推理引擎
    ├── indexer.py / focus.py         # 后端：SQLite 特征索引与局部区域存储
    ├── fixed.py / query.py / overlay.py  # 后端：固定机位背景中位数、中文时间解析、PP-OCRv4
    ├── library.db                    # 数据库：SQLite (WAL 模式，首次运行自动建表)
    ├── models/                       # 基础模型权重、SHA-256 校验表与开源许可证
    └── training/                     # 岭回归训练代码（train.py）、标注与一键校验（verify.py）
```

- **SQLite 数据库表 (`程序/library.db`)**：
  - `photos`：存储图片副本（去除 EXIF）、缩略图、机位 `cam`、时间戳 `stamp`、来源与人工复核状态 `checked`
  - `features` / `regions`（由 `indexer.py` & `focus.py` 建表）：持久化图像全局特征向量与局部目标区域特征，重启无需重复计算

---

## 三、部署与一键启动说明

运行环境：Windows 10/11 x64，推荐 16 GB 内存，Python 3.11+（CPU 可运行，兼容 CUDA 的 PyTorch 可选用 GPU）。

```bat
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r 程序\requirements.txt
```

下载基础模型包 [guanlan-base-models-v3.1.zip](https://github.com/guzmz1/guanlan-saig09/releases/download/models-v3.1/guanlan-base-models-v3.1.zip)（约 729 MB，SHA-256: `bd1d9a914611530f5597e68aafc5e446e59d8f3c9fa375481c3fd7a1863e9b8b`），将五个基础模型与词表放入 `程序/models/`（保留源码自带的 `prompt_ranker.npz`）。

### 校验与启动
```bat
.venv\Scripts\python.exe -X utf8 程序\training\verify.py --all
.\一键启动.cmd
```
或手动运行 `.venv\Scripts\python.exe -X utf8 launcher.py`。默认监听 `http://127.0.0.1:18039`，后台状态页为 `/static/backend.html`。

---

## 四、模型来源、引用与开源许可

| 本地文件 | 用途 | 原始来源与引用链接 | 开源许可 |
| --- | --- | --- | --- |
| `cn.bin`、`vocab.txt` | 中文图文跨模态编码（Chinese-CLIP ViT-B/16） | [ModelScope Chinese-CLIP](https://modelscope.cn/models/damo/multi-modal_clip-vit-base-patch16_zh)（Yang et al., *Chinese CLIP: Contrastive Vision-Language Pretraining in Chinese*, arXiv:2211.01335） | Apache-2.0 |
| `yolox_tiny.onnx` | 局部目标检测与候选重排（YOLOX-Tiny） | [Megvii-BaseDetection/YOLOX 0.1.1rc0](https://github.com/Megvii-BaseDetection/YOLOX/releases/tag/0.1.1rc0)（Ge et al., arXiv:2107.08430） | Apache-2.0 |
| `ocr-det.onnx`、`ocr.onnx` | 画面时间戳与机位文字识别（PP-OCRv4） | [rapidocr_onnxruntime 1.4.4](https://pypi.org/project/rapidocr-onnxruntime/1.4.4/) / PaddleOCR PP-OCRv4 | Apache-2.0 |
| `prompt_ranker.npz` | 17 项冻结特征多标签岭回归排序权重 | 本项目本地训练，详见 [TRAINING.md](TRAINING.md)、[labels.json](程序/training/labels.json)、[metrics.json](程序/training/metrics.json) 与 [verify.py](程序/training/verify.py) | 本仓库开源 |

详细许可文件与 SHA-256 摘要见 [程序/models/SOURCES.md](程序/models/SOURCES.md)。

---

## 五、AI 辅助开发与使用边界声明

- **AI 辅助开发声明**：本项目在系统架构梳理、前后端交互代码编写、文档撰写与部分合成训练/演示样本制作过程中使用了生成式 AI（GPT 等大语言模型及图像生成工具）辅助开发，所有本地检索推理链路、SQLite 持久化与评测脚本均由作者在本地真实运行与校验。
- **隐私与合规红线**：仅使用合规公开图、标明来源的合成图或经本人同意的自拍素材，**禁止真实监控图片**。系统 100% 本地离线运行，**不做人脸识别、不做身份比对、不做自动处置**，相似度排序结果仅供人工复核。
