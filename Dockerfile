# Test i uruchamianie na Linuksie.
#   docker build -t sound-matcher .
#   docker run --rm sound-matcher                                   # testy
#   docker run --rm -it -v "$PWD/in:/data/in" -v "$PWD/out:/data/out" -w /data sound-matcher \
#       ./sound-matcher-run "in/zrodlo.mp4" "in/obraz.mkv" out
FROM python:3.13-slim-trixie

RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt requirements-dev.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-dev.txt

COPY sound_matcher ./sound_matcher
COPY tests ./tests
COPY pytest.ini sound-matcher ./
RUN chmod +x sound-matcher && ln -s /app/sound-matcher /usr/local/bin/sound-matcher-run

CMD ["python", "-m", "pytest", "-q"]
