# Reads the mode and pump buttons from the Blynk app and forwards changes
# to Adafruit_main.py through a System V message queue.
import os
import time

import requests
from ipcqueue import sysvmq

# Blynk auth token comes from the environment so it is never committed.
TOKEN = os.environ.get("BLYNK_AUTH_TOKEN")
if not TOKEN:
    raise SystemExit("Set BLYNK_AUTH_TOKEN before starting Blynk_sender.py")

BLYNK_URL = "https://blynk.cloud/external/api/get"
REQUEST_TIMEOUT = 5   # seconds; a hung request must not freeze the loop
POLL_INTERVAL = 1     # seconds between polls
RETRY_DELAY = 5       # seconds to wait after a network error

queue = sysvmq.Queue(1)  # Queue shared with Adafruit_main.py


def read_virtual_pin(pin):
    """Return the value of a Blynk virtual pin, or None if the request fails."""
    try:
        # Same URL shape as before: ...get?token=<token>&<pin>
        response = requests.get(f"{BLYNK_URL}?token={TOKEN}&{pin}", timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        return response.text.strip()
    except requests.RequestException as error:
        print(f"Blynk read of {pin} failed: {error}")
        return None


def main():
    prev_mode = None
    prev_data = None
    while True:
        mode = read_virtual_pin("v1")  # mode button
        data = read_virtual_pin("v0")  # pump button
        if mode is None or data is None:
            time.sleep(RETRY_DELAY)
            continue
        if mode != prev_mode or data != prev_data:
            queue.put((mode, data))
            prev_mode, prev_data = mode, data
        time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    main()
