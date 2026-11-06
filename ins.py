import asyncio
import os
import logging
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import CommandStart
from aiohttp import web
from dotenv import load_dotenv
import yt_dlp

load_dotenv()
TOKEN = os.getenv("BOT_TOKEN")

if not TOKEN:
    raise ValueError("Не найден BOT_TOKEN в переменных окружения или файле .env!")

bot = Bot(token=TOKEN)
dp = Dispatcher()

DOWNLOAD_DIR = "downloads"
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

# Веб-сервер для поддержания активности на Render (чтобы бот не засыпал)
async def handle_ping(request):
    return web.Response(text="Bot is running and alive!")

async def web_server():
    app = web.Application()
    app.router.add_get("/", handle_ping)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", 8080))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()

@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    await message.answer(
        "Привет! Отправь мне ссылку на пост, Reels или видео из Instagram, и я скачаю его для тебя."
    )

@dp.message(F.text.contains("instagram.com"))
async def download_instagram(message: types.Message):
    url = message.text.strip()
    processing_msg = await message.answer("⏳ Скачиваю видео из Instagram, подождите...")

    ydl_opts = {
        'outtmpl': os.path.join(DOWNLOAD_DIR, '%(id)s.%(ext)s'),
        'format': 'best',
        'quiet': True,
        'no_warnings': True,
        'cookiefile': 'cookies.txt',  # Обязательно для обхода ошибки 429
        'http_headers': {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36',
        }
    }

    try:
        def download_video():
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                return ydl.prepare_filename(info)

        # Выполняем загрузку в отдельном потоке, чтобы не блокировать бота
        file_path = await asyncio.to_thread(download_video)

        if os.path.exists(file_path):
            video_file = types.FSInputFile(file_path)
            await message.answer_video(video_file)
            try:
                await bot.delete_message(chat_id=message.chat.id, message_id=processing_msg.message_id)
            except Exception:
                pass
            
            # Удаляем локальный файл после отправки
            try:
                os.remove(file_path)
            except Exception:
                pass
        else:
            await message.answer("❌ Не удалось найти скачанный файл.")
    except Exception as e:
        logging.error(f"Ошибка при скачивании: {e}")
        await message.answer(f"❌ Произошла ошибка при скачивании:\n`{e}`", parse_mode="Markdown")
        try:
            await bot.delete_message(chat_id=message.chat.id, message_id=processing_msg.message_id)
        except Exception:
            pass

async def main():
    logging.basicConfig(level=logging.INFO)
    # Запускаем веб-сервер в фоне
    asyncio.create_task(web_server())
    # Запускаем поллинг бота
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())