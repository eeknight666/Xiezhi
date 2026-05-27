"""
獬豸项目 - CLI模式的AI提供商实现
支持: claude code, codex
"""

from typing import List, Dict, AsyncGenerator
import asyncio
import subprocess
import os

from .base import AIProvider, AIProviderFactory

class BaseCLIProvider(AIProvider):
    """CLI提供商基类"""

    def __init__(self, provider_name: str, config: Dict):
        super().__init__(provider_name, config)
        self.cli_command = config.get("cli_command", "")
        self.working_dir = config.get("working_dir", ".")
        self.timeout = config.get("timeout", 60)  # 默认60秒超时

    async def chat(self, messages: List[Dict], stream: bool = False) -> str:
        """通过CLI发送消息"""
        prompt = self._format_messages(messages)

        if stream:
            response = ""
            async for chunk in self.stream_chat(messages):
                response += chunk
            return response

        # 非流式模式 - 在线程池中执行避免阻塞
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(self._execute_cli_sync, prompt),
                timeout=self.timeout
            )
        except asyncio.TimeoutError:
            return f"CLI执行超时 ({self.timeout}秒)"

    def _execute_cli_sync(self, prompt: str) -> str:
        """同步执行CLI命令（在线程池中运行）"""
        cmd = self._get_command_list(prompt)

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=self.timeout - 5,
                cwd=self.working_dir
            )
            return result.stdout.strip() if result.returncode == 0 else f"CLI错误: {result.stderr[:200]}"
        except subprocess.TimeoutExpired:
            return f"CLI执行超时 ({self.timeout}秒)"
        except Exception as e:
            return f"CLI执行异常: {str(e)[:200]}"

    async def stream_chat(self, messages: List[Dict]) -> AsyncGenerator[str, None]:
        """流式CLI输出 - 使用线程池避免阻塞"""
        prompt = self._format_messages(messages)
        cmd = self._get_command_list(prompt)

        # 使用队列在线程和异步之间传递数据
        queue = asyncio.Queue()
        loop = asyncio.get_event_loop()

        def run_subprocess():
            try:
                process = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    cwd=self.working_dir,
                    text=True,
                    encoding='utf-8',
                    errors='replace'
                )

                # 读取输出，带超时
                import time
                start_time = time.time()
                while True:
                    line = process.stdout.readline()
                    if line:
                        loop.call_soon_threadsafe(queue.put_nowait, line)
                        start_time = time.time()  # 重置超时
                    elif process.poll() is not None:
                        break
                    elif time.time() - start_time > 30:  # 30秒无输出则超时
                        process.kill()
                        loop.call_soon_threadsafe(queue.put_nowait, "\n[CLI执行超时]\n")
                        break

                process.wait()
            except Exception as e:
                loop.call_soon_threadsafe(queue.put_nowait, f"CLI错误: {str(e)[:200]}\n")
            finally:
                loop.call_soon_threadsafe(queue.put_nowait, None)  # 结束信号

        # 在线程池中启动子进程
        asyncio.get_event_loop().run_in_executor(None, run_subprocess)

        # 从队列中读取输出，带总超时
        try:
            async with asyncio.timeout(self.timeout):
                while True:
                    chunk = await queue.get()
                    if chunk is None:
                        break
                    yield chunk
        except asyncio.TimeoutError:
            yield f"\n[CLI执行超时 ({self.timeout}秒)]\n"

    def _format_messages(self, messages: List[Dict]) -> str:
        """格式化消息为CLI可接受的格式"""
        parts = []
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role == "system":
                parts.append(f"System: {content}")
            elif role == "user":
                parts.append(f"User: {content}")
            elif role == "assistant":
                parts.append(f"Assistant: {content}")
        return "\n\n".join(parts)

    def _get_command_list(self, prompt: str) -> List[str]:
        """获取CLI命令列表"""
        raise NotImplementedError

@AIProviderFactory.register("cli", "claude-code")
class ClaudeCodeProvider(BaseCLIProvider):
    """Claude Code CLI提供商"""

    def __init__(self, provider_name: str, config: Dict):
        config.setdefault("cli_command", "claude")
        super().__init__(provider_name, config)

    def _get_command_list(self, prompt: str) -> List[str]:
        return ["claude", "-p", prompt, "--output-format", "text"]

    @staticmethod
    def is_available() -> bool:
        try:
            result = subprocess.run(
                ["claude", "--version"],
                capture_output=True,
                timeout=10
            )
            return result.returncode == 0
        except Exception:
            return False

@AIProviderFactory.register("cli", "codex")
class CodexProvider(BaseCLIProvider):
    """OpenAI Codex CLI提供商 (使用openai CLI)"""

    def __init__(self, provider_name: str, config: Dict):
        # 尝试多个可能的CLI命令
        possible_commands = ["openai", "openai-cli", "codex"]
        cli_command = config.get("cli_command")

        if not cli_command:
            # 自动检测可用的CLI命令
            for cmd in possible_commands:
                if self._test_command(cmd):
                    cli_command = cmd
                    break
            else:
                cli_command = "openai"  # 默认使用openai

        config["cli_command"] = cli_command
        super().__init__(provider_name, config)

    def _test_command(self, cmd: str) -> bool:
        """测试命令是否可用"""
        try:
            result = subprocess.run(
                [cmd, "--help"],
                capture_output=True,
                timeout=5,
                text=True
            )
            return result.returncode == 0
        except Exception:
            return False

    def _get_command_list(self, prompt: str) -> List[str]:
        # 根据不同的CLI工具使用不同的命令格式
        cli_cmd = self.config.get("cli_command", "openai")

        if cli_cmd == "openai":
            # 使用OpenAI官方CLI
            return ["openai", "api", "completions.create",
                   "-m", "gpt-3.5-turbo-instruct",
                   "-p", prompt,
                   "--max-tokens", "1000"]
        elif cli_cmd == "codex":
            # 原始codex命令
            return ["codex", "--quiet", prompt]
        else:
            # 通用格式
            return [cli_cmd, prompt]

    @staticmethod
    def is_available() -> bool:
        # 检查多个可能的CLI工具
        possible_commands = ["openai", "openai-cli", "codex"]

        for cmd in possible_commands:
            try:
                result = subprocess.run(
                    [cmd, "--help"],
                    capture_output=True,
                    timeout=10,
                    text=True
                )
                if result.returncode == 0:
                    return True
            except Exception:
                continue

        return False
