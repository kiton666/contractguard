FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    CONTRACTGUARD_MODE=hash \
    PORT=8000

WORKDIR /app

RUN groupadd --system app \
    && useradd --system --gid app --create-home app

# 可选组件用构建参数控制，默认镜像只含 hash 模式依赖（体积小、启动即用）：
#   docker build --build-arg INSTALL_BGE=true -t contractguard:bge .
#   docker build --build-arg INSTALL_OCR=true -t contractguard:ocr .
ARG INSTALL_BGE=false
ARG INSTALL_OCR=false

COPY requirements.txt requirements-app.txt requirements-bge.txt requirements-ocr.txt ./
RUN pip install --no-cache-dir -r requirements-app.txt \
    && if [ "$INSTALL_BGE" = "true" ]; then pip install --no-cache-dir -r requirements-bge.txt; fi \
    && if [ "$INSTALL_OCR" = "true" ]; then pip install --no-cache-dir -r requirements-ocr.txt; fi

COPY src ./src
COPY app ./app
COPY scripts ./scripts
COPY data ./data
COPY README.md ./

RUN chown -R app:app /app
USER app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ.get('PORT', '8000') + '/api/health', timeout=3)"

CMD ["sh", "-c", "python app/main.py --host 0.0.0.0 --port ${PORT:-8000}"]
