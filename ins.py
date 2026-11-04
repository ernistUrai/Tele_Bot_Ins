import os
import time
import random

import asyncio
import logging
import yt_dlp
from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, FSInputFile
from aiogram.filters import Command
from aiogram.client.session.aiohttp import AiohttpSession
from dotenv import load_dotenv

load_dotenv()  # Загружаем переменные окружения из .env файла

# Вставьте ваш токен от @BotFather
TOKEN = os.getenv("BOT_TOKEN")

logging.basicConfig(level=logging.INFO)

session = AiohttpSession()
bot = Bot(token=TOKEN, session=session)
dp = Dispatcher()

DOWNLOAD_DIR = "downloads"
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

def download_instagram_video(url: str) -> str:
    """Скачивает видео и Reels из Instagram без авторизации."""
    # Делаем паузу от 1 до 3 секунд, чтобы снизить риск ошибки 429
    time.sleep(random.uniform(1.0, 3.0))
    
    ydl_opts = {
        'outtmpl': os.path.join(DOWNLOAD_DIR, '%(id)s.%(ext)s'),
        'format': 'best',
        'quiet': True,
        'no_warnings': True,
    }
    
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        filename = ydl.prepare_filename(info)
        return filename

@dp.message(Command("start"))
async def cmd_start(message: Message):
    await message.answer(
        "👋 Привет! Я бот для скачивания **видео и Reels** из Instagram.\n\n"
        "Просто отправь мне ссылку на публикацию или рилс, и я пришлю видео!"
    )

@dp.message(F.text.contains("instagram.com"))
async def handle_instagram_link(message: Message):
    url = message.text.strip()
    status_msg = await message.answer("⏳ Скачиваю видео, подождите...")
    
    filename = None
    try:
        filename = await asyncio.to_thread(download_instagram_video, url)
        
        if filename and os.path.exists(filename):
            video = FSInputFile(filename)
            await message.answer_video(video=video, caption="Вот ваше видео! 📥")
            await status_msg.delete()
        else:
            await status_msg.edit_text("❌ Не удалось найти файл после скачивания.")
            
    except Exception as e:
        logging.error(f"Ошибка: {e}")
        await status_msg.edit_text("❌ Ошибка при скачивании. Убедитесь, что это публичное видео или Reels.")
    finally:
        if filename and os.path.exists(filename):
            try:
                os.remove(filename)
            except:
                pass

@dp.message()
async def handle_other(message: Message):
    await message.answer("Пожалуйста, отправьте ссылку на видео или Reels из Instagram.")

async def main():
    print("Бот запущен!")
    while True:
        try:
            await dp.start_polling(bot)
        except Exception as e:
            await asyncio.sleep(5)

if __name__ == "__main__":
    asyncio.run(main())