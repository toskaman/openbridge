# OpenBridge demo edition in a container (Python standard library only).
#
#   docker run --rm -p 127.0.0.1:18765:18765 ghcr.io/toskaman/openbridge:latest
#   then open http://127.0.0.1:18765
#
# Publish the port on 127.0.0.1 only: OpenBridge answers requests addressed to 127.0.0.1:18765 and nothing else.
# The image runs the demo edition (public models only, see src/runtime/edition.py). A container cannot see your
# home network's Bluetooth or multicast discovery by default, so it is meant for trying OpenBridge, the offline demo
# and the API; for real devices use the Windows download or run from source.
# Base image pinned by digest (Docker Hub, 2026-12-11). Keep comments off the FROM line:
# trailing words parse as extra arguments and Docker rejects the instruction.
FROM python:3.14-slim@sha256:03d49e06b761277805c529646a538515c22d7b1e2240fc62b704b0e027a2ae2e

LABEL org.opencontainers.image.title="OpenBridge (demo edition)" \
      org.opencontainers.image.source="https://github.com/toskaman/openbridge" \
      org.opencontainers.image.licenses="AGPL-3.0-only" \
      org.opencontainers.image.description="Local, owner-approved control of the devices you already own. Demo edition: public models only."

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    OB_EDITION=demo \
    OB_HOST=0.0.0.0

RUN useradd --create-home --uid 10001 openbridge
WORKDIR /app
COPY src ./src
COPY config ./config
COPY docs/schemas ./docs/schemas
COPY docs/tutorials ./docs/tutorials
COPY docs/INSTALL_FACTS.json docs/TROUBLESHOOTING.md docs/TROUBLESHOOTING.fr.md ./docs/
COPY docs/evidence/demo-replay-s5-s5b.json ./docs/evidence/demo-replay-s5-s5b.json
COPY LICENSE README.md README.fr.md CHANGELOG.md pyproject.toml ./
COPY .github/SECURITY.md ./SECURITY.md
COPY LICENSES ./LICENSES
RUN printf 'demo\n' > EDITION \
 && printf '#!/bin/sh\nPYTHONPATH=/app exec python -P -m src.cli "$@"\n' > /usr/local/bin/openbridge \
 && chmod +x /usr/local/bin/openbridge \
 && python -m compileall -q src

USER openbridge
EXPOSE 18765
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import http.client; c=http.client.HTTPConnection('127.0.0.1', 18765, timeout=4); c.request('GET', '/', headers={'Host': '127.0.0.1:18765'}); raise SystemExit(0 if c.getresponse().status == 200 else 1)"]
CMD ["python", "-P", "-m", "src.server", "--port", "18765"]
