import os
import asyncio
import logging
import random
import time
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command
import yt_dlp
from aiohttp import web

# Настройка логирования
logging.basicConfig(level=logging.INFO)

# Загрузка переменных окружения из .env файла (для локального запуска)
load_dotenv()

TOKEN = os.getenv("BOT_TOKEN")

if not TOKEN:
    raise ValueError("❌ Токен бота не найден! Убедитесь, что переменная BOT_TOKEN задана.")

bot = Bot(token=TOKEN)
dp = Dispatcher()

DOWNLOAD_DIR = "downloads"
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

def download_instagram_video(url: str) -> str:
    """Скачивает видео или Reels из Instagram с помощью yt-dlp."""
    # Небольшая случайная пауза для снижения риска ошибки 429
    time.sleep(random.uniform(1.0, 2.0))
    
    ydl_opts = {
        'outtmpl': os.path.join(DOWNLOAD_DIR, '%(id)s.%(ext)s'),
        'format': 'best',
        'quiet': True,
        'no_warnings': True,
        'cookiefile': 'cookies.txt',  # Указываем файл с куки
        'http_headers': {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
        }
    }
    
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        filename = ydl.prepare_filename(info)
        return filename

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await message.answer(
        "Привет! 👋 Отправь мне ссылку на Instagram Reels или пост, и я скачаю для тебя видео."
    )

@dp.message(F.text.contains("instagram.com"))
async def handle_instagram_link(message: types.Message):
    url = message.text.strip()
    processing_msg = await message.answer("⏳ Скачиваю видео из Instagram, подождите...")
    
    video_path = None
    try:
        # Запускаем скачивание в отдельном потоке, чтобы не блокировать бота
        loop = asyncio.get_running_loop()
        video_path = await loop.run_in_executor(None, download_instagram_video, url)
        
        if video_path and os.path.exists(video_path):
            await message.answer_video(types.FSInputFile(video_path))
            await processing_msg.delete()
        else:
            await message.answer("❌ Не удалось найти видео по этой ссылке.")
            await processing_msg.delete()
    except Exception as e:
        logging.error(f"Ошибка при скачивании: {e}")
        await message.answer(f"❌ Произошла ошибка при скачивании: {e}")
        try:
            await processing_msg.delete()
        except:
            pass
    finally:
        # Удаляем файл после отправки, чтобы не забивать диск
        if video_path and os.path.exists(video_path):
            try:
                os.remove(video_path)
            except Exception as e:
                logging.error(f"Ошибка при удалении файла: {e}")

# Простейший веб-сервер на aiohttp для прохождения проверки порта на Render (Free Web Service)
async def handle_ping(request):
    return web.Response(text="Bot is running!")

async def start_web_server():
    app = web.Application()
    app.router.add_get("/", handle_ping)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", 10000))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logging.info(f"Веб-сервер успешно запущен на порту {port}")

async def main():
    # Запускаем веб-сервер для Render
    await start_web_server()
    # Запуск бота в режиме long-polling
    logging.info("Бот запущен и ожидает сообщений...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logging.info("Бот остановлен.")