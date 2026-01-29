import base64
import io
from docxtpl import InlineImage
from docx.shared import Mm
import re
import os
from pathlib import Path
from PIL import Image  
import copy

def merge_up_one_layer(data):
    """
    将 JSON/字典数据向上合并一层（去掉最外层 Key，保留第二层 Key）。
    同时执行深拷贝。
    """
    # 1. 创建一个新的空字典作为新的根
    new_root = {}

    # 2. 遍历原数据的最外层
    for key, inner_content in data.items():
        if isinstance(inner_content, dict):
            new_root.update(copy.deepcopy(inner_content))
    
    return new_root

def process_images_in_context(doc, context: dict) -> dict:
    """
    1. 递归遍历 context。
    2. 找到键名以 '_images' 结尾的项。
    3. 假设该项是一个列表，遍历列表中的每个字典。
    4. 将字典中 key 为 'img' 的 Base64 字符串转换为 InlineImage 对象。
    """
    for key, value in context.items():
        # 1. 判断 Key 是否以 "_images" 结尾，且值是列表 (符合你的 xxx_images 结构)
        if (key == 'images' or key.endswith('_images')) and isinstance(value, list):
            for item in value:
                # 确保 item 是字典，且包含 'img' 键
                if isinstance(item, dict) and 'img' in item:
                    _convert_base64_to_image(doc, item, 'img')
        elif isinstance(value, dict):
            process_images_in_context(doc, value)
    return context

def _convert_base64_to_image(doc, item_dict, key_name):
    """辅助函数：执行具体的 Base64 转 InlineImage 逻辑"""
    base64_val = item_dict.get(key_name)
    
    WIDTH_MM = 150   # A4纸除去页边距后的最大宽度 (约 160mm)
    HEIGHT_MM = 170  # 限制最大高度，防止竖图占满一页 (约半页高)

    # 校验是否为有效的非空字符串
    if isinstance(base64_val, str) and base64_val.strip():
        try:
            if "图片" in base64_val:
                print("⚠️ 图片数据为占位符，跳过转换")
                return
            # 处理前缀 data:image/png;base64,
            if "base64," in base64_val:
                base64_val = base64_val.split("base64,")[1]
            else:
                return 
            # 解码
            image_data = base64.b64decode(base64_val)
            image_stream = io.BytesIO(image_data)
            #图像
            img_pil = Image.open(image_stream)
            orig_w, orig_h = img_pil.size
            aspect_ratio = orig_w / orig_h # 计算宽高比
            final_width = None
            final_height = None

            image_stream.seek(0)
            if aspect_ratio > 1:
                final_width = Mm(WIDTH_MM)
                img_obj = InlineImage(doc, image_stream, width=final_width)
            else:
                final_height = Mm(HEIGHT_MM)
                img_obj = InlineImage(doc, image_stream, height=final_height)
            
            # 【原地修改】将字符串替换为对象
            item_dict[key_name] = img_obj
            # print(f"DEBUG: 已转换图片")
            
        except Exception as e:
            print(f"⚠️ 图片转换失败: {e}")




