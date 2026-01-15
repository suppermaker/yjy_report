import os
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()

# DashScope 配置
DASHSCOPE_API_KEY = os.getenv('DASHSCOPE_API_KEY')
if not DASHSCOPE_API_KEY:
    raise ValueError("请在 .env 文件中设置 DASHSCOPE_API_KEY 环境变量")

# 模型配置
MODEL_CONFIG = {
    'model': 'qwen-vl-max',
    'result_format': 'message',
    'stream': False  # 如需流式改为 True
}