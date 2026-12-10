#!/usr/bin/env python3
"""
adv_test.py -- advertisement laboratory for the LEGO Mario relay, v2.

WHAT WE LEARNED (2026-12-09 evening):
  * The real Mario advertises as "Mario QpES" with LEGO manufacturer
    data 00 43 03 ff ff 00 (company 0x0397) -- measured by mode 1.
  * The relay's provider-only fake: not seen by the phone app.
  * Publisher fakes only started once EXTENDED advertising was on --
    and were still not seen. Likely reason: Android apps scan in
    LEGACY mode by default, so Bluetooth 5 extended advertisements
    never reach the app at all. The real Mario is a legacy advertiser.
  * The real figure's payload arithmetic: flags (3) + 128-bit service
    UUID (18) + manufacturer block (10) = exactly 31 bytes, the legacy
    packet limit -- so his name must ride in the scan-response packet.
    Android merges adv + scan response before the app sees them.

v2 tested legacy payload combinations and ALL were refused -- even a
21-byte UUID-only one. v3 therefore bisects properly: a pre-flight
radio reset, then ONE variable at a time starting from a truly EMPTY
advertisement (the null test v2 never ran):

  1  Dump the REAL Mario's advertisement (Mario ON)
  2  Fake: GATT provider only, legacy        (Mario OFF)
  3  Fake: legacy publisher bisect ladder    (Mario OFF)
       B0 empty, B1 name, B2 manufacturer, B3 UUID, then pairs,
       B7 full clone. The pattern of refusals IS the diagnosis.
  4  Fake: provider + legacy publisher       (Mario OFF)

GROUND TRUTH INSTRUMENT: install the free "nRF Connect" app (Nordic)
on the phone and watch its scanner during a rung. nRF shows every
advertiser the phone's radio can hear. If nRF sees the PC but the LEGO
app does not, the app is filtering; if nRF sees nothing either, the
PC's radio is not transmitting anything the phone can receive, and no
payload change will fix that.

Everything is also written to adv-test-<time>.log next to this script.
"""

import asyncio
import sys
import uuid as uuidlib
from datetime import datetime
from pathlib import Path

LWP_SERVICE_UUID = "00001623-1212-efde-1623-785feabcd123"
FAKE_NAME = "Mario QpES"   # measured from the real figure, mode 1
MANUFACTURER_COMPANY_ID = 0x0397          # LEGO System A/S
MANUFACTURER_DATA = bytes([0x00, 0x43, 0x03, 0xFF, 0xFF, 0x00])

LOG = None


def say(text=""):
    print(text, flush=True)
    if LOG is not None:
        LOG.write(text + "\n")
        LOG.flush()


# ---------------------------------------------------------------------------
# Mode 1: dump the real figure's advertisement
# ---------------------------------------------------------------------------

async def mode_dump(seconds=20):
    from bleak import BleakScanner
    say("Turn the REAL Mario ON now. Scanning %ds..." % seconds)
    seen = {}

    def cb(device, adv):
        uuids = [u.lower() for u in (adv.service_uuids or [])]
        name = (adv.local_name or device.name or "")
        if LWP_SERVICE_UUID in uuids or "mario" in name.lower():
            seen[device.address] = adv

    scanner = BleakScanner(detection_callback=cb)
    await scanner.start()
    await asyncio.sleep(seconds)
    await scanner.stop()
    if not seen:
        say("Figure not seen. Was it on and awake?")
        return
    for addr, adv in seen.items():
        say("=" * 60)
        say("REAL MARIO advertisement from %s" % addr)
        say("  local_name : %r" % (adv.local_name,))
        say("  service_uuids: %s" % (adv.service_uuids,))
        say("  tx_power   : %s" % (adv.tx_power,))
        md = adv.manufacturer_data or {}
        if md:
            for company_id, data in md.items():
                say("  manufacturer: company_id=0x%04x (%d) data=%s"
                    % (company_id, company_id, bytes(data).hex(" ")))
        else:
            say("  manufacturer: (none)")
        say("  service_data: %s" % (adv.service_data,))
    say("=" * 60)


# ---------------------------------------------------------------------------
# Publisher helpers
# ---------------------------------------------------------------------------

def payload_size(name, with_uuid, with_mfr):
    size = 3  # flags
    if with_uuid:
        size += 18
    if name:
        size += 2 + len(name.encode("utf-8"))
    if with_mfr:
        size += 2 + 2 + len(MANUFACTURER_DATA)
    return size


def make_publisher(name, with_uuid, with_mfr):
    """Legacy advertisement (extended advertising stays OFF)."""
    from winrt.windows.devices.bluetooth.advertisement import (
        BluetoothLEAdvertisement,
        BluetoothLEAdvertisementPublisher,
        BluetoothLEManufacturerData,
    )
    from winrt.windows.storage.streams import DataWriter

    adv = BluetoothLEAdvertisement()
    if name:
        adv.local_name = name
    if with_uuid:
        adv.service_uuids.append(uuidlib.UUID(LWP_SERVICE_UUID))
    if with_mfr:
        md = BluetoothLEManufacturerData()
        md.company_id = MANUFACTURER_COMPANY_ID
        writer = DataWriter()
        writer.write_bytes(MANUFACTURER_DATA)
        md.data = writer.detach_buffer()
        adv.manufacturer_data.append(md)
    return BluetoothLEAdvertisementPublisher(adv)


async def wait_enter(prompt):
    say(prompt)
    say("(press ENTER here to stop)")
    if sys.platform.startswith("win"):
        import msvcrt
        while True:
            if msvcrt.kbhit():
                if msvcrt.getwch() in ("\r", "\n"):
                    return
            await asyncio.sleep(0.1)
    else:
        await asyncio.get_running_loop().run_in_executor(None, input)


# ---------------------------------------------------------------------------
# Modes
# ---------------------------------------------------------------------------

async def mode_provider_only():
    import mario_relay
    mario_relay.LOG = LOG
    relay = mario_relay.Relay(asyncio.get_running_loop())
    await relay.start_app_side()
    await wait_enter("Provider-only fake is advertising.")
    await relay.stop()


# v3 bisect ladder: ONE variable at a time, starting from a truly EMPTY
# advertisement -- the null test the earlier ladders never ran. If even
# the empty legacy ad is refused, legacy publishing is dead on this
# Windows install and no payload matters. If empty starts but a specific
# field kills it, the failing rung names the poison.
RUNGS = [
    ("B0", None, False, False, "EMPTY advertisement (null test)"),
    ("B1", FAKE_NAME, False, False, "name only"),
    ("B2", None, False, True, "manufacturer only"),
    ("B3", None, True, False, "UUID only"),
    ("B4", FAKE_NAME, False, True, "name + manufacturer"),
    ("B5", FAKE_NAME, True, False, "name + UUID"),
    ("B6", None, True, True, "UUID + manufacturer"),
    ("B7", FAKE_NAME, True, True, "EVERYTHING (full clone)"),
]


async def mode_ladder():
    say("PRE-FLIGHT (do these first, they matter):")
    say("  1. Close EVERY other Python/terminal window (old relays hold")
    say("     the radio and can poison every advertisement).")
    say("  2. Toggle Windows Bluetooth OFF, wait 5 seconds, ON.")
    say("  3. Real Mario OFF. Then press ENTER.")
    await wait_enter("Pre-flight checklist shown.")
    for tag, name, with_uuid, with_mfr, label in RUNGS:
        size = payload_size(name, with_uuid, with_mfr)
        say("-" * 60)
        say("%s: %s  (%d bytes)" % (tag, label, size))
        publisher = make_publisher(name, with_uuid, with_mfr)
        try:
            publisher.start()
        except Exception as exc:
            say("   Windows refused this rung: %s" % exc)
            continue
        say("   STARTED. Check the phone app AND nRF Connect now.")
        await wait_enter("%s is live." % tag)
        publisher.stop()
        say("   %s stopped." % tag)
    say("Ladder finished. The pattern of which rungs started IS the answer.")


async def mode_both():
    import mario_relay
    mario_relay.LOG = LOG
    relay = mario_relay.Relay(asyncio.get_running_loop())
    await relay.start_app_side()
    publisher = make_publisher(None, True, True)  # R1 payload
    try:
        publisher.start()
        say("Legacy publisher (UUID + manufacturer) started.")
    except Exception as exc:
        say("Publisher refused: %s -- provider is live alone." % exc)
        publisher = None
    await wait_enter("Provider + legacy publisher are live.")
    if publisher is not None:
        publisher.stop()
    await relay.stop()


MENU = """
Choose a mode:
  1  Dump the REAL Mario's advertisement (Mario ON)
  2  Fake: provider only                 (Mario OFF)
  3  Fake: legacy publisher ladder       (Mario OFF)
  4  Fake: provider + legacy publisher   (Mario OFF)
  q  Quit
"""


async def async_main():
    global LOG
    script_dir = Path(__file__).resolve().parent
    log_path = script_dir / ("adv-test-%s.log"
                             % datetime.now().strftime("%Y%m%d-%H%M%S"))
    LOG = open(log_path, "w", encoding="utf-8")
    say("Advertisement test lab v2 -- log: %s" % log_path)
    while True:
        print(MENU)
        choice = input("Mode: ").strip().lower()
        say(">>> mode %s" % choice)
        try:
            if choice == "1":
                await mode_dump()
            elif choice == "2":
                await mode_provider_only()
            elif choice == "3":
                await mode_ladder()
            elif choice == "4":
                await mode_both()
            elif choice in ("q", ""):
                break
            else:
                print("Unknown choice.")
        except Exception as exc:
            import traceback
            say("!! mode failed: %s" % exc)
            say(traceback.format_exc())
        say("Mode ended. Back to menu.")
    LOG.close()
    return 0


def main():
    try:
        return asyncio.run(async_main())
    except KeyboardInterrupt:
        print("\nInterrupted.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
