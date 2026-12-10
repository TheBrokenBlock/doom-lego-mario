#!/usr/bin/env python3
"""
mario_probe.py -- probe for the LEGO Mario / Luigi / Peach figure.

Cannot modify or brick the figure: no firmware writes, ever.

Almost everything this script sends is a documented LEGO Wireless
Protocol 3 (LWP3) "please tell me about yourself" request:

  * Hub Properties -> Request Update   (message 0x01, operation 0x05)
  * Port Information Request           (message 0x21)
  * Port Mode Information Request      (message 0x22)

The one exception, added 2026-12-09 with Cayden's explicit OK: during the
Step 3 listen window it also sends Port Input Format Setup (message 0x41)
to switch the sensor modes ON, so the figure streams live values while he
plays with it. That is the standard subscription every LWP3 app sends; it
is session state only, changes nothing permanent, and ends the moment the
probe disconnects (the probe also switches the modes back off first).

It NEVER sends firmware-update, boot-mode, lock-memory or output/action
messages (no 0x10 / 0x11 / 0x81 / 0x02 traffic of any kind), and it never
writes to any characteristic other than the one LWP3 command
characteristic. Nothing here can change, erase or reprogram the toy.

What it does:
  1. Scans for the figure over Bluetooth LE.
  2. Connects, lists every GATT service/characteristic it exposes.
  3. Listens to notifications and decodes the LWP3 messages as best it can.
  4. Asks the figure for all of its hub properties (firmware version!),
     the full port map, and the metadata of every port mode -- including
     port 3's DEBUG mode and the unidentified port 4 (I/O type 0x55).
  5. Writes everything to a timestamped .log file next to this script.

Facts used here, verified 2026-12-07 against primary sources:
  * LWP3 service  00001623-1212-efde-1623-785feabcd123
    LWP3 char     00001624-1212-efde-1623-785feabcd123
    (LEGO, "LEGO Wireless Protocol 3.0.00" docs, section 3:
     https://lego.github.io/lego-ble-wireless-protocol-docs/)
  * Bootloader service 00001625-1212-efde-1623-785feabcd123 /
    characteristic     00001626-1212-efde-1623-785feabcd123
    (only *looked for*, never written to -- see UPDATE_PATH.md)
  * Port map (0=accel 0x47, 1=colour 0x49, 2=pants 0x4A, 3=events/debug
    0x46, 4=unknown 0x55, 6=voltage 0x14) and advertising system types
    (0x43 Mario, 0x44 Luigi, 0x45 Peach):
    bricklife, LEGO-Mario-Reveng --
    https://github.com/bricklife/LEGO-Mario-Reveng

Usage:
    python mario_probe.py [--listen SECONDS] [--bootloader-scan]

Requires: Python 3.9+ and the "bleak" package  (pip install bleak)
"""

import argparse
import asyncio
import sys
import time
from datetime import datetime
from pathlib import Path

try:
    from bleak import BleakClient, BleakScanner
except ImportError:
    print("Oops -- the 'bleak' Bluetooth library is not installed.")
    print("Install it with:   pip install bleak")
    print("(On some systems:  python -m pip install bleak)")
    sys.exit(2)

# --------------------------------------------------------------------------
# Constants (see header for sources)
# --------------------------------------------------------------------------

LWP_SERVICE_UUID = "00001623-1212-efde-1623-785feabcd123"
LWP_CHAR_UUID = "00001624-1212-efde-1623-785feabcd123"
BOOTLOADER_SERVICE_UUID = "00001625-1212-efde-1623-785feabcd123"
BOOTLOADER_CHAR_UUID = "00001626-1212-efde-1623-785feabcd123"
# Texas Instruments OAD (over-the-air download) service family. Spotted on
# Cayden's Mario on the first probe run (2026-12-09): this UUID base is TI's
# documented firmware-update channel for their CC254x/CC26xx BLE chips --
# i.e. very likely the door the LEGO app itself uses to update the figure.
OAD_SERVICE_UUID = "f000ffc0-0451-4000-b000-000000000000"
OAD_CHAR_UUIDS = {
    "f000ffc1-0451-4000-b000-000000000000",
    "f000ffc2-0451-4000-b000-000000000000",
    "f000ffc5-0451-4000-b000-000000000000",
}

LEGO_COMPANY_ID = 0x0397  # LEGO System A/S, from the Bluetooth SIG registry
SYSTEM_TYPE_NAMES = {0x43: "Mario", 0x44: "Luigi", 0x45: "Peach"}

# bricklife's published port map for the figures: port -> expected I/O type.
KNOWN_PORTS = {0: 0x47, 1: 0x49, 2: 0x4A, 3: 0x46, 4: 0x55, 6: 0x14}
IO_TYPE_NAMES = {
    0x47: "Accelerometer (+ gestures)",
    0x49: "Colour / barcode sensor",
    0x4A: "Pants sensor",
    0x46: "Events / version / DEBUG",
    0x55: "UNKNOWN device (input+output, 'FS Code' / 'Events')",
    0x14: "Battery voltage",
}

