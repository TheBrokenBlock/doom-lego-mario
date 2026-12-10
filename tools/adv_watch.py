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

v2: also logs advertisements coming from the figure's identity
address with NO payload at all -- directed advertising (the kind a
peripheral aims at one specific phone) carries no name and no
manufacturer data, and v1's filter would have thrown those away.
And a re-appearance after several seconds of silence is logged
even when the content is unchanged, so disconnect/reconnect gaps
show up in the timeline.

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
FIGURE_IDENTITY = "0C:4B:EE:D1:8D:51"  # the figure's primary MAC
GAP_SECONDS = 5.0  # silence after which a re-appearance is news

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
    say("adv_watch v2: logging to %s" % log_path)
    say("Watching for LEGO advertisements, anything named like "
        "Mario, and ANY packet from the figure's identity address "
        "%s (including payload-less directed advertisements)."
        % FIGURE_IDENTITY)
    say("Start the DIRECT update on the phone now; Ctrl+C here "
        "when it finishes.")
    say("-" * 60)

    seen = {}       # address -> (state tuple, last-seen monotonic)
    t0 = time.monotonic()

    def cb(device, adv):
        mfr = adv.manufacturer_data or {}
        is_lego = LEGO_COMPANY_ID in mfr
        name = adv.local_name or device.name or ""
        if not (is_lego or "mario" in name.lower()
                or device.address.upper() == FIGURE_IDENTITY):
            return
        now = time.monotonic()
        mfr_bytes = bytes(mfr.get(LEGO_COMPANY_ID, b""))
        uuids = tuple(sorted(u.lower()
                             for u in (adv.service_uuids or [])))
        state = (name, uuids, mfr_bytes)
        prev = seen.get(device.address)
        if prev is not None:
            prev_state, prev_time = prev
            if prev_state == state and now - prev_time < GAP_SECONDS:
                seen[device.address] = (state, now)
                return
        seen[device.address] = (state, now)
        say("[+%7.1fs] addr=%s name=%r mfr=%s uuids=%s"
            % (now - t0, device.address, name,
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
