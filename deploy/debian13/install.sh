#!/bin/sh
set -eu
# Keep DISPLAY, XAUTHORITY, desktop bus, input and scaling settings.
unset PYTHONHOME PYTHONPATH VIRTUAL_ENV LD_LIBRARY_PATH LD_PRELOAD
unset QT_PLUGIN_PATH QT_QPA_PLATFORM_PLUGIN_PATH QT_QPA_PLATFORM QT_API
unset QML_IMPORT_PATH QML2_IMPORT_PATH QT_QPA_PLATFORMTHEME QT_STYLE_OVERRIDE
export PATH=/usr/bin:/bin
export QT_QPA_PLATFORM=xcb
export PIP_CONFIG_FILE=/dev/null
exec /usr/bin/python3 -I "$(dirname "$0")/install.py" "$@"
