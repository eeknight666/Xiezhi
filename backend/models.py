"""
獬豸项目 - SQLAlchemy ORM模型定义 (V2.0)
"""

from sqlalchemy import Column, String, Text, Integer, DateTime, ForeignKey, Boolean, JSON
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
import uuid

from database import Base

def generate_uuid():
    return str(uuid.uuid4())

class Project(Base):
    """项目总览表"""
    __tablename__ = "projects"

    id = Column(String, primary_key=True, default=generate_uuid)
    name = Column(String, nullable=False)
    global_context = Column(Text, nullable=False)
    expanded_context = Column(Text, default="")
    status = Column(String, default="init")  # init, discussing, generating, reviewing, completed
    created_at = Column(DateTime, default=datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=datetime.now(timezone.utc), onupdate=datetime.now(timezone.utc))

    # 关系
    providers = relationship("AIProviderConfig", back_populates="project", cascade="all, delete-orphan")
    units = relationship("DiscussionUnit", back_populates="project", cascade="all, delete-orphan")
    documents = relationship("GeneratedDocument", back_populates="project", cascade="all, delete-orphan")
    token_records = relationship("TokenUsage", back_populates="project", cascade="all, delete-orphan")

class AIProviderConfig(Base):
    """AI提供商配置表"""
    __tablename__ = "ai_providers"

    id = Column(String, primary_key=True, default=generate_uuid)
    project_id = Column(String, ForeignKey("projects.id"), nullable=False)
    provider_type = Column(String, nullable=False)  # api 或 cli
    provider_name = Column(String, nullable=False)  # deepseek, claude, gpt, claude-code, codex等
    config = Column(JSON, default=dict)  # API key, model等配置
    role_name = Column(String, nullable=False)  # 角色名称
    is_active = Column(Boolean, default=True)

    # 关系
    project = relationship("Project", back_populates="providers")
    discussion_logs = relationship("DiscussionLog", back_populates="provider")

class DiscussionUnit(Base):
    """讨论单元表"""
    __tablename__ = "discussion_units"

    id = Column(String, primary_key=True, default=generate_uuid)
    project_id = Column(String, ForeignKey("projects.id"), nullable=False)
    parent_id = Column(String, ForeignKey("discussion_units.id"), nullable=True)
    title = Column(String, nullable=False)
    content = Column(Text, default="")
    status = Column(String, default="pending")  # pending, discussing, locked
    order_index = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.now(timezone.utc))

    # 关系
    project = relationship("Project", back_populates="units")
    parent = relationship("DiscussionUnit", remote_side=[id], backref="children")
    logs = relationship("DiscussionLog", back_populates="unit", cascade="all, delete-orphan")

class DiscussionLog(Base):
    """讨论记录表"""
    __tablename__ = "discussion_logs"

    id = Column(String, primary_key=True, default=generate_uuid)
    unit_id = Column(String, ForeignKey("discussion_units.id"), nullable=False)
    provider_id = Column(String, ForeignKey("ai_providers.id"), nullable=True)
    role_name = Column(String, nullable=False)
    content = Column(Text, nullable=False)
    prompt_tokens = Column(Integer, default=0)
    completion_tokens = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.now(timezone.utc))

    # 关系
    unit = relationship("DiscussionUnit", back_populates="logs")
    provider = relationship("AIProviderConfig", back_populates="discussion_logs")

class GeneratedDocument(Base):
    """生成文档表"""
    __tablename__ = "generated_documents"

    id = Column(String, primary_key=True, default=generate_uuid)
    project_id = Column(String, ForeignKey("projects.id"), nullable=False)
    doc_type = Column(String, nullable=False)  # frontend, backend, api, database, acceptance, roadmap
    title = Column(String, nullable=False)
    content = Column(Text, default="")
    version = Column(Integer, default=1)
    status = Column(String, default="draft")  # draft, reviewing, approved
    created_at = Column(DateTime, default=datetime.now(timezone.utc))

    # 关系
    project = relationship("Project", back_populates="documents")

class TokenUsage(Base):
    """Token使用统计表"""
    __tablename__ = "token_usage"

    id = Column(String, primary_key=True, default=generate_uuid)
    project_id = Column(String, ForeignKey("projects.id"), nullable=True)
    provider_id = Column(String, ForeignKey("ai_providers.id"), nullable=True)
    provider_name = Column(String, nullable=False)
    prompt_tokens = Column(Integer, default=0)
    completion_tokens = Column(Integer, default=0)
    total_tokens = Column(Integer, default=0)
    operation_type = Column(String, nullable=False)  # expand, discuss, generate, review
    created_at = Column(DateTime, default=datetime.now(timezone.utc))

    # 关系
    project = relationship("Project", back_populates="token_records")