MESSAGE_TYPE_NAMES = {
    0x01: "Hub Properties",
    0x02: "Hub Actions",
    0x03: "Hub Alerts",
    0x04: "Hub Attached I/O",
    0x05: "Generic Error",
    0x08: "H/W Network Commands",
    0x10: "F/W Update - Go Into Boot Mode",
    0x11: "F/W Update Lock Memory",
    0x12: "F/W Update Lock Status Request",
    0x13: "F/W Lock Status",
    0x21: "Port Information Request",
    0x22: "Port Mode Information Request",
    0x41: "Port Input Format Setup (Single)",
    0x42: "Port Input Format Setup (CombinedMode)",
    0x43: "Port Information",
    0x44: "Port Mode Information",
    0x45: "Port Value (Single)",
    0x46: "Port Value (CombinedMode)",
    0x47: "Port Input Format (Single)",
    0x48: "Port Input Format (CombinedMode)",
    0x61: "Virtual Port Setup",
    0x81: "Port Output Command",
    0x82: "Port Output Command Feedback",
}

HUB_PROPERTY_NAMES = {
    0x01: "Advertising Name",
    0x02: "Button",
    0x03: "FW Version",
    0x04: "HW Version",
    0x05: "RSSI",
    0x06: "Battery Voltage",
    0x07: "Battery Type",
    0x08: "Manufacturer Name",
    0x09: "Radio Firmware Version",
    0x0A: "LWP Protocol Version",
    0x0B: "System Type ID",
    0x0C: "H/W Network ID",
    0x0D: "Primary MAC Address (app)",
    0x0E: "Secondary MAC Address (BOOT LOADER)",
    0x0F: "H/W Network Family",
}

ERROR_CODE_NAMES = {
    0x01: "ACK",
    0x02: "MACK",
    0x03: "Buffer Overflow",
    0x04: "Timeout",
    0x05: "Command NOT recognized",
    0x06: "Invalid Use (Downstream)",
    0x07: "Overcurrent",
    0x08: "Internal Error",
}

MODE_INFO_TYPE_NAMES = {
    0x00: "NAME",
    0x01: "RAW range",
    0x02: "PCT range",
    0x03: "SI range",
    0x04: "SYMBOL",
    0x05: "MAPPING",
    0x07: "MOTOR BIAS",
    0x08: "CAPABILITY BITS",
    0x80: "VALUE FORMAT",
}
# The mode-info questions we ask for every mode of every port.
MODE_INFO_TYPES_TO_ASK = [0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x80]

DATASET_TYPE_NAMES = {0: "8-bit", 1: "16-bit", 2: "32-bit", 3: "float"}


# --------------------------------------------------------------------------
# Logging: everything goes to the screen AND to the timestamped log file.
# --------------------------------------------------------------------------

class ProbeLog:
    def __init__(self, path):
        self.path = path
        self._fh = open(path, "w", encoding="utf-8")

    def say(self, text=""):
        print(text, flush=True)
        self._fh.write(text + "\n")
        self._fh.flush()

    def raw(self, text):
        """Write to the log file only (for very chatty detail)."""
        self._fh.write(text + "\n")
        self._fh.flush()

    def close(self):
        try:
            self._fh.close()
        except Exception:
            pass


LOG = None  # set in main()


def say(text=""):
    LOG.say(text)


# --------------------------------------------------------------------------
# Small shared state, filled in by the notification decoder as replies land.
# --------------------------------------------------------------------------

class ProbeState:
    def __init__(self):
        self.ports = {}          # port -> {"io_type": int|None, "mode_count": int|None}
        self.mode_names = {}     # (port, mode) -> name string from 0x44 NAME replies
        self.facts = {}          # friendly facts: fw version, name, macs, ...
        self.saw_bootloader_service = False
        self.saw_oad_service = False


STATE = ProbeState()


# --------------------------------------------------------------------------
# LWP3 message framing helpers
# --------------------------------------------------------------------------

def build_message(msg_type, payload):
    """Build an LWP3 message: [length, hub-id=0, type, payload...].
    All messages we send are < 128 bytes, so the 1-byte length form is used."""
    body = bytes([0x00, msg_type]) + bytes(payload)
    return bytes([len(body) + 1]) + body


def split_messages(buffer):
    """Split a byte stream into complete LWP3 messages.

    Returns (list_of_messages, leftover_bytes). Length encoding per the
    LEGO docs: lengths < 128 use one byte; if bit 7 of the first byte is
    set, the length is (second_byte << 7) | (first_byte & 0x7F) and the
    header is 2 bytes long."""
    messages = []
    buf = bytes(buffer)
    while buf:
        b0 = buf[0]
        if b0 & 0x80:
            if len(buf) < 2:
                break
            length = ((buf[1] << 7) | (b0 & 0x7F))
            header = 2
        else:
            length = b0
            header = 1
        if length < header + 2 or len(buf) < length:
            break  # incomplete (or nonsense) -- wait for more bytes
        messages.append(buf[:length])
        buf = buf[length:]
    return messages, buf


