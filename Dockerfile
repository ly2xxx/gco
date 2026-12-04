FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY . /app

RUN groupadd --gid 1000 gco \
    && useradd --uid 1000 --gid 1000 --create-home --shell /usr/sbin/nologin gco \
    && chown -R gco:gco /app

USER gco

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request; assert urllib.request.urlopen('http://localhost:8501/_stcore/health', timeout=3).read() == b'ok'"

CMD ["streamlit", "run", "streamlit_app.py", "--server.port=8501", "--server.address=0.0.0.0"]
