FROM python:3.11-slim

WORKDIR /app

# Install system dependencies needed for Matplotlib & LightGBM
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8006

ENV PORT=8006
ENV PYTHONUNBUFFERED=1

CMD ["uvicorn", "--app-dir", "src", "app:app", "--host", "0.0.0.0", "--port", "8006"]