def decode_version(value):
    """LEGO version-number encoding: 4 bytes -> 'Major.Minor.Bugfix.Build'."""
    if len(value) < 4:
        return value.hex(" ")
    b0, b1, b2, b3 = value[0], value[1], value[2], value[3]
    return "%d.%d.%02X.%02X%02X" % (b3 >> 4, b3 & 0x0F, b2, b1, b0)


def decode_hub_property_value(prop, value):
    try:
        if prop in (0x01, 0x08, 0x09):  # name-like strings
            return value.decode("ascii", errors="replace").strip("\x00")
        if prop in (0x03, 0x04):  # FW / HW version
            return decode_version(value)
        if prop == 0x02:
            return "PRESSED" if value and value[0] else "released"
        if prop == 0x05:
            return "%d dBm (approx.)" % (value[0] - 256 if value[0] > 127 else value[0])
        if prop == 0x06:
            return "%d %%" % value[0]
        if prop == 0x07:
            return "rechargeable" if value and value[0] else "normal batteries"
        if prop == 0x0A:  # LWP version, BCD-ish uint16 little endian
            return "%02X.%02X" % (value[1], value[0])
        if prop == 0x0B:
            return "0x%02X (%s)" % (value[0], SYSTEM_TYPE_NAMES.get(value[0], "unknown system"))
        if prop in (0x0D, 0x0E):  # MAC addresses, big-endian per the docs
            return ":".join("%02X" % b for b in value[:6])
        return value.hex(" ")
    except Exception:
        return value.hex(" ")


# --------------------------------------------------------------------------
# Notification decoding (best effort -- anything unknown is logged as hex)
# --------------------------------------------------------------------------

def describe_message(msg):
    """Return a human description of one complete LWP3 message, and record
    anything we learn into STATE."""
    if len(msg) < 3:
        return "runt message: " + msg.hex(" ")
    # Skip the length header (1 or 2 bytes) to find hub id + type.
    hdr = 2 if (msg[0] & 0x80) else 1
    hub_id = msg[hdr]
    mtype = msg[hdr + 1]
    payload = msg[hdr + 2:]
    tname = MESSAGE_TYPE_NAMES.get(mtype, "UNKNOWN TYPE 0x%02X" % mtype)
    head = "%s (0x%02X), hub %d" % (tname, mtype, hub_id)

    try:
        if mtype == 0x01 and len(payload) >= 2:  # Hub Properties update
            prop, op = payload[0], payload[1]
            pname = HUB_PROPERTY_NAMES.get(prop, "property 0x%02X" % prop)
            if op == 0x06:
                val = decode_hub_property_value(prop, payload[2:])
                STATE.facts[pname] = val
                return "%s: %s = %s" % (head, pname, val)
            return "%s: %s, operation 0x%02X" % (head, pname, op)

        if mtype == 0x02 and payload:  # Hub Actions (upstream notifications)
            action = {0x30: "hub WILL SWITCH OFF", 0x31: "hub WILL DISCONNECT",
                      0x32: "hub WILL GO INTO BOOT MODE"}.get(payload[0],
                      "action 0x%02X" % payload[0])
            return "%s: %s" % (head, action)

        if mtype == 0x04 and len(payload) >= 2:  # Hub Attached I/O
            port, event = payload[0], payload[1]
            ev_name = {0: "DETACHED", 1: "ATTACHED", 2: "ATTACHED VIRTUAL"}.get(
                event, "event 0x%02X" % event)
            if event in (1, 2) and len(payload) >= 4:
                io_type = payload[2] | (payload[3] << 8)
                info = STATE.ports.setdefault(port, {})
                info["io_type"] = io_type
                extra = ""
                if len(payload) >= 12:
                    extra = ", HW rev %s, SW rev %s" % (
                        decode_version(payload[4:8]), decode_version(payload[8:12]))
                return "%s: port %d %s, I/O type 0x%04X (%s)%s" % (
                    head, port, ev_name, io_type,
                    IO_TYPE_NAMES.get(io_type, "unknown"), extra)
            if event == 0:
                STATE.ports.pop(port, None)
            return "%s: port %d %s" % (head, port, ev_name)

        if mtype == 0x05 and len(payload) >= 2:  # Generic Error
            cmd = payload[0]
            err = payload[1]
            return "%s: the figure REJECTED a 0x%02X (%s) message: %s (0x%02X)" % (
                head, cmd, MESSAGE_TYPE_NAMES.get(cmd, "?"),
                ERROR_CODE_NAMES.get(err, "unknown error"), err)

        if mtype == 0x13 and payload:  # F/W Lock Status
            status = payload[0]
            meaning = {0x00: "LOCK STATUS OK", 0xFF: "NOT LOCKED"}.get(
                status, "unknown")
            return "%s: lock status byte 0x%02X (%s)" % (head, status, meaning)

        if mtype == 0x43 and len(payload) >= 2:  # Port Information
            port, itype = payload[0], payload[1]
            if itype == 0x01 and len(payload) >= 8:
                caps = payload[2]
                mode_count = payload[3]
                in_modes = payload[4] | (payload[5] << 8)
                out_modes = payload[6] | (payload[7] << 8)
                info = STATE.ports.setdefault(port, {})
                info["mode_count"] = mode_count
                cap_bits = []
                if caps & 0x01: cap_bits.append("output")
                if caps & 0x02: cap_bits.append("input")
                if caps & 0x04: cap_bits.append("combinable")
                if caps & 0x08: cap_bits.append("synchronizable")
                return ("%s: port %d MODE INFO: %d modes, input modes mask "
                        "0x%04X, output modes mask 0x%04X, capabilities: %s"
                        % (head, port, mode_count, in_modes, out_modes,
                           ", ".join(cap_bits) or "none"))
            if itype == 0x02:
                combos = []
                raw = payload[2:]
                for i in range(0, len(raw) - 1, 2):
                    combos.append("0x%04X" % (raw[i] | (raw[i + 1] << 8)))
                return "%s: port %d MODE COMBINATIONS: %s" % (
                    head, port, " ".join(combos))
            return "%s: port %d, info type 0x%02X, data: %s" % (
                head, port, itype, payload[2:].hex(" "))

        if mtype == 0x44 and len(payload) >= 3:  # Port Mode Information
            port, mode, itype = payload[0], payload[1], payload[2]
            data = payload[3:]
            label = MODE_INFO_TYPE_NAMES.get(itype, "info 0x%02X" % itype)
            detail = data.hex(" ")
            if itype == 0x00:  # NAME
                name = data.decode("ascii", errors="replace")
                STATE.mode_names[(port, mode)] = name
                detail = '"%s"' % name
            elif itype in (0x01, 0x02, 0x03) and len(data) >= 8:  # ranges
                import struct
                lo, hi = struct.unpack("<ff", data[:8])
                detail = "%g .. %g" % (lo, hi)
            elif itype == 0x04:  # SYMBOL
                detail = '"%s"' % data.decode("ascii", errors="replace")
            elif itype == 0x80 and len(data) >= 4:  # VALUE FORMAT
                detail = ("%d dataset(s) of %s, %d figures, %d decimals"
                          % (data[0], DATASET_TYPE_NAMES.get(data[1], "?"),
                             data[2], data[3]))
            return "%s: port %d mode %d %s = %s" % (head, port, mode, label, detail)

        if mtype == 0x45 and payload:  # Port Value (Single)
            return "%s: port %d value bytes: %s" % (
                head, payload[0], payload[1:].hex(" "))

        if mtype == 0x47 and len(payload) >= 2:  # Port Input Format echo
            return "%s: port %d mode %d input format confirmed" % (
                head, payload[0], payload[1])
    except Exception as exc:  # decoding must never kill the probe
        return "%s: (decode hiccup: %s) raw: %s" % (head, exc, msg.hex(" "))

    return "%s: payload: %s" % (head, payload.hex(" "))


