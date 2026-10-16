# Test i uruchamianie na Linuksie.
#   docker build -t sound-matcher .
#   docker run --rm sound-matcher                                   # testy
#   docker run --rm -it -v "$PWD/in:/data/in" -v "$PWD/out:/data/out" -w /data sound-matcher \
#       sound-matcher-run "in/zrodlo.mp4" "in/obraz.mkv" out
FROM python:3.13-slim-trixie
COPY --from=ghcr.io/astral-sh/uv:0.10.9 /uv /uvx /bin/

RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg \
 && rm -rf /var/lib/apt/lists/*

ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_COMPILE_BYTECODE=1
WORKDIR /app

# najpierw same zależności (osobna warstwa, nie przebudowuje się przy zmianach kodu)
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-install-project

COPY sound_matcher ./sound_matcher
COPY tests ./tests
COPY sound-matcher sound-matcher.bat build_dist.py ./
RUN uv sync --locked \
 && chmod +x sound-matcher \
 && ln -s /app/sound-matcher /usr/local/bin/sound-matcher-run

CMD ["uv", "run", "pytest", "-q"]
