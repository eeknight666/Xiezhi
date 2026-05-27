"""
獬豸项目 - 数据库初始化脚本
运行此脚本创建空数据库（含表结构，无数据）
用法: python init_db.py
"""

import os
import sys

# 确保能找到项目模块
sys.path.insert(0, os.path.dirname(__file__))

from database import engine, Base, DB_PATH
from models import Project, AIProviderConfig, DiscussionUnit, DiscussionLog, GeneratedDocument, TokenUsage

def init():
    """创建所有表"""
    # 如果数据库已存在，提示用户
    if os.path.exists(DB_PATH):
        print(f"⚠️  数据库已存在: {DB_PATH}")
        choice = input("是否删除并重新创建？(y/N): ").strip().lower()
        if choice != 'y':
            print("取消操作")
            return

        os.remove(DB_PATH)
        # 删除 WAL 相关文件
        for ext in ['-shm', '-wal']:
            path = DB_PATH + ext
            if os.path.exists(path):
                os.remove(path)
        print("已删除旧数据库")

    Base.metadata.create_all(bind=engine)
    print(f"✅ 数据库初始化完成: {DB_PATH}")
    print("   表: projects, ai_providers, discussion_units, discussion_logs, generated_documents, token_usage")
    print("   模式: SQLite WAL")

if __name__ == "__main__":
    init()
