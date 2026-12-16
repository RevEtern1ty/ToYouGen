# Run the demo as an unprivileged user with a matching FFmpeg and ffprobe pair.
FROM python:3.14-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    PATH="/opt/venv/bin:$PATH"

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 demo \
    && install -d -o demo -g demo /home/demo/.toyougen-demo

WORKDIR /app
COPY requirements-lock.txt requirements-lock.sha256 ./
RUN sha256sum -c requirements-lock.sha256 \
    && python -m venv /opt/venv \
    && python -m pip install --no-cache-dir --disable-pip-version-check -r requirements-lock.txt \
    && python -m pip check

COPY cli/ ./cli/
COPY core/ ./core/
COPY exceptions/ ./exceptions/
COPY ui/ ./ui/
COPY release.json topics.example.yaml ./

USER demo
CMD ["python", "-m", "ui.demo", "--no-browser"]
