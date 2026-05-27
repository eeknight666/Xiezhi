"""
獬豸 - 工作流主模块：项目完整工作流、阶段重启
"""

from typing import List, Dict
import asyncio

from database import SessionLocal
from models import Project, AIProviderConfig, DiscussionUnit
from api.websocket import (
    broadcast_phase_change, broadcast_state_change,
    broadcast_unit_created, broadcast_project_completed,
    broadcast_stage_completed
)
from .helpers import (
    _cap, _wait_for_signal, _drain_stale_signals
)
from .requirement import requirement_expander
from .discussion import (
    discussion_round_with_user, extract_questions, create_sub_units,
    check_consensus, leader_unit_summary
)
from .documents import (
    generate_initial_documents, review_documents, optimize_documents,
    leader_summarize
)


async def run_project_workflow(project_id: str):
    """运行项目完整工作流（V4.1）

    流程：
    1. 需求扩展 (Q&A + 生成需求描述) → 自动进入下一阶段
    2. 群聊讨论 (AI讨论 + 用户参与) → 等待用户决定
    3. 文档生成 (生成技术文档) → 等待用户确认
    4. 优化循环 (用户反馈 → 优化文档) → 直到用户完成
    """
    db = SessionLocal()
    try:
        project = db.query(Project).filter(Project.id == project_id).first()
        if not project:
            print(f"项目不存在: {project_id}")
            return

        providers = db.query(AIProviderConfig).filter(
            AIProviderConfig.project_id == project_id,
            AIProviderConfig.is_active == True
        ).all()

        if len(providers) < 2:
            print(f"AI提供商不足: {len(providers)}")
            project.status = "error"
            db.commit()
            return

        provider_list = [
            {
                "id": p.id,
                "provider_type": p.provider_type,
                "provider_name": p.provider_name,
                "config": p.config,
                "role_name": p.role_name
            }
            for p in providers
        ]

        # 调试：打印提供商配置
        print(f"[DEBUG] 加载了 {len(provider_list)} 个AI提供商:")
        for p in provider_list:
            api_key = p["config"].get("api_key", "")
            api_key_preview = api_key[:10] + "..." if len(api_key) > 10 else api_key
            print(f"  - {p['role_name']} ({p['provider_name']}): model={p['config'].get('model', 'N/A')}, key={api_key_preview}")

        # ====== 阶段1: 需求扩展 (Q&A + 生成需求描述) ======
        print(f"[{project_id}] 阶段1: 需求扩展")
        await broadcast_phase_change(project_id, "expand", "Leader正在分析需求...")
        result = await requirement_expander(project_id, provider_list)
        if result != "expanded":
            print(f"需求扩展失败")
            project.status = "error"
            db.commit()
            return

        # 自动进入下一阶段
        print(f"[{project_id}] 需求扩展完成，自动进入群聊讨论")

        # ====== 阶段2: 群聊讨论 ======
        print(f"[{project_id}] 阶段2: 群聊讨论")
        project.status = "discussing"
        db.commit()
        await broadcast_state_change(project_id, None, "discussing")

        unit = DiscussionUnit(
            project_id=project_id,
            title="整体架构讨论",
            content=project.expanded_context or project.global_context,
            status="discussing",
            order_index=0
        )
        db.add(unit)
        db.commit()
        db.refresh(unit)
        unit_id = unit.id

        await broadcast_unit_created(project_id, {
            "id": unit.id,
            "title": unit.title,
            "status": unit.status
        })

        # ====== 群聊讨论流程（改进版）======
        # 第一轮：广泛讨论 + 必须提取问题创建子单元（不检查共识）
        print(f"  第一轮：广泛讨论 + 提取问题")
        await broadcast_phase_change(project_id, "discuss", "第一轮：AI团队广泛讨论，提取关键问题")

        discussion_messages = await discussion_round_with_user(project_id, unit_id, provider_list)

        # 必须提取问题并创建子单元
        questions = await extract_questions(project_id, unit_id, provider_list, discussion_messages)
        if questions:
            print(f"  发现 {len(questions)} 个关键问题，创建子单元")
            await create_sub_units(project_id, unit_id, questions)
        else:
            # 如果没提取到问题，再讨论一轮后重新提取
            print(f"  首次未提取到问题，进行第二轮讨论")
            await broadcast_phase_change(project_id, "discuss", "第二轮讨论，深入挖掘问题")
            discussion_messages = await discussion_round_with_user(project_id, unit_id, provider_list)
            questions = await extract_questions(project_id, unit_id, provider_list, discussion_messages)
            if questions:
                print(f"  第二轮发现 {len(questions)} 个问题")
                await create_sub_units(project_id, unit_id, questions)

        # 主单元标记为已完成广泛讨论
        unit.status = "locked"
        db.commit()
        await broadcast_state_change(project_id, unit_id, "locked")

        # 处理所有子单元讨论（每个子单元最多 2 轮讨论 + 共识检查）
        db.refresh(project)
        pending_units = db.query(DiscussionUnit).filter(
            DiscussionUnit.project_id == project_id,
            DiscussionUnit.status == "pending"
        ).order_by(DiscussionUnit.order_index).all()

        print(f"[{project_id}] 发现 {len(pending_units)} 个待讨论的子单元")

        for i, pending_unit in enumerate(pending_units):
            # 检查是否暂停
            db.refresh(project)
            if project.status == "paused":
                print(f"[{project_id}] 项目已暂停，等待继续...")
                while project.status == "paused":
                    await asyncio.sleep(1)
                    db.refresh(project)
                print(f"[{project_id}] 项目已继续")

            print(f"  讨论子单元 [{i+1}/{len(pending_units)}]: {pending_unit.title[:50]}...")
            await broadcast_phase_change(project_id, "discuss", f"讨论子单元 [{i+1}/{len(pending_units)}]: {pending_unit.title[:30]}...")
            pending_unit.status = "discussing"
            db.commit()

            await broadcast_state_change(project_id, pending_unit.id, "discussing")

            # 子单元最多 5 轮讨论，Leader 可通过共识检查提前结束
            for sub_round in range(5):
                await discussion_round_with_user(project_id, pending_unit.id, provider_list)
                is_consensus = await check_consensus(project_id, pending_unit.id, provider_list)
                if is_consensus:
                    print(f"    子单元达成共识")
                    break

            # Leader 单元总结
            await leader_unit_summary(project_id, pending_unit.id, provider_list)

            # 标记为完成
            if pending_unit.status != "locked":
                pending_unit.status = "locked"
                db.commit()
                await broadcast_state_change(project_id, pending_unit.id, "locked")

        # 讨论完成
        unit.status = "locked"
        project.status = "discussed"
        db.commit()
        await broadcast_state_change(project_id, None, "discussed")

        # ====== Leader 综合总结 ======
        print(f"[{project_id}] Leader 综合总结")
        leader_summary = await leader_summarize(project_id, provider_list)

        await broadcast_stage_completed(project_id, "discuss", "讨论完成，可以生成技术文档或直接完成")

        # 等待用户决定：生成文档 or 完成
        user_decision = await _wait_for_signal(project_id)

        # 如果用户选择完成，直接结束
        if user_decision.get("action") == "complete":
            project.status = "completed"
            db.commit()
            await broadcast_state_change(project_id, None, "completed")
            await broadcast_project_completed(project_id)
            print(f"[{project_id}] 项目完成!")
            return

        # ====== 阶段3: 文档生成 ======
        print(f"[{project_id}] 阶段3: 生成文档")
        project.status = "generating"
        db.commit()
        await broadcast_state_change(project_id, None, "generating")

        documents = await generate_initial_documents(project_id, provider_list)

        if not documents:
            print(f"文档生成失败")
            project.status = "error"
            db.commit()
            return

        # ====== 文档审查 ======
        print(f"[{project_id}] 文档审查")
        await review_documents(project_id, provider_list, leader_summary)

        project.status = "generated"
        db.commit()
        await broadcast_state_change(project_id, None, "generated")
        await broadcast_stage_completed(project_id, "generate", "技术文档已生成并审查通过，可以优化或完成")

        # 清除可能的残留信号（防止双击 resume 跳过此等待点）
        _drain_stale_signals(project_id)

        # 等待用户决定：优化 or 完成
        user_decision = await _wait_for_signal(project_id)

        # 如果用户直接点完成
        if user_decision.get("action") == "complete":
            project.status = "completed"
            db.commit()
            await broadcast_state_change(project_id, None, "completed")
            await broadcast_project_completed(project_id)
            print(f"[{project_id}] 项目完成!")
            return

        # ====== 优化循环 ======
        # 第一轮用触发信号中的 content 作为反馈（用户点"优化文档"时已附带反馈内容）
        initial_feedback = user_decision.get("content", "")
        optimization_round = 0
        while True:
            optimization_round += 1
            print(f"[{project_id}] 优化轮次: {optimization_round}")

            if initial_feedback:
                user_content = initial_feedback
                initial_feedback = ""  # 只用一次
            else:
                await broadcast_phase_change(project_id, "optimize", "请提供优化建议，或点击完成")
                feedback_data = await _wait_for_signal(project_id)

                user_content = feedback_data.get("content", "")
                user_action = feedback_data.get("action", "")

                if user_action == "complete" or not user_content.strip():
                    break

            project.status = "optimizing"
            db.commit()
            await broadcast_state_change(project_id, None, "optimizing")
            await optimize_documents(project_id, provider_list, user_content)

            project.status = "generated"
            db.commit()
            await broadcast_state_change(project_id, None, "generated")
            await broadcast_stage_completed(project_id, "optimize", f"第{optimization_round}轮优化完成，请查看文档")

        # ====== 完成 ======
        project.status = "completed"
        db.commit()
        await broadcast_state_change(project_id, None, "completed")
        await broadcast_project_completed(project_id)
        print(f"[{project_id}] 项目完成!")

    except Exception as e:
        print(f"工作流执行错误: {e}")
        import traceback
        traceback.print_exc()
        try:
            project = db.query(Project).filter(Project.id == project_id).first()
            if project:
                project.status = "error"
                db.commit()
        except Exception:
            pass
    finally:
        db.close()


