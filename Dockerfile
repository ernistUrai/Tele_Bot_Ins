FROM python:3.11-slim

# Устанавливаем системные зависимости, включая ffmpeg для yt-dlp
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Устанавливаем зависимости Python
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Копируем весь исходный код, включая main.py и cookies.txt
COPY . .

# Cloud Run автоматически передает переменную PORT, которую считывает наш aiohttp сервер
CMD ["python", "ins.py"]