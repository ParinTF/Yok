"""ตัวต่อกับโมเดล ทุกตัวมีเมธอดเดียวคือ ask() ตามที่ loop.py ต้องการ"""

from __future__ import annotations

import os
import re
import time
from collections.abc import Iterable

from .loop import Model, Reply, Usage

DEFAULT_MODEL = "claude-sonnet-5-6"


class ModelError(RuntimeError):
    """เรียกโมเดลไม่สำเร็จ"""


class Claude:
    """Claude ผ่าน API ของ Anthropic"""

    def __init__(self, name: str) -> None:
        import anthropic

        self.name = name
        self._sdk = anthropic
        self._client = anthropic.Anthropic(max_retries=4)
        if not (self._client.api_key or self._client.auth_token):
            raise ModelError("ยังไม่ได้ตั้ง ANTHROPIC_API_KEY ดูวิธีตั้งใน README")

    def ask(self, system: str, messages: list[dict[str, str]]) -> Reply:
        try:
            response = self._client.messages.create(
                model=self.name,
                max_tokens=16_000,
                system=system,
                messages=messages,
                # ทุกรอบส่งบทสนทนาเดิมซ้ำทั้งหมด แคชจึงลดค่าใช้จ่ายได้เยอะ
                cache_control={"type": "ephemeral"},
            )
        except self._sdk.APIStatusError as error:
            raise ModelError(f"API ตอบกลับว่า {error.message}") from error
        except self._sdk.APIConnectionError as error:
            raise ModelError(f"ต่อ API ไม่ได้: {error}") from error
        if response.stop_reason == "refusal":
            raise ModelError("โมเดลปฏิเสธที่จะทำงานนี้")
        used = response.usage
        return Reply(
            text="".join(block.text for block in response.content if block.type == "text"),
            usage=Usage(
                input=used.input_tokens,
                cache_write=used.cache_creation_input_tokens or 0,
                cache_read=used.cache_read_input_tokens or 0,
                output=used.output_tokens,
            ),
        )


class OpenAICompatible:
    """เซิร์ฟเวอร์ที่พูดภาษาเดียวกับ OpenAI เช่น llama.cpp, vLLM, Ollama หรือ OpenAI เอง"""

    # โมเดลบางตัวอย่าง Qwen3 แปะความคิดมาใน <think> ต้องตัดออกก่อน ไม่งั้นจะไปรันคำสั่งที่มันแค่คิด
    _THINKING = re.compile(r"<think>.*?(?:</think>|\Z)", re.DOTALL)

    def __init__(self, name: str, base_url: str) -> None:
        import openai

        self.name = name
        self._sdk = openai
        self._client = openai.OpenAI(
            base_url=base_url,
            api_key=os.environ.get("OPENAI_API_KEY") or "not-needed",
            max_retries=4,
        )

    def ask(self, system: str, messages: list[dict[str, str]]) -> Reply:
        try:
            response = self._client.chat.completions.create(
                model=self.name,
                messages=[{"role": "system", "content": system}, *messages],
            )
        except self._sdk.APIStatusError as error:
            raise ModelError(f"API ตอบกลับว่า {error.message}") from error
        except self._sdk.APIConnectionError as error:
            raise ModelError(f"ต่อ {self._client.base_url} ไม่ได้: {error}") from error
        if not response.choices:
            raise ModelError("API ตอบกลับมาโดยไม่มีข้อความ")
        used = response.usage
        details = getattr(used, "prompt_tokens_details", None)
        cached = getattr(details, "cached_tokens", None) or 0
        return Reply(
            text=self._THINKING.sub("", response.choices[0].message.content or ""),
            usage=Usage(
                input=used.prompt_tokens - cached,
                cache_read=cached,
                output=used.completion_tokens,
            )
            if used
            else Usage(),
        )


class Scripted:
    """โมเดลปลอมที่ตอบตามบท ใช้ในเดโมและเทสต์ pace คือวินาทีที่แกล้งคิดต่อหนึ่งตัวอักษร"""

    def __init__(self, replies: Iterable[str], name: str = "บทที่เตรียมไว้", pace: float = 0) -> None:
        self.name = name
        self._replies = iter(replies)
        self._pace = pace

    def ask(self, system: str, messages: list[dict[str, str]]) -> Reply:
        try:
            text = next(self._replies)
        except StopIteration:
            raise ModelError("บทของโมเดลปลอมหมดแล้ว") from None
        time.sleep(self._pace * len(text))
        return Reply(text)


def load(name: str, base_url: str | None) -> Model:
    return OpenAICompatible(name, base_url) if base_url else Claude(name)
