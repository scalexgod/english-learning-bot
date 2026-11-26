"""ИИ-функции через OpenRouter (OpenAI-совместимый API).

1) check_writing — проверка письменного задания (2+ английских предложения).
2) tutor_reply — ИИ-собеседник: отвечает на английском, ошибки ученика
   разбирает короткой строкой на русском.
Моделей несколько (OPENROUTER_MODELS): занятая/молчащая → следующая.
Если ИИ недоступен совсем — запасная проверка по правилам / вежливый отказ в чате.
"""
import asyncio
import json
import logging
import re

from openai import AsyncOpenAI

from config import OPENROUTER_API_KEY, OPENROUTER_BASE_URL, OPENROUTER_MODELS

log = logging.getLogger("ai_checker")

_MAX_TOKENS = 1500
_ROUND_PAUSE_SEC = 10

_client: AsyncOpenAI | None = None


def _get_client() -> AsyncOpenAI | None:
    global _client
    if _client is None and OPENROUTER_API_KEY:
        _client = AsyncOpenAI(
            base_url=OPENROUTER_BASE_URL,
            api_key=OPENROUTER_API_KEY,
            default_headers={
                "HTTP-Referer": "https://github.com/english-learning-bot",
                "X-Title": "English Learning Bot",
            },
        )
    return _client


def _extract_json(text: str) -> dict | None:
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None


async def _ask_models(messages: list[dict], temperature: float) -> str | None:
    """Проходит по цепочке моделей, возвращает первый непустой ответ или None."""
    client = _get_client()
    if client is None:
        return None
    had_error = False
    for round_no in range(2):
        for model in OPENROUTER_MODELS:
            try:
                resp = await client.chat.completions.create(
                    model=model,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=_MAX_TOKENS,
                )
                msg = resp.choices[0].message
                content = (msg.content or "").strip()
                if content:
                    return content
                content = (getattr(msg, "reasoning", "") or "").strip()
                if content:
                    return content
            except Exception as exc:
                had_error = True
                log.warning("Model %s failed: %s", model, exc)
                continue
        if round_no == 0 and had_error:
            await asyncio.sleep(_ROUND_PAUSE_SEC)
    return None


# ---------- письменное задание ----------

WRITING_SYSTEM = (
    "Ты — строгий, но доброжелательный учитель английского. Проверяешь задание ученика. "
    "Отвечай ТОЛЬКО валидным JSON без markdown."
)

WRITING_PROMPT = """Задание ученика: написать 2-3 простых предложения на английском о своём дне.
{words_hint}

Ответ ученика:
\"\"\"{answer}\"\"\"

Считай задание выполненным (ok = true), ТОЛЬКО если:
- есть минимум 2 предложения на английском;
- текст в целом понятен (небольшие опечатки и ошибки времени — не повод для провала);
- это не бессмысленный набор слов и не копия примера.

Верни JSON строго вида:
{{"ok": true, "feedback": "Разбор ученику на русском: что хорошо, какие ошибки и как правильно (2-4 предложения)."}}"""


async def check_writing(answer: str, words_today: list[str]) -> tuple[bool, str, bool]:
    """Возвращает (задание_зачтено, разбор, использован_ли_ИИ)."""
    hint = ""
    if words_today:
        hint = f"Желательно использовать слова: {', '.join(words_today)} (не обязательно для зачёта)."
    raw = await _ask_models(
        [{"role": "system", "content": WRITING_SYSTEM},
         {"role": "user", "content": WRITING_PROMPT.format(answer=answer[:2000], words_hint=hint)}],
        temperature=0.2,
    )
    if raw:
        data = _extract_json(raw)
        if data is not None and "ok" in data:
            ok = bool(data["ok"])
            feedback = str(data.get("feedback", "")).strip() or (
                "Хорошая работа!" if ok else "Есть ошибки — попробуй ещё раз в следующий раз."
            )
            return ok, feedback, True

    # запасная проверка по правилам: считаем английские слова и предложения
    tokens = re.findall(r"[A-Za-z']+", answer)
    parts = [p for p in re.split(r"[.!?\n]+", answer) if p.strip()]
    ok = len(tokens) >= 6 and len(parts) >= 2
    if ok:
        feedback = "Зачтено: есть несколько предложений на английском. (ИИ был недоступен, проверил по правилам.)"
    else:
        feedback = "Пока не зачтено: нужно минимум 2 английских предложения. (ИИ был недоступен, проверил по правилам.)"
    return ok, feedback, False


# ---------- ИИ-собеседник ----------

TUTOR_SYSTEM = (
    "Ты — дружелюбный носитель английского, собеседник ученика уровня A2-B1. "
    "Правила ответа: 1) отвечай на простом английском (2-5 предложений, поддерживай разговор, "
    "задай встречный вопрос); 2) если в сообщении ученика были ошибки — ПОСЛЕ ответа добавь "
    "строку вида: '🔧 Поправка: <как правильно> — <короткое объяснение по-русски>'. "
    "Если ошибок нет — строку не добавляй. Не пиши ничего на русском, кроме строки '🔧 Поправка'."
)


async def tutor_reply(history: list[dict], user_text: str) -> str | None:
    """Ответ собеседника. history — последние сообщения [{"role", "content"}]."""
    messages = [
        {"role": "system", "content": TUTOR_SYSTEM},
        *history[-8:],
        {"role": "user", "content": user_text},
    ]
    return await _ask_models(messages, temperature=0.6)
