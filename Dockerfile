# Imagem do Assistente de Sessão para rodar num servidor (modo servidor).
ARG BASE=python:3.12-slim
FROM ${BASE}

ARG WHISPER=small
ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    ASSISTENTE_SERVIDOR=1 \
    ASSISTENTE_DADOS=/dados \
    ASSISTENTE_WHISPER=${WHISPER} \
    HF_HOME=/modelos \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-por \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

# Baixa o modelo de transcrição já na construção da imagem (a primeira transcrição não espera download).
RUN python -c "from faster_whisper import WhisperModel; WhisperModel('${WHISPER}', device='cpu', compute_type='int8')"

COPY . .
RUN useradd -m app && mkdir -p /dados && chown -R app /dados /modelos
USER app
VOLUME /dados
EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health',timeout=4).status==200 else 1)"

CMD ["sh", "-c", "python -m core.servidor && exec streamlit run app.py --server.address 0.0.0.0 --server.port 8501 --server.headless true"]
