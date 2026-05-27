"""
獬豸 - 文档模块：文档生成、审查、优化、全局一致性检查
"""

from typing import List, Dict
import json
import re

from database import SessionLocal
from models import Project, DiscussionUnit, GeneratedDocument
from api.websocket import (
    broadcast_phase_change, broadcast_state_change,
    broadcast_unit_created, broadcast_document_generated
)
from prompts import (
    DOC_TYPES, get_doc_system_prompt,
    get_optimize_system_prompt, get_optimize_user_prompt,
    LEADER_SUMMARY_SYSTEM_PROMPT, get_leader_summary_user_prompt,
    DOC_REVIEW_CHECK_SYSTEM_PROMPT,
    LOCAL_OPTIMIZE_SYSTEM_PROMPT, get_local_optimize_user_prompt,
    CASCADE_CHECK_SYSTEM_PROMPT, get_cascade_check_prompt,
    CASCADE_FIX_SYSTEM_PROMPT, get_cascade_fix_prompt,
    GLOBAL_CONSISTENCY_SYSTEM_PROMPT, get_global_consistency_prompt,
    DOC_PLAN_SYSTEM_PROMPT, get_doc_plan_user_prompt
)
from .helpers import (
    _cap, get_ai_provider, call_ai, stream_ai,
    record_token_usage, save_discussion_log
)


