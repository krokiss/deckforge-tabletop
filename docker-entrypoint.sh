#!/bin/sh
# Start the hosted LanguageTool server inside this image, then start DeckForge.
# DeckForge connects to it through LANGUAGETOOL_URL, so all grammar checks and
# review summaries use the LanguageTool service hosted in this container.
#
# LanguageTool loads its rules on the first check. That takes a long time on a
# small container, so this script does not wait for it. The web server starts
# at once and warms LanguageTool in a background thread (see server.py). When a
# person saves an exercise, the review waits for LanguageTool to be ready.
set -e

LT_PORT="${LANGUAGETOOL_PORT:-8010}"
LT_ROOT="${LTP_PATH:-/opt/languagetool}"
LT_JAR="$LT_ROOT/LanguageTool-6.8/languagetool-server.jar"

if [ "${LANGUAGETOOL_HOSTED:-1}" = "1" ] && [ -f "$LT_JAR" ]; then
  # Java on a 512 MB container defaults to a 128 MB heap, which is too small
  # for LanguageTool checks. Give it a fixed heap that fits the container.
  JAVA_OPTS="${LANGUAGETOOL_JAVA_OPTS:--Xms32m -Xmx288m}"
  java $JAVA_OPTS -cp "$LT_JAR" org.languagetool.server.HTTPServer -p "$LT_PORT" >/tmp/languagetool.log 2>&1 &
  export LANGUAGETOOL_URL="${LANGUAGETOOL_URL:-http://127.0.0.1:$LT_PORT}"
fi

exec python server.py --host 0.0.0.0
