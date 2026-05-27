"""
獬豸 - 讨论模块：群聊讨论、问题提取、子单元创建、共识检查
"""

from typing import List, Dict
import json
import re

from database import SessionLocal
from models import Project, AIProviderConfig, DiscussionUnit, DiscussionLog
from api.websocket import (
    broadcast_phase_change, broadcast_state_change,
    broadcast_agent_thinking, broadcast_unit_created
)
from prompts import (
    get_discussion_system_prompt, get_discussion_user_prompt,
    CONSENSUS_SYSTEM_PROMPT, get_consensus_user_prompt,
    EXTRACT_QUESTIONS_SYSTEM_PROMPT, get_extract_questions_user_prompt,
    LEADER_UNIT_SUMMARY_SYSTEM_PROMPT
)
from .helpers import (
    _cap, get_ai_provider, call_ai, stream_ai,
    record_token_usage, save_discussion_log
)


async def discussion_round_with_user(project_id: str, unit_id: str, ai_providers: List[Dict]) -> List[Dict]:
    """讨论轮次（Leader 主持式）：
    - 从 DB 加载该单元所有历史消息作为上下文
    - Leader 第 1 轮提出方案，第 2 轮起综合讨论
    - 讨论者针对 Leader 和彼此的观点回应
    """
    db = SessionLocal()
    try:
        unit = db.query(DiscussionUnit).filter(DiscussionUnit.id == unit_id).first()
        if not unit:
            return []

        project = db.query(Project).filter(Project.id == project_id).first()
        if not project or project.status == "paused":
            return []

        await broadcast_phase_change(project_id, "discuss", f"正在讨论：{unit.title}")

        leader = [p for p in ai_providers if p["role_name"] == "Leader"]
        discussants = [p for p in ai_providers if p["role_name"] != "Leader"]
        ordered_providers = leader + discussants

        # 获取上下文：需求描述 + 父单元结论
        context = project.expanded_context or project.global_context if project else ""
        if unit.parent_id:
            parent_unit = db.query(DiscussionUnit).filter(DiscussionUnit.id == unit.parent_id).first()
            if parent_unit and parent_unit.content:
                context += f"\n\n【整体架构讨论结论】\n{_cap(parent_unit.content, 3000)}"

        # ★ 从 DB 加载该单元所有历史消息（跨轮次累积上下文）
        existing_logs = db.query(DiscussionLog).filter(
            DiscussionLog.unit_id == unit_id
        ).order_by(DiscussionLog.created_at).all()

        history_text = ""
        if existing_logs:
            history_text = "\n\n".join([
                f"【{log.role_name}】:\n{_cap(log.content)}"
                for log in existing_logs
            ])

        # 判断是否是第一轮（历史中 Leader 没发过言 = 第一轮）
        leader_spoke_before = any(log.role_name == "Leader" for log in existing_logs)

        messages = []
        for i, provider_config in enumerate(ordered_providers):
            db.refresh(project)
            if project.status == "paused":
                print(f"[{project_id}] 项目已暂停，停止讨论")
                return messages

            role_name = provider_config["role_name"]
            print(f"[{project_id}] {role_name} 正在发言...")

            await broadcast_agent_thinking(project_id, role_name, provider_config["provider_name"])

            # 构建提示词
            if role_name == "Leader":
                if not leader_spoke_before and not messages:
                    # 第一轮：Leader 提出方案
                    system_prompt = get_discussion_system_prompt("Leader", is_synthesis=False)
                    user_prompt = f"""作为项目Leader，请为以下讨论主题提出你的观点和框架：

讨论主题：{unit.title}

{unit.content}

项目上下文：{_cap(context, 3000)}

请从架构设计角度提出你的初步观点，为后续讨论定下基调。"""
                else:
                    # 第 2 轮起：Leader 综合上轮讨论
                    system_prompt = get_discussion_system_prompt("Leader", is_synthesis=True)
                    # 本轮内讨论者的发言（如果 Leader 不是第一个说话的情况）
                    current_round_text = "\n\n".join([f"【{m['role']}】:\n{_cap(m['content'])}" for m in messages]) if messages else ""
                    all_discussion = history_text
                    if current_round_text:
                        all_discussion += f"\n\n--- 本轮发言 ---\n{current_round_text}"

                    user_prompt = f"""讨论主题：{unit.title}

之前的讨论内容：
{all_discussion}

请综合以上讨论，提炼共识点和分歧点，推进讨论。"""
            else:
                # 讨论者：看到所有历史 + 本轮 Leader 和其他人的发言
                system_prompt = get_discussion_system_prompt(role_name)
                current_round_text = "\n\n".join([f"【{m['role']}】:\n{_cap(m['content'])}" for m in messages]) if messages else ""
                all_discussion = history_text
                if current_round_text:
                    all_discussion += f"\n\n--- 本轮发言 ---\n{current_round_text}"

                user_prompt = get_discussion_user_prompt(unit.title, unit.content, context)
                if all_discussion:
                    user_prompt += f"\n\n之前的讨论内容：\n{all_discussion}"
                user_prompt += "\n\n请针对前面的讨论内容发表你的看法，回应Leader和其他人的观点。"

            ai_messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ]

            response = await stream_ai(project_id, provider_config, ai_messages,
                                       role=role_name, unit_id=unit_id)

            if not response:
                print(f"[{project_id}] {role_name} 发言被跳过")
                continue

            provider = get_ai_provider(provider_config)
            token_usage = provider.calculate_tokens(ai_messages, response)

            save_discussion_log(db, unit_id, provider_config.get("id", ""),
                               role_name, response,
                               token_usage.prompt_tokens, token_usage.completion_tokens)
            db.commit()

            record_token_usage(project_id, provider_config.get("id", ""),
                              provider_config["provider_name"],
                              token_usage.prompt_tokens, token_usage.completion_tokens, "discuss")

            messages.append({
                "role": role_name,
                "content": response,
                "provider_name": provider_config["provider_name"]
            })

        db.commit()
        await broadcast_phase_change(project_id, "discuss", "本轮讨论完成")

        return messages
    finally:
        db.close()