async def generate_initial_documents(project_id: str, ai_providers: List[Dict]) -> List[Dict]:
    """文档生成：AI 先规划需要哪些文档，再逐个生成（支持断点续传）"""
    db = SessionLocal()
    try:
        leader_config = ai_providers[0]
        project = db.query(Project).filter(Project.id == project_id).first()

        requirement = project.expanded_context or project.global_context

        # 获取 Leader 综合总结
        summary_unit = db.query(DiscussionUnit).filter(
            DiscussionUnit.project_id == project_id,
            DiscussionUnit.title == "技术决策总结"
        ).first()
        leader_summary = summary_unit.content if summary_unit else ""

        # 检查是否已有部分文档（断点续传）
        existing_docs = db.query(GeneratedDocument).filter(
            GeneratedDocument.project_id == project_id
        ).all()
        existing_types = {doc.doc_type for doc in existing_docs}

        if existing_types:
            print(f"[{project_id}] 发现已有 {len(existing_types)} 份文档，断点续传")

        # ====== 动态规划：AI 决定生成哪些文档（流式显示在讨论区）======
        plan_unit = DiscussionUnit(
            project_id=project_id,
            title="文档规划",
            content="Leader 根据项目需求规划需要生成的文档类型",
            status="discussing",
            order_index=9998
        )
        db.add(plan_unit)
        db.commit()
        db.refresh(plan_unit)

        await broadcast_unit_created(project_id, {
            "id": plan_unit.id,
            "title": plan_unit.title,
            "status": plan_unit.status
        })

        await broadcast_phase_change(project_id, "generate", "Leader正在规划文档类型...")

        plan_messages = [
            {"role": "system", "content": DOC_PLAN_SYSTEM_PROMPT},
            {"role": "user", "content": get_doc_plan_user_prompt(requirement, leader_summary)}
        ]
        plan_response = await stream_ai(project_id, leader_config, plan_messages, role="Leader", unit_id=plan_unit.id)

        # 保存规划结果
        if plan_response:
            save_discussion_log(db, plan_unit.id, leader_config.get("id", ""), "Leader", plan_response)
            db.commit()

        plan_unit.status = "locked"
        plan_unit.content = plan_response or ""
        db.commit()
        await broadcast_state_change(project_id, plan_unit.id, "locked")

        # 解析规划结果
        planned_docs = []
        if plan_response:
            try:
                json_match = re.search(r'\{[^{}]*"docs"\s*:\s*\[.*?\]\s*\}', plan_response, re.DOTALL)
                if json_match:
                    result = json.loads(json_match.group())
                    planned_docs = result.get("docs", [])
            except (json.JSONDecodeError, ValueError):
                pass

        # 如果规划失败，使用默认文档列表
        if not planned_docs:
            print(f"[{project_id}] 文档规划解析失败，使用默认列表")
            planned_docs = [
                {"type": dt, "title": title} for dt, title in DOC_TYPES
            ]

        # 过滤掉已生成的文档（断点续传）
        docs_to_generate = [d for d in planned_docs if d["type"] not in existing_types]
        total_docs = len(planned_docs)
        already_done = len(planned_docs) - len(docs_to_generate)

        if not docs_to_generate:
            print(f"[{project_id}] 所有文档已生成，无需重复")
            return [{"doc_type": d.doc_type, "title": d.title, "content": d.content} for d in existing_docs]

        print(f"[{project_id}] 规划生成 {total_docs} 份文档，已完成 {already_done}，待生成 {len(docs_to_generate)}")

        # ====== 逐个生成文档 ======
        generated_docs = []
        for i, doc_plan in enumerate(docs_to_generate):
            doc_type = doc_plan["type"]
            doc_title = doc_plan.get("title", doc_type)
            progress = f"({already_done + i + 1}/{total_docs})"

            print(f"  生成文档 {progress}: {doc_title}")
            await broadcast_phase_change(project_id, "generate", f"正在生成{doc_title} {progress}...")

            doc_input = f"项目需求：\n{requirement}"
            if leader_summary:
                doc_input += f"\n\n技术决策总结：\n{leader_summary}"
            doc_input += f"\n\n请生成{doc_title}："

            messages = [
                {"role": "system", "content": get_doc_system_prompt(doc_title)},
                {"role": "user", "content": doc_input}
            ]

            response = await call_ai(leader_config, messages, project_id=project_id, role="Leader")

            if response:
                doc = GeneratedDocument(
                    project_id=project_id,
                    doc_type=doc_type,
                    title=doc_title,
                    content=response,
                    version=1,
                    status="draft"
                )
                db.add(doc)
                db.commit()
                db.refresh(doc)
                generated_docs.append({
                    "doc_type": doc_type,
                    "title": doc_title,
                    "content": response
                })

                await broadcast_document_generated(project_id, {
                    "id": doc.id,
                    "doc_type": doc_type,
                    "title": doc_title,
                    "content": response,
                    "version": doc.version,
                    "status": doc.status,
                    "project_id": project_id
                })
            else:
                print(f"  文档生成失败/跳过: {doc_title}")

        return generated_docs + [{"doc_type": d.doc_type, "title": d.title, "content": d.content} for d in existing_docs]
    finally:
        db.close()


async def optimize_documents(project_id: str, ai_providers: List[Dict], user_feedback: str) -> List[Dict]:
    """优化文档：根据用户反馈和讨论结果优化文档"""
    db = SessionLocal()
    try:
        leader_config = ai_providers[0]
        project = db.query(Project).filter(Project.id == project_id).first()

        await broadcast_phase_change(project_id, "optimize", "Leader正在根据反馈优化文档...")

        docs = db.query(GeneratedDocument).filter(
            GeneratedDocument.project_id == project_id
        ).all()

        units = db.query(DiscussionUnit).filter(
            DiscussionUnit.project_id == project_id,
            DiscussionUnit.status == "locked"
        ).all()

        discussion_summary = "\n\n".join([
            f"## {unit.title}\n{_cap(unit.content, 3000)}"
            for unit in units
        ]) if units else "暂无讨论内容"

        optimized_docs = []
        for doc in docs:
            await broadcast_phase_change(project_id, "optimize", f"正在优化{doc.title}...")

            messages = [
                {"role": "system", "content": get_optimize_system_prompt(doc.title)},
                {"role": "user", "content": get_optimize_user_prompt(doc.content, user_feedback, discussion_summary)}
            ]

            response = await call_ai(leader_config, messages, project_id=project_id, role="Leader")

            if response and not response.startswith("AI调用失败"):
                doc.content = response
                doc.version += 1
                doc.status = "draft"
                optimized_docs.append({
                    "doc_type": doc.doc_type,
                    "title": doc.title,
                    "content": response
                })

                await broadcast_document_generated(project_id, {
                    "id": doc.id,
                    "doc_type": doc.doc_type,
                    "title": doc.title,
                    "content": response,
                    "version": doc.version,
                    "status": doc.status,
                    "project_id": project_id
                })

        db.commit()
        return optimized_docs
    finally:
        db.close()


