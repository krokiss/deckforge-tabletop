FROM python:3.11-slim-bookworm

WORKDIR /app

# LanguageTool runs on the server (never in the browser), so the image needs
# Java 17+ and the language_tool_python package.
RUN apt-get update \
    && apt-get install -y --no-install-recommends openjdk-17-jre-headless \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir language_tool_python==4.0.0

# Download the LanguageTool files at build time into the default cache
# folder, so the live site can run grammar checks without downloading them
# on every start.
ENV LTP_PATH=/opt/languagetool
RUN python -c "import language_tool_python as lt; lt.LanguageTool('en-US').close()"

COPY . .

# Start the hosted LanguageTool server, then DeckForge, from the entrypoint.
RUN chmod +x docker-entrypoint.sh

EXPOSE 8420

# $PORT (set by Render/Railway/etc.) is honored by server.py automatically.
ENTRYPOINT ["/app/docker-entrypoint.sh"]
