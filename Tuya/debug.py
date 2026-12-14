#!../tuya-venv/bin/python3

import tinytuya; tinytuya.set_debug(True)
from tinytuya.Contrib import IRRemoteControlDevice as I

ir = I('DEVICE_ID','192.168.1.50','LOCAL_KEY',version=3.3)
print('control type:', ir.control_type)
print(ir.receive_button(timeout=20))