async def leader_summarize(project_id: str, ai_providers: List[Dict]) -> str:
    """子单元讨论完成后，Leader 综合所有讨论结论输出技术决策总结"""
    db = SessionLocal()
    try:
        leader_config = ai_providers[0]
        project = db.query(Project).filter(Project.id == project_id).first()
        requirement = project.expanded_context or project.global_context

        # 收集所有 locked 单元的结论
        locked_units = db.query(DiscussionUnit).filter(
            DiscussionUnit.project_id == project_id,
            DiscussionUnit.status == "locked"
        ).order_by(DiscussionUnit.order_index).all()

        conclusions = "\n\n".join([
            f"## {unit.title}\n{_cap(unit.content, 3000)}"
            for unit in locked_units
        ])

        # 先创建单元，再流式输出到该单元（这样用户能实时看到 + 点击能看到内容）
        summary_unit = DiscussionUnit(
            project_id=project_id,
            title="技术决策总结",
            content="",
            status="discussing",
            order_index=9999
        )
        db.add(summary_unit)
        db.commit()
        db.refresh(summary_unit)

        await broadcast_unit_created(project_id, {
            "id": summary_unit.id,
            "title": summary_unit.title,
            "status": summary_unit.status
        })

        await broadcast_phase_change(project_id, "summarize", "Leader正在综合讨论结论，生成技术决策总结...")

        messages = [
            {"role": "system", "content": LEADER_SUMMARY_SYSTEM_PROMPT},
            {"role": "user", "content": get_leader_summary_user_prompt(requirement, conclusions)}
        ]

        # 流式输出到该单元（前端能实时看到）
        summary = await stream_ai(project_id, leader_config, messages, role="Leader", unit_id=summary_unit.id)
        if not summary:
            summary = conclusions  # fallback

        # 保存为 DiscussionLog（点击单元时能查到）
        save_discussion_log(db, summary_unit.id, leader_config.get("id", ""), "Leader", summary)
        summary_unit.content = summary
        summary_unit.status = "locked"
        db.commit()

        await broadcast_state_change(project_id, summary_unit.id, "locked")

        return summary
    finally:
        db.close()


async def review_documents(project_id: str, ai_providers: List[Dict], leader_summary: str) -> bool:
    """全局文档审查：一次性审查所有文档，结果显示在讨论区。
    失败不阻塞主流程。
    """
    db = SessionLocal()
    try:
        project = db.query(Project).filter(Project.id == project_id).first()
        requirement = project.expanded_context or project.global_context
        leader_config = ai_providers[0]

        docs = db.query(GeneratedDocument).filter(
            GeneratedDocument.project_id == project_id
        ).all()

        if not docs:
            return True

        # 创建审查讨论单元（让用户能看到审查过程）
        review_unit = DiscussionUnit(
            project_id=project_id,
            title="文档审查",
            content="AI 全局审查所有文档的质量和一致性",
            status="discussing",
            order_index=9997
        )
        db.add(review_unit)
        db.commit()
        db.refresh(review_unit)

        await broadcast_unit_created(project_id, {
            "id": review_unit.id,
            "title": review_unit.title,
            "status": review_unit.status
        })

        await broadcast_phase_change(project_id, "review", "全局审查文档中...")

        # 拼接所有文档（每份限 5000 字）
        all_docs_text = "\n\n".join([
            f"### {doc.title} (type: {doc.doc_type})\n{_cap(doc.content, 5000)}"
            for doc in docs
        ])

        # 一次性全局审查（流式输出到讨论区）
        review_prompt = f"""需求文档：
{_cap(requirement, 3000)}

技术决策总结：
{_cap(leader_summary, 2000)}

所有生成的技术文档：
{all_docs_text}

请审查以上所有文档，检查：
1. 每份文档是否完整覆盖了需求中的相关功能
2. 跨文档一致性（接口定义、数据模型、技术选型是否统一）
3. 是否有明显的技术错误或遗漏

请先用中文描述你发现的问题（让用户能看懂），然后在最后输出JSON格式的问题列表：
{{"issues": [{{"doc_type": "文档type", "title": "文档标题", "problem": "问题描述", "suggestion": "修正建议"}}]}}
如果没有问题：{{"issues": []}}"""

        messages = [
            {"role": "system", "content": DOC_REVIEW_CHECK_SYSTEM_PROMPT},
            {"role": "user", "content": review_prompt}
        ]

        # 流式输出审查结果到讨论区
        response = await stream_ai(project_id, leader_config, messages, role="Leader", unit_id=review_unit.id)

        if not response:
            review_unit.status = "locked"
            review_unit.content = "审查调用失败，已跳过"
            db.commit()
            await broadcast_state_change(project_id, review_unit.id, "locked")
            return True

        # 保存审查结果
        save_discussion_log(db, review_unit.id, leader_config.get("id", ""), "Leader", response)
        db.commit()

        # 解析问题列表
        issues = []
        try:
            json_match = re.search(r'\{[^{}]*"issues"\s*:\s*\[.*?\]\s*\}', response, re.DOTALL)
            if json_match:
                result = json.loads(json_match.group())
                issues = result.get("issues", [])
        except (json.JSONDecodeError, ValueError):
            pass

        if not issues:
            review_unit.status = "locked"
            review_unit.content = "文档审查通过，无问题 ✓"
            db.commit()
            await broadcast_state_change(project_id, review_unit.id, "locked")
            await broadcast_phase_change(project_id, "review", "文档审查通过 ✓")
            return True

        # 按 doc_type 分组修正
        issues_by_doc = {}
        for issue in issues:
            dt = issue.get("doc_type", "")
            if dt not in issues_by_doc:
                issues_by_doc[dt] = []
            issues_by_doc[dt].append(issue)

        total_to_fix = len(issues_by_doc)
        await broadcast_phase_change(project_id, "review",
                                     f"发现 {len(issues)} 个问题，修正 {total_to_fix} 份文档...")

        fix_count = 0
        for doc_type, doc_issues in issues_by_doc.items():
            fix_count += 1
            doc = next((d for d in docs if d.doc_type == doc_type), None)
            if not doc:
                continue

            await broadcast_phase_change(project_id, "review",
                                         f"修正中 ({fix_count}/{total_to_fix}): {doc.title}...")

            issues_text = "\n".join([
                f"- {iss.get('problem', '')}（建议：{iss.get('suggestion', '')}）"
                for iss in doc_issues
            ])

            fix_messages = [
                {"role": "system", "content": "你是项目Leader，文档审查发现以下问题，请修正文档。保持整体结构，只修正问题点。输出修正后的完整文档。"},
                {"role": "user", "content": f"文档（{doc.title}）：\n{doc.content}\n\n审查发现的问题：\n{issues_text}\n\n请修正："}
            ]
            fixed = await call_ai(leader_config, fix_messages)
            if fixed:
                doc.content = fixed
                doc.version += 1
                await broadcast_document_generated(project_id, {
                    "id": doc.id,
                    "doc_type": doc.doc_type,
                    "title": doc.title,
                    "content": fixed,
                    "version": doc.version,
                    "status": doc.status,
                    "project_id": project_id
                })

        db.commit()

        # 更新审查单元
        review_unit.status = "locked"
        review_unit.content = f"审查完成：发现 {len(issues)} 个问题，修正了 {total_to_fix} 份文档"
        db.commit()
        await broadcast_state_change(project_id, review_unit.id, "locked")
        await broadcast_phase_change(project_id, "review",
                                     f"文档审查完成，修正了 {total_to_fix} 份文档 ✓")
        return True
    except Exception as e:
        print(f"[WARNING] 文档审查出错，跳过: {e}")
        import traceback
        traceback.print_exc()
        return True
    finally:
        db.close()


async def optimize_single_document(project_id: str, doc_id: str, user_feedback: str, ai_providers: List[Dict]):
    """局部优化：优化选中文档 → 检查级联影响 → 修正相关文档"""
    db = SessionLocal()
    try:
        leader_config = ai_providers[0]
        project = db.query(Project).filter(Project.id == project_id).first()
        requirement = project.expanded_context or project.global_context

        # 获取 Leader 总结
        summary_unit = db.query(DiscussionUnit).filter(
            DiscussionUnit.project_id == project_id,
            DiscussionUnit.title == "技术决策总结"
        ).first()
        leader_summary = summary_unit.content if summary_unit else ""

        target_doc = db.query(GeneratedDocument).filter(GeneratedDocument.id == doc_id).first()
        if not target_doc:
            return

        await broadcast_phase_change(project_id, "optimize", f"正在优化{target_doc.title}...")

        # Step 1: 优化选中文档
        messages = [
            {"role": "system", "content": LOCAL_OPTIMIZE_SYSTEM_PROMPT},
            {"role": "user", "content": get_local_optimize_user_prompt(
                target_doc.content, user_feedback, requirement, leader_summary
            )}
        ]
        optimized = await call_ai(leader_config, messages, project_id=project_id, role="Leader")
        if not optimized:
            return

        target_doc.content = optimized
        target_doc.version += 1
        db.commit()

        await broadcast_document_generated(project_id, {
            "id": target_doc.id,
            "doc_type": target_doc.doc_type,
            "title": target_doc.title,
            "content": optimized,
            "version": target_doc.version,
            "status": target_doc.status,
            "project_id": project_id
        })

        # Step 2: 检查级联影响
        await broadcast_phase_change(project_id, "optimize", "检查是否影响其他文档...")

        other_docs = db.query(GeneratedDocument).filter(
            GeneratedDocument.project_id == project_id,
            GeneratedDocument.id != doc_id
        ).all()

        other_docs_summary = "\n\n".join([
            f"### {d.title}\n{_cap(d.content, 2000)}"
            for d in other_docs
        ])

        cascade_messages = [
            {"role": "system", "content": CASCADE_CHECK_SYSTEM_PROMPT},
            {"role": "user", "content": get_cascade_check_prompt(
                target_doc.title, optimized, other_docs_summary
            )}
        ]
        cascade_response = await call_ai(leader_config, cascade_messages, project_id=project_id, role="Leader")

        affected_docs = []
        if cascade_response:
            try:
                json_match = re.search(r'\{[^{}]*"affected"\s*:\s*\[.*?\]\s*\}', cascade_response, re.DOTALL)
                if json_match:
                    result = json.loads(json_match.group())
                    affected_docs = result.get("affected", [])
            except (json.JSONDecodeError, ValueError):
                pass

        # Step 3: 修正受影响文档
        if affected_docs:
            await broadcast_phase_change(project_id, "optimize",
                                         f"联动修正 {len(affected_docs)} 份相关文档...")

            for affected in affected_docs:
                affected_type = affected.get("doc_type", "")
                reason = affected.get("reason", "")

                affected_doc = next((d for d in other_docs if d.doc_type == affected_type), None)
                if not affected_doc:
                    continue

                fix_messages = [
                    {"role": "system", "content": CASCADE_FIX_SYSTEM_PROMPT},
                    {"role": "user", "content": get_cascade_fix_prompt(
                        affected_doc.content, reason, target_doc.title, optimized
                    )}
                ]
                fixed = await call_ai(leader_config, fix_messages, project_id=project_id, role="Leader")
                if fixed:
                    affected_doc.content = fixed
                    affected_doc.version += 1
                    await broadcast_document_generated(project_id, {
                        "id": affected_doc.id,
                        "doc_type": affected_doc.doc_type,
                        "title": affected_doc.title,
                        "content": fixed,
                        "version": affected_doc.version,
                        "status": affected_doc.status,
                        "project_id": project_id
                    })

            db.commit()

        await broadcast_phase_change(project_id, "optimize", "局部优化完成")
    finally:
        db.close()