async def start_discussion_phase(project_id: str):
    """独立启动群聊讨论阶段（用于阶段重启）"""
    db = SessionLocal()
    try:
        project = db.query(Project).filter(Project.id == project_id).first()
        if not project:
            return

        # 获取AI提供商配置
        ai_providers = db.query(AIProviderConfig).filter(
            AIProviderConfig.project_id == project_id,
            AIProviderConfig.is_active == True
        ).all()

        if not ai_providers:
            print(f"[{project_id}] 没有配置AI提供商")
            return

        provider_list = []
        for p in ai_providers:
            provider_list.append({
                "id": p.id,
                "provider_type": p.provider_type,
                "provider_name": p.provider_name,
                "role_name": p.role_name,
                "config": p.config or {}
            })

        # 创建讨论单元
        unit = DiscussionUnit(
            project_id=project_id,
            title="整体架构讨论",
            content=project.expanded_context or project.global_context,
            status="discussing",
            order_index=0
        )
        db.add(unit)
        db.commit()
        db.refresh(unit)

        await broadcast_unit_created(project_id, {
            "id": unit.id,
            "title": unit.title,
            "status": unit.status
        })

        # 群聊讨论流程（改进版）：第一轮广泛讨论 + 提取问题 + 子单元讨论
        print(f"[{project_id}] 第一轮：广泛讨论 + 提取问题")
        await broadcast_phase_change(project_id, "discuss", "第一轮：AI团队广泛讨论，提取关键问题")

        discussion_messages = await discussion_round_with_user(project_id, unit.id, provider_list)

        questions = await extract_questions(project_id, unit.id, provider_list, discussion_messages)
        if questions:
            print(f"[{project_id}] 发现 {len(questions)} 个关键问题")
            await create_sub_units(project_id, unit.id, questions)

        # 主单元标记完成
        unit.status = "locked"
        db.commit()
        await broadcast_state_change(project_id, unit.id, "locked")

        # 子单元讨论
        pending_units = db.query(DiscussionUnit).filter(
            DiscussionUnit.project_id == project_id,
            DiscussionUnit.status == "pending"
        ).order_by(DiscussionUnit.order_index).all()

        for i, pending_unit in enumerate(pending_units):
            print(f"[{project_id}] 讨论子单元 [{i+1}/{len(pending_units)}]: {pending_unit.title[:50]}...")
            await broadcast_phase_change(project_id, "discuss", f"讨论子单元 [{i+1}/{len(pending_units)}]: {pending_unit.title[:30]}...")
            pending_unit.status = "discussing"
            db.commit()
            await broadcast_state_change(project_id, pending_unit.id, "discussing")

            for sub_round in range(5):
                await discussion_round_with_user(project_id, pending_unit.id, provider_list)
                is_consensus = await check_consensus(project_id, pending_unit.id, provider_list)
                if is_consensus:
                    break

            # Leader 单元总结
            await leader_unit_summary(project_id, pending_unit.id, provider_list)

            if pending_unit.status != "locked":
                pending_unit.status = "locked"
                db.commit()
                await broadcast_state_change(project_id, pending_unit.id, "locked")

        # Leader 综合总结
        await leader_summarize(project_id, provider_list)

        # 讨论完成
        project.status = "discussed"
        db.commit()
        await broadcast_state_change(project_id, None, "discussed")
        await broadcast_stage_completed(project_id, "discuss", "群聊讨论完成，可以生成技术文档")

    except Exception as e:
        print(f"[{project_id}] 群聊讨论执行错误: {e}")
        import traceback
        traceback.print_exc()
        try:
            project = db.query(Project).filter(Project.id == project_id).first()
            if project:
                project.status = "error"
                db.commit()
        except Exception:
            pass
    finally:
        db.close()