# --------------------------------------------------------------------------
# Device discovery
# --------------------------------------------------------------------------

def score_advertisement(device, adv):
    """Score how likely an advertisement is our figure. Returns (score, why)."""
    score = 0
    why = []
    uuids = [u.lower() for u in (adv.service_uuids or [])]
    if LWP_SERVICE_UUID in uuids:
        score += 4
        why.append("advertises the LWP3 service")
    if BOOTLOADER_SERVICE_UUID in uuids:
        score += 4
        why.append("advertises the BOOTLOADER service (!)")
    name = adv.local_name or device.name or ""
    for hero in ("mario", "luigi", "peach"):
        if hero in name.lower():
            score += 3
            why.append("name mentions '%s'" % hero)
    mfg = adv.manufacturer_data or {}
    if LEGO_COMPANY_ID in mfg:
        score += 2
        why.append("LEGO manufacturer data")
        raw = mfg[LEGO_COMPANY_ID]
        # After the company ID: [button, system type, capabilities, ...]
        if len(raw) >= 2 and raw[1] in SYSTEM_TYPE_NAMES:
            score += 3
            why.append("system type 0x%02X = %s"
                       % (raw[1], SYSTEM_TYPE_NAMES[raw[1]]))
    return score, why


async def scan_for_figures(seconds):
    """Scan and return a list of (score, device, adv, why), best first."""
    found = {}

    def callback(device, adv):
        found[device.address] = (device, adv)

    scanner = BleakScanner(detection_callback=callback)
    await scanner.start()
    try:
        await asyncio.sleep(seconds)
    finally:
        await scanner.stop()

    results = []
    for device, adv in found.values():
        score, why = score_advertisement(device, adv)
        if score > 0:
            results.append((score, device, adv, why))
    results.sort(key=lambda r: -r[0])
    return results