def get_mock_context():
    # 一个 1x1 像素红色点的 PNG Base64 字符串 (非常短，适合测试)
    RED_DOT_B64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="

    # 一个 1x1 像素蓝色点的 PNG Base64 字符串
    BLUE_DOT_B64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
    return {
        "var_0_context_1": {
            "v1": "",
            "v2": "",
            "v3": "",
            "v4": "",
        },
        "var_0_context_2": {
            "v1": "",
        },
        "var_0_table_1": {
            "firm": {
                "name": "",
                "address": "",
                "code": "",
                "department": "",
                "linkman": {
                    "name": "",
                    "post": "",
                    "department": "",
                    "number": "",
                    "phone": "",
                    "email": "",
                },
            },
            "system": {
                "name": "",
                "key": {
                    "is_assertion_yes": False,
                    "is_assertion_no": False,
                    "department": "",
                },
                "class": {
                    "is_assertion_yes": False,
                    "is_assertion_no": False,
                    "class_num": "",
                    "class_key": "",
                    "number": "",
                    "isconsistent_yes": False,
                    "isconsistent_no": False,
                    "explain": "",
                    "now_class_num": "",
                },
                "network": {
                    "is_assertion_done": {
                        "is_assertion": False,
                        "date": "",
                        "conclusion": "",
                    },
                    "is_assertion_doing": {
                        "is_assertion": False,
                        "name": "",
                    },
                    "is_assertion_dont": {
                        "is_assertion": False
                    }
                },
            },
        },
        "var_0_table_2": {
            "system_name": "",
            "brief_introduction": "",
            "review_situation": "",
            "conclusion": "",
            "score": "",
            "no_applicable": "",
            "high_risk": "",
        },
        "var_0_context_3_1": {
            "v1": "",
            "v2": "",
            "v3": "",
            "v4": "",
            "v5": "",
        },
        "var_0_context_3_2": {
            "v1": "",
            "v2": "",
            "v3": "",
            "v4": "",
            "v5": "",
        },
        "var_0_context_3_3": {
            "v1": "",
            "v2": "",
            "v3": "",
            "v4": "",
            "v5": "",
        },
        "var_0_context_3_4": {
            "v1": "",
            "v2": "",
            "v3": "",
            "v4": "",
            "v5": "",
        },
        "var_0_context_3_5": {
            "v1": "",
            "v2": "",
            "v3": "",
            "v4": "",
            "v5": "",
        },
        "var_0_context_3_6": {
            "v1": "",
            "v2": "",
            "v3": "",
            "v4": "",
            "v5": "",
        },
        "var_0_context_3_7": {
            "v1": "",
            "v2": "",
            "v3": "",
            "v4": "",
            "v5": "",
        },
        "var_0_context_3_8": {
            "v1": "",
            "v2": "",
            "v3": "",
            "v4": "",
            "v5": "",
        },
        "var_0_context_3_9": {
            "v1": "",
            "v2": "",
            "v3": "",
            "v4": "",
            "v5": "",
        },
        "var_0_context_3_10": {
            "v1": "",
            "v2": "",
            "v3": "",
        },
        "var_0_context_4_1":{
            "v1": "",
            "v2": "",
        },
        "var_0_context_4_2":{
            "v1": "",
            "v2": "",
        },
        "var_0_context_4_3":{
            "v1": "",
            "v2": "",
        },
        "var_0_context_4_4":{
            "v1": "",
            "v2": "",
        },"var_0_context_4_5":{
            "v1": "",
            "v2": "",
        },
        "var_0_context_4_6":{
            "v1": "",
            "v2": "",
        },
        "var_0_context_4_7":{
            "v1": "",
            "v2": "",
        },
        "var_0_context_4_8":{
            "v1": "",
            "v2": "",
        },
        "var_1_1_context_1": {
            "v1": "",
            "v2": "",
            "v3": "",
            "v4": "",
            "v5": "",
        },
        "var_1_3_1_table_1": {
            "member": {
                "rooms": [
                {"idx": 1, "name": "", "v1": "", "v2": ""},
                ],
            },
            "leader": {
                "name": "",
                "task": "",
                "pass": "",
            }
        },
        "var_1_3_2_context_1": "",
        "var_1_3_3_context_1": "",
        "var_1_3_4_context_1": "",
        "var_1_3_5_context_1": "",
        "var_2_1_context_1": "",
        "var_2_2_images": [
            {
                "img": "暂无图片",
                "txt": ""
            }
        ],
        "var_2_2_context_1": "",
        "var_2_3_1_context_1": "",
        "var_2_3_2_context_1": "",
        "var_2_3_3_context_1": "",
        "var_2_3_4_context_1": "",
        "var_2_4_1_table_1": {
            "rooms": [
                {"idx": 1, "name": "", "v1": "", "v2": ""},
            ],
        },
       "var_2_4_2_table_1": {
            "rooms": [
                {"idx": 1, "name": "", "v1": "", "v2": "", "v3": "",},
            ],
        },
        "var_2_4_3_table_1": {
            "rooms": [
                {"idx": 1, "name": "", "v1": "", "v2": "", "v3": "", "v4": "", "v5": "",},
            ],
        },
        "var_2_4_4_table_1": {
            "rooms": [
                {"idx": 1, "name": "", "v1": "", "v2": "", "v3": "","v4": "", "v5": "", "v6": "", "v7": "",},
            ],
        },
        "var_2_4_5_table_1": {
            "rooms": [
                {"idx": 1, "name": "", "v1": "", "v2": "", "v3": "","v4": "", "v5": "",}
            ],
        },
        "var_2_4_6_table_1": {
            "rooms": [
                {"idx": 1, "name": "", "v1": "", "v2": "", "v3": "","v4": "", },
            ],
        },
        "var_2_4_7_table_1": {
            "rooms": [
                {"idx": 1, "name": "", "v1": "", "v2": "", "v3": "",},
            ],
        },
        "var_2_4_8_table_1": {
            "rooms": [
                {"idx": 1, "name": "", "v1": "", "v2": "", "v3": "", "v4": ""},
            ],
        },
        "var_2_4_9_table_1": {
            "rooms": [
                {"idx": 1, "name": "", "v1": "",},
            ],
        },
        "var_2_4_10_table_1": {
            "rooms": [
                {"idx": 1, "name": "", "v1": "", "v2": "", "v3": "",},
            ],
        },
        "var_2_5_table_1": {
            "rooms": [
                {"idx": 1, "name": "", "v1": ""},
            ],
        },
        "var_2_7_context_1": "",
        "var_3_1_2_context_1": "",
        "var_3_1_3_table_1": {
            "rooms": [
                {"idx": 1, "name": "", "v1": "", "v2": "", "v3": ""},
            ],
            "total_v1": "",
        },
        "var_3_2_2_table_1": {
            "rooms": [
                {"idx": 1, "name": "", "v1": "", "v2": "", "v3": ""},
            ],
        },
        "var_3_2_3_images": [
            {
                "img": "暂无图片",
                "txt": ""
            }
        ],
        "var_3_2_3_context_1": "",
        "var_3_3_2_1_table_1": {
            "rooms": [
                {"idx": 1, "name": "", "v1": {"interview": False, "doc": False, "site": False, "config": False, "tool": False}, "v2": ""},
            ],
        },
        "var_3_3_2_1_table_2": {
            "rooms": [
                {"idx": 1, "name": "", "v1": {"interview": False, "doc": False, "site": False, "config": False, "tool": False}, "v2": ""},
            ],
        },
        "var_3_3_2_1_table_3": {
            "rooms": [
                {"idx": 1, "name": "", "v1": {"interview": False, "doc": False, "site": False, "config": False, "tool": False}, "v2": ""},
            ],
        },
        "var_3_3_2_1_table_4": {
            "rooms": [
                {"idx": 1, "name": "", "v1": {"interview": False, "doc": False, "site": False, "config": False, "tool": False}, "v2": ""},
            ],
        },
        "var_5_1_table_1": {
            "data_confidentiality": {
                "rooms": [{'idx': 1, 'name': '', 'v1': '', 'v2': '', 'v3': '', }]
            },
            "data_integrity": {
                "rooms": [{'idx': 1, 'name': '', 'v1': '', 'v2': '', 'v3': '', }]
            },
        },
        # 场景 1: 直接位于根目录下的 images
        "var_A_1_images": [
            {
                # 测试带前缀的情况
                "img": f"暂无图片", 
                "txt": ""
            },
            {
                # 测试不带前缀的情况
                "img": "暂无图片", 
                "txt": ""
            }
        ],
        'var_A_1_table_1': 
        {
        'identity':
            {
                'rooms': [{'idx': 1, 'name': '西电', 'v1': '0', 'v2': '1', 'v3': '-1', 'v4': '0', 'score': '1'}, {'idx': 1, 'name': '西电', 'v1': '0', 'v2': '1', 'v3': '-1', 'v4': '0', 'score': '1'}], 
                'score': '0.5'
            },
        'access_integrity': {
                'rooms': [{'idx': 1, 'name': '西电', 'v1': '0', 'v2': '1', 'v3': '-1', 'v4': '0', 'score': '1'}, {'idx': 1, 'name': '西电', 'v1': '0', 'v2': '1', 'v3': '-1', 'v4': '0', 'score': '1'}], 
                'score': '0.5'
            },
        'surveillance_integrity': {
            'rooms': [{'idx': 1, 'name': '西电', 'v1': '0', 'v2': '1', 'v3': '-1', 'v4': '0', 'score': '1'}, {'idx': 1, 'name': '西电', 'v1': '0', 'v2': '1', 'v3': '-1', 'v4': '0', 'score': '1'}], 
            'score': '0.5'
        }},
        "var_A_2_images": [
            {
                # 测试带前缀的情况
                "img": "暂无图片", 
                "txt": ""
            },
        ],
        "var_A_3_images": [
            {
                # 测试带前缀的情况
                "img": "暂无图片", 
                "txt": ""
            }
        ],
        "var_A_4_images": [
            {
                # 测试带前缀的情况
                "img": "暂无图片", 
                "txt": ""
            },
        ],
        "var_A_5_images": [
            {
                "img": "暂无图片", 
                "txt": ""
            }
        ],
        "var_A_6_images": [
            {
                "img": "暂无图片", 
                "txt": ""
            }
        ],
        "var_A_7_images": [
            {
                # 测试带前缀的情况
                "img": "暂无图片", 
                "txt": ""
            }
        ],
        "var_A_8_images": [
            {
                # 测试带前缀的情况
                "img": "暂无图片", 
                "txt": ""
            }
        ],
        "var_B_1_table_1": {
            "text": {
                "type": "",
                "date": "",
                "firm": "",
                "money": "",
                "unit_price": "",  
            },
            "images": [
                {
                    "img": "暂无图片", 
                    "txt": ""
                }
            ]
        },
        "var_B_2_table_1": {
            "date_in": "",
            "date_out": "",
            "firm": "",
            "personnel": "",
        },
        "var_B_2_1_images": [
            {
                "img": "测评地点在本地，无需提供图片。", 
                "txt": ""
            }
        ],
        "var_B_2_table_2": {
            "text": {
                "date_in": "",
                "date_out": "",
                "firm": "",
                "site": "",
                "personnel": "",
            },
            "images": [
                {
                    "img": "暂无图片", 
                    "txt": ""
                }
            ]  
        },
        "var_B_3_table_1": {
            "images": [
                {
                    "img": "暂无图片", 
                    "txt": ""   
                }
            ]
        },
        "var_B_3_table_2": {
            "images": [
                {
                    "img": "暂无图片", 
                    "txt": ""   
                }
            ]
        },
        "var_B_3_table_3": {
            "text": {
                "name": "",
                "date": "",
            },
            "images": [
                {   
                    "img": "暂无图片", 
                    "txt": ""   
                }
            ]
        },
        "var_B_3_table_4": {
            "text": {
                "date": "",
            },
            "images": [
                {   
                    "img": "暂无图片", 
                    "txt": ""   
                }
            ]
        },
        "var_B_4_table_1": {
            "rooms": [{
                "idx": 1,
                "v1": "",
                "v2": "",
                "v3": "",
            }],
        },
        "var_B_4_1_images": [
            {
                "img1": "",
                "img2": "",
                "img3": ""
            },
        ],
        "var_B_5_table_1": {
            "text": {
                "name": "",
                "date": "",
            },
            "images": [
                {   
                    "img": "暂无图片", 
                    "txt": ""   
                }
            ],
        },

    }


