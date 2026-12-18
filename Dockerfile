FROM python:3.12-slim
WORKDIR /studio
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr && rm -rf /var/lib/apt/lists/*
COPY tessdata tessdata
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py provider.py studio.html rates.json ./
COPY prompts prompts
ENV BIND=0.0.0.0
CMD ["python","app.py"]
