# Reads the sensors, drives the pump, charger and fan relays, and publishes
# readings to Adafruit IO. Mode and pump commands arrive from Blynk_sender.py
# through a System V message queue.
import os
import queue
from time import sleep

import Adafruit_MCP3008
import paho.mqtt.client as mqtt
from ipcqueue import sysvmq

import ADC_main
import Cpu_Temp_f
import DHT_f
import relay_f

# Adafruit IO credentials come from the environment so they are never committed.
ADAFRUIT_IO_USERNAME = os.environ.get("ADAFRUIT_IO_USERNAME")
ADAFRUIT_IO_KEY = os.environ.get("ADAFRUIT_IO_KEY")
if not ADAFRUIT_IO_USERNAME or not ADAFRUIT_IO_KEY:
    raise SystemExit("Set ADAFRUIT_IO_USERNAME and ADAFRUIT_IO_KEY before starting Adafruit_main.py")

# MQTT client. loop_start() runs paho's network thread, which sends keepalive
# pings and reconnects after a dropped connection.
try:
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
except AttributeError:  # paho-mqtt < 2.0
    client = mqtt.Client()
client.username_pw_set(ADAFRUIT_IO_USERNAME, ADAFRUIT_IO_KEY)
client.connect("io.adafruit.com", 1883, 60)
client.loop_start()

# Actuator pins (BCM numbering)
FAN = 20
CHARGER = 21
PUMP = 17

# Thresholds
MOISTURE_PUMP_ON = 50     # % above which the soil is dry: pump on
MOISTURE_PUMP_OFF = 25    # % below which the soil is wet enough: pump off
BATTERY_CHARGE_AT = 25    # % at or below which the charger turns on
CPU_FAN_TEMP = 40         # degrees C
BATTERY_FULL_VOLTS = 12.6

# Sensors
dht_sensor = DHT_f.DHT_init()
adc = Adafruit_MCP3008.MCP3008(clk=11, cs=8, miso=9, mosi=10)

command_queue = sysvmq.Queue(1)  # Queue shared with Blynk_sender.py


def send_to_adafruit_io(feed_name, value):
    client.publish(f"{ADAFRUIT_IO_USERNAME}/feeds/{feed_name}", str(value))


def latest_command(mode, data):
    """Return the newest (mode, data) from Blynk without blocking.

    Blynk_sender.py only sends when a button changes, so the loop keeps the
    last values and runs every cycle instead of waiting for the next press.
    """
    try:
        while True:
            mode, data = command_queue.get(block=False)
    except queue.Empty:
        pass
    return mode, data


def run_cycle(mode, data, pump_state):
    """Read every sensor, update the relays and publish. Returns the pump state."""
    send_to_adafruit_io("mode", 0 if mode == "0" else 1)

    cpu_temperature = Cpu_Temp_f.get_cpu_temperature()
    if cpu_temperature is not None:
        cpu_temperature = int(cpu_temperature)
        send_to_adafruit_io("cpu_temp", cpu_temperature)
    sleep(0.5)

    humidity, temperature = DHT_f.DHT22_read(dht_sensor, 4)
    if humidity is not None and temperature is not None:
        send_to_adafruit_io("Temperature", temperature)
        send_to_adafruit_io("Humidity", humidity)
    sleep(0.5)

    volts, moisture = ADC_main.read_ADC(adc)
    battery = max(0, min(100, int((volts * 100) / BATTERY_FULL_VOLTS)))
    sleep(0.5)

    if mode == "0":  # automatic: water by soil moisture
        if moisture is not None and moisture > MOISTURE_PUMP_ON:
            pump_state = 1
            relay_f.on(PUMP)
        elif moisture is not None and moisture < MOISTURE_PUMP_OFF:
            pump_state = 0
            relay_f.off(PUMP)
    elif mode == "1":  # manual: follow the pump button
        if data == "1":
            relay_f.on(PUMP)
            pump_state = 1
        elif data == "0":
            relay_f.off(PUMP)
            pump_state = 0

    if moisture is not None and 0 < moisture < 100:
        send_to_adafruit_io("soil moisture", moisture)
        sleep(1.5)

    send_to_adafruit_io("BatteryCapacity", battery)
    sleep(1.5)

    if battery <= BATTERY_CHARGE_AT:
        relay_f.on(CHARGER)
        send_to_adafruit_io("AutoCharge", 1)
    else:
        relay_f.off(CHARGER)
        send_to_adafruit_io("AutoCharge", 0)
    sleep(1.5)

    # Same relay calls as the original code. Check the fan wiring: below
    # CPU_FAN_TEMP this calls relay_f.on() but reports the fan as off.
    if cpu_temperature is not None:
        if cpu_temperature < CPU_FAN_TEMP:
            relay_f.on(FAN)
            send_to_adafruit_io("fan_indicator", 0)
        else:
            relay_f.off(FAN)
            send_to_adafruit_io("fan_indicator", 1)
        sleep(0.5)

    return pump_state


def main():
    mode, data = "0", "0"  # automatic mode, pump off
    pump_state = 0
    while True:
        mode, data = latest_command(mode, data)
        pump_state = run_cycle(mode, data, pump_state)
        send_to_adafruit_io("pump_indicator", pump_state)
        sleep(3)


if __name__ == "__main__":
    main()
