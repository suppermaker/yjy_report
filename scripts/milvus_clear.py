import os
from pymilvus import connections, utility

# 配置信息
CONFIG = {
    "milvus": {
        "host": "127.0.0.1",
        "port": "19530"
    }
}


def clear_all_collections():
    """清空数据库中的所有集合"""
    print("=== 清空 Milvus 数据库 ===")

    try:
        # 连接到 Milvus
        connections.connect(
            "default",
            host=CONFIG["milvus"]["host"],
            port=CONFIG["milvus"]["port"]
        )
        print("✓ 成功连接到 Milvus")
    except Exception as e:
        print(f"✗ 连接 Milvus 失败: {e}")
        return

    # 获取所有集合
    collections = utility.list_collections()

    if not collections:
        print("✓ 数据库中没有集合")
        return

    print(f"找到 {len(collections)} 个集合:")

    for collection_name in collections:
        try:
            # 删除集合
            utility.drop_collection(collection_name)
            print(f"✓ 已删除集合: {collection_name}")
        except Exception as e:
            print(f"✗ 删除集合 '{collection_name}' 失败: {e}")

    print(f"\n🎉 数据库清空完成！共删除 {len(collections)} 个集合")


if __name__ == "__main__":
    clear_all_collections()
