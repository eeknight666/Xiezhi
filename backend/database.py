"""
獬豸项目 - 数据库连接与会话管理
SQLite + SQLAlchemy ORM + WAL模式
"""

from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, declarative_base
import os

# 数据库文件路径
DB_PATH = os.path.join(os.path.dirname(__file__), "xiezhi.db")
DATABASE_URL = f"sqlite:///{DB_PATH}"

# 创建引擎，启用WAL模式
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
    echo=False
)

# 启用WAL模式
@event.listens_for(engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.close()

# 创建会话工厂
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# 声明基类
Base = declarative_base()

def get_db():
    """获取数据库会话"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def init_db():
    """初始化数据库，创建所有表"""
    from models import Project, AIProviderConfig, DiscussionUnit, DiscussionLog, GeneratedDocument, TokenUsage
    Base.metadata.create_all(bind=engine)
    print("数据库初始化完成，WAL模式已启用")
