# 基础模型与来源

以下文件用于本地图文匹配、目标检测和时间识别。程序在运行中不会下载模型。解压模型包后请将五个模型和词表文件放入本目录。源码中另附本项目训练的 prompt_ranker.npz，使用方式见仓库根目录 TRAINING.md。

| 文件名 | 发布来源 | 用途 |
| --- | --- | --- |
| cn.bin | [ModelScope · damo/multi-modal_clip-vit-base-patch16_zh](https://modelscope.cn/models/damo/multi-modal_clip-vit-base-patch16_zh) 的 pytorch_model.bin | Chinese-CLIP ViT-B/16 预训练权重 |
| vocab.txt | 同一模型提供的词表 | 文本分词 |
| yolox_tiny.onnx | [Megvii YOLOX 0.1.1rc0](https://github.com/Megvii-BaseDetection/YOLOX/releases/tag/0.1.1rc0) | 候选区域检测 |
| ocr-det.onnx | [rapidocr_onnxruntime 1.4.4](https://pypi.org/project/rapidocr-onnxruntime/1.4.4/) 中的中文 PP-OCRv4 检测模型 | 定位文字 |
| ocr.onnx | 同一软件包中的中文 PP-OCRv4 识别模型 | 识别时间等字段 |

以上基础模型按来源所列 Apache-2.0 许可分发。除部分文件重命名外保留原始内容。许可全文及 Megvii 版权声明见同目录 LICENSE-Apache-2.0.txt、LICENSE-YOLOX。OCR 模型来自 [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR)。本项目新增的排序参数与第三方基础模型分开存放。