async def start_expand_phase(project_id: str):
    """独立启动需求扩展阶段（用于阶段重启）"""
    db = SessionLocal()
    try:
        project = db.query(Project).filter(Project.id == project_id).first()
        if not project:
            return

        # 获取AI提供商配置
        ai_providers = db.query(AIProviderConfig).filter(
            AIProviderConfig.project_id == project_id,
            AIProviderConfig.is_active == True
        ).all()

        if not ai_providers:
            print(f"[{project_id}] 没有配置AI提供商")
            return

        provider_list = []
        for p in ai_providers:
            provider_list.append({
                "id": p.id,
                "provider_type": p.provider_type,
                "provider_name": p.provider_name,
                "role_name": p.role_name,
                "config": p.config or {}
            })

        # 调用需求扩展函数
        result = await requirement_expander(project_id, provider_list)

        if result == "expanded":
            # requirement_expander 内部已保存 expanded_context，这里只需更新状态
            db.refresh(project)
            project.status = "discussing"
            db.commit()
            await broadcast_state_change(project_id, None, "discussing")
            print(f"[{project_id}] 需求扩展完成，进入群聊讨论")

            # 自动进入群聊讨论
            await start_discussion_phase(project_id)
        else:
            print(f"[{project_id}] 需求扩展失败")
            project.status = "error"
            db.commit()

    except Exception as e:
        print(f"[{project_id}] 需求扩展执行错误: {e}")
        import traceback
        traceback.print_exc()
        try:
            project = db.query(Project).filter(Project.id == project_id).first()
            if project:
                project.status = "error"
                db.commit()
        except Exception:
            pass
    finally:
        db.close()
