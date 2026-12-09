import asyncio
import logging
import os
import re
import tempfile
from pathlib import Path
from dotenv import load_dotenv
load_dotenv()

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import FSInputFile, Message
from yt_dlp import YoutubeDL

BOT_TOKEN = '9229197087:AAHB2HSancTbQkGo4j0XR43WapWBIp2mZ8s'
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
    bot = Bot(BOT_TOKEN)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())