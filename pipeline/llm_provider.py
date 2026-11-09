"""
Skill 10: Model Layer (Free LLMs).
Abstract LLMProvider interface with automatic fallback chain:
Gemini Free -> Groq Free -> OpenRouter Free -> Ollama Local -> Hugging Face -> Offline.
Exponential backoff on rate limits; keys live in .env, never in code.
"""

from __future__ import annotations

import json
import os
import re
import time
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

try:
    import requests
except ImportError:
    requests = None


class LLMProvider(ABC):
    """Abstract LLM Provider interface."""
    name: str = "base"

    @abstractmethod
    def is_available(self) -> bool:
        """Check if API key / endpoint is configured."""
        pass

    @abstractmethod
    def generate(self, prompt: str, json_mode: bool = False) -> str:
        """Generate response text from prompt."""
        pass


class GeminiProvider(LLMProvider):
    name = "gemini"

    def __init__(self, api_key: Optional[str] = None, model: str = "gemini-1.5-flash"):
        self.api_key = api_key or os.getenv("GEMINI_API_KEY")
        self.model = model

    def is_available(self) -> bool:
        return bool(self.api_key and requests)

    def generate(self, prompt: str, json_mode: bool = False) -> str:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent?key={self.api_key}"
        payload: Dict[str, Any] = {"contents": [{"parts": [{"text": prompt}]}]}
        if json_mode:
            payload["generationConfig"] = {
                "response_mime_type": "application/json",
                "temperature": 0.7,
            }

        res = requests.post(url, json=payload, timeout=30)
        res.raise_for_status()
        data = res.json()
        return data["candidates"][0]["content"]["parts"][0]["text"]


class GroqProvider(LLMProvider):
    name = "groq"

    def __init__(self, api_key: Optional[str] = None, model: str = "llama-3.1-70b-versatile"):
        self.api_key = api_key or os.getenv("GROQ_API_KEY")
        self.model = model

    def is_available(self) -> bool:
        return bool(self.api_key and requests)

    def generate(self, prompt: str, json_mode: bool = False) -> str:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": "You are a professional faceless YouTube video architect."},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.7,
            "max_tokens": 2048,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        res = requests.post("https://api.groq.com/openai/v1/chat/completions", headers=headers, json=payload, timeout=30)
        res.raise_for_status()
        return res.json()["choices"][0]["message"]["content"]


class OpenRouterProvider(LLMProvider):
    name = "openrouter"

    def __init__(self, api_key: Optional[str] = None, model: str = "meta-llama/llama-3-8b-instruct:free"):
        self.api_key = api_key or os.getenv("OPENROUTER_API_KEY")
        self.model = model

    def is_available(self) -> bool:
        return bool(self.api_key and requests)

    def generate(self, prompt: str, json_mode: bool = False) -> str:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/faceless-yt",
        }
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.7,
        }
        res = requests.post("https://openrouter.ai/api/v1/chat/completions", headers=headers, json=payload, timeout=30)
        res.raise_for_status()
        return res.json()["choices"][0]["message"]["content"]


class OllamaProvider(LLMProvider):
    name = "ollama"

    def __init__(self, host: Optional[str] = None, model: str = "llama3"):
        self.host = (host or os.getenv("OLLAMA_HOST", "http://localhost:11434")).rstrip("/")
        self.model = model

    def is_available(self) -> bool:
        if not requests:
            return False
        try:
            r = requests.get(f"{self.host}/api/tags", timeout=2)
            return r.status_code == 200
        except Exception:
            return False

    def generate(self, prompt: str, json_mode: bool = False) -> str:
        payload: Dict[str, Any] = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
        }
        if json_mode:
            payload["format"] = "json"

        res = requests.post(f"{self.host}/api/generate", json=payload, timeout=45)
        res.raise_for_status()
        return res.json().get("response", "")


class HuggingFaceProvider(LLMProvider):
    name = "huggingface"

    def __init__(self, api_key: Optional[str] = None, model: str = "mistralai/Mistral-7B-Instruct-v0.3"):
        self.api_key = api_key or os.getenv("HF_TOKEN") or os.getenv("HUGGINGFACE_API_KEY")
        self.model = model

    def is_available(self) -> bool:
        return bool(self.api_key and requests)

    def generate(self, prompt: str, json_mode: bool = False) -> str:
        headers = {"Authorization": f"Bearer {self.api_key}"}
        url = f"https://api-inference.huggingface.co/models/{self.model}"
        payload = {"inputs": prompt, "parameters": {"max_new_tokens": 1500, "temperature": 0.7}}
        res = requests.post(url, headers=headers, json=payload, timeout=35)
        res.raise_for_status()
        data = res.json()
        if isinstance(data, list) and len(data) > 0:
            return data[0].get("generated_text", "")
        return str(data)


class LLMManager:
    """Orchestrates provider selection, automatic failover, and exponential backoff."""

    def __init__(self, provider_order: Optional[List[str]] = None):
        self.providers: Dict[str, LLMProvider] = {
            "gemini": GeminiProvider(),
            "groq": GroqProvider(),
            "openrouter": OpenRouterProvider(),
            "ollama": OllamaProvider(),
            "huggingface": HuggingFaceProvider(),
        }
        self.order = provider_order or ["gemini", "groq", "openrouter", "ollama", "huggingface"]

    def generate(self, prompt: str, json_mode: bool = False) -> Optional[str]:
        """Tries each provider in order with exponential backoff on rate limits."""
        for name in self.order:
            provider = self.providers.get(name)
            if not provider or not provider.is_available():
                continue

            for attempt in range(2):
                try:
                    print(f"[LLM] Querying provider: {name} (attempt {attempt + 1})...")
                    res = provider.generate(prompt, json_mode=json_mode)
                    if res and len(res.strip()) > 10:
                        return res
                except Exception as e:
                    print(f"[LLM] Provider '{name}' failed: {e}")
                    time.sleep(1.5 * (2 ** attempt))

        return None