async def extract_questions(project_id: str, unit_id: str, ai_providers: List[Dict], discussion_messages: List[Dict]) -> List[str]:
    """从讨论内容中提取待解决的关键技术问题"""
    leader_config = ai_providers[0]

    discussion_summary = "\n\n".join([
        f"【{msg['role']}】:\n{_cap(msg['content'])}"
        for msg in discussion_messages
    ])

    messages = [
        {"role": "system", "content": EXTRACT_QUESTIONS_SYSTEM_PROMPT},
        {"role": "user", "content": get_extract_questions_user_prompt(discussion_summary)}
    ]

    response = await call_ai(leader_config, messages, project_id=project_id, role="Leader")

    if not response:
        return []

    questions = []
    for q in response.split("\n"):
        q = q.strip()
        if not q or q.startswith("#") or q.startswith("System:") or q.startswith("User:"):
            continue
        if q and q[0].isdigit() and q[1] in ['.', '、', ')']:
            q = q[2:].strip()
        if q and (q.endswith('?') or q.endswith('？') or len(q) > 10):
            questions.append(q)

    return questions[:5]


async def create_sub_units(project_id: str, parent_id: str, questions: List[str]) -> List[str]:
    """创建子讨论单元"""
    db = SessionLocal()
    try:
        # 获取父单元的内容作为上下文
        parent_unit = db.query(DiscussionUnit).filter(DiscussionUnit.id == parent_id).first()
        parent_content = parent_unit.content if parent_unit else ""

        # 获取项目需求上下文
        project = db.query(Project).filter(Project.id == project_id).first()
        project_context = project.expanded_context or project.global_context if project else ""

        max_order = db.query(DiscussionUnit).filter(
            DiscussionUnit.project_id == project_id
        ).count()

        unit_ids = []
        for i, question in enumerate(questions[:5]):
            # 为每个子单元创建有意义的内容
            content = f"讨论主题：{question}\n\n"
            if parent_content:
                content += f"背景信息：{parent_content[:300]}\n\n"
            if project_context:
                content += f"项目需求：{project_context[:300]}"

            unit = DiscussionUnit(
                project_id=project_id,
                parent_id=parent_id,
                title=question,
                content=content,
                status="pending",
                order_index=max_order + i
            )
            db.add(unit)
            db.commit()
            db.refresh(unit)
            unit_ids.append(unit.id)

            await broadcast_unit_created(project_id, {
                "id": unit.id,
                "title": unit.title,
                "status": unit.status
            })

        return unit_ids
    finally:
        db.close()


async def check_consensus(project_id: str, unit_id: str, ai_providers: List[Dict]) -> bool:
    """共识检查：由Leader判断各AI角色的观点是否趋于一致"""
    db = SessionLocal()
    try:
        leader_config = ai_providers[0]
        unit = db.query(DiscussionUnit).filter(DiscussionUnit.id == unit_id).first()
        if not unit:
            return False

        logs = db.query(DiscussionLog).filter(DiscussionLog.unit_id == unit_id).all()

        discussion_summary = "\n\n".join([
            f"【{log.role_name}】:\n{_cap(log.content)}"
            for log in logs
        ])

        messages = [
            {"role": "system", "content": CONSENSUS_SYSTEM_PROMPT},
            {"role": "user", "content": get_consensus_user_prompt(unit.title, discussion_summary)}
        ]

        response = await call_ai(leader_config, messages, project_id=project_id, role="Leader")

        if not response:
            return False

        is_consensus = False
        try:
            json_match = re.search(r'\{[^{}]*"consensus"\s*:\s*(true|false)[^{}]*\}', response, re.IGNORECASE)
            if json_match:
                result = json.loads(json_match.group())
                is_consensus = bool(result.get("consensus", False))
            else:
                is_consensus = "共识" in response and "分歧" not in response
        except (json.JSONDecodeError, ValueError):
            is_consensus = "共识" in response and "分歧" not in response

        if is_consensus:
            unit.status = "locked"
            unit.content = response
            db.commit()
            await broadcast_state_change(project_id, unit_id, "locked")

        return is_consensus
    finally:
        db.close()


