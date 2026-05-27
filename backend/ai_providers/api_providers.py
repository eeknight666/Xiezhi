"""
獬豸项目 - API模式的AI提供商实现
支持: deepseek, kimi, qwen, glm, gemini, claude, gpt
"""

from typing import List, Dict, AsyncGenerator
import httpx
import json

from .base import AIProvider, AIProviderFactory

class BaseAPIProvider(AIProvider):
    """API提供商基类"""

    def __init__(self, provider_name: str, config: Dict):
        super().__init__(provider_name, config)
        self.api_key = config.get("api_key", "")
        self.model = config.get("model", "")
        self.base_url = config.get("base_url", "")
        self.max_tokens = config.get("max_tokens", 65536)
        self.temperature = config.get("temperature", 0.7)

    async def chat(self, messages: List[Dict], stream: bool = False) -> str:
        """发送消息并获取回复"""
        if stream:
            response = ""
            async for chunk in self.stream_chat(messages):
                response += chunk
            return response

        async with httpx.AsyncClient() as client:
            headers = self._get_headers()
            payload = self._get_payload(messages, stream=False)

            response = await client.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload,
                timeout=300.0
            )
            response.raise_for_status()
            data = response.json()

            return data["choices"][0]["message"]["content"]

    async def stream_chat(self, messages: List[Dict]) -> AsyncGenerator[str, None]:
        """流式聊天"""
        async with httpx.AsyncClient() as client:
            headers = self._get_headers()
            payload = self._get_payload(messages, stream=True)

            # 调试：打印请求信息（不包含完整API key）
            api_key_preview = self.api_key[:10] + "..." if len(self.api_key) > 10 else self.api_key
            print(f"[DEBUG] API请求: {self.base_url}/chat/completions")
            print(f"[DEBUG] 模型: {self.model}")
            print(f"[DEBUG] API Key: {api_key_preview}")

            async with client.stream(
                "POST",
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload,
                timeout=300.0
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if line.startswith("data: "):
                        line = line[6:]
                        if line.strip() == "[DONE]":
                            break
                        try:
                            data = json.loads(line)
                            choices = data.get("choices", [])
                            if not choices:
                                continue
                            delta = choices[0].get("delta", {})
                            content = delta.get("content", "")
                            if content:
                                yield content
                        except json.JSONDecodeError:
                            continue

    def _get_headers(self) -> Dict:
        """获取请求头"""
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

    def _get_payload(self, messages: List[Dict], stream: bool) -> Dict:
        """获取请求体"""
        return {
            "model": self.model,
            "messages": messages,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "stream": stream
        }

@AIProviderFactory.register("api", "deepseek")
class DeepSeekProvider(BaseAPIProvider):
    """DeepSeek API提供商"""
    def __init__(self, provider_name: str, config: Dict):
        config.setdefault("base_url", "https://api.deepseek.com/v1")
        config.setdefault("model", "deepseek-chat")
        super().__init__(provider_name, config)

@AIProviderFactory.register("api", "kimi")
class KimiProvider(BaseAPIProvider):
    """Kimi (Moonshot AI) API提供商"""
    def __init__(self, provider_name: str, config: Dict):
        config.setdefault("base_url", "https://api.moonshot.cn/v1")
        config.setdefault("model", "kimi-k2.5")
        super().__init__(provider_name, config)
        # Kimi K2.x 模型要求 temperature 必须为 1
        if "kimi-k2" in self.model:
            self.temperature = 1.0

@AIProviderFactory.register("api", "qwen")
class QwenProvider(BaseAPIProvider):
    """通义千问 API提供商"""
    def __init__(self, provider_name: str, config: Dict):
        config.setdefault("base_url", "https://dashscope.aliyuncs.com/compatible-mode/v1")
        config.setdefault("model", "qwen3.5-plus")
        super().__init__(provider_name, config)
        # 非 max 模型限制 max_tokens
        if "max" not in self.model:
            self.max_tokens = min(self.max_tokens, 16384)
        # 验证API key格式
        if self.api_key and not self.api_key.startswith("sk-"):
            print(f"[WARNING] Qwen API key 通常以 'sk-' 开头，当前 key: {self.api_key[:10]}...")

    def _is_thinking_model(self) -> bool:
        """判断是否是支持深度思考的 qwen3 系列模型"""
        return self.model.startswith("qwen3-") or self.model.startswith("qwen3.")

    def _get_payload(self, messages: List[Dict], stream: bool) -> Dict:
        """Qwen3 系列模型在流式模式下启用 enable_thinking"""
        payload = super()._get_payload(messages, stream)
        # 只在流式模式 + qwen3 系列模型时启用深度思考
        if stream and self._is_thinking_model():
            payload["enable_thinking"] = True
        return payload

    async def stream_chat(self, messages: List[Dict]) -> AsyncGenerator[str, None]:
        """重写流式聊天：处理 qwen3 的 reasoning_content + content 双字段"""
        async with httpx.AsyncClient() as client:
            headers = self._get_headers()
            payload = self._get_payload(messages, stream=True)

            api_key_preview = self.api_key[:10] + "..." if len(self.api_key) > 10 else self.api_key
            print(f"[DEBUG] API请求: {self.base_url}/chat/completions")
            print(f"[DEBUG] 模型: {self.model}")
            print(f"[DEBUG] API Key: {api_key_preview}")

            async with client.stream(
                "POST",
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload,
                timeout=300.0
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if line.startswith("data: "):
                        line = line[6:]
                        if line.strip() == "[DONE]":
                            break
                        try:
                            data = json.loads(line)
                            choices = data.get("choices", [])
                            if not choices:
                                continue
                            delta = choices[0].get("delta", {})
                            # qwen3 系列：优先取 content（正式回复），跳过 reasoning_content（思考过程）
                            content = delta.get("content", "")
                            if content:
                                yield content
                        except json.JSONDecodeError:
                            continue

@AIProviderFactory.register("api", "glm")
class GLMProvider(BaseAPIProvider):
    """智谱AI GLM API提供商"""
    def __init__(self, provider_name: str, config: Dict):
        config.setdefault("base_url", "https://open.bigmodel.cn/api/paas/v4")
        config.setdefault("model", "glm-4-flash")
        super().__init__(provider_name, config)

@AIProviderFactory.register("api", "gemini")
class GeminiProvider(BaseAPIProvider):
    """Google Gemini API提供商"""
    def __init__(self, provider_name: str, config: Dict):
        config.setdefault("base_url", "https://generativelanguage.googleapis.com/v1beta/openai")
        config.setdefault("model", "gemini-pro")
        super().__init__(provider_name, config)

@AIProviderFactory.register("api", "claude")
class ClaudeProvider(BaseAPIProvider):
    """Anthropic Claude API提供商"""
    def __init__(self, provider_name: str, config: Dict):
        config.setdefault("base_url", "https://api.anthropic.com")
        config.setdefault("model", "claude-3-sonnet-20240229")
        super().__init__(provider_name, config)

    def _get_headers(self) -> Dict:
        return {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json"
        }

    def _get_payload(self, messages: List[Dict], stream: bool) -> Dict:
        system_msg = ""
        chat_messages = []
        for msg in messages:
            if msg["role"] == "system":
                system_msg = msg["content"]
            else:
                chat_messages.append(msg)

        payload = {
            "model": self.model,
            "messages": chat_messages,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "stream": stream
        }
        if system_msg:
            payload["system"] = system_msg
        return payload

    async def chat(self, messages: List[Dict], stream: bool = False) -> str:
        if stream:
            response = ""
            async for chunk in self.stream_chat(messages):
                response += chunk
            return response

        async with httpx.AsyncClient() as client:
            headers = self._get_headers()
            payload = self._get_payload(messages, stream=False)

            response = await client.post(
                f"{self.base_url}/messages",
                headers=headers,
                json=payload,
                timeout=300.0
            )
            response.raise_for_status()
            data = response.json()

            return data["content"][0]["text"]

    async def stream_chat(self, messages: List[Dict]) -> AsyncGenerator[str, None]:
        async with httpx.AsyncClient() as client:
            headers = self._get_headers()
            payload = self._get_payload(messages, stream=True)

            async with client.stream(
                "POST",
                f"{self.base_url}/messages",
                headers=headers,
                json=payload,
                timeout=300.0
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if line.startswith("data: "):
                        line = line[6:]
                        if line.strip() == "[DONE]":
                            break
                        try:
                            data = json.loads(line)
                            if data.get("type") == "content_block_delta":
                                text = data.get("delta", {}).get("text", "")
                                if text:
                                    yield text
                        except json.JSONDecodeError:
                            continue

@AIProviderFactory.register("api", "gpt")
class GPTProvider(BaseAPIProvider):
    """OpenAI GPT API提供商"""
    def __init__(self, provider_name: str, config: Dict):
        config.setdefault("base_url", "https://api.openai.com/v1")
        config.setdefault("model", "gpt-4o-mini")
        super().__init__(provider_name, config)

@AIProviderFactory.register("api", "custom")
class CustomAPIProvider(BaseAPIProvider):
    """自定义API提供商 - 用户提供base_url和api_key"""
    def __init__(self, provider_name: str, config: Dict):
        # 自定义提供商不设置默认值，完全由用户提供
        if not config.get("base_url"):
            raise ValueError("自定义提供商必须提供base_url")
        if not config.get("api_key"):
            raise ValueError("自定义提供商必须提供api_key")
        config.setdefault("model", "gpt-3.5-turbo")
        super().__init__(provider_name, config)
