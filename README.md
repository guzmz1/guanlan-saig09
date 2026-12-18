# 观澜 · 中文抓拍图片离线检索

用中文描述画面，查看按相似度排序的候选图片和时间。可按日期、时段和摄像头筛选，人工复核后导出 JPEG 与 CSV。程序使用 Windows 本机回环地址，不需要云端推理或大语言模型。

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

把下列模型文件放入 程序/models。可从离线完整版同名位置复制这五个文件，或按下表从原发布方准备。

| 本地文件 | 来源 |
| --- | --- |
| cn.bin | [ModelScope Chinese-CLIP](https://modelscope.cn/models/damo/multi-modal_clip-vit-base-patch16_zh) 的 pytorch_model.bin，改名后使用 |
| vocab.txt | 上述模型的同名词表 |
| yolox_tiny.onnx | [YOLOX 0.1.1rc0](https://github.com/Megvii-BaseDetection/YOLOX/releases/tag/0.1.1rc0) 的同名 ONNX 模型 |
| ocr-det.onnx | [rapidocr_onnxruntime 1.4.4](https://pypi.org/project/rapidocr-onnxruntime/1.4.4/) 安装包中的中文 PP-OCRv4 检测模型 |
| ocr.onnx | 同一安装包中的中文 PP-OCRv4 识别模型 |

模型来源标注 Apache-2.0，相关许可文件保存在 程序/models。首次启动会校验 cn.bin 的 SHA-256。与现场版本一致的文件摘要见下表。

~~~text
7198e28a6741c77c78df6ada4f4071aedb3ee3c57425f5fff0cf8603bc04a14d  cn.bin
45bbac6b341c319adc98a532532882e91a9cefc0329aa57bac9ae761c27b291c  vocab.txt
427cc366d34e27ff7a03e2899b5e3671425c262ea2291f88bb942bc1cc70b0f7  yolox_tiny.onnx
d2a7720d45a54257208b1e13e36a8479894cb74155a5efe29462512d42f49da9  ocr-det.onnx
48fc40f24f6d2a207a2b1091d3437eb3cc3eb6b676dc3ef9c37384005483683b  ocr.onnx
~~~

~~~bat
.venv\Scripts\python.exe -X utf8 launcher.py
~~~

保留终端窗口，等待浏览器左下角显示「本地模型就绪」。浏览器未弹出时可打开终端显示的本机地址。默认端口为 18039，若被占用会自动切换。后台状态页面为同一地址下的 /static/backend.html。按 Ctrl+C 结束。

## 自行验证

1. 启动后从空图库开始。导入经授权的图片，检查文件名解析出的机位和时间。
2. 输入「穿红色外套背黑色双肩包的人」等描述，核对前五候选，再用时段和机位缩小范围。
3. 点击图片核对候选区域，保存复核状态，勾选后导出 ZIP。检查 JPEG 与 CSV 中的时间、机位和人工复核字段。
4. 在后台状态页面核对模型、设备、图库统计和自动入库队列。

公开仓库只提供源代码与说明，不含图片、数据库、运行环境和模型权重。现场离线包中的演示图库、帽型参考图片、训练素材与 prompt_ranker.npz 均未发布。缺少可选资源时自动跳过对应功能。训练脚本需要按脚本中的顺序提供合成训练素材，直接检索无需执行训练。请勿将现场材料加入公开仓库。

## 使用边界

只使用合规公开图、标明来源的合成图或经本人同意的自拍，禁止真实监控图片。导入副本与索引保存在本地。相似度排序用于人工复核，无法证明目标存在。系统不做人脸识别、身份比对或自动处置。
