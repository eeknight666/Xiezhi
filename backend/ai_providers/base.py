"""
獬豸项目 - AI提供商抽象基类
"""

from abc import ABC, abstractmethod
from typing import List, Dict, AsyncGenerator, Optional
from dataclasses import dataclass
import tiktoken

@dataclass
class TokenResult:
    """单次调用的Token使用结果"""
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int

class AIProvider(ABC):
    """AI提供商抽象基类"""

    def __init__(self, provider_name: str, config: Dict):
        self.provider_name = provider_name
        self.config = config
        self._token_usage = TokenResult(0, 0, 0)

    @abstractmethod
    async def chat(self, messages: List[Dict], stream: bool = False) -> str:
        """发送消息并获取回复"""
        pass

    @abstractmethod
    async def stream_chat(self, messages: List[Dict]) -> AsyncGenerator[str, None]:
        """流式聊天"""
        pass

    def get_token_count(self, text: str) -> int:
        """计算token数量（默认使用tiktoken）"""
        try:
            encoding = tiktoken.encoding_for_model("gpt-3.5-turbo")
            return len(encoding.encode(text))
        except Exception:
            # 简单估算：1个中文字符约2个token，1个英文单词约1个token
            return len(text) // 2

    def calculate_tokens(self, messages: List[Dict], response: str) -> TokenResult:
        """计算token使用量"""
        prompt_tokens = sum(self.get_token_count(m.get("content", "")) for m in messages)
        completion_tokens = self.get_token_count(response)
        total_tokens = prompt_tokens + completion_tokens

        self._token_usage.prompt_tokens += prompt_tokens
        self._token_usage.completion_tokens += completion_tokens
        self._token_usage.total_tokens += total_tokens

        return TokenResult(prompt_tokens, completion_tokens, total_tokens)

    def get_total_usage(self) -> TokenResult:
        """获取总token使用量"""
        return self._token_usage

    def reset_usage(self):
        """重置token统计"""
        self._token_usage = TokenResult(0, 0, 0)

class AIProviderFactory:
    """AI提供商工厂"""

    _providers: Dict[str, type] = {}

    @classmethod
    def register(cls, provider_type: str, provider_name: str):
        """注册AI提供商（装饰器）"""
        def decorator(provider_class):
            key = f"{provider_type}:{provider_name}"
            cls._providers[key] = provider_class
            return provider_class
        return decorator

    @classmethod
    def create(cls, provider_type: str, provider_name: str, config: Dict) -> AIProvider:
        """创建AI提供商实例"""
        key = f"{provider_type}:{provider_name}"
        if key not in cls._providers:
            raise ValueError(f"Unknown provider: {key}")
        return cls._providers[key](provider_name, config)

    @classmethod
    def get_available_providers(cls) -> List[str]:
        """获取所有可用的提供商"""
        return list(cls._providers.keys())
