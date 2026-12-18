# 观澜 · 中文抓拍图片离线检索

用中文描述画面，查看按相似度排序的候选图片和时间。可按日期、时段和摄像头筛选，人工复核后导出 JPEG 与 CSV。程序使用 Windows 本机回环地址，不需要云端推理或大语言模型。

## 权重与训练记录

| 想做什么 | 对应文件 |
| --- | --- |
| 查看从问题定位、制作样本到评测的完整过程 | [训练与检索优化记录](TRAINING.md) |
| 使用本项目训练的 17 项排序权重 | [prompt_ranker.npz](程序/models/prompt_ranker.npz) 已包含在源码中，启动时自动加载 |
| 下载图文编码、目标检测、文字识别模型和词表 | [基础模型包 · GitHub Release](https://github.com/guzmz1/guanlan-saig09/releases/tag/models-v3.1) |
| 核对训练标注和名次变化 | [训练标注](程序/training/labels.json) · [评测结果](程序/training/metrics.json) · [校验程序](程序/training/verify.py) |

本项目用 66 张合成图对冻结的 Chinese-CLIP 图像特征进行多标签岭回归。在 22 张留出图的 12 条查询上，只比较向量排序时，首位命中由 9/12 变为 10/12，前五命中保持 12/12。唯一上升的查询是“戴头盔骑电动车的人”，由第 2 位升到第 1 位。样本较少，详细限制见训练记录。

## 检索方法

- Chinese-CLIP ViT-B/16 编码中文描述和图像，结合 YOLOX-Tiny 提取的局部区域重排候选。
- 对同一机位至少三张背景相近的图片，使用背景中位数和局部变化作为排序辅助。光照和遮挡也会产生变化。
- 时间按人工填写、文件名、EXIF、画面 OCR 的顺序取值。文件名示例为 CAM-05_20261218_152200.jpg。时间可手动校正，未知时间不参与时段筛选。
- 词库包含 60 条描述。可选的排序加权采用冻结图像特征上的岭回归，训练逻辑与标注在 程序/training。未安装权重时自动使用基础排序。

## 从源码运行

Windows 11 x64，推荐 16 GB 内存、4 GB 可用空间，图库另计。CPU 可运行，兼容 CUDA 的 PyTorch 可选用 GPU。建议使用 Python 3.11。在项目根目录的命令提示符执行以下命令。

~~~bat
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r 程序\requirements.txt
~~~

下载 [guanlan-base-models-v3.1.zip](https://github.com/guzmz1/guanlan-saig09/releases/download/models-v3.1/guanlan-base-models-v3.1.zip)（约 729 MB），将其中五个模型与词表文件直接放入 程序/models，保留源码自带的 prompt_ranker.npz。也可以从现场离线包复制这五个文件，或按下表从原发布方准备。准备好依赖和模型后即可离线运行。

模型压缩包 SHA-256 为 bd1d9a914611530f5597e68aafc5e446e59d8f3c9fa375481c3fd7a1863e9b8b。

| 本地文件 | 来源 |
| --- | --- |
| cn.bin | [ModelScope Chinese-CLIP](https://modelscope.cn/models/damo/multi-modal_clip-vit-base-patch16_zh) 的 pytorch_model.bin，改名后使用 |
| vocab.txt | 上述模型的同名词表 |
| yolox_tiny.onnx | [YOLOX 0.1.1rc0](https://github.com/Megvii-BaseDetection/YOLOX/releases/tag/0.1.1rc0) 的同名 ONNX 模型 |
| ocr-det.onnx | [rapidocr_onnxruntime 1.4.4](https://pypi.org/project/rapidocr-onnxruntime/1.4.4/) 安装包中的中文 PP-OCRv4 检测模型 |
| ocr.onnx | 同一安装包中的中文 PP-OCRv4 识别模型 |

[基础模型来源与许可](程序/models/SOURCES.md)列明 Apache-2.0，相关许可文件保存在 程序/models。首次启动会校验 cn.bin 的 SHA-256。与现场版本一致的文件摘要见下表。

~~~text
7198e28a6741c77c78df6ada4f4071aedb3ee3c57425f5fff0cf8603bc04a14d  cn.bin
45bbac6b341c319adc98a532532882e91a9cefc0329aa57bac9ae761c27b291c  vocab.txt
427cc366d34e27ff7a03e2899b5e3671425c262ea2291f88bb942bc1cc70b0f7  yolox_tiny.onnx
d2a7720d45a54257208b1e13e36a8479894cb74155a5efe29462512d42f49da9  ocr-det.onnx
48fc40f24f6d2a207a2b1091d3437eb3cc3eb6b676dc3ef9c37384005483683b  ocr.onnx
~~~

在项目根目录检查模型和词条映射，然后启动。若只需检查仓库自带的排序权重与评测记录，可省略 --all，无需下载基础模型包。

~~~bat
.venv\Scripts\python.exe -X utf8 程序\training\verify.py --all
.venv\Scripts\python.exe -X utf8 launcher.py
~~~

保留终端窗口，等待浏览器左下角显示「本地模型就绪」。浏览器未弹出时可打开终端显示的本机地址。默认端口为 18039，若被占用会自动切换。后台状态页面为同一地址下的 /static/backend.html。按 Ctrl+C 结束。

## 自行验证

1. 启动后从空图库开始。导入经授权的图片，检查文件名解析出的机位和时间。
2. 输入「穿红色外套背黑色双肩包的人」等描述，核对前五候选，再用时段和机位缩小范围。
3. 点击图片核对候选区域，保存复核状态，勾选后导出 ZIP。检查 JPEG 与 CSV 中的时间、机位和人工复核字段。
4. 在后台状态页面核对模型、设备、图库统计和自动入库队列。

用“下午三点后穿红色外套背黑色双肩包的人”检索，查看“训练加权 #51”标签。切换“训练加权”可比较同一图库下的排序。未收录的描述仍可进行基础图文检索。

公开源码从空图库启动。演示图片、帽型参考图、训练素材、数据库和 Python 运行环境未发布。缺少帽型参考图时跳过帽型参考复排。直接检索无需训练。若要重新拟合权重，请按[训练记录](TRAINING.md)准备合成素材，避免将现场材料加入公开仓库。

## 使用边界

只使用合规公开图、标明来源的合成图或经本人同意的自拍，禁止真实监控图片。导入副本与索引保存在本地。相似度排序用于人工复核，无法证明目标存在。系统不做人脸识别、身份比对或自动处置。
