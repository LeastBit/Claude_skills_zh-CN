# 本文件基于 Anthropic Skills 进行简体中文本地化。
import sys
from pypdf import PdfReader




reader = PdfReader(sys.argv[1])
if (reader.get_fields()):
    print("此 PDF 包含可填写的表单字段")
else:
    print("此 PDF 没有可填写的表单字段。请查看页面图像以确定输入位置")
