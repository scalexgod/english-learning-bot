"""Telegram-бот для изучения английского.

Каждый день 2 раза в случайное время между 10:00 и 15:00 бот присылает:
📖 мини-урок грамматики → 📚 слова дня → 🎯 квиз из 4 вопросов (по 5 баллов)
→ ✍️ письменное задание, которое проверяет ИИ (+15 баллов).
Плюс режим /chat — ИИ-собеседник на английском, который исправляет ошибки.
Запуск: python bot.py
"""
import asyncio
import datetime as dt
import html
import json
import logging
import random
import time

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger

import ai_checker
import db
from config import (
    BOT_TOKEN, MAX_RUN_MINUTES, MAX_SESSION_POINTS, QUIZ_QUESTION_POINTS,
    TASKS_PER_DAY, TIMEZONE, WINDOW_END_HOUR, WINDOW_START_HOUR, WRITING_POINTS,
)
from lessons import LESSONS
from words import WORDS

log = logging.getLogger("bot")
router = Router()
scheduler = AsyncIOScheduler(timezone=TIMEZONE or None)

# Активные сессии: user_id -> {"id", "quiz", "q_idx", "quiz_points", "stage", "words", "lesson_id"}
ACTIVE: dict[int, dict] = {}

# ИИ-собеседник: user_id -> [{"role": "user"/"assistant", "content": ...}]
CHAT: dict[int, list] = {}

LETTER_MAP = {"a": 0, "b": 1, "c": 2, "d": 3, "а": 0, "б": 1, "в": 2, "г": 3}

HELP_TEXT = (
    "🎓 <b>English Learning Bot</b> — учим английский понемногу каждый день\n\n"
    "Каждый день бот напишет тебе 2 раза (в случайное время между 10:00 и 15:00):\n"
    "📖 мини-урок грамматики\n"
    "📚 два новых слова с транскрипцией и примером\n"
    "🎯 квиз из 4 вопросов — по <b>5 баллов</b> за верный ответ с первой попытки\n"
    "✍️ письменное задание — <b>+15 баллов</b>, если ИИ зачтёт\n\n"
    f"Максимум за сессию: <b>{MAX_SESSION_POINTS} баллов</b>\n\n"
    "<b>Команды:</b>\n"
    "/now — занятие прямо сейчас\n"
    "/skip — пропустить текущее занятие\n"
    "/chat — включить/выключить ИИ-собеседника (чат на английском)\n"
    "/stats — твоя статистика\n"
    "/focus — темы, которым стоит уделить внимание\n"
    "/top — рейтинг учеников\n"
    "/privacy — какие данные хранит бот\n"
    "/forget — удалить все мои данные\n"
    "/help — правила"
)


def tzinfo():
    if TIMEZONE:
        from zoneinfo import ZoneInfo
        return ZoneInfo(TIMEZONE)
    return dt.datetime.now().astimezone().tzinfo


def now_tz() -> dt.datetime:
    return dt.datetime.now(tzinfo())


# ---------- сборка занятия ----------

def build_session(user_id: int) -> dict:
    """Собирает слова, урок и квиз (3 вопроса из урока + 1 на слова)."""
    seen = db.seen_words(user_id)
    unseen = [w for w in WORDS if w[0] not in seen]
    pool = unseen if len(unseen) >= 2 else WORDS
    new_words = random.sample(pool, 2)

    n_done = db.get_stats(user_id)["done"]
    lesson_id = n_done % len(LESSONS)
    lesson = LESSONS[lesson_id]

    quiz = []
    for text, options, correct in lesson["questions"]:
        quiz.append({
            "type": "lesson", "question": text, "options": options,
            "correct": correct, "answered": False,
        })

    # First repeat words which are due according to personal spaced repetition.
    old = db.due_review_words(user_id, 5)
    if not old:
        # Compatibility for learners who used an older bot version without a schedule.
        old = db.random_seen_words(user_id, 5)
    old = [w for w in old if w["word"] not in {x[0] for x in new_words}]
    if old:
        w = random.choice(old)
        distractors = [x[1] for x in random.sample(WORDS, 6)
                       if x[1] != w["translation"]][:3]
        options = [w["translation"], *distractors]
        random.shuffle(options)
        quiz.append({
            "type": "vocab", "question": f'Как переводится слово «{w["word"]}»?',
            "options": options, "correct": options.index(w["translation"]),
            "word": w["word"], "answered": False,
        })
    else:
        w = new_words[0]
        distractors = [x[1] for x in random.sample(WORDS, 6)
                       if x[1] != w[2]][:3]
        options = [w[2], *distractors]
        random.shuffle(options)
        quiz.append({
            "type": "vocab", "question": f'Как переводится слово «{w[0]}»?',
            "options": options, "correct": options.index(w[2]),
            "word": w[0], "answered": False,
        })

    return {
        "lesson_id": lesson_id, "lesson": lesson, "words": new_words,
        "quiz": quiz, "q_idx": 0, "quiz_points": 0, "stage": "quiz",
    }


