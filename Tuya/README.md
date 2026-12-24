# Tuya local control

Scripts for getting Tuya / Grid Connect local keys and controlling devices on
the LAN without the cloud.

- `tuya_keys.py` – logs in once with the Smart Life app's QR code and saves
  every device's id and local key to `tuya_keys.json`.
- `tuya_fan.py` – controls fans locally (on/off, speed, oscillation, mode),
  with JSON output for Node-RED.

Both scripts expect a Python virtual environment at `../tuya-venv` (one level
above this folder). Their shebang lines point there.

## 1. Create the venv

On Debian/Ubuntu, install the venv module if you haven't already:

```sh
sudo apt install python3-venv
```

Then, from this folder:

```sh
python3 -m venv ../tuya-venv
```

## 2. Install the packages

```sh
../tuya-venv/bin/pip install --upgrade pip
../tuya-venv/bin/pip install tinytuya tuya-device-sharing-sdk qrcode
```

| Package | Used by |
|---|---|
| `tinytuya` | `tuya_fan.py` (local control), `python -m tinytuya scan` |
| `tuya-device-sharing-sdk` | `tuya_keys.py` (QR login, local keys) |
| `qrcode` | `tuya_keys.py` (prints the login QR code) |

## 3. Make the scripts executable

```sh
chmod +x tuya_keys.py
chmod +x path/to/tuya_fan.py
```

The shebangs use relative paths, so run the scripts from their own folder
(`./tuya_keys.py`). Anywhere else, such as a Node-RED exec node, call the venv's
Python explicitly:

```sh
/full/path/to/tuya-venv/bin/python3 /full/path/to/tuya_fan.py Fan_01 status
```

## 4. Get the keys and IPs

```sh
./tuya_keys.py                          # QR scan the first time only
../tuya-venv/bin/python -m tinytuya scan  # LAN IPs and protocol versions
```

Put the IPs and versions in `tuya_overrides.json` next to `tuya_fan.py`, keyed
by device id:

```json
{
  "DEVICE_ID": {"ip": "192.168.x.x", "version": "3.5"}
}
```

## Keep secrets out of git

`tuya_session.json` (login token) and `tuya_keys.json` (local keys) give
access to your devices. Add them to `.gitignore`:

```
tuya_session.json
tuya_keys.json
```

## Updating packages later

```sh
../tuya-venv/bin/pip install --upgrade tinytuya tuya-device-sharing-sdk qrcode
```
