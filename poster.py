"""
Авто-постер новостей из RSS лент в Telegram канал.
Читает несколько RSS лент, постит новые записи в канал,
избегает дубликатов сохраняя историю в JSON файл.
Проверяет ленты каждые 15 минут.
"""

import os
import json
import time
import hashlib
import logging
from datetime import datetime
from pathlib import Path

import httpx
import feedparser
import schedule
from dotenv import load_dotenv

# Загружаем переменные окружения
load_dotenv()

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
TELEGRAM_CHANNEL = os.getenv("TELEGRAM_CHANNEL")  # например: @mychannel или -100123456789

# Файл с историей опубликованных постов
HISTORY_FILE = Path("posted_history.json")

# RSS ленты для мониторинга (можно добавить любые)
RSS_FEEDS = [
    {
        "name": "Хабр / Python",
        "url": "https://habr.com/ru/rss/hub/python/articles/",
        "emoji": "🐍",
    },
    {
        "name": "dev.to / Python",
        "url": "https://dev.to/feed/tag/python",
        "emoji": "💻",
    },
    {
        "name": "Real Python",
        "url": "https://realpython.com/atom.xml",
        "emoji": "📚",
    },
]

# Настраиваем логирование
logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(message)s",
    level=logging.INFO,
    handlers=[
        logging.FileHandler("autoposter.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger(__name__)

# Максимальная длина описания в посте
MAX_DESCRIPTION_LENGTH = 300


def load_history() -> set:
    """Загружает историю опубликованных записей (хэши)."""
    if HISTORY_FILE.exists():
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            return set(json.load(f))
    return set()


def save_history(history: set) -> None:
    """Сохраняет историю опубликованных хэшей в JSON файл."""
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(list(history), f, indent=2)


def get_entry_hash(entry_url: str) -> str:
    """
    Генерирует уникальный хэш для записи RSS по URL.
    Используется для определения дубликатов.
    """
    return hashlib.md5(entry_url.encode()).hexdigest()


def parse_feed(feed_url: str) -> list[dict]:
    """
    Парсит RSS/Atom ленту и возвращает список статей.
    Каждая статья: {title, url, description, published}
    """
    articles = []

    try:
        # feedparser умеет работать с RSS и Atom форматами
        feed = feedparser.parse(feed_url)

        if feed.bozo and not feed.entries:
            logger.warning(f"Ошибка парсинга ленты {feed_url}: {feed.bozo_exception}")
            return []

        for entry in feed.entries:
            title = entry.get("title", "Без заголовка").strip()
            url = entry.get("link", "")

            if not url:
                continue

            # Пробуем получить описание из разных полей
            description = ""
            if hasattr(entry, "summary"):
                description = entry.summary
            elif hasattr(entry, "description"):
                description = entry.description

            # Убираем HTML теги из описания
            description = _strip_html(description)

            # Обрезаем описание до максимальной длины
            if len(description) > MAX_DESCRIPTION_LENGTH:
                description = description[:MAX_DESCRIPTION_LENGTH] + "..."

            # Дата публикации
            published = ""
            if hasattr(entry, "published"):
                published = entry.published
            elif hasattr(entry, "updated"):
                published = entry.updated

            articles.append({
                "title": title,
                "url": url,
                "description": description,
                "published": published,
                "hash": get_entry_hash(url),
            })

    except Exception as e:
        logger.error(f"Ошибка при парсинге ленты {feed_url}: {e}")

    return articles


def _strip_html(text: str) -> str:
    """Удаляет HTML теги из строки."""
    import re
    clean = re.sub(r"<[^>]+>", "", text)
    clean = clean.replace("&nbsp;", " ").replace("&amp;", "&")
    clean = clean.replace("&lt;", "<").replace("&gt;", ">")
    clean = clean.replace("&quot;", '"').replace("&#39;", "'")
    return " ".join(clean.split())  # убираем лишние пробелы


def send_to_channel(message: str) -> bool:
    """
    Отправляет сообщение в Telegram канал.
    Возвращает True при успехе, False при ошибке.
    """
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHANNEL,
        "text": message,
        "parse_mode": "Markdown",
        "disable_web_page_preview": False,  # показываем превью ссылки
    }

    try:
        with httpx.Client(timeout=10) as client:
            resp = client.post(url, json=payload)
            if resp.status_code == 200:
                return True
            else:
                logger.error(f"Ошибка отправки: {resp.status_code} — {resp.text}")
                return False
    except httpx.RequestError as e:
        logger.error(f"Ошибка сети: {e}")
        return False


def format_post(article: dict, feed_emoji: str, feed_name: str) -> str:
    """Форматирует статью для публикации в Telegram канале."""
    title = article["title"]
    url = article["url"]
    description = article["description"]

    lines = [f"{feed_emoji} *{title}*\n"]

    if description:
        lines.append(f"{description}\n")

    lines.append(f"🔗 [Читать полностью]({url})")
    lines.append(f"\n_Источник: {feed_name}_")

    return "\n".join(lines)


def check_and_post() -> None:
    """
    Основная функция: проверяет все RSS ленты и публикует новые статьи.
    """
    logger.info("Начинаем проверку RSS лент...")

    # Загружаем историю опубликованных постов
    posted_hashes = load_history()
    new_count = 0

    for feed_config in RSS_FEEDS:
        feed_name = feed_config["name"]
        feed_url = feed_config["url"]
        feed_emoji = feed_config["emoji"]

        logger.info(f"Проверяем ленту: {feed_name}")

        articles = parse_feed(feed_url)
        logger.info(f"  Найдено статей: {len(articles)}")

        # Публикуем только новые статьи
        for article in articles:
            article_hash = article["hash"]

            if article_hash in posted_hashes:
                continue  # уже публиковали — пропускаем

            # Форматируем и отправляем пост
            message = format_post(article, feed_emoji, feed_name)

            if send_to_channel(message):
                posted_hashes.add(article_hash)
                new_count += 1
                logger.info(f"  ✅ Опубликовано: {article['title'][:60]}")
                time.sleep(2)  # пауза между постами, чтобы не спамить
            else:
                logger.warning(f"  ❌ Не удалось опубликовать: {article['title'][:60]}")

    if new_count > 0:
        logger.info(f"Опубликовано новых постов: {new_count}")
    else:
        logger.info("Новых статей нет")

    # Сохраняем обновлённую историю
    save_history(posted_hashes)


def add_feed(name: str, url: str, emoji: str = "📰") -> None:
    """
    Программно добавляет новую RSS ленту в список мониторинга.
    Использование: вызвать до main() или модифицировать RSS_FEEDS напрямую.
    """
    RSS_FEEDS.append({"name": name, "url": url, "emoji": emoji})
    logger.info(f"Добавлена лента: {name} ({url})")


def main() -> None:
    """Запускает авто-постер с интервалом 15 минут."""
    if not all([TELEGRAM_TOKEN, TELEGRAM_CHANNEL]):
        raise ValueError("Заполните TELEGRAM_TOKEN и TELEGRAM_CHANNEL в .env")

    print(f"📰 RSS авто-постер запущен")
    print(f"📡 Канал: {TELEGRAM_CHANNEL}")
    print(f"📋 Лент: {len(RSS_FEEDS)}")
    for feed in RSS_FEEDS:
        print(f"   {feed['emoji']} {feed['name']}")
    print(f"⏱️  Проверка каждые 15 минут\n")

    # Первая проверка сразу при запуске
    check_and_post()

    # Планируем повторные проверки каждые 15 минут
    schedule.every(15).minutes.do(check_and_post)

    while True:
        schedule.run_pending()
        time.sleep(60)


if __name__ == "__main__":
    main()
