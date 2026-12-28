"""ตัวต่อกับโมเดล ทุกตัวมีเมธอดเดียวคือ ask() ตามที่ loop.py ต้องการ"""

from __future__ import annotations

import json
import math
import os
import re
import shlex
import time
from collections.abc import Iterable
from typing import Any

from .loop import BLOCK, DONE, Model, Reply, TooLong, Usage

DEFAULT_MODEL = "claude-sonnet-5-6"


class ModelError(RuntimeError):
    """เรียกโมเดลไม่สำเร็จ"""


class TooLongForModel(ModelError, TooLong):
    """ModelError ที่ loop.py แก้เองได้ด้วยการตัดบทสนทนาให้สั้นลง"""


# แต่ละเจ้าบอกว่ายาวเกินไปคนละแบบ
TOO_LONG = re.compile(
    r"context (?:size|length|window)|context_length|exceed_context|prompt is too long",
    re.IGNORECASE,
)


def _refused(message: str) -> ModelError:
    kind = TooLongForModel if TOO_LONG.search(message) else ModelError
    return kind(f"API ตอบกลับว่า {message}")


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
            raise _refused(error.message) from error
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


# โมเดลบางตัวอย่าง Qwen3 แปะความคิดมาใน <think> ต้องตัดออกก่อน ไม่งั้นจะไปรันคำสั่งที่มันแค่คิด
# บางเซิร์ฟเวอร์ส่งมาแค่แท็กปิด เพราะแท็กเปิดอยู่ท้ายสิ่งที่ถามไปแล้ว
THINKING = re.compile(
    r"\A(?:(?!<think>).)*?</think>|<think>.*?(?:</think>|\Z)",
    re.DOTALL,
)

# โมเดลเปิดที่ฝึกมาเป็น agent มักเรียก bash ตามแบบที่มันเคยชิน แม้เราจะบอกว่าไม่มีเครื่องมือให้เรียก
CALL = re.compile(r"<tool_call>\s*(.*?)\s*</tool_call>", re.DOTALL)
PARAMETER = re.compile(r"<parameter=(\w+)>\n?(.*?)\n?</parameter>", re.DOTALL)
SHELL = {"bash", "cmd", "command", "commands", "input", "script"}  # ชื่อช่องที่ใช้ใส่คำสั่ง


def plain(content: str, calls: Iterable[str] = ()) -> str:
    """เปลี่ยนการเรียกเครื่องมือให้เป็นบล็อก bash ที่ loop.py อ่านได้ calls คือที่เซิร์ฟเวอร์แยกมาให้แล้ว"""
    text = THINKING.sub("", content)
    written = CALL.findall(text)
    commands = [command for call in (*written, *calls) if (command := _command(call))]
    if len(commands) < len(written):  # เรียกอย่างอื่นที่ไม่ใช่ bash ให้ loop.py ตีกลับไปเอง
        return text
    text = CALL.sub("", text)
    if commands:
        text += "\n````bash\n" + "\n".join(commands) + "\n````\n"
    return text


def unsaid(thoughts: str) -> str:
    """คำตอบที่ค้างอยู่ท้ายความคิด เพราะโมเดลตัวเล็กลืมบอกว่าคิดเสร็จแล้ว

    นับเฉพาะตอนที่มันหยุดเองทันทีหลังคำสั่งหรือหลังบอกว่าเสร็จ คำสั่งที่แค่คิดผ่านๆ ไม่นับ
    """
    text = thoughts.strip()
    blocks = [*BLOCK.finditer(text)]
    if blocks and blocks[-1].end() == len(text):
        before = text[: blocks[-1].start()].strip()
        return f"{before.split('\n\n')[-1]}\n\n{blocks[-1].group()}"
    if DONE.search(text.rpartition("\n")[2]):
        return "\n\n".join(text.split("\n\n")[-2:])
    return ""


def unlooped(text: str) -> str:
    """ถ้าท้ายข้อความเป็นเรื่องเดิมวนไม่จบ ตัดให้เหลือรอบเดียว ถ้าไม่ได้วนก็คืนข้อความเดิม

    โมเดลตัวเล็กเป็นแบบนี้บ้าง เช่นพิมพ์ 0 ไปเรื่อยๆ ปล่อยไว้จนครบเพดานจะเสียครึ่งชั่วโมงบน CPU
    """
    for size in range(1, min(len(text), 400) + 1):
        unit = text[-size:]
        if text.endswith(unit * max(8, math.ceil(1200 / size))):
            while text.endswith(unit * 2):
                text = text[:-size]
            break
    return text


def _command(call: str) -> str:
    """คำสั่งที่อยู่ในการเรียกหนึ่งครั้ง ว่างถ้าไม่ใช่เครื่องมือที่รับคำสั่งอย่างเดียว"""
    try:
        given = json.loads(call)
    except ValueError:
        values = PARAMETER.findall(call)
    else:
        given = given.get("arguments", given) if isinstance(given, dict) else None
        values = [*given.items()] if isinstance(given, dict) else []
    if len(values) != 1 or values[0][0].lower() not in SHELL:
        return ""
    command = values[0][1]
    if isinstance(command, list):  # แบบของ gpt-oss เช่น ["bash", "-lc", "ls"]
        words = [*map(str, command)]
        command = words[2] if len(words) == 3 and words[1] in ("-c", "-lc") else shlex.join(words)
    return command if isinstance(command, str) else ""


