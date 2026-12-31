FROM node:26.15.1-bookworm-slim AS web
WORKDIR /src
RUN --mount=type=bind,target=/input --mount=type=secret,id=ca \
    set -e; if [ -e /run/secrets/ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/ca; fi; \
    cp -r /input/package*.json /input/src /input/public /input/index.html /input/tsconfig.json .; \
    npm ci --no-audit --no-fund && npm run build

FROM python:3.12.16-slim-trixie
WORKDIR /app
ENV PATH="/opt/dns/bin:${PATH}" DNS_DATA=/data DNS_BIND=0.0.0.0 PYTHONDONTWRITEBYTECODE=1
# One installation layer avoids repeating multi-gigabyte tools on Docker's vfs driver.
RUN --mount=type=bind,target=/input --mount=type=bind,from=web,source=/src/dist,target=/site --mount=type=secret,id=ca \
    set -eu; if [ -e /run/secrets/ca ]; then export PIP_CERT=/run/secrets/ca CURL_CA_BUNDLE=/run/secrets/ca; fi; \
    apt-get update && apt-get install -y --no-install-recommends curl xz-utils libx11-6 libxrender1 libxfixes3 libxi6 libxkbcommon0 libgl1 libsm6 libxext6 libxxf86vm1 libxcursor1 libxrandr2 libxinerama1 libcurl3t64-gnutls libmms0 fonts-dejavu-core tzdata; \
    cp -r /input/production /input/serve.py /input/requirements.txt /input/native.py /input/native-lock.json .; \
    cp -r /site ./dist; \
    pip install --no-cache-dir --require-hashes -r requirements.txt; \
    python native.py --prefix /opt/dns --cache /tmp/dns-cache; \
    blender --version && ffmpeg -version && mediainfo --version; \
    useradd -m -u 10101 studio && mkdir /data && chown -R studio:studio /data /app; \
    python -c "import shutil;shutil.rmtree('/tmp/dns-cache');shutil.rmtree('/var/lib/apt/lists')"
USER studio
EXPOSE 3000
CMD ["python","serve.py"]