def print_advertisement(device, adv, why):
    name = adv.local_name or device.name or "(no name)"
    say("  * %s  [%s]  RSSI %s" % (name, device.address, adv.rssi))
    say("      looks like our figure because: %s" % "; ".join(why))
    if adv.service_uuids:
        say("      advertised services: %s" % ", ".join(adv.service_uuids))
    mfg = adv.manufacturer_data or {}
    if LEGO_COMPANY_ID in mfg:
        say("      LEGO manufacturer data: %s" % mfg[LEGO_COMPANY_ID].hex(" "))


# --------------------------------------------------------------------------
# The probe itself
# --------------------------------------------------------------------------

_rx_buffer = bytearray()


def notification_handler(_sender, data):
    """Called by bleak for every notification on the LWP characteristic."""
    global _rx_buffer
    _rx_buffer.extend(bytes(data))
    messages, leftover = split_messages(_rx_buffer)
    _rx_buffer = bytearray(leftover)
    stamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    for msg in messages:
        say("[%s] <-- %s" % (stamp, msg.hex(" ")))
        say("       %s" % describe_message(msg))


async def send(client, msg, label):
    """Send one read-only request and log it. Never raises."""
    stamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    say("[%s] --> %s   (%s)" % (stamp, bytes(msg).hex(" "), label))
    try:
        await client.write_gatt_char(LWP_CHAR_UUID, bytes(msg), response=False)
    except Exception as exc:
        say("       !! could not send (%s) -- continuing anyway" % exc)


def oad_notification_handler(_sender, data):
    """Log anything the figure volunteers on the TI OAD characteristics.
    Listening only -- the probe never writes to these."""
    stamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    say("[%s] <-- OAD %s: %s"
        % (stamp, getattr(_sender, "uuid", _sender), bytes(data).hex(" ")))


async def try_pair(client):
    """Pair with the figure. The first run (2026-12-09) connected fine but
    subscribing to notifications failed with GATT error 5 (Insufficient
    Authentication): the figure wants a paired/bonded connection first,
    exactly like the LEGO app does. Pairing is an ordinary OS-level bond;
    it writes nothing to the figure's firmware. Never raises."""
    pair = getattr(client, "pair", None)
    if pair is None:
        say("    (this bleak build has no pair() -- if subscribing fails, "
            "pair the figure from Windows Bluetooth settings, then re-run)")
        return
    try:
        say("    Pairing with the figure first -- Windows may show a "
            "pairing prompt; accept it (there is no PIN)...")
        await pair()
        say("    Paired.")
    except Exception as exc:
        say("    !! pairing attempt failed (%s) -- continuing anyway" % exc)


