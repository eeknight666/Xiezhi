"""
獬豸 - 需求扩展模块：多轮Q&A对话 + 生成需求描述
"""

from typing import List, Dict, Optional

from database import SessionLocal
from models import Project, DiscussionUnit
from api.websocket import (
    broadcast_phase_change, broadcast_state_change, broadcast_unit_created
)
from prompts import (
    QA_SYSTEM_PROMPT, FOLLOW_UP_PROMPT,
    REQUIREMENT_DESC_SYSTEM_PROMPT, REQUIREMENT_DESC_USER_PROMPT,
    DOC_REVIEW_SYSTEM_PROMPT
)
from .helpers import (
    _cap, get_ai_provider, stream_ai, record_token_usage,
    save_discussion_log, _wait_for_signal
)


async def requirement_expander(project_id: str, ai_providers: List[Dict]) -> Optional[str]:
    """阶段1-需求扩展：多轮Q&A对话 + 生成需求描述

    流程：
    1. Leader提问（Round 1）
    2. 用户回答（或点击"进入下一阶段"跳过）
    3. Leader追问，最多5轮
    4. 生成需求描述
    5. 用户审阅需求描述（可提前跳过）
    """
    db = SessionLocal()
    try:
        project = db.query(Project).filter(Project.id == project_id).first()
        if not project:
            return None

        leader_config = ai_providers[0] if ai_providers else None
        if not leader_config:
            return None

        provider = get_ai_provider(leader_config)
        max_qa_rounds = 5
        max_doc_rounds = 5

        # 创建需求扩展的讨论单元，用于持久化Q&A消息
        qa_unit = DiscussionUnit(
            project_id=project_id,
            title="需求扩展",
            content="",
            status="discussing",
            order_index=0
        )
        db.add(qa_unit)
        db.commit()
        db.refresh(qa_unit)

        await broadcast_unit_created(project_id, {
            "id": qa_unit.id,
            "title": qa_unit.title,
            "status": qa_unit.status
        })

        # ====== 阶段A：需求澄清 Q&A ======
        conversation_history = [
            {"role": "system", "content": QA_SYSTEM_PROMPT},
            {"role": "user", "content": f"用户需求：{project.global_context}\n\n请分析需求并提出需要我确认的问题。"}
        ]

        # Round 1：Leader提问
        await broadcast_phase_change(project_id, "expand", "Leader正在分析需求...")
        current_response = await stream_ai(project_id, leader_config, conversation_history, role="Leader", unit_id=qa_unit.id)

        if not current_response:
            # 用户跳过失败的 AI 调用，需求扩展无法继续
            print(f"[{project_id}] 需求扩展首轮提问被跳过，终止扩展")
            qa_unit.status = "locked"
            project.status = "error"
            db.commit()
            return None

        token_usage = provider.calculate_tokens(conversation_history, current_response)
        record_token_usage(project_id, leader_config.get("id", ""), leader_config["provider_name"],
                          token_usage.prompt_tokens, token_usage.completion_tokens, "expand")

        # 保存Leader消息到数据库
        save_discussion_log(db, qa_unit.id, leader_config.get("id", ""), "Leader",
                           current_response, token_usage.prompt_tokens, token_usage.completion_tokens)
        db.commit()

        conversation_history.append({"role": "assistant", "content": current_response})

        # 多轮Q&A循环
        skip_all_expand = False  # 用户点"进入下一阶段"时跳过后续所有扩展子阶段
        for qa_round in range(max_qa_rounds):
            await broadcast_phase_change(project_id, "expand_feedback",
                                         f"请回答Leader的问题（第{qa_round + 1}轮，共{max_qa_rounds}轮）")
            signal = await _wait_for_signal(project_id)

            # 用户点击"进入下一阶段"，跳过 Q&A + 后续 doc review
            if signal.get("type") == "resume":
                skip_all_expand = True
                break

            user_answer = signal.get("content", "")
            if not user_answer or not user_answer.strip():
                break

            # 保存用户消息到数据库
            save_discussion_log(db, qa_unit.id, "", "User", user_answer)
            db.commit()

            conversation_history.append({"role": "user", "content": user_answer})

            # Leader追问
            await broadcast_phase_change(project_id, "expand",
                                         f"Leader正在评估并追问（第{qa_round + 2}轮）...")

            follow_up_messages = [
                conversation_history[0],
                *conversation_history[1:],
                {"role": "user", "content": FOLLOW_UP_PROMPT}
            ]

            eval_response = await stream_ai(project_id, leader_config, follow_up_messages, role="Leader", unit_id=qa_unit.id)

            if not eval_response:
                # 用户跳过本次追问，结束 Q&A 进入下一阶段
                print(f"[{project_id}] Q&A 第{qa_round + 2}轮 Leader 调用被跳过，结束 Q&A")
                break

            token_usage = provider.calculate_tokens(follow_up_messages, eval_response)
            record_token_usage(project_id, leader_config.get("id", ""), leader_config["provider_name"],
                              token_usage.prompt_tokens, token_usage.completion_tokens, "expand")

            # 保存Leader追问到数据库
            save_discussion_log(db, qa_unit.id, leader_config.get("id", ""), "Leader",
                               eval_response, token_usage.prompt_tokens, token_usage.completion_tokens)
            db.commit()

            conversation_history.append({"role": "assistant", "content": eval_response})

            if "需求已经明确" in eval_response or "需求明确" in eval_response:
                break

            if qa_round < max_qa_rounds - 1:
                await broadcast_phase_change(project_id, "expand_feedback",
                                             f"Leader还有问题需要确认（第{qa_round + 2}轮）")

        # ====== 阶段B：生成需求描述 ======
        await broadcast_phase_change(project_id, "expand", "Leader正在根据对话生成需求描述...")

        doc_prompt = [
            {"role": "system", "content": REQUIREMENT_DESC_SYSTEM_PROMPT},
            *conversation_history[1:],
            {"role": "user", "content": REQUIREMENT_DESC_USER_PROMPT}
        ]

        current_response = await stream_ai(project_id, leader_config, doc_prompt, role="Leader", unit_id=qa_unit.id)

        if not current_response:
            # 用户跳过生成需求描述：保留 Q&A 中已经达成的对话作为最终需求
            print(f"[{project_id}] 需求描述生成被跳过，使用 Q&A 末次回答作为需求")
            current_response = next(
                (m["content"] for m in reversed(conversation_history) if m["role"] == "assistant"),
                project.global_context
            )
            project.expanded_context = current_response
            qa_unit.content = current_response
            qa_unit.status = "locked"
            project.status = "expanded"
            db.commit()
            await broadcast_state_change(project_id, qa_unit.id, "locked")
            return "expanded"

        token_usage = provider.calculate_tokens(doc_prompt, current_response)
        record_token_usage(project_id, leader_config.get("id", ""), leader_config["provider_name"],
                          token_usage.prompt_tokens, token_usage.completion_tokens, "expand")

        # 保存需求描述到数据库
        save_discussion_log(db, qa_unit.id, leader_config.get("id", ""), "Leader",
                           current_response, token_usage.prompt_tokens, token_usage.completion_tokens)
        db.commit()

        # ====== 阶段C：用户审阅需求描述（skip_all_expand 时跳过）======
        if not skip_all_expand:
            doc_conversation = [
                {"role": "system", "content": DOC_REVIEW_SYSTEM_PROMPT},
                {"role": "assistant", "content": current_response}
            ]

            for doc_round in range(max_doc_rounds):
                await broadcast_phase_change(project_id, "expand_feedback",
                                             f"请审阅需求描述，提出修改建议或确认通过（第{doc_round + 1}轮）")
                signal = await _wait_for_signal(project_id)

                if signal.get("type") == "resume":
                    break

                user_review = signal.get("content", "")
                if not user_review or not user_review.strip():
                    break

                # 保存用户审阅反馈
                save_discussion_log(db, qa_unit.id, "", "User", user_review)
                db.commit()

                doc_conversation.append({"role": "user", "content": user_review})

                await broadcast_phase_change(project_id, "expand",
                                             f"Leader正在根据反馈修改需求描述（第{doc_round + 2}轮）...")
                current_response = await stream_ai(project_id, leader_config, doc_conversation, role="Leader", unit_id=qa_unit.id)

                if not current_response:
                    current_response = next(
                        (m["content"] for m in reversed(doc_conversation) if m["role"] == "assistant"),
                        project.global_context
                    )
                    break

                token_usage = provider.calculate_tokens(doc_conversation, current_response)
                record_token_usage(project_id, leader_config.get("id", ""), leader_config["provider_name"],
                                  token_usage.prompt_tokens, token_usage.completion_tokens, "expand")

                save_discussion_log(db, qa_unit.id, leader_config.get("id", ""), "Leader",
                                   current_response, token_usage.prompt_tokens, token_usage.completion_tokens)
                db.commit()

                doc_conversation.append({"role": "assistant", "content": current_response})

        # 保存最终需求描述到项目
        project.expanded_context = current_response
        qa_unit.content = current_response
        qa_unit.status = "locked"
        project.status = "expanded"
        db.commit()

        # 广播单元状态变更，让前端显示 ✅
        await broadcast_state_change(project_id, qa_unit.id, "locked")

        return "expanded"
    finally:
        db.close()
