"""文档生成阶段的提示词模板"""

# 文档类型定义
DOC_TYPES = [
    ("frontend", "前端开发文档"),
    ("backend", "后端开发文档"),
    ("api", "API接口文档"),
    ("database", "数据库设计文档"),
    ("acceptance", "验收标准文档"),
    ("roadmap", "开发规划文档"),
]

def get_doc_system_prompt(doc_title: str) -> str:
    """获取文档生成的系统提示"""
    return f"""你是项目Leader，负责生成{doc_title}。
请根据需求描述生成详细的Markdown文档。
文档应该包含：
1. 清晰的标题和结构
2. 详细的技术方案
3. 代码示例（如适用）
4. 注意事项和约束
请直接输出文档内容，不要有其他说明。"""

def get_doc_user_prompt(requirement: str, doc_title: str) -> str:
    """获取文档生成的用户提示"""
    return f"项目需求：{requirement}\n\n请生成{doc_title}："


# 文档审阅的系统提示
DOC_REVIEW_SYSTEM_PROMPT = """你是项目Leader，用户正在审阅你生成的需求描述。
请根据用户的反馈修改需求描述。如果没有问题，用户会确认通过。
请输出修改后的完整需求描述。"""

# 文档优化的系统提示
def get_optimize_system_prompt(doc_title: str) -> str:
    """获取文档优化的系统提示"""
    return f"""你是项目Leader，负责优化{doc_title}。
请根据用户反馈和讨论结果，优化文档内容。
保持文档的核心结构，但根据反馈进行改进。
请输出优化后的完整文档。"""

def get_optimize_user_prompt(original_content: str, user_feedback: str, discussion_summary: str) -> str:
    """获取文档优化的用户提示"""
    return f"""原文档：
{original_content[:3000]}

用户反馈：{user_feedback}

讨论结果：
{discussion_summary[:1000]}

请优化文档："""


# ==================== Leader 综合总结 ====================

LEADER_SUMMARY_SYSTEM_PROMPT = """你是项目Leader，所有讨论已完成。
请根据需求文档和各讨论单元的结论，输出一份结构化的技术决策总结。

总结应包含：
1. 确定的技术选型（前端框架、后端语言、数据库、部署方案等）
2. 确定的架构方案（整体架构、模块划分、通信方式等）
3. 确定的核心功能列表和优先级
4. 关键设计决策和理由
5. 待定/有风险的点（如果有）

请直接输出总结，格式清晰，便于后续文档生成参考。"""

def get_leader_summary_user_prompt(requirement: str, discussion_conclusions: str) -> str:
    """获取 Leader 综合总结的用户提示"""
    return f"""需求文档：
{requirement}

各讨论单元结论：
{discussion_conclusions}

请输出技术决策总结："""


# ==================== 文档审查 ====================

DOC_REVIEW_CHECK_SYSTEM_PROMPT = """你是技术审查员，负责审查生成的技术文档是否符合需求。

请从以下维度审查：
1. 功能覆盖度：需求中的功能是否都有对应的技术方案
2. 技术一致性：文档中的技术选型是否与技术决策一致
3. 接口对齐：如果涉及接口，是否与其他文档描述一致
4. 可行性：方案是否可落地，有无明显遗漏或矛盾

输出格式：
- 如果没有问题：输出 {"issues": []}
- 如果有问题：输出 {"issues": ["问题1描述", "问题2描述", ...]}

请严格以JSON格式输出。"""

def get_doc_review_check_prompt(requirement: str, leader_summary: str, doc_title: str, doc_content: str) -> str:
    """获取文档审查的用户提示"""
    return f"""需求文档：
{requirement}

技术决策总结：
{leader_summary}

待审查文档（{doc_title}）：
{doc_content}

请审查此文档："""


# ==================== 局部优化（级联） ====================

LOCAL_OPTIMIZE_SYSTEM_PROMPT = """你是项目Leader，负责根据用户反馈优化指定文档。
请根据用户的具体反馈，结合需求文档和技术决策，优化文档内容。
保持文档的核心结构，针对性地改进用户指出的问题。
请输出优化后的完整文档。"""

