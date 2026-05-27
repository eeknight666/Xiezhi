"""
獬豸项目 - 项目相关API路由 (V2.0)
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from typing import List, Optional, Dict
from datetime import datetime
import asyncio

from database import get_db
from models import Project, AIProviderConfig, DiscussionUnit, DiscussionLog, GeneratedDocument, TokenUsage

router = APIRouter(prefix="/api", tags=["projects"])

# Pydantic模型
class ProjectCreate(BaseModel):
    name: str = Field(max_length=200)
    global_context: str = Field(max_length=50000)

class ProjectResponse(BaseModel):
    id: str
    name: str
    global_context: str
    expanded_context: str
    status: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class ProviderCreate(BaseModel):
    provider_type: str  # api 或 cli
    provider_name: str  # deepseek, claude, gpt, claude-code, codex等
    config: Dict = {}
    role_name: str

class ProviderResponse(BaseModel):
    id: str
    project_id: str
    provider_type: str
    provider_name: str
    config: Dict
    role_name: str
    is_active: bool

    class Config:
        from_attributes = True

class UnitResponse(BaseModel):
    id: str
    project_id: str
    parent_id: Optional[str]
    title: str
    content: str
    status: str
    order_index: int
    created_at: datetime

    class Config:
        from_attributes = True

class DocumentResponse(BaseModel):
    id: str
    project_id: str
    doc_type: str
    title: str
    content: str
    version: int
    status: str
    created_at: datetime

    class Config:
        from_attributes = True

class ResolveRequest(BaseModel):
    conclusion: str = Field(max_length=10000)
    action: str = Field(max_length=50)

class ProviderTestRequest(BaseModel):
    provider_type: str
    provider_name: str
    config: Dict = {}

class TokenStatsResponse(BaseModel):
    provider_name: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    operation_count: int

# 项目API
@router.post("/projects", response_model=ProjectResponse)
def create_project(project: ProjectCreate, db: Session = Depends(get_db)):
    """创建项目"""
    db_project = Project(
        name=project.name,
        global_context=project.global_context,
        status="init"
    )
    db.add(db_project)
    db.commit()
    db.refresh(db_project)
    return db_project

@router.get("/projects", response_model=List[ProjectResponse])
def list_projects(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    """获取项目列表（历史项目）"""
    projects = db.query(Project).order_by(Project.updated_at.desc()).offset(skip).limit(limit).all()
    return projects

@router.get("/projects/{project_id}", response_model=ProjectResponse)
def get_project(project_id: str, db: Session = Depends(get_db)):
    """获取项目详情"""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    return project

@router.delete("/projects/{project_id}")
def delete_project(project_id: str, db: Session = Depends(get_db)):
    """删除项目"""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")
    db.delete(project)
    db.commit()
    return {"message": "项目已删除"}

# AI提供商API
@router.post("/projects/{project_id}/providers", response_model=ProviderResponse)
def add_provider(project_id: str, provider: ProviderCreate, db: Session = Depends(get_db)):
    """添加AI提供商"""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")

    # 检查是否已存在相同类型的提供商
    existing = db.query(AIProviderConfig).filter(
        AIProviderConfig.project_id == project_id,
        AIProviderConfig.provider_name == provider.provider_name
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="该AI提供商已存在")

    db_provider = AIProviderConfig(
        project_id=project_id,
        provider_type=provider.provider_type,
        provider_name=provider.provider_name,
        config=provider.config,
        role_name=provider.role_name
    )
    db.add(db_provider)
    db.commit()
    db.refresh(db_provider)
    return db_provider

@router.get("/projects/{project_id}/providers", response_model=List[ProviderResponse])
def list_providers(project_id: str, db: Session = Depends(get_db)):
    """获取项目的AI提供商列表"""
    providers = db.query(AIProviderConfig).filter(
        AIProviderConfig.project_id == project_id
    ).all()
    return providers

@router.delete("/projects/{project_id}/providers/{provider_id}")
def remove_provider(project_id: str, provider_id: str, db: Session = Depends(get_db)):
    """移除AI提供商"""
    provider = db.query(AIProviderConfig).filter(
        AIProviderConfig.id == provider_id,
        AIProviderConfig.project_id == project_id
    ).first()
    if not provider:
        raise HTTPException(status_code=404, detail="提供商不存在")
    db.delete(provider)
    db.commit()
    return {"message": "提供商已移除"}

# 讨论单元API
@router.get("/projects/{project_id}/units", response_model=List[UnitResponse])
def list_units(project_id: str, db: Session = Depends(get_db)):
    """获取讨论单元列表"""
    units = db.query(DiscussionUnit).filter(
        DiscussionUnit.project_id == project_id
    ).order_by(DiscussionUnit.order_index).all()
    return units

class MessageResponse(BaseModel):
    id: str
    unit_id: str
    role: str
    content: str
    provider_name: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True

@router.get("/projects/{project_id}/units/{unit_id}/messages", response_model=List[MessageResponse])
def get_unit_messages(project_id: str, unit_id: str, db: Session = Depends(get_db)):
    """获取讨论单元的消息列表"""
    unit = db.query(DiscussionUnit).filter(
        DiscussionUnit.id == unit_id,
        DiscussionUnit.project_id == project_id
    ).first()
    if not unit:
        raise HTTPException(status_code=404, detail="讨论单元不存在")

    messages = db.query(DiscussionLog).filter(
        DiscussionLog.unit_id == unit_id
    ).order_by(DiscussionLog.created_at).all()

    return [
        {
            "id": msg.id,
            "unit_id": msg.unit_id,
            "role": msg.role_name,
            "content": msg.content,
            "provider_name": msg.provider.provider_name if msg.provider else "",
            "created_at": msg.created_at.isoformat() if msg.created_at else ""
        }
        for msg in messages
    ]

@router.post("/projects/{project_id}/units/{unit_id}/resolve")
def resolve_unit(project_id: str, unit_id: str, request: ResolveRequest, db: Session = Depends(get_db)):
    """人类介入讨论单元"""
    unit = db.query(DiscussionUnit).filter(
        DiscussionUnit.id == unit_id,
        DiscussionUnit.project_id == project_id
    ).first()
    if not unit:
        raise HTTPException(status_code=404, detail="讨论单元不存在")

    unit.content = request.conclusion
    unit.status = "locked"
    db.commit()

    return {"message": "讨论单元已锁定", "unit_id": unit_id}

# 文档API
@router.get("/projects/{project_id}/documents", response_model=List[DocumentResponse])
def list_documents(project_id: str, db: Session = Depends(get_db)):
    """获取生成的文档列表"""
    docs = db.query(GeneratedDocument).filter(
        GeneratedDocument.project_id == project_id
    ).all()
    return docs

@router.get("/projects/{project_id}/documents/{doc_id}", response_model=DocumentResponse)
def get_document(project_id: str, doc_id: str, db: Session = Depends(get_db)):
    """获取文档详情"""
    doc = db.query(GeneratedDocument).filter(
        GeneratedDocument.id == doc_id,
        GeneratedDocument.project_id == project_id
    ).first()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")
    return doc

# Token统计API
@router.get("/projects/{project_id}/tokens", response_model=List[TokenStatsResponse])
def get_project_tokens(project_id: str, db: Session = Depends(get_db)):
    """获取项目的Token统计"""
    from sqlalchemy import func

    stats = db.query(
        TokenUsage.provider_name,
        func.sum(TokenUsage.prompt_tokens).label("prompt_tokens"),
        func.sum(TokenUsage.completion_tokens).label("completion_tokens"),
        func.sum(TokenUsage.total_tokens).label("total_tokens"),
        func.count().label("operation_count")
    ).filter(
        TokenUsage.project_id == project_id
    ).group_by(TokenUsage.provider_name).all()

    return [
        TokenStatsResponse(
            provider_name=s.provider_name,
            prompt_tokens=s.prompt_tokens or 0,
            completion_tokens=s.completion_tokens or 0,
            total_tokens=s.total_tokens or 0,
            operation_count=s.operation_count or 0
        )
        for s in stats
    ]

@router.get("/tokens/global")
def get_global_tokens(db: Session = Depends(get_db)):
    """获取全局Token统计"""
    from sqlalchemy import func

    total = db.query(
        func.sum(TokenUsage.total_tokens).label("total_tokens"),
        func.sum(TokenUsage.prompt_tokens).label("prompt_tokens"),
        func.sum(TokenUsage.completion_tokens).label("completion_tokens"),
        func.count().label("total_operations")
    ).first()

    by_provider = db.query(
        TokenUsage.provider_name,
        func.sum(TokenUsage.total_tokens).label("total_tokens"),
        func.count().label("operations")
    ).group_by(TokenUsage.provider_name).all()

    return {
        "total_tokens": total.total_tokens or 0,
        "prompt_tokens": total.prompt_tokens or 0,
        "completion_tokens": total.completion_tokens or 0,
        "total_operations": total.total_operations or 0,
        "by_provider": [
            {
                "provider_name": p.provider_name,
                "total_tokens": p.total_tokens or 0,
                "operations": p.operations or 0
            }
            for p in by_provider
        ]
    }

# 开始项目流程
@router.post("/projects/{project_id}/start")
async def start_project(project_id: str, db: Session = Depends(get_db)):
    """开始项目流程"""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")

    if project.status not in ("init", "error"):
        raise HTTPException(status_code=400, detail="项目已开始或已完成，请先重置")

    # 检查是否有AI提供商
    providers = db.query(AIProviderConfig).filter(
        AIProviderConfig.project_id == project_id,
        AIProviderConfig.is_active == True
    ).all()

    if len(providers) < 2:
        raise HTTPException(status_code=400, detail="至少需要2个AI提供商才能开始")

    # 启动后台任务
    import asyncio
    from graph import run_project_workflow
    asyncio.create_task(run_project_workflow(project_id))

    project.status = "expanding"
    db.commit()

    return {"message": "项目流程已启动", "project_id": project_id}

@router.post("/projects/{project_id}/restart")
async def restart_project(project_id: str, db: Session = Depends(get_db)):
    """重启项目流程，清除旧的讨论记录和文档，将状态重置为init"""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")

    # 清除旧的讨论记录和文档
    db.query(DiscussionLog).filter(
        DiscussionLog.unit_id.in_(
            db.query(DiscussionUnit.id).filter(DiscussionUnit.project_id == project_id)
        )
    ).delete(synchronize_session=False)
    db.query(DiscussionUnit).filter(DiscussionUnit.project_id == project_id).delete()
    db.query(GeneratedDocument).filter(GeneratedDocument.project_id == project_id).delete()
    db.query(TokenUsage).filter(TokenUsage.project_id == project_id).delete()

    project.status = "init"
    project.expanded_context = ""
    db.commit()

    return {"message": "项目已重置", "project_id": project_id}

@router.post("/projects/{project_id}/restart-phase")
async def restart_current_phase(project_id: str, db: Session = Depends(get_db)):
    """重启当前阶段，不清除需求扩展内容"""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")

    current_status = project.status

    # 根据当前阶段执行不同的重置逻辑
    if current_status in ["discussing", "discussed"]:
        # 重置群聊讨论阶段：清除讨论记录，但保留需求扩展
        db.query(DiscussionLog).filter(
            DiscussionLog.unit_id.in_(
                db.query(DiscussionUnit.id).filter(DiscussionUnit.project_id == project_id)
            )
        ).delete(synchronize_session=False)
        db.query(DiscussionUnit).filter(DiscussionUnit.project_id == project_id).delete()

        project.status = "discussing"
        db.commit()

        # 重新启动群聊讨论
        from graph import start_discussion_phase
        asyncio.create_task(start_discussion_phase(project_id))

        return {"message": "群聊讨论阶段已重新开始", "project_id": project_id, "new_status": "discussing"}

    elif current_status in ["generating", "generated"]:
        # 重置文档生成阶段：清除生成的文档
        db.query(GeneratedDocument).filter(GeneratedDocument.project_id == project_id).delete()

        project.status = "discussed"
        db.commit()

        return {"message": "文档生成阶段已重置，请重新生成文档", "project_id": project_id, "new_status": "discussed"}

    elif current_status in ["optimize", "optimizing"]:
        # 重置优化迭代阶段：清除优化后的文档版本
        # 保留第一个版本的文档
        docs = db.query(GeneratedDocument).filter(
            GeneratedDocument.project_id == project_id
        ).order_by(GeneratedDocument.version).all()

        if len(docs) > 1:
            for doc in docs[1:]:
                db.delete(doc)

        project.status = "generated"
        db.commit()

        return {"message": "优化迭代阶段已重置", "project_id": project_id, "new_status": "generated"}

    elif current_status in ["expanding", "expand_feedback"]:
        # 重置需求扩展阶段
        db.query(DiscussionLog).filter(
            DiscussionLog.unit_id.in_(
                db.query(DiscussionUnit.id).filter(DiscussionUnit.project_id == project_id)
            )
        ).delete(synchronize_session=False)
        db.query(DiscussionUnit).filter(DiscussionUnit.project_id == project_id).delete()

        project.status = "expanding"
        db.commit()

        # 重新启动需求扩展
        from graph import start_expand_phase
        asyncio.create_task(start_expand_phase(project_id))

        return {"message": "需求扩展阶段已重新开始", "project_id": project_id, "new_status": "expanding"}

    else:
        raise HTTPException(status_code=400, detail=f"当前阶段 {current_status} 不支持重新开始")

@router.post("/projects/{project_id}/resume")
async def resume_project(project_id: str, db: Session = Depends(get_db)):
    """用户确认后继续工作流的下一阶段"""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")

    # 如果项目处于暂停状态，恢复到之前的状态
    if project.status == "paused":
        # 根据expanded_context判断之前的状态
        if project.expanded_context:
            project.status = "discussing"
        else:
            project.status = "expanding"
        db.commit()
        return {"message": "项目已继续", "project_id": project_id}

    # 如果工作流在等待中，触发继续
    from graph import trigger_resume
    if trigger_resume(project_id):
        return {"message": "已继续下一阶段", "project_id": project_id}

    return {"message": "项目不在等待状态", "project_id": project_id}

class RequirementFeedback(BaseModel):
    feedback: str = Field(max_length=10000)

@router.post("/projects/{project_id}/requirement-feedback")
async def submit_requirement_feedback(project_id: str, data: RequirementFeedback, db: Session = Depends(get_db)):
    """提交需求扩展的用户反馈"""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")

    from graph import submit_requirement_feedback as submit_feedback
    if submit_feedback(project_id, data.feedback):
        return {"message": "反馈已提交", "project_id": project_id}

    return {"message": "项目不在等待反馈状态", "project_id": project_id}

@router.post("/projects/{project_id}/pause")
async def pause_project(project_id: str, db: Session = Depends(get_db)):
    """暂停项目"""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")

    if project.status in ("discussing", "generating", "reviewing"):
        project.status = "paused"
        db.commit()
        return {"message": "项目已暂停", "project_id": project_id}

    return {"message": f"项目当前状态({project.status})不可暂停", "project_id": project_id}

@router.post("/projects/{project_id}/retry-ai")
async def retry_failed_ai_call(project_id: str, db: Session = Depends(get_db)):
    """重试当前失败的 AI 调用（针对 stream_ai/call_ai 自动重试用尽后挂起的工作流）"""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")

    from graph import submit_retry_signal
    submit_retry_signal(project_id)
    return {"message": "已触发重试", "project_id": project_id}

@router.post("/projects/{project_id}/skip-ai")
async def skip_failed_ai_call(project_id: str, db: Session = Depends(get_db)):
    """跳过当前失败的 AI 调用，让工作流继续后续步骤"""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")

    from graph import submit_skip_signal
    submit_skip_signal(project_id)
    return {"message": "已跳过失败调用", "project_id": project_id}

class DocOptimizeRequest(BaseModel):
    doc_id: str
    feedback: str = Field(max_length=10000)

@router.post("/projects/{project_id}/optimize-doc")
async def optimize_single_doc(project_id: str, request: DocOptimizeRequest, db: Session = Depends(get_db)):
    """局部优化：优化指定文档并级联更新相关文档"""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")

    doc = db.query(GeneratedDocument).filter(
        GeneratedDocument.id == request.doc_id,
        GeneratedDocument.project_id == project_id
    ).first()
    if not doc:
        raise HTTPException(status_code=404, detail="文档不存在")

    # 获取 AI 提供商
    providers = db.query(AIProviderConfig).filter(
        AIProviderConfig.project_id == project_id,
        AIProviderConfig.is_active == True
    ).all()
    if not providers:
        raise HTTPException(status_code=400, detail="没有配置AI提供商")

    provider_list = [
        {"id": p.id, "provider_type": p.provider_type, "provider_name": p.provider_name,
         "config": p.config, "role_name": p.role_name}
        for p in providers
    ]

    from graph import optimize_single_document
    asyncio.create_task(optimize_single_document(project_id, request.doc_id, request.feedback, provider_list))
    return {"message": "局部优化已启动", "project_id": project_id, "doc_id": request.doc_id}

@router.post("/projects/{project_id}/global-optimize")
async def global_optimize(project_id: str, db: Session = Depends(get_db)):
    """全局一致性检查：检查所有文档间的矛盾并修正"""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")

    providers = db.query(AIProviderConfig).filter(
        AIProviderConfig.project_id == project_id,
        AIProviderConfig.is_active == True
    ).all()
    if not providers:
        raise HTTPException(status_code=400, detail="没有配置AI提供商")

    provider_list = [
        {"id": p.id, "provider_type": p.provider_type, "provider_name": p.provider_name,
         "config": p.config, "role_name": p.role_name}
        for p in providers
    ]

    from graph import global_consistency_check
    asyncio.create_task(global_consistency_check(project_id, provider_list))
    return {"message": "全局一致性检查已启动", "project_id": project_id}

@router.post("/projects/{project_id}/units/{unit_id}/restart-discussion")
async def restart_unit_discussion_api(project_id: str, unit_id: str, db: Session = Depends(get_db)):
    """重新开始某个讨论单元（清除历史，重新讨论）"""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")

    unit = db.query(DiscussionUnit).filter(
        DiscussionUnit.id == unit_id,
        DiscussionUnit.project_id == project_id
    ).first()
    if not unit:
        raise HTTPException(status_code=404, detail="讨论单元不存在")

    from graph import restart_unit_discussion
    asyncio.create_task(restart_unit_discussion(project_id, unit_id))
    return {"message": "讨论单元已重新开始", "unit_id": unit_id}

@router.post("/projects/{project_id}/units/{unit_id}/continue-discussion")
async def continue_unit_discussion_api(project_id: str, unit_id: str, db: Session = Depends(get_db)):
    """继续某个讨论单元（从断点继续）"""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")

    unit = db.query(DiscussionUnit).filter(
        DiscussionUnit.id == unit_id,
        DiscussionUnit.project_id == project_id
    ).first()
    if not unit:
        raise HTTPException(status_code=404, detail="讨论单元不存在")

    if unit.status == "locked":
        raise HTTPException(status_code=400, detail="该单元已完成讨论")

    from graph import continue_unit_discussion
    asyncio.create_task(continue_unit_discussion(project_id, unit_id))
    return {"message": "讨论单元继续中", "unit_id": unit_id}

@router.get("/configured-providers")
def get_configured_providers():
    """获取已配置的AI提供商列表（前端通过此端点获取，实际配置存储在前端localStorage）"""
    return []

@router.get("/projects/{project_id}/messages")
def get_project_messages(project_id: str, db: Session = Depends(get_db)):
    """获取项目的所有讨论消息（跨单元的全局消息）"""
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在")

    messages = db.query(DiscussionLog).join(
        DiscussionUnit, DiscussionLog.unit_id == DiscussionUnit.id
    ).filter(
        DiscussionUnit.project_id == project_id
    ).order_by(DiscussionLog.created_at).all()

    return [
        {
            "id": msg.id,
            "unit_id": msg.unit_id,
            "role": msg.role_name,
            "content": msg.content,
            "provider_name": msg.provider.provider_name if msg.provider else "",
            "created_at": msg.created_at.isoformat() if msg.created_at else ""
        }
        for msg in messages
    ]

@router.post("/providers/test")
async def test_provider(request: ProviderTestRequest):
    """测试AI提供商连通性"""
    try:
        from ai_providers import AIProviderFactory
        provider = AIProviderFactory.create(
            request.provider_type,
            request.provider_name,
            request.config
        )
        # 发送简单测试消息
        test_messages = [{"role": "user", "content": "你好，请回复'连接成功'"}]
        response = await provider.chat(test_messages, stream=False)
        return {
            "success": True,
            "message": "连接成功",
            "response_preview": response[:100] if response else ""
        }
    except Exception as e:
        return {
            "success": False,
            "message": f"连接失败: {str(e)[:200]}"
        }
