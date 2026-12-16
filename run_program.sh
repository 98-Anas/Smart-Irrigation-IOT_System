#!/bin/bash
# Starts the Blynk reader and the Adafruit controller from this folder.
# Needs BLYNK_AUTH_TOKEN, ADAFRUIT_IO_USERNAME and ADAFRUIT_IO_KEY in the environment.
set -euo pipefail
cd "$(dirname "$0")/sys_run"

python3 Blynk_sender.py &
python3 Adafruit_main.py &