async def global_consistency_check(project_id: str, ai_providers: List[Dict]):
    """全局一致性检查：检查所有文档间的矛盾并修正"""
    db = SessionLocal()
    try:
        leader_config = ai_providers[0]
        project = db.query(Project).filter(Project.id == project_id).first()
        requirement = project.expanded_context or project.global_context

        docs = db.query(GeneratedDocument).filter(
            GeneratedDocument.project_id == project_id
        ).all()

        if not docs:
            return

        # 更新状态让进度条显示"优化迭代"
        project.status = "optimizing"
        db.commit()
        await broadcast_state_change(project_id, None, "optimizing")

        await broadcast_phase_change(project_id, "optimize", "正在进行全局一致性检查...")

        all_docs_content = "\n\n".join([
            f"## {doc.title}\n{_cap(doc.content, 3000)}"
            for doc in docs
        ])

        messages = [
            {"role": "system", "content": GLOBAL_CONSISTENCY_SYSTEM_PROMPT},
            {"role": "user", "content": get_global_consistency_prompt(all_docs_content, requirement)}
        ]

        response = await call_ai(leader_config, messages, project_id=project_id, role="Leader")

        inconsistencies = []
        if response:
            try:
                json_match = re.search(r'\{[^{}]*"inconsistencies"\s*:\s*\[.*?\]\s*\}', response, re.DOTALL)
                if json_match:
                    result = json.loads(json_match.group())
                    inconsistencies = result.get("inconsistencies", [])
            except (json.JSONDecodeError, ValueError):
                pass

        if not inconsistencies:
            await broadcast_phase_change(project_id, "optimize", "全局一致性检查通过，无矛盾")
            project.status = "generated"
            db.commit()
            await broadcast_state_change(project_id, None, "generated")
            return

        await broadcast_phase_change(project_id, "optimize",
                                     f"发现 {len(inconsistencies)} 处不一致，正在修正...")

        # 逐个修正
        for issue in inconsistencies:
            affected_doc_names = issue.get("docs", [])
            suggestion = issue.get("suggestion", "")

            for doc_name in affected_doc_names:
                doc = next((d for d in docs if d.title == doc_name or d.doc_type == doc_name), None)
                if not doc:
                    continue

                fix_messages = [
                    {"role": "system", "content": "你是项目Leader，全局一致性检查发现文档间存在矛盾。请根据修正建议更新文档。输出修正后的完整文档。"},
                    {"role": "user", "content": f"当前文档（{doc.title}）：\n{doc.content}\n\n不一致问题：{issue.get('issue', '')}\n\n修正建议：{suggestion}\n\n请修正："}
                ]
                fixed = await call_ai(leader_config, fix_messages, project_id=project_id, role="Leader")
                if fixed:
                    doc.content = fixed
                    doc.version += 1
                    await broadcast_document_generated(project_id, {
                        "id": doc.id,
                        "doc_type": doc.doc_type,
                        "title": doc.title,
                        "content": fixed,
                        "version": doc.version,
                        "status": doc.status,
                        "project_id": project_id
                    })

        db.commit()
        await broadcast_phase_change(project_id, "optimize", "全局一致性修正完成")

        # 恢复状态
        project.status = "generated"
        db.commit()
        await broadcast_state_change(project_id, None, "generated")
    finally:
        db.close()
