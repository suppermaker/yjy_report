import os
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()



# --- 新增配置：OpenWebUI API ---
OPENWEBUI_BASE_URL = os.getenv('OPENWEBUI_BASE_URL', 'http://127.0.0.1:3081')
OPENWEBUI_API_KEY = os.getenv('OPENWEBUI_API_KEY')

# 模型配置
MODEL_CONFIG = {
    'temperature': 0.01, # 降低随机性，利于OCR
    'top_p': 0.1,
    'max_tokens': 4096
}
