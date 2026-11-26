"""Конфигурация бота: всё читается из .env (шаблон — .env.example)."""
import os

from dotenv import load_dotenv

load_dotenv()

# --- Telegram ---
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()

# --- OpenRouter (OpenAI-совместимый API: проверка письменной части и ИИ-собеседник) ---
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
OPENROUTER_BASE_URL = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").strip()
# Список моделей через запятую: если одна перегружена/молчит — пробуется следующая
OPENROUTER_MODELS = [
    m.strip()
    for m in os.getenv(
        "OPENROUTER_MODELS",
        "baidu/ernie-5.5-flash-preview:free,nvidia/nemotron-3.5-lightning:free,"
        "recursive/flint-v1.0:free,openrouter/free",
    ).split(",")
    if m.strip()
]

# --- База данных ---
DB_PATH = os.getenv("DB_PATH", "bot.db")

# --- Расписание: TASKS_PER_DAY случайных моментов внутри окна [START, END) ---
TASKS_PER_DAY = int(os.getenv("TASKS_PER_DAY", "2"))
WINDOW_START_HOUR = int(os.getenv("WINDOW_START_HOUR", "10"))
WINDOW_END_HOUR = int(os.getenv("WINDOW_END_HOUR", "15"))
TIMEZONE = os.getenv("TIMEZONE", "").strip()  # например "Europe/Moscow"; пусто = время компьютера

# Авто-остановка через N минут после старта (для GitHub Actions). 0 = работать бесконечно
MAX_RUN_MINUTES = int(os.getenv("MAX_RUN_MINUTES", "0") or "0")

# --- Баллы ---
QUIZ_QUESTION_POINTS = 5    # за верный ответ на вопрос квиза с первой попытки
WRITING_POINTS = 15         # за письменное задание, одобренное ИИ
MAX_SESSION_POINTS = 4 * QUIZ_QUESTION_POINTS + WRITING_POINTS  # 35
