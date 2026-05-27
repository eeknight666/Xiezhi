"""
獬豸项目 - 工作流引擎 (Package)
拆分为 helpers / requirement / discussion / documents / workflow 五个模块
"""

from .helpers import (
    call_ai, stream_ai, get_ai_provider, record_token_usage, save_discussion_log,
    submit_user_input, submit_resume_signal, submit_retry_signal, submit_skip_signal,
    submit_requirement_feedback, trigger_resume, _cap, _wait_for_signal, _drain_stale_signals
)
from .requirement import requirement_expander
from .discussion import (
    discussion_round_with_user, extract_questions, create_sub_units, check_consensus,
    leader_unit_summary, run_single_unit_discussion, restart_unit_discussion, continue_unit_discussion
)
from .documents import (
    generate_initial_documents, review_documents, optimize_documents,
    optimize_single_document, global_consistency_check, leader_summarize
)
from .workflow import run_project_workflow, start_discussion_phase, start_expand_phase
