import asyncio
import logging
import os
import re
import sqlite3
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware, Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart
from aiogram.types import FSInputFile, Message, TelegramObject
from dotenv import load_dotenv
from yt_dlp import YoutubeDL

load_dotenv()

BOT_TOKEN = "9229197087:AAHB2HSancTbQkGo4j0XR43WapWBIp2mZ8s"
ADMIN_ID = "6015160130"
DB_PATH = os.getenv("DB_PATH", "/tmp/bot_stats.db")
COOKIES_FILE = os.getenv("COOKIES_FILE", "cookies.txt")  # нужен для сторис
MAX_SIZE = 50 * 1024 * 1024  # лимит Telegram Bot API для отправки файлов

INSTA_RE = re.compile(
    r"https?://(?:www\.)?instagram\.com/(?:p|reel|reels|tv|stories)/\S+",
    re.IGNORECASE,
)
VIDEO_EXT = {".mp4", ".mov", ".webm", ".mkv"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}

logging.basicConfig(level=logging.INFO)
dp = Dispatcher()
semaphore = asyncio.Semaphore(3)  # не более 3 загрузок одновременно


def init_db() -> None:
    db_file = Path(DB_PATH)
    db_file.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                last_seen TEXT NOT NULL
            )
            """
        )
        conn.commit()


def track_user(message: Message) -> None:
    if not message.from_user:
        return
    u = message.from_user
    now = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT INTO users (user_id, username, first_name, last_seen)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username = excluded.username,
                first_name = excluded.first_name,
                last_seen = excluded.last_seen
            """,
            (u.id, u.username, u.first_name, now),
        )
        conn.commit()


def get_stats() -> tuple[int, int]:
    now = datetime.now(timezone.utc).timestamp()
    day_ago_iso = datetime.fromtimestamp(now - 86400, tz=timezone.utc).isoformat()
    with sqlite3.connect(DB_PATH) as conn:
        total = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        active_24h = conn.execute(
            "SELECT COUNT(*) FROM users WHERE last_seen >= ?",
            (day_ago_iso,),
        ).fetchone()[0]
    return total, active_24h


class TrackUserMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if isinstance(event, Message):
            await asyncio.to_thread(track_user, event)
        return await handler(event, data)


dp.message.middleware(TrackUserMiddleware())


def download(url: str, out_dir: str) -> list[Path]:
    opts = {
        "outtmpl": f"{out_dir}/%(id)s.%(ext)s",
        "format": "best[ext=mp4]/best",
        "quiet": True,
        "noprogress": True,
    }
    if Path(COOKIES_FILE).exists():
        opts["cookiefile"] = COOKIES_FILE
    with YoutubeDL(opts) as ydl:
        ydl.download([url])
    return sorted(p for p in Path(out_dir).iterdir() if p.is_file())


@dp.message(CommandStart())
async def start(message: Message):
    await message.answer(
        "Привет! Отправь мне ссылку на Instagram:\n"
        "• пост или Reels с видео\n"
        "• сторис (instagram.com/stories/...)\n\n"
        "и я пришлю видео."
    )


@dp.message(Command("stats"))
async def stats_handler(message: Message):
    if not ADMIN_ID or not message.from_user or message.from_user.id != ADMIN_ID:
        return
    total, active_24h = await asyncio.to_thread(get_stats)
    await message.answer(
        f"📊 Статистика бота:\n"
        f"• Всего пользователей: {total}\n"
        f"• Активных за 24 часа: {active_24h}"
    )


@dp.message(F.text.regexp(INSTA_RE))
async def handle_link(message: Message):
    url = INSTA_RE.search(message.text).group(0)
    status = await message.answer("⏳ Скачиваю...")

    async with semaphore:
        with tempfile.TemporaryDirectory() as tmp:
            try:
                files = await asyncio.to_thread(download, url, tmp)
            except Exception as e:
                logging.exception("download failed")
                hint = ""
                if "stories" in url and not Path(COOKIES_FILE).exists():
                    hint = "\nДля сторис нужен файл cookies.txt."
                elif "login" in str(e).lower() or "private" in str(e).lower():
                    hint = "\nВозможно, аккаунт закрытый или нужен вход (cookies.txt)."
                await status.edit_text(f"❌ Не удалось скачать.{hint}")
                return

            if not files:
                await status.edit_text("❌ Видео не найдено.")
                return

            for f in files:
                if f.stat().st_size > MAX_SIZE:
                    await message.answer(f"⚠️ {f.name} больше 50 МБ — Telegram не даёт отправить.")
                    continue
                if f.suffix.lower() in VIDEO_EXT:
                    await message.answer_video(FSInputFile(f), supports_streaming=True)
                elif f.suffix.lower() in IMAGE_EXT:
                    await message.answer_photo(FSInputFile(f))
                else:
                    await message.answer_document(FSInputFile(f))

    await status.delete()


@dp.message()
async def fallback(message: Message):
    await message.answer("Пришли ссылку на пост, Reels или сторис из Instagram.")


async def main():
    if not BOT_TOKEN:
        raise SystemExit("Задай переменную окружения BOT_TOKEN")
    init_db()
    bot = Bot(BOT_TOKEN)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())