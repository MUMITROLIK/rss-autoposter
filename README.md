# 📰 RSS Autoposter — Авто-постинг новостей в Telegram канал

## Описание

Скрипт читает несколько RSS/Atom лент и автоматически постит новые статьи в Telegram канал.
Проверяет ленты каждые 15 минут. Исключает дубликаты через хэши URL в `posted_history.json`.

## Технологии

- **Python 3.11+**
- `feedparser` — парсинг RSS/Atom лент
- `httpx` — HTTP-запросы к Telegram API
- `schedule` — планировщик
- `python-dotenv` — конфигурация

## Установка

```bash
cd rss_autoposter
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

## Настройка

1. Создайте канал в Telegram и добавьте бота как администратора
2. Заполните `.env`:

```env
TELEGRAM_TOKEN=123456789:ABCdef...
TELEGRAM_CHANNEL=@your_channel
```

3. Отредактируйте список `RSS_FEEDS` в `poster.py`:

```python
RSS_FEEDS = [
    {"name": "Хабр / Python", "url": "https://habr.com/ru/rss/hub/python/articles/", "emoji": "🐍"},
    {"name": "Ваш сайт", "url": "https://yoursite.com/rss.xml", "emoji": "📰"},
]
```

## Запуск

```bash
python poster.py
```

## Примеры использования

В канале появятся посты формата:

```
🐍 Как правильно использовать async/await в Python

Статья о лучших практиках асинхронного программирования...

🔗 Читать полностью

_Источник: Хабр / Python_
```

> **Скриншот:** `[screenshot placeholder]`