async def send_session(bot: Bot, user_id: int) -> None:
    sess = build_session(user_id)
    sent_at = time.time()
    session_id = db.start_session(user_id, sent_at)
    sess["id"] = session_id
    ACTIVE[user_id] = sess

    for word, transcription, translation, example in sess["words"]:
        db.add_vocab(user_id, word, transcription, translation)

    lesson = sess["lesson"]
    words_block = "\n\n".join(
        f"🔤 <b>{w[0]}</b> {w[1]} — {w[2]}\n<i>{html.escape(w[3])}</i>"
        for w in sess["words"]
    )
    await bot.send_message(
        user_id,
        f"🔔 <b>Время учить английский!</b>\n\n"
        f"📖 <b>Мини-урок: {lesson['title']}</b>\n{lesson['body']}\n\n"
        f"📚 <b>Слова дня:</b>\n{words_block}\n\n"
        "🎯 Дальше квиз из 4 вопросов — пиши букву ответа: A, B, C или D",
    )
    await send_quiz_question(bot, user_id)


async def send_quiz_question(bot: Bot, user_id: int) -> None:
    sess = ACTIVE[user_id]
    q = sess["quiz"][sess["q_idx"]]
    options = "\n".join(f"{chr(65 + i)}) {html.escape(o)}" for i, o in enumerate(q["options"]))
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=f"{chr(65 + i)}. {option}",
            callback_data=f"quiz:{sess['id']}:{sess['q_idx']}:{i}",
        )]
        for i, option in enumerate(q["options"])
    ])
    await bot.send_message(
        user_id,
        f"🎯 <b>Вопрос {sess['q_idx'] + 1}/{len(sess['quiz'])}</b>"
        f"{' (на повторение)' if q['type'] == 'vocab' and q.get('word') else ''}\n"
        f"{html.escape(q['question'])}\n\n{options}",
        reply_markup=keyboard,
    )


def parse_answer(text: str) -> int | None:
    text = (text or "").strip().lower()
    if text in LETTER_MAP:
        return LETTER_MAP[text]
    if text in {"1", "2", "3", "4"}:
        return int(text) - 1
    return None


# ---------- обработка ответов ----------

async def handle_quiz_answer(
    m: Message, sess: dict, answer_index: int | None = None, user_id: int | None = None,
) -> None:
    q = sess["quiz"][sess["q_idx"]]
    uid = user_id if user_id is not None else m.from_user.id
    idx = parse_answer(m.text) if answer_index is None else answer_index

    if idx is None:
        await m.answer("Не поняла 🙈 Напиши букву ответа: A, B, C или D")
        return

    if idx == q["correct"]:
        if not q["answered"]:  # баллы только с первой попытки
            sess["quiz_points"] += QUIZ_QUESTION_POINTS
        q["answered"] = True
        await m.answer(f"✅ Верно! +{QUIZ_QUESTION_POINTS} балл(ов)")
        if q["type"] == "vocab" and q.get("word"):
            db.set_vocab_quiz_ok(uid, q["word"], True)
            db.record_vocab_result(uid, q["word"], True)
    else:
        q["answered"] = True
        correct_letter = chr(65 + q["correct"])
        await m.answer(
            f"❌ Не совсем. Правильный ответ: <b>{correct_letter}) "
            f"{html.escape(q['options'][q['correct']])}</b>"
        )
        if q["type"] == "vocab" and q.get("word"):
            db.set_vocab_quiz_ok(uid, q["word"], False)
            db.record_vocab_result(uid, q["word"], False)
        elif q["type"] == "lesson":
            db.record_mistake(uid, sess["lesson"]["title"])

    sess["q_idx"] += 1
    if sess["q_idx"] < len(sess["quiz"]):
        await send_quiz_question(m.bot, uid)
        return

    # квиз закончен — письменное задание
    sess["stage"] = "writing"
    words_hint = ", ".join(w[0] for w in sess["words"])
    await m.answer(
        f"🎯 Квиз пройден: {sess['quiz_points']} балл(ов) из {len(sess['quiz']) * QUIZ_QUESTION_POINTS}.\n\n"
        f"✍️ <b>Письменное задание</b> (+{WRITING_POINTS} баллов):\n"
        f"Напиши 2-3 простых предложения на английском о своём дне. "
        f"Постарайся использовать слова: <b>{html.escape(words_hint)}</b>"
    )


