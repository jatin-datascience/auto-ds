# Dockerfile — the recipe to build the AutoDS backend image.
# Build:  docker build -t autods-backend .
# Run:    docker run --rm -p 8000:8000 --env-file .env -v autods-data:/app/data autods-backend

# 1) Start from an official, small Python image (same Python version as our laptop)
FROM python:3.13-slim

# 2) Python settings for containers
#    PYTHONDONTWRITEBYTECODE: don't create __pycache__/.pyc files inside the image
#    PYTHONUNBUFFERED: print logs immediately (otherwise `docker logs` can look empty)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# 3) Every following command runs inside /app in the container
WORKDIR /app

# 4) Install dependencies FIRST, before copying our code.
#    Docker caches each step (layer). requirements.txt rarely changes, so editing
#    app code later re-uses this slow pip layer instead of reinstalling everything.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 5) Now copy our application code (changes often -> cheap layer at the end)
COPY app ./app

# 6) Security: don't run as root. Create a normal user that owns only the data folder.
RUN useradd --create-home --shell /usr/sbin/nologin appuser \
    && mkdir -p /app/data/runs \
    && chown -R appuser:appuser /app/data
USER appuser

# 7) Documentation: the app listens on port 8000 (publishing happens with -p at run time)
EXPOSE 8000

# 8) Docker checks /health every 30s; 3 failures in a row -> container marked "unhealthy".
#    Uses Python's urllib because the slim image has no curl.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')" || exit 1

# 9) The command that runs when the container starts.
#    --host 0.0.0.0 = listen on all network interfaces. With the default 127.0.0.1
#    the server would only be reachable from INSIDE the container.
#    No --reload: that is for development only.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