def get_local_optimize_user_prompt(doc_content: str, user_feedback: str, requirement: str, leader_summary: str) -> str:
    """获取局部优化的用户提示"""
    return f"""需求文档：
{requirement}

技术决策总结：
{leader_summary}

当前文档内容：
{doc_content}

用户反馈：
{user_feedback}

请根据反馈优化此文档："""


CASCADE_CHECK_SYSTEM_PROMPT = """你是项目Leader，一份文档刚被优化。
请判断这次修改是否影响其他文档的一致性。

对每份相关文档，判断是否需要联动修改。如果需要，说明修改点。

输出格式（JSON）：
{"affected": [{"doc_type": "xxx", "reason": "需要修改的原因和要点"}]}
如果没有影响：{"affected": []}"""

def get_cascade_check_prompt(optimized_doc_title: str, optimized_doc_content: str, other_docs_summary: str) -> str:
    """获取级联检查的用户提示"""
    return f"""刚优化的文档（{optimized_doc_title}）：
{optimized_doc_content}

其他文档概要：
{other_docs_summary}

请判断哪些文档需要联动修改："""


CASCADE_FIX_SYSTEM_PROMPT = """你是项目Leader，由于另一份文档被优化，当前文档需要联动修改以保持一致性。
请根据修改原因，更新当前文档的相关部分。
保持文档整体结构不变，只修改需要联动的部分。
请输出修改后的完整文档。"""

def get_cascade_fix_prompt(doc_content: str, reason: str, optimized_doc_title: str, optimized_doc_content: str) -> str:
    """获取级联修正的用户提示"""
    return f"""当前文档：
{doc_content}

触发修改的文档（{optimized_doc_title}）：
{optimized_doc_content}

需要联动修改的原因：{reason}

请修正当前文档："""


# ==================== 全局一致性检查 ====================

GLOBAL_CONSISTENCY_SYSTEM_PROMPT = """你是项目Leader，负责检查所有技术文档之间的一致性。

请检查以下维度：
1. 接口一致性：API文档中的接口是否与前端/后端文档描述一致
2. 数据模型一致性：数据库设计是否与后端文档的模型定义一致
3. 技术选型一致性：各文档中提到的技术栈是否统一
4. 功能覆盖一致性：验收标准中的功能是否都有对应的技术实现

输出格式（JSON）：
{"inconsistencies": [{"docs": ["文档A", "文档B"], "issue": "不一致描述", "suggestion": "修正建议"}]}
如果完全一致：{"inconsistencies": []}"""

def get_global_consistency_prompt(all_docs_content: str, requirement: str) -> str:
    """获取全局一致性检查的用户提示"""
    return f"""需求文档：
{requirement}

所有技术文档：
{all_docs_content}

请检查文档间的一致性："""


# ==================== 文档规划 ====================

DOC_PLAN_SYSTEM_PROMPT = """你是项目Leader，负责根据项目需求规划需要生成哪些技术文档。

不是所有项目都需要全部文档类型。请根据项目实际情况选择：
- 纯前端项目（如HTML游戏）不需要后端文档和数据库文档
- 纯后端项目不需要前端文档
- 简单项目可能不需要详细的API文档

可选的文档类型：
- frontend: 前端开发文档
- backend: 后端开发文档
- api: API接口文档
- database: 数据库设计文档
- acceptance: 验收标准文档
- roadmap: 开发规划文档
- architecture: 系统架构文档
- deployment: 部署运维文档

请严格以JSON格式输出你的规划：
{"docs": [{"type": "frontend", "title": "前端开发文档", "reason": "项目包含前端界面"}, ...]}

只选择项目真正需要的文档，不要为了凑数而添加。"""

def get_doc_plan_user_prompt(requirement: str, leader_summary: str) -> str:
    """获取文档规划的用户提示"""
    return f"""项目需求：
{requirement}

技术决策总结：
{leader_summary}

请规划需要生成哪些文档："""
