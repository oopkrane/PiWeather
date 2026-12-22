#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
[[ -x "$ROOT/.venv/bin/python" ]] || { echo 'Run install-pi.sh first'; exit 1; }
mkdir -p "$HOME/.config/autostart"
# An explicit argument also allows installation over SSH before desktop login.
MODE="${1:-auto}"
if [[ "$MODE" == auto ]]; then
  if [[ "${XDG_CURRENT_DESKTOP:-}" == *labwc* ]] || pgrep -x labwc >/dev/null; then
    MODE=labwc
  elif pgrep -x wayfire >/dev/null; then
    MODE=wayfire
  elif [[ -z "${XDG_CURRENT_DESKTOP:-}" ]] && command -v labwc >/dev/null; then
    MODE=labwc
  else
    MODE=xdg
  fi
fi
case "$MODE" in labwc|wayfire|xdg) ;; *) echo 'Usage: setup-autostart.sh [auto|labwc|wayfire|xdg]'; exit 1 ;; esac
if [[ "$MODE" == labwc ]]; then
  mkdir -p "$HOME/.config/labwc"
  AUTOSTART="$HOME/.config/labwc/autostart"
  touch "$AUTOSTART"
  if ! grep -Fq '# PiWeather' "$AUTOSTART"; then
    printf '\n# PiWeather\nbash %q &\n' "$ROOT/scripts/run-pi.sh" >> "$AUTOSTART"
  fi
elif [[ "$MODE" == wayfire ]]; then
  "$ROOT/.venv/bin/python" - "$ROOT/scripts/run-pi.sh" <<'PY'
import configparser, pathlib, shlex, sys
path = pathlib.Path.home()/'.config/wayfire.ini'
config = configparser.ConfigParser(interpolation=None, strict=False)
config.read(path)
if not config.has_section('autostart'):
    config.add_section('autostart')
config.set('autostart', 'piweather', 'bash '+shlex.quote(sys.argv[1]))
path.parent.mkdir(parents=True, exist_ok=True)
if path.exists():
    path.with_suffix('.ini.piweather-backup').write_bytes(path.read_bytes())
with path.open('w') as stream:
    config.write(stream)
PY
else
  # Desktop Exec quoting: escape reserved characters in a path.
  ESCAPED="${ROOT//\\/\\\\}"
  ESCAPED="${ESCAPED//\"/\\\"}"
  ESCAPED="${ESCAPED//\$/\\\$}"
  ESCAPED="${ESCAPED//\`/\\\`}"
  ESCAPED="${ESCAPED//%/%%}"
  cat > "$HOME/.config/autostart/piweather.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=PiWeather
Exec=bash "$ESCAPED/scripts/run-pi.sh"
Terminal=false
X-GNOME-Autostart-enabled=true
EOF
fi
printf '%s\n' 'Autostart installed for this user. Enable desktop auto-login using sudo raspi-config, then reboot.'
