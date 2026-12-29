#!/bin/sh
# Start the hosted LanguageTool server inside this image, then start DeckForge.
# DeckForge connects to it through LANGUAGETOOL_URL, so all grammar checks and
# review summaries use the LanguageTool service hosted in this container.
set -e

LT_PORT="${LANGUAGETOOL_PORT:-8010}"
LT_ROOT="${LTP_PATH:-/opt/languagetool}"
LT_JAR="$LT_ROOT/LanguageTool-6.8/languagetool-server.jar"

if [ "${LANGUAGETOOL_HOSTED:-1}" = "1" ] && [ -f "$LT_JAR" ]; then
  java -cp "$LT_JAR" org.languagetool.server.HTTPServer -p "$LT_PORT" >/tmp/languagetool.log 2>&1 &
  export LANGUAGETOOL_URL="${LANGUAGETOOL_URL:-http://127.0.0.1:$LT_PORT}"
  i=0
  while [ "$i" -lt 60 ]; do
    if python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:$LT_PORT/v2/languages', timeout=2)" >/dev/null 2>&1; then
      break
    fi
    i=$((i + 1))
    sleep 1
  done
fi

exec python server.py --host 0.0.0.0