BASH = {
    "type": "function",
    "function": {
        "name": "bash",
        "description": "Run commands in the repository and get their output",
        "parameters": {
            "type": "object",
            "properties": {"command": {"type": "string"}},
            "required": ["command"],
        },
    },
}


class OpenAICompatible:
    """เซิร์ฟเวอร์ที่พูดภาษาเดียวกับ OpenAI เช่น llama.cpp, vLLM, Ollama หรือ OpenAI เอง

    เริ่มจากคุยเป็นข้อความธรรมดา แต่ gpt-oss กับโมเดลที่ฝึกมาคล้ายกันจะเรียกเครื่องมือที่มันเคยชินอยู่ดี
    แล้วเซิร์ฟเวอร์ก็ทิ้งข้อความนั้นไปทั้งอันเพราะไม่มีเครื่องมือชื่อนั้น ถ้าเจอแบบนี้จะบอกมันว่ามี bash ให้เรียก
    """

    def __init__(self, name: str, base_url: str) -> None:
        import openai

        self.name = name
        self._tools: dict[str, Any] = {}
        self._offered = False
        self._sdk = openai
        self._client = openai.OpenAI(
            base_url=base_url,
            api_key=os.environ.get("OPENAI_API_KEY") or "not-needed",
            max_retries=4,
            timeout=3600,  # โมเดลที่รันบน CPU อาจคิดนานเป็นสิบนาที
        )

    def ask(self, system: str, messages: list[dict[str, str]]) -> Reply:
        everything = [{"role": "system", "content": system}, *messages]
        reply, _ = self._ask(everything, self._tools)
        if reply.text or self._offered:
            return reply
        self._offered = True  # ลองครั้งเดียวพอ
        tools = {"tools": [BASH]}
        try:
            again, called = self._ask(everything, tools)
        except ModelError:  # เซิร์ฟเวอร์นี้ไม่รับเครื่องมือ
            return reply
        if called:
            self._tools = tools
        return Reply(again.text, reply.usage + again.usage)

    def _ask(self, messages: list[dict[str, str]], options: dict[str, Any]) -> tuple[Reply, bool]:
        for tries_left in (2, 1, 0):
            answering = False
            try:
                with self._client.chat.completions.create(
                    model=self.name,
                    messages=messages,
                    stream=True,
                    stream_options={"include_usage": True},
                    **options,
                ) as stream:
                    answering = True
                    return self._read(stream)
            except self._sdk.APIConnectionError as error:
                # ถ้าต่อไม่ติดตั้งแต่แรก SDK ลองซ้ำให้แล้ว ถ้าสายหลุดกลางคำตอบต้องถามใหม่เอง
                if not (answering and tries_left):
                    raise ModelError(f"ต่อ {self._client.base_url} ไม่ได้: {error}") from error
            except self._sdk.APIError as error:
                raise _refused(error.message) from error
        raise AssertionError("รอบสุดท้ายต้องคืนคำตอบหรือไม่ก็ error")

    def _read(self, stream: Iterable[Any]) -> tuple[Reply, bool]:
        """ฟังคำตอบไปทีละนิด จะได้หยุดได้ทันทีถ้าโมเดลเริ่มพิมพ์วน"""
        text = thoughts = ""
        calls: dict[int, str] = {}
        used = None
        pieces = 0
        for chunk in stream:
            used = chunk.usage or used
            if not chunk.choices:
                continue
            pieces += 1
            said = chunk.choices[0].delta
            text += said.content or ""
            thought = getattr(said, "reasoning_content", None) or getattr(said, "reasoning", None)
            thoughts += thought or ""
            for call in said.tool_calls or ():
                if call.function:
                    calls[call.index] = calls.get(call.index, "") + (call.function.arguments or "")
            if pieces % 50 == 0:
                heard = (text, thoughts, *calls.values())
                if any(unlooped(part) != part for part in heard):
                    break
        if not pieces:
            raise ModelError("API ตอบกลับมาโดยไม่มีข้อความ")
        usage = Usage(output=pieces)  # หยุดกลางคัน เซิร์ฟเวอร์เลยไม่ทันบอก แต่หนึ่งชิ้นคือราวหนึ่ง token
        if used:
            details = getattr(used, "prompt_tokens_details", None)
            cached = getattr(details, "cached_tokens", None) or 0
            fresh = used.prompt_tokens - cached
            usage = Usage(input=fresh, cache_read=cached, output=used.completion_tokens)
        whole = plain(unlooped(text), calls.values()).strip() or unsaid(unlooped(thoughts))
        return Reply(whole, usage), bool(calls)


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
