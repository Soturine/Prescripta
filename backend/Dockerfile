# syntax=docker/dockerfile:1.11
FROM python:3.12.16-slim-trixie@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76 AS build

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PATH="/opt/venv/bin:$PATH"

RUN python -m venv /opt/venv

WORKDIR /app/backend

COPY backend/requirements-lock.txt ./requirements-lock.txt
RUN python -m pip install --no-cache-dir --requirement requirements-lock.txt \
    && python -m pip check
# `--build-arg PRESCRIPTA_RESEARCH=false` deixa de fora a biblioteca estatística (cerca de 180 MB).
# O resto funciona igual; só a análise comparativa de pesquisa responde que não está instalada.
ARG PRESCRIPTA_RESEARCH=true
RUN if [ "$PRESCRIPTA_RESEARCH" = false ]; then \
    python -m pip uninstall --yes scikit-learn scipy joblib threadpoolctl narwhals; fi

# Dados de idioma da leitura de imagem (Apache-2.0). São os mesmos resumos de `app/cli/ocr_data.py`.
FROM scratch AS ocr-data
ADD --chmod=444 --checksum=sha256:c4932b937207a9514b7514d518b931a99938c02a28a5a5a553f8599ed58b7deb \
  https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/por.traineddata /opt/ocr-data/
ADD --chmod=444 --checksum=sha256:7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2 \
  https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/eng.traineddata /opt/ocr-data/
ADD --chmod=444 --checksum=sha256:6f2e04d02774a18f01bed44b1111f2cd7f3ba7ac9dc4373cd3f898a40ea6b464 \
  https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/4.1.0/spa.traineddata /opt/ocr-data/

FROM gcr.io/distroless/cc-debian13:nonroot@sha256:147226966a55b5d45e282d5c504872f2b0abcc2ef2a3a7eba44f8e175f872bdd AS base

# CVE-2026-146838 só é alcançável pelos conversores CP1255 e CP1258 da glibc, que a aplicação não usa.
# O Debian ainda não publicou pacote corrigido; sem os módulos, o código vulnerável não é chamado.
FROM build AS base-files
COPY --from=base / /rootfs/
RUN rm /rootfs/usr/lib/x86_64-linux-gnu/gconv/CP1255.so /rootfs/usr/lib/x86_64-linux-gnu/gconv/CP1258.so

FROM scratch AS runtime
COPY --from=base-files /rootfs/ /

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PRESCRIPTA_OCR_DATA_DIR=/opt/ocr-data \
    SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt \
    PATH="/opt/venv/bin:/usr/local/bin:/usr/bin:/bin"

WORKDIR /app/backend

COPY --from=build /usr/local /usr/local
COPY --from=build /opt/venv /opt/venv
COPY --from=ocr-data /opt/ocr-data /opt/ocr-data
COPY --from=build /usr/lib/x86_64-linux-gnu/libffi.so.8* /usr/lib/x86_64-linux-gnu/
COPY --from=build /usr/lib/x86_64-linux-gnu/libsqlite3.so.0* /usr/lib/x86_64-linux-gnu/
COPY --chown=65532:65532 VERSION /app/VERSION
COPY --chown=65532:65532 backend/app ./app
COPY --chown=65532:65532 backend/migrations ./migrations
COPY --chown=65532:65532 backend/alembic.ini ./alembic.ini

USER 65532:65532
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=3s --start-period=20s --retries=5 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/ready', timeout=2).read()"]

ENTRYPOINT ["python", "-m", "uvicorn", "app.main:app"]
CMD ["--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips=127.0.0.1", "--no-access-log"]