async def run_probe(client):
    """Phases 2-5 once connected: enumerate, listen, ask questions."""
    # -- Phase 2: enumerate every GATT service/characteristic --------------
    say("")
    say("=== Everything this device exposes (GATT services) ===")
    lwp_char_found = False
    for service in client.services:
        say("  Service %s  (%s)" % (service.uuid, service.description or ""))
        if service.uuid.lower() == BOOTLOADER_SERVICE_UUID:
            STATE.saw_bootloader_service = True
            say("      *** THIS IS THE BOOTLOADER SERVICE -- big news, "
                "see UPDATE_PATH.md ***")
        if service.uuid.lower() == OAD_SERVICE_UUID:
            STATE.saw_oad_service = True
            say("      *** THIS MATCHES TI's OAD SERVICE -- the documented")
            say("          firmware-update channel for TI BLE chips. ***")
        for char in service.characteristics:
            props = ", ".join(char.properties)
            say("    Characteristic %s  [%s]" % (char.uuid, props))
            if char.uuid.lower() in OAD_CHAR_UUIDS:
                say("      *** OAD characteristic (firmware update pipe) ***")
            if char.uuid.lower() == BOOTLOADER_CHAR_UUID:
                STATE.saw_bootloader_service = True
                say("      *** THIS IS THE BOOTLOADER CHARACTERISTIC ***")
            if char.uuid.lower() == LWP_CHAR_UUID:
                lwp_char_found = True
    if not lwp_char_found:
        say("")
        say("!! The LWP3 characteristic was not found, so we cannot ask "
            "the figure any questions. Everything above is still useful -- "
            "please send the log file back.")
        return

    # -- Phase 3: pair, subscribe, catch the connection burst --------------
    say("")
    say("=== Listening for whatever the figure tells us on its own ===")
    await try_pair(client)
    try:
        await client.start_notify(LWP_CHAR_UUID, notification_handler)
    except Exception as exc:
        say("!! Subscribing to the LWP3 channel failed: %s" % exc)
        say("   Without notifications the figure cannot answer questions, "
            "so the interview is skipped this run.")
        say("   If this was an authentication error: pair the figure from "
            "Windows Bluetooth settings, then re-run the probe.")
        return
    say("    (subscribed -- the figure usually announces its attached "
        "ports right about now)")
    oad_subscribed = []
    if STATE.saw_oad_service:
        for char_uuid in sorted(OAD_CHAR_UUIDS):
            try:
                await client.start_notify(char_uuid, oad_notification_handler)
                oad_subscribed.append(char_uuid)
            except Exception:
                pass
        if oad_subscribed:
            say("    (also listening on the TI OAD characteristics -- "
                "ears only, the probe never writes to them)")
    await asyncio.sleep(2.0)

    try:
        # -- Phase 4: hub properties -------------------------------------
        say("")
        say("=== Asking for hub properties (name, versions, MACs...) ===")
        for prop in sorted(HUB_PROPERTY_NAMES):
            msg = build_message(0x01, [prop, 0x05])  # Request Update
            await send(client, msg, "Hub Property %s -> Request Update"
                       % HUB_PROPERTY_NAMES[prop])
            await asyncio.sleep(0.25)
        await asyncio.sleep(1.0)

        # -- Phase 5a: port information ----------------------------------
        say("")
        say("=== Asking about every port (the sensor map) ===")
        candidate_ports = sorted(set(KNOWN_PORTS) | set(STATE.ports)
                                 | set(range(0, 11)))
        for port in candidate_ports:
            for itype, label in ((0x01, "Mode Info"),
                                 (0x02, "Mode Combinations")):
                msg = build_message(0x21, [port, itype])
                await send(client, msg, "Port %d Information Request: %s"
                           % (port, label))
                await asyncio.sleep(0.25)
        await asyncio.sleep(1.0)

        # -- Phase 5b: mode information for every port/mode ---------------
        say("")
        say("=== Asking about every mode of every port ===")
        say("    (port 3 mode 3 is the DEBUG mode; port 4 is the mystery "
            "0x55 device -- watch for their answers)")
        for port in candidate_ports:
            info = STATE.ports.get(port, {})
            mode_count = info.get("mode_count")
            if mode_count:
                modes = range(mode_count)
            elif port in KNOWN_PORTS:
                modes = range(4)  # no reply heard; try the plausible range
            else:
                continue  # port never answered at all -- skip quietly
            for mode in modes:
                for itype in MODE_INFO_TYPES_TO_ASK:
                    msg = build_message(0x22, [port, mode, itype])
                    await send(client, msg,
                               "Port %d Mode %d Info: %s"
                               % (port, mode,
                                  MODE_INFO_TYPE_NAMES.get(itype, "?")))
                    await asyncio.sleep(0.12)
            await asyncio.sleep(0.3)
    finally:
        try:
            await client.stop_notify(LWP_CHAR_UUID)
        except Exception:
            pass
        for char_uuid in oad_subscribed:
            try:
                await client.stop_notify(char_uuid)
            except Exception:
                pass


async def bootloader_scan(seconds):
    """Optional phase: look for the figure in BOOTLOADER mode.

    Scanning and (if found) listing services only -- this phase sends
    absolutely nothing to any device."""
    say("")
    say("=== Bootloader hunt ===")
    say("Now: turn the figure OFF, then turn it back on while HOLDING its")
    say("Bluetooth button, and keep holding for a few seconds. On LEGO's")
    say("hubs that gesture boots into the Bluetooth bootloader. Whether")
    say("Mario does the same is one of the things we're testing.")
    say("Scanning for %d seconds..." % seconds)

    found = {}

    def callback(device, adv):
        uuids = [u.lower() for u in (adv.service_uuids or [])]
        name = (adv.local_name or device.name or "").lower()
        if BOOTLOADER_SERVICE_UUID in uuids or "boot" in name:
            found[device.address] = (device, adv)

    scanner = BleakScanner(detection_callback=callback)
    await scanner.start()
    try:
        await asyncio.sleep(seconds)
    finally:
        await scanner.stop()

    if not found:
        say("No bootloader device appeared. That does NOT prove there is")
        say("no bootloader -- the entry gesture may be different, or the")
        say("bootloader may only wake up when the app asks it to. Logged;")
        say("this is a data point for UPDATE_PATH.md's decision tree.")
        return

    for device, adv in found.values():
        name = adv.local_name or device.name or "(no name)"
        say("!! FOUND a bootloader-flavoured device: %s [%s]"
            % (name, device.address))
        say("   advertised services: %s" % ", ".join(adv.service_uuids or []))
        say("   Connecting just to LIST its services (sending nothing)...")
        try:
            async with BleakClient(device, timeout=20.0) as bclient:
                for service in bclient.services:
                    say("   Service %s (%s)"
                        % (service.uuid, service.description or ""))
                    for char in service.characteristics:
                        say("     Characteristic %s [%s]"
                            % (char.uuid, ", ".join(char.properties)))
            say("   Disconnected again. If one of those services is")
            say("   00001625-... (bootloader), Mario very likely has the")
            say("   same kind of bootloader as LEGO's hubs. Big news.")
        except Exception as exc:
            say("   Could not connect/list (%s) -- still logged." % exc)