@router.callback_query(F.data.startswith("quiz:"))
async def on_quiz_button(callback: CallbackQuery) -> None:
    """Accept only buttons belonging to the user's current in-memory session."""
    if callback.message is None or callback.from_user is None:
        await callback.answer("Не удалось прочитать ответ.", show_alert=True)
        return
    try:
        _, session_id, question_index, answer_index = (callback.data or "").split(":")
        session_id, question_index, answer_index = map(int, (session_id, question_index, answer_index))
    except ValueError:
        await callback.answer("Эта кнопка устарела.", show_alert=True)
        return

    sess = ACTIVE.get(callback.from_user.id)
    if not sess or sess["id"] != session_id or sess["q_idx"] != question_index:
        await callback.answer("Этот вопрос уже закрыт. Открой следующий 🙂", show_alert=True)
        return
    await callback.answer()
    await handle_quiz_answer(callback.message, sess, answer_index, callback.from_user.id)


async def handle_writing(m: Message, sess: dict) -> None:
    await m.bot.send_chat_action(m.from_user.id, "typing")
    words_today = [w[0] for w in sess["words"]]
    ok, feedback, ai_used = await ai_checker.check_writing(m.text or "", words_today)
    writing_pts = WRITING_POINTS if ok else 0
    total = sess["quiz_points"] + writing_pts
    db.save_session_result(
        sess["id"], sess["lesson_id"], sess["words"], sess["quiz"],
        sess["quiz_points"], m.text or "", ok, writing_pts, total, ai_used,
    )
    ACTIVE.pop(m.from_user.id, None)

    verdict = f"✅ Зачтено: +{WRITING_POINTS} баллов" if ok else "❌ Не зачтено: 0 баллов"
    await m.answer(
        f"{verdict}\n\n🤖 <b>Разбор ИИ:</b>\n{html.escape(feedback)}\n\n"
        f"🏁 <b>Итого за занятие: {total} из {MAX_SESSION_POINTS} баллов</b>"
    )


# ---------- ИИ-собеседник ----------

async def handle_chat(m: Message) -> None:
    uid = m.from_user.id
    history = CHAT.setdefault(uid, [])
    await m.bot.send_chat_action(uid, "typing")
    reply = await ai_checker.tutor_reply(history, m.text or "")
    if reply is None:
        await m.answer("🤖 ИИ сейчас недоступен (модели перегружены). Попробуй позже!")
        return
    history.append({"role": "user", "content": m.text or ""})
    history.append({"role": "assistant", "content": reply})
    del history[:-10]  # держим хвост диалога
    await m.answer(html.escape(reply))


# ---------- команды ----------

@router.message(CommandStart())
async def cmd_start(m: Message) -> None:
    db.upsert_user(m.from_user.id, m.from_user.username, m.from_user.first_name)
    await m.answer(HELP_TEXT)


@router.message(Command("help"))
async def cmd_help(m: Message) -> None:
    await m.answer(HELP_TEXT)


@router.message(Command("now"))
async def cmd_now(m: Message) -> None:
    db.upsert_user(m.from_user.id, m.from_user.username, m.from_user.first_name)
    if m.from_user.id in ACTIVE:
        await m.answer("Сначала закончи текущее занятие или отправь /skip.")
        return
    await send_session(m.bot, m.from_user.id)


@router.message(Command("skip"))
async def cmd_skip(m: Message) -> None:
    sess = ACTIVE.pop(m.from_user.id, None)
    if sess:
        db.mark_skipped(sess["id"])
        await m.answer("Занятие пропущено. Следующее придёт по расписанию 🙂")
    else:
        await m.answer("Сейчас активного занятия нет.")


