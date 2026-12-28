#!/data/user/0/ai.antigem/files/usr/bin/bash
set -uo pipefail
ROOT="$HOME/projects/mcport"
source "$ROOT/env.sh"
URL="${1:?url}"; NAME="${2:?name}"
SRC="$ROOT/work/$NAME"; LOG="$ROOT/reports/$NAME"; OUT="$ROOT/out"
mkdir -p "$SRC" "$LOG" "$OUT"
echo "### PORT $NAME"
rm -rf "$SRC"; git clone --depth 1 "$URL" "$SRC" >"$LOG/clone.log" 2>&1 || { echo "CLONE_FAIL"; exit 1; }
BF="$SRC/build.gradle"; [ -f "$SRC/build.gradle.kts" ] && BF="$SRC/build.gradle.kts"
grep -qE "net\.fabricmc|fabric-loom" "$BF" && echo "loader=fabric" || { echo "NOT_FABRIC"; exit 2; }
echo "orig_mc=$(grep -hoE '^minecraft_version *= *[0-9a-zA-Z.+-]+' "$SRC/gradle.properties" | cut -d= -f2 | tr -d ' ')"
echo "license=$(head -2 "$SRC"/LICENSE* 2>/dev/null | tr -d '\n' | cut -c1-60)"
python3 "$ROOT/patch.py" "$SRC" || echo "PATCH_WARN"
gradle --no-daemon --console=plain build -p "$SRC" >"$LOG/build.log" 2>&1
RC=$?
echo "build_exit=$RC"
if [ $RC -eq 0 ]; then
  find "$SRC/build/libs" -name '*.jar' ! -name '*-sources*' ! -name '*-dev*' -exec cp {} "$OUT/" \; 2>/dev/null
  ls -la "$OUT" | grep -i "$NAME" | tail -2
else
  grep -E "error:|FAILURE|Unsupported class|Could not (resolve|find)|Cannot|symbol:|location:" "$LOG/build.log" | head -15
fi
