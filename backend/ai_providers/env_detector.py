"""
獬豸项目 - 环境检测器
检测CLI工具是否可用
"""

import shutil
import subprocess
from typing import Dict, List
from dataclasses import dataclass

@dataclass
class CLIStatus:
    """CLI工具状态"""
    name: str
    available: bool
    version: str = ""
    path: str = ""

class CLIEnvironmentDetector:
    """CLI环境检测器"""

    @staticmethod
    def detect_claude_code() -> CLIStatus:
        """检测Claude Code是否可用"""
        path = shutil.which("claude")
        if path:
            try:
                result = subprocess.run(
                    ["claude", "--version"],
                    capture_output=True,
                    text=True,
                    timeout=5
                )
                version = result.stdout.strip() if result.returncode == 0 else "unknown"
                return CLIStatus("claude-code", True, version, path)
            except Exception:
                return CLIStatus("claude-code", True, "unknown", path)
        return CLIStatus("claude-code", False)

    @staticmethod
    def detect_codex() -> CLIStatus:
        """检测Codex是否可用"""
        path = shutil.which("codex")
        if path:
            try:
                result = subprocess.run(
                    ["codex", "--version"],
                    capture_output=True,
                    text=True,
                    timeout=5
                )
                version = result.stdout.strip() if result.returncode == 0 else "unknown"
                return CLIStatus("codex", True, version, path)
            except Exception:
                return CLIStatus("codex", True, "unknown", path)
        return CLIStatus("codex", False)

    @classmethod
    def detect_all(cls) -> Dict[str, CLIStatus]:
        """检测所有CLI工具"""
        return {
            "claude-code": cls.detect_claude_code(),
            "codex": cls.detect_codex()
        }

    @classmethod
    def get_available_clis(cls) -> List[str]:
        """获取所有可用的CLI工具名称"""
        all_status = cls.detect_all()
        return [name for name, status in all_status.items() if status.available]