@router.message(Command("chat"))
async def cmd_chat(m: Message) -> None:
    db.upsert_user(m.from_user.id, m.from_user.username, m.from_user.first_name)
    if m.from_user.id in CHAT:
        CHAT.pop(m.from_user.id)
        await m.answer("💬 ИИ-собеседник выключен.")
    else:
        CHAT[m.from_user.id] = []
        await m.answer(
            "💬 <b>ИИ-собеседник включён!</b>\n"
            "Пиши мне на английском — я отвечу и поправлю ошибки "
            "(строка «🔧 Поправка»). /chat — выключить."
        )


@router.message(Command("stats"))
async def cmd_stats(m: Message) -> None:
    db.upsert_user(m.from_user.id, m.from_user.username, m.from_user.first_name)
    s = db.get_stats(m.from_user.id)
    if s["done"] == 0:
        await m.answer("Пока нет законченных занятий. Отправь /now 🙂")
        return
    weak = db.weak_topics(m.from_user.id, 3)
    weak_line = ("\nСлабые темы: <b>" + ", ".join(html.escape(x["topic"]) for x in weak) + "</b>"
                 if weak else "")
    await m.answer(
        "📊 <b>Твоя статистика</b>\n\n"
        f"Занятий пройдено: <b>{s['done']}</b>\n"
        f"Всего баллов: <b>{s['points']}</b>\n"
        f"Средний результат квиза: {s['avg_quiz']:.1f} из 20\n"
        f"Письменных зачтено: {s['writing_ok']} из {s['done']}\n"
        f"Слов в словаре: {s['words']} (уверенно выучено: {s['words_mastered']})"
        f"{weak_line}"
    )


@router.message(Command("focus"))
async def cmd_focus(m: Message) -> None:
    weak = db.weak_topics(m.from_user.id, 3)
    if not weak:
        await m.answer("Пока недостаточно ответов для карты ошибок. Пройди занятие через /now 🙂")
        return
    lines = ["🧭 <b>Твоя карта ошибок</b>", ""]
    for item in weak:
        lines.append(f"• {html.escape(item['topic'])} — ошибок: {item['mistakes']}")
    lines.append("\nВ следующем уроке бот будет напоминать эти темы. Главное — не зубрить, а замечать правило в примерах.")
    await m.answer("\n".join(lines))


@router.message(Command("privacy"))
async def cmd_privacy(m: Message) -> None:
    await m.answer(
        "🔒 <b>Приватность</b>\n\n"
        "Бот хранит Telegram ID, отображаемое имя, результаты занятий, слова и твои ответы, "
        "чтобы вести прогресс. В версии на GitHub база сохраняется только в зашифрованном виде.\n\n"
        "Тексты письменных заданий и сообщений в режиме /chat отправляются в настроенный ИИ-сервис "
        "для проверки или ответа. Не отправляй туда пароли, адреса, документы и другую личную информацию.\n\n"
        "Команда /forget ДА удаляет твои данные из базы бота."
    )


@router.message(Command("top"))
async def cmd_top(m: Message) -> None:
    rows = db.get_top()
    if not rows:
        await m.answer("Рейтинг пока пуст — никто не закончил ни одного занятия.")
        return
    lines = ["🏆 <b>Рейтинг</b>\n"]
    for i, r in enumerate(rows, 1):
        medal = {1: "🥇", 2: "🥈", 3: "🥉"}.get(i, f"{i}.")
        lines.append(f"{medal} {html.escape(r['name'])} — {r['points']} б. ({r['done']} зан.)")
    await m.answer("\n".join(lines))


@router.message(Command("forget"))
async def cmd_forget(m: Message) -> None:
    if (m.text or "").strip().lower() not in ("/forget да", "/forget yes"):
        await m.answer(
            "⚠️ <b>/forget</b> удаляет все твои баллы, слова и статистику безвозвратно.\n"
            "Для подтверждения отправь: <code>/forget ДА</code>"
        )
        return
    deleted = db.delete_user_data(m.from_user.id)
    ACTIVE.pop(m.from_user.id, None)
    CHAT.pop(m.from_user.id, None)
    await m.answer(
        f"🗑 Удалено занятий: {deleted}, словарь очищен.\n"
        "Все твои данные стёрты. /start — начнём заново."
    )


# ---------- текстовые сообщения ----------

