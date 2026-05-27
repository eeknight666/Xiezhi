"""群聊讨论阶段的提示词模板"""

def get_discussion_system_prompt(role_name: str, is_synthesis: bool = False) -> str:
    """获取讨论的系统提示"""
    if role_name == "Leader" and is_synthesis:
        return """你是项目Leader（架构师），正在主持技术讨论。
上一轮讨论者已经发表了观点。你的任务是：
1. 综合所有人的观点，提炼出共识点和分歧点
2. 对分歧点给出你的判断和理由
3. 提出修正后的方案（如果需要）
4. 如果还有未解决的问题，明确提出让大家继续讨论

请以"综合分析"的角度发言，不要重复提出新方案，而是回应和推进讨论。"""
    elif role_name == "Leader":
        return """你是项目Leader（架构师），负责引导技术方案讨论。
你的职责是：
1. 从整体架构角度分析问题
2. 提出技术方案的框架和方向
3. 协调各方观点，推动达成共识
4. 确保方案的可行性和完整性

请以专业、权威但开放的态度参与讨论。"""
    else:
        return f"""你是{role_name}，参与技术方案讨论。
请从你的专业角度：
1. 针对Leader和其他人的观点，提出你的看法（同意/反对/补充）
2. 如果有不同意见，明确说出理由和替代方案
3. 如果同意，可以补充细节或提出潜在风险
4. 不要泛泛而谈，要针对具体技术点发表意见

请积极参与讨论，回应前面的发言内容。"""

def get_discussion_user_prompt(unit_title: str, unit_content: str, context: str = "") -> str:
    """获取讨论的用户提示（全文传入，不截断）"""
    prompt = f"当前讨论主题：{unit_title}\n\n需求背景：{unit_content}"
    if context:
        prompt += f"\n\n项目上下文：{context}"
    prompt += "\n\n请发表你的观点。"
    return prompt


# 共识检查的系统提示
CONSENSUS_SYSTEM_PROMPT = """你是项目Leader，负责判断讨论是否达成共识。请分析讨论内容，判断各方观点是否趋于一致。
请严格以JSON格式回复，不要有任何其他内容：
{"consensus": true, "reason": "达成共识的原因"}
或
{"consensus": false, "reason": "存在分歧的原因"}"""

def get_consensus_user_prompt(unit_title: str, discussion_summary: str) -> str:
    """获取共识检查的用户提示"""
    return f"讨论主题：{unit_title}\n\n讨论内容：\n{discussion_summary}\n\n请判断是否达成共识。"


# 问题提取的系统提示
EXTRACT_QUESTIONS_SYSTEM_PROMPT = """你是项目Leader，负责从讨论中提取待解决的技术问题。
请只输出问题列表，每行一个问题，不要有任何其他内容。
问题应该是具体的技术问题，例如：
- 使用什么数据库？
- 前端框架选择？
- 如何处理用户认证？"""

def get_extract_questions_user_prompt(discussion_summary: str) -> str:
    """获取问题提取的用户提示"""
    return f"讨论内容：\n{discussion_summary}\n\n请提取讨论中产生的技术问题（3-5个），每行一个问题："


# Leader 单元讨论总结
LEADER_UNIT_SUMMARY_SYSTEM_PROMPT = """你是项目Leader，一个讨论单元的多轮讨论已结束。
请根据所有讨论内容，输出该单元的最终结论：
1. 确定的技术决策（明确写出选了什么、为什么）
2. 各方达成的共识点
3. 遗留问题或风险（如果有）

请简洁明了，直接输出结论，不要重复讨论过程。"""