def pre_process_data(conetxt: dict) -> dict:
    """
    通用预处理函数：
    1. 扫描 context 中所有 key
    2. 如果 key 以 "table_" 后跟数字结尾 (模拟 table_x)
    3. 并且内容包含 rooms 列表
    4. 并且 rooms 里包含 v1 字典
    -> 则自动生成 c_开头 的符号字段
    """
    pattern = re.compile(r'table_\d+$')
    # 遍历最外层的每一个变量 (例如: var_4_xxx_table_1, var_5_xxx_table_2)
    for key, value in conetxt.items():
        if not pattern.search(key):
            continue  #如果不匹配，直接跳过
        if 'rooms' not in value or not isinstance(value['rooms'], list):
            continue
        if re.search(r'table_\d+$', key):
            # 遍历 rooms 列表中的每一行数据
            for room in value['rooms']:
                # --- 条件3：room 中必须有 v1，且 v1 必须是字典 ---
                if 'v1' in room and isinstance(room['v1'], dict):
                    # 动态遍历 v1 里的所有字段 (interview, doc, tool...)
                    for sub_key, sub_val in room['v1'].items():

                        room['v1'][sub_key] = "☑" if sub_val else "☐"
    return conetxt

def get_session_img_path(thread_id: str) -> str:
    """根据 thread_id 生成独立的文件路径"""

    current_dir = Path(__file__).resolve().parent
    target_path = current_dir / "../../../image_agent/nodes/sessions_data"
    STORAGE_DIR = target_path.resolve()
    # 清洗文件名，防止非法字符 (比如有人传了 '../../hack')
    safe_id = re.sub(r'[^a-zA-Z0-9_\-]', '_', thread_id)
    if not safe_id:
        safe_id = "default_user"
    return os.path.join(STORAGE_DIR, f"{safe_id}.json")