async def leader_unit_summary(project_id: str, unit_id: str, ai_providers: List[Dict]) -> str:
    """单个子单元讨论结束后，Leader 输出该单元的结论总结"""
    db = SessionLocal()
    try:
        leader_config = ai_providers[0]
        unit = db.query(DiscussionUnit).filter(DiscussionUnit.id == unit_id).first()
        if not unit:
            return ""

        logs = db.query(DiscussionLog).filter(
            DiscussionLog.unit_id == unit_id
        ).order_by(DiscussionLog.created_at).all()

        discussion_text = "\n\n".join([
            f"【{log.role_name}】:\n{_cap(log.content)}"
            for log in logs
        ])

        messages = [
            {"role": "system", "content": LEADER_UNIT_SUMMARY_SYSTEM_PROMPT},
            {"role": "user", "content": f"讨论主题：{unit.title}\n\n讨论记录：\n{discussion_text}\n\n请输出该单元的最终结论："}
        ]

        summary = await stream_ai(project_id, leader_config, messages, role="Leader", unit_id=unit_id)
        if summary:
            # 保存总结到单元 content 和日志
            unit.content = summary
            save_discussion_log(db, unit_id, leader_config.get("id", ""), "Leader", summary)
            db.commit()

        return summary or ""
    finally:
        db.close()


async def run_single_unit_discussion(project_id: str, unit_id: str):
    """独立运行单个单元的完整讨论流程（可用于继续或重新开始）"""
    db = SessionLocal()
    try:
        project = db.query(Project).filter(Project.id == project_id).first()
        if not project:
            return

        unit = db.query(DiscussionUnit).filter(DiscussionUnit.id == unit_id).first()
        if not unit:
            return

        providers = db.query(AIProviderConfig).filter(
            AIProviderConfig.project_id == project_id,
            AIProviderConfig.is_active == True
        ).all()
        if not providers:
            return

        provider_list = [
            {"id": p.id, "provider_type": p.provider_type, "provider_name": p.provider_name,
             "config": p.config, "role_name": p.role_name}
            for p in providers
        ]

        # 计算已完成的轮次（Leader 发言次数）
        existing_leader_count = db.query(DiscussionLog).filter(
            DiscussionLog.unit_id == unit_id,
            DiscussionLog.role_name == "Leader"
        ).count()
        remaining_rounds = max(1, 5 - existing_leader_count)

        unit.status = "discussing"
        db.commit()
        await broadcast_state_change(project_id, unit_id, "discussing")

        # 讨论循环
        for sub_round in range(remaining_rounds):
            await discussion_round_with_user(project_id, unit_id, provider_list)
            is_consensus = await check_consensus(project_id, unit_id, provider_list)
            if is_consensus:
                break

        # Leader 单元总结
        await leader_unit_summary(project_id, unit_id, provider_list)

        # 标记完成
        db.refresh(unit)
        if unit.status != "locked":
            unit.status = "locked"
            db.commit()
            await broadcast_state_change(project_id, unit_id, "locked")

    except Exception as e:
        print(f"[{project_id}] 单元讨论执行错误: {e}")
        import traceback
        traceback.print_exc()
    finally:
        db.close()


async def restart_unit_discussion(project_id: str, unit_id: str):
    """重新开始某个单元的讨论（清除历史日志后重跑）"""
    db = SessionLocal()
    try:
        # 清除该单元的所有讨论日志
        db.query(DiscussionLog).filter(DiscussionLog.unit_id == unit_id).delete()
        unit = db.query(DiscussionUnit).filter(DiscussionUnit.id == unit_id).first()
        if unit:
            unit.status = "discussing"
            # 保留原始 content（讨论主题），清除之前的结论
            if "【结论】" in (unit.content or ""):
                # 只保留讨论主题部分
                unit.content = unit.content.split("【结论】")[0].strip()
        db.commit()
    finally:
        db.close()

    # 重新运行讨论
    await run_single_unit_discussion(project_id, unit_id)


async def continue_unit_discussion(project_id: str, unit_id: str):
    """继续某个单元的讨论（从断点继续）"""
    await run_single_unit_discussion(project_id, unit_id)
