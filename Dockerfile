FROM public.ecr.aws/docker/library/python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOST=0.0.0.0 \
    PORT=4175

RUN groupadd --system --gid 10001 bankvilla \
    && useradd --system --uid 10001 --gid bankvilla --home-dir /app bankvilla

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=10001:10001 server.py index.html app.js styles.css admin.html admin.js admin.css ./
COPY --chown=10001:10001 assets ./assets
RUN mkdir -p /app/data /app/assets/uploads \
    && chown -R 10001:10001 /app/data /app/assets/uploads

USER 10001:10001
EXPOSE 4175
CMD ["python", "server.py"]
