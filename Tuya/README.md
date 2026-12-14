### Setting it up

su -s /bin/bash - node-red
NRHOME=$(getent passwd node-red | cut -d: -f6)
python3 -m venv "$NRHOME/tuya-venv"
"$NRHOME/tuya-venv/bin/pip" install tinytuya
mkdir -p "$NRHOME/tuya/toshiba"
chmod 700 tuya/toshiba/irremote.py
