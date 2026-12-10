#!/usr/bin/env python3
"""adv_watch.py -- passive advertisement watcher for the LEGO Mario
figure. It connects to NOTHING and pairs with NOTHING; it just
writes down every advertisement the figure makes, with timestamps,
so the advertising timeline of a DIRECT phone<->figure firmware
update can be observed from the outside:

  - when the figure stops advertising (the phone connected),
  - whether it re-appears mid-update, from which address, and with
    which manufacturer block (mode byte 03 = app, 02 = update),
  - when normal advertising resumes at the end.

Run it on the Pi (or any Linux box with Bluetooth) BEFORE starting
the direct update on the phone, and stop it with Ctrl+C after.
Output goes to the console and to adv-watch-<timestamp>.log.

    sudo python3 adv_watch.py
"""

import asyncio
import sys
import time
from datetime import datetime
from pathlib import Path

LEGO_COMPANY_ID = 0x0397

_log_file = None


def say(msg=""):
    line = str(msg)
    print(line, flush=True)
    if _log_file is not None:
        _log_file.write(line + "\n")
        _log_file.flush()


async def main():
    global _log_file
    from bleak import BleakScanner

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    log_path = Path(__file__).with_name("adv-watch-%s.log" % stamp)
    _log_file = open(log_path, "a", buffering=1)
    say("adv_watch: logging to %s" % log_path)
    say("Watching for LEGO advertisements (company 0x0397) and any "
        "device named like Mario. Start the DIRECT update on the "
        "phone now; Ctrl+C here when it finishes.")
    say("-" * 60)

    seen = {}   # address -> (name, uuids tuple, mfr bytes)
    t0 = time.monotonic()

    def cb(device, adv):
        mfr = adv.manufacturer_data or {}
        is_lego = LEGO_COMPANY_ID in mfr
        name = adv.local_name or device.name or ""
        if not is_lego and "mario" not in name.lower():
            return
        mfr_bytes = bytes(mfr.get(LEGO_COMPANY_ID, b""))
        uuids = tuple(sorted(u.lower()
                             for u in (adv.service_uuids or [])))
        state = (name, uuids, mfr_bytes)
        if seen.get(device.address) != state:
            seen[device.address] = state
            say("[+%7.1fs] addr=%s name=%r mfr=%s uuids=%s"
                % (time.monotonic() - t0, device.address, name,
                   mfr_bytes.hex(" ") or "-", list(uuids)))

    scanner = BleakScanner(detection_callback=cb)
    await scanner.start()
    try:
        while True:
            await asyncio.sleep(1)
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
    finally:
        await scanner.stop()
        say("-" * 60)
        say("adv_watch stopped. Send the log chunk covering the "
            "update.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(0)