@router.message(F.text)
async def on_text(m: Message) -> None:
    uid = m.from_user.id
    db.upsert_user(uid, m.from_user.username, m.from_user.first_name)

    sess = ACTIVE.get(uid)
    if sess is not None:
        if sess["stage"] == "quiz":
            await handle_quiz_answer(m, sess)
        else:
            await handle_writing(m, sess)
        return

    if uid in CHAT:
        await handle_chat(m)
        return

    await m.answer(
        "Сейчас активного занятия нет — бот напишет сам в случайное время "
        "между 10:00 и 15:00 🙂 Отправь /now прямо сейчас или /chat для общения на английском."
    )


@router.message()
async def on_other(m: Message) -> None:
    await m.answer("Пришли сообщение текстом 🙂")


# ---------- расписание ----------

def random_times_today() -> list[dt.datetime]:
    """TASKS_PER_DAY случайных моментов сегодня внутри окна 10:00–15:00."""
    tz = tzinfo()
    start = now_tz().replace(hour=WINDOW_START_HOUR, minute=0, second=0, microsecond=0)
    end = now_tz().replace(hour=WINDOW_END_HOUR, minute=0, second=0, microsecond=0)
    now = now_tz()
    if now >= end:
        return []
    start = max(start, now + dt.timedelta(minutes=2))
    span = int((end - start).total_seconds())
    times: set[dt.datetime] = set()
    while len(times) < min(TASKS_PER_DAY, max(1, span // 1200)):
        times.add(start + dt.timedelta(seconds=random.randrange(span)))
    return sorted(times)


async def schedule_day_tasks(bot: Bot) -> None:
    key = f"times_{now_tz().date().isoformat()}"
    stored = db.kv_get(key)
    if stored is not None:
        times = [dt.datetime.fromisoformat(s) for s in json.loads(stored)]
    else:
        times = random_times_today()
        db.kv_set(key, json.dumps([t.isoformat() for t in times]))

    for t in times:
        if t <= now_tz():
            continue
        scheduler.add_job(
            send_session_to_everyone, DateTrigger(run_date=t), args=[bot],
            id=f"tasks_{t.isoformat()}",
        )
        log.info("Scheduled sessions at %s", t.isoformat())


async def send_session_to_everyone(bot: Bot) -> None:
    for user_id in db.all_users():
        if user_id in ACTIVE:
            continue
        try:
            await send_session(bot, user_id)
        except Exception as exc:
            log.warning("Can't send session to a user: %s", exc)


async def send_weekly_reports(bot: Bot) -> None:
    """Short weekly feedback, without exposing anyone's results to other users."""
    for user_id in db.all_users():
        summary = db.weekly_summary(user_id)
        if not summary["done"]:
            continue
        weak = summary["weak_topics"]
        focus = (html.escape(weak[0]["topic"]) if weak else "закрепление слов")
        try:
            await bot.send_message(
                user_id,
                "📬 <b>Твой итог недели</b>\n\n"
                f"Занятий: <b>{summary['done']}</b> · Баллов: <b>{summary['points']}</b>\n"
                f"Средний квиз: <b>{summary['avg_quiz']:.1f}/20</b> · Новых слов: <b>{summary['new_words']}</b>\n\n"
                f"🎯 Фокус на следующую неделю: <b>{focus}</b>.\n"
                "Открой /now, когда будет 5 минут — регулярность важнее идеального результата.",
            )
        except Exception as exc:
            log.warning("Can't send weekly report: %s", exc)


# ---------- запуск ----------

async def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    if not BOT_TOKEN:
        raise SystemExit(
            "BOT_TOKEN не задан. Скопируй .env.example в .env и впиши токен от @BotFather."
        )
    db.init_db()

    bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.include_router(router)

    scheduler.add_job(
        schedule_day_tasks, CronTrigger(hour=0, minute=4), args=[bot], id="daily_plan",
    )
    scheduler.add_job(
        send_weekly_reports, CronTrigger(day_of_week="sun", hour=14, minute=30), args=[bot],
        id="weekly_report",
    )
    await schedule_day_tasks(bot)
    scheduler.start()

    await bot.delete_webhook(drop_pending_updates=True)
    log.info("Bot started")
    polling = asyncio.create_task(dp.start_polling(bot))
    if MAX_RUN_MINUTES:  # режим GitHub Actions: гасим себя по расписанию
        await asyncio.sleep(MAX_RUN_MINUTES * 60)
        log.info("MAX_RUN_MINUTES=%s reached, stopping", MAX_RUN_MINUTES)
        polling.cancel()
    try:
        await polling
    except asyncio.CancelledError:
        pass
    await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
