"""A pretend Tempest hub. Tests and tools/screenshots.py build packets with it, and

    python3 -m tests.fake_hub [PORT]

sends made-up weather to this computer (default port 50333, away from a real hub's), for
trying the app without a station: ./mp-tempest --profile fake --port 50333
"""

from __future__ import annotations

import json
import math
import random
import socket
import sys
import time

SERIAL = "ST-00000001"


def rapid_wind(speed, direction, epoch=None, serial=SERIAL) -> bytes:
    return json.dumps({"serial_number": serial, "type": "rapid_wind", "hub_sn": "HB-00000001",
                       "ob": [int(epoch or time.time()), speed, direction]}).encode()


def obs_st(temp=20.0, humidity=50.0, rain=0.0, gust=3.0, avg=2.0, direction=180, interval=1,
           epoch=None, serial=SERIAL) -> bytes:
    ob = [int(epoch or time.time()), 0.5, avg, gust, direction, 3, 1010.0, temp, humidity, 9000, 1.2, 80,
          rain, 1 if rain else 0, 0, 0, 2.6, interval]
    return json.dumps({"serial_number": serial, "type": "obs_st", "hub_sn": "HB-00000001",
                       "obs": [ob], "firmware_revision": 181}).encode()


def send(data: bytes, port: int) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.sendto(data, ("127.0.0.1", port))


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 50333
    print(f"Sending made-up weather to 127.0.0.1:{port} (Ctrl+C stops it)")
    n, direction = 0, 220.0
    while True:
        direction = (direction + random.uniform(-12, 12)) % 360
        speed = max(0.0, 5 + 4 * math.sin(n / 9) + random.uniform(-1.5, 1.5))
        send(rapid_wind(round(speed, 2), round(direction)), port)
        if n % 20 == 0:
            send(obs_st(temp=12.3, humidity=81, rain=0.12, gust=speed + 2, avg=speed,
                        direction=round(direction)), port)
        n += 1
        time.sleep(3)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