# Step 3 sensor subscriptions: (port, mode, delta). Confirmed against the
# figure's own port map on 2026-12-09. Delta is the minimum change before
# the figure bothers sending a new value.
#
# Lesson from the first play session: ONE active mode per port -- when two
# modes on the same port are subscribed, only the last one set streams;
# the other sends a single initial sample and goes silent. So each set
# below picks exactly one mode per port. "main" is what the first play
# session heard (GEST / RGB / DEBUG); "alt" hears the other three
# (RAW / TAG / EVENTS).
STEP3_MAIN = [
    (0, 1, 1),     # accelerometer GEST (gestures)
    (1, 1, 1),     # colour sensor RGB
    (2, 0, 1),     # pants sensor
    (3, 3, 1),     # system device DEBUG
    (4, 0, 1),     # mystery 0x55 device "Events"
    (6, 0, 100),   # battery voltage (slow-changing; coarse delta)
]
STEP3_ALT = [
    (0, 0, 1),     # accelerometer RAW (the three axes, live)
    (1, 0, 1),     # colour sensor TAG (barcode / colour codes)
    (2, 0, 1),     # pants sensor
    (3, 2, 1),     # system device EVENTS
    (4, 0, 1),     # mystery 0x55 device "Events"
    (6, 0, 100),   # battery voltage
]

# Timed prompts printed during Step 3 so the log can be segmented by action
# afterwards. Roughly six seconds per move.
CHOREO_ALT = [
    "hold him STILL and level (baseline)",
    "tilt him LEFT and hold... then back to level",
    "tilt him RIGHT and hold... then back to level",
    "tilt him FORWARD, face-down... then back",
    "tilt him BACKWARD, face-up... then back",
    "flip him UPSIDE DOWN and hold him there",
    "SHAKE him, then STOMP him down on the table",
    "scan a BARCODE TILE, or hold his feet over strong colours",
]
CHOREO_MAIN = [
    "hold him STILL (baseline)",
    "tilt and turn him slowly",
    "SHAKE him, then STOMP him",
    "hold his feet over different colours",
]


async def choreography(steps):
    """Print the timed Step 3 prompts. Cancelled when listening stops."""
    for i, step in enumerate(steps, 1):
        say("")
        say(">>> MOVE %d of %d: %s" % (i, len(steps), step))
        await asyncio.sleep(6)
    say("")
    say(">>> Moves done -- free play now; ENTER when you are finished.")


async def set_step3_modes(client, enable, activations):
    """Switch the Step 3 sensor modes on/off via Port Input Format Setup
    (0x41) -- the standard LWP3 subscription. Session state only."""
    for port, mode, delta in activations:
        d = delta if enable else 0
        msg = build_message(0x41, [port, mode,
                                   d & 0xFF, (d >> 8) & 0xFF,
                                   (d >> 16) & 0xFF, (d >> 24) & 0xFF,
                                   0x01 if enable else 0x00])
        await send(client, msg, "Port %d Mode %d subscription %s"
                   % (port, mode, "ON" if enable else "off"))
        await asyncio.sleep(0.15)
    await asyncio.sleep(0.5)


async def listen_until_stopped(cap_seconds):
    """Step 3 listening window: runs until ENTER is pressed in the console
    (Windows) or the cap runs out. cap_seconds <= 0 means 'no cap' -- a
    one-hour safety net so a forgotten run still ends on its own."""
    if cap_seconds <= 0:
        cap_seconds = 3600
    if sys.platform.startswith("win"):
        import msvcrt
        elapsed = 0.0
        while elapsed < cap_seconds:
            if msvcrt.kbhit():
                key = msvcrt.getwch()
                if key in ("\r", "\n"):
                    say("    (ENTER pressed -- stopping the listen window)")
                    return
            await asyncio.sleep(0.1)
            elapsed += 0.1
        say("    (listen window reached its time cap)")
    else:
        await asyncio.sleep(cap_seconds)


