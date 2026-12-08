# shellcheck shell=bash
# Windows for the shell tools (System Update, codecs); sourced only.

dialog() {        # zenity's options and answers; inside Wheelhouse when started from it
  if [ -n "${EVENKEEL_OS_PANEL:-}" ]; then /usr/libexec/evenkeel-os-dialog "$@"; else zenity "$@"; fi
}

width() {         # $1 grown with the text size, as Wheelhouse's windows are (at most what fits 1366 x 768)
  awk -v n="$1" -v s="$(gsettings get org.gnome.desktop.interface text-scaling-factor 2>/dev/null)" \
    'BEGIN { if (s + 0 < 1) s = 1; w = int(n * s + 0.5); print (w > 1200 ? 1200 : w) }'
}