async def async_main(args):
    started = datetime.now()
    say("=" * 70)
    say("LEGO Mario probe -- %s" % started.strftime("%Y-%m-%d %H:%M:%S"))
    say("This script asks the figure questions and, in Step 3, subscribes")
    say("to its sensor feed (session-only). It cannot change, erase or")
    say("reprogram anything. Full details in the file header.")
    say("=" * 70)

    say("")
    say("=== Step 1: looking for the figure (12 seconds) ===")
    say("Make sure the figure is ON, close by, and that you pressed its")
    say("Bluetooth button. (Also: the LEGO app on your phone must NOT be")
    say("connected to it -- only one connection at a time.)")
    results = await scan_for_figures(12.0)

    if not results:
        say("")
        say("No LEGO figure found. Checklist:")
        say("  - Is the figure switched on, with decent batteries?")
        say("  - Did you press its Bluetooth button (on its back)?")
        say("  - Is the phone app closed / phone Bluetooth off, so the")
        say("    figure isn't already taken?")
        say("  - Is this PC's Bluetooth turned on?")
        say("Send the log file back anyway -- a clean 'not found' is data.")
        return 1

    for _score, device, adv, why in results:
        print_advertisement(device, adv, why)

    _score, device, adv, _why = results[0]
    say("")
    say("=== Step 2: connecting to the best match ===")
    try:
        async with BleakClient(device, timeout=25.0) as client:
            say("Connected to %s." % device.address)
            await run_probe(client)
            say("")
            if args.listen > 0:
                say("=== Step 3: listening for up to %d seconds "
                    "(ENTER stops it early) ===" % args.listen)
            else:
                say("=== Step 3: listening until you press ENTER ===")
            say("Switching the sensor modes ON, then listening. Follow the")
            say("MOVE prompts as they appear (about 6 seconds each) -- the")
            say("timestamps let us match every value to the move that")
            say("caused it. Press ENTER when you are done playing.")
            # Notifications were stopped at the end of run_probe if we got
            # that far; re-subscribe defensively for the listen window.
            try:
                await client.start_notify(LWP_CHAR_UUID, notification_handler)
            except Exception:
                pass
            if args.modes == "alt":
                activations, steps = STEP3_ALT, CHOREO_ALT
            else:
                activations, steps = STEP3_MAIN, CHOREO_MAIN
            await set_step3_modes(client, True, activations)
            choreo = asyncio.create_task(choreography(steps))
            try:
                await listen_until_stopped(args.listen)
            finally:
                choreo.cancel()
            await set_step3_modes(client, False, activations)
            try:
                await client.stop_notify(LWP_CHAR_UUID)
            except Exception:
                pass
        say("Disconnected cleanly.")
    except Exception as exc:
        say("!! Connection trouble: %s" % exc)
        say("   (The log still has everything up to this point.)")

    # -- Summary ------------------------------------------------------------
    say("")
    say("=== What we learned (summary) ===")
    for key in ("Advertising Name", "FW Version", "HW Version",
                "Radio Firmware Version", "LWP Protocol Version",
                "System Type ID", "Battery Voltage",
                "Primary MAC Address (app)", "Secondary MAC Address (BOOT LOADER)"):
        if key in STATE.facts:
            say("  %s: %s" % (key, STATE.facts[key]))
    if STATE.ports:
        say("  Ports that answered:")
        for port in sorted(STATE.ports):
            info = STATE.ports[port]
            io_type = info.get("io_type")
            io_str = ("0x%04X (%s)" % (io_type, IO_TYPE_NAMES.get(io_type, "?"))
                      if io_type is not None else "not announced")
            modes = info.get("mode_count")
            say("    port %d: I/O %s, %s" % (
                port, io_str,
                ("%d modes" % modes) if modes is not None else "mode count unknown"))
            for (p, m), name in sorted(STATE.mode_names.items()):
                if p == port:
                    say("      mode %d is named %r" % (m, name))
    if STATE.saw_bootloader_service:
        say("  *** The BOOTLOADER service/characteristic was visible in the")
        say("      GATT table while the normal firmware was running. ***")
    if STATE.saw_oad_service:
        say("  *** The TI OAD service (f000ffc0) is exposed -- that is the")
        say("      documented firmware-update channel for TI BLE chips,")
        say("      very likely how the LEGO app updates this figure. ***")
    bl_mac = STATE.facts.get("Secondary MAC Address (BOOT LOADER)")
    if bl_mac and bl_mac != "00:00:00:00:00:00":
        say("  The figure reported a separate BOOT LOADER MAC address --")
        say("  the protocol expects a bootloader to exist. See UPDATE_PATH.md.")
    elif bl_mac:
        say("  The BOOT LOADER MAC field reads all zeros -- no separate")
        say("  bootloader address is exposed over this protocol.")

    if args.bootloader_scan:
        await bootloader_scan(20.0)

    say("")
    say("Done. The full log is in: %s" % LOG.path)
    say("Send that whole file back to Muse -- that's the treasure.")
    return 0


def main():
    parser = argparse.ArgumentParser(
        description="BLE probe for the LEGO Mario figure (questions + "
                    "Step 3 sensor subscription; never writes firmware).")
    parser.add_argument("--listen", type=int, default=0,
                        help="cap in seconds for the Step 3 listen window; "
                             "0 (default) = listen until ENTER is pressed")
    parser.add_argument("--modes", choices=("alt", "main"), default="alt",
                        help="which sensor set Step 3 subscribes: alt "
                             "(default) = RAW axes / TAG / EVENTS; main = "
                             "GEST / RGB / DEBUG (the first session's set)")
    parser.add_argument("--bootloader-scan", action="store_true",
                        help="after the main probe, hunt for the figure "
                             "in bootloader mode (scan + list services only)")
    args = parser.parse_args()

    script_dir = Path(__file__).resolve().parent
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    log_path = script_dir / ("mario-probe-%s.log" % stamp)

    global LOG
    LOG = ProbeLog(log_path)
    try:
        return asyncio.run(async_main(args))
    except KeyboardInterrupt:
        say("")
        say("Interrupted -- partial log is in %s" % log_path)
        return 130
    finally:
        LOG.close()


if __name__ == "__main__":
    sys.exit(main())
