#!/usr/bin/env python3
"""
mario_relay.py -- BLE tunnel for the LEGO Mario figure (Windows).

The PC plays both ends at once:

  * CENTRAL side (bleak): connects to the REAL figure, pairs with it,
    subscribes to its notifications -- exactly like tools/mario_probe.py.
  * PERIPHERAL side (native WinRT): advertises a fake figure with the
    same LWP3 + TI OAD services and characteristics as the real one.
    (An earlier version used the 'bless' library here; bless is pinned
    to an old bleak generation and cannot run on current bleak, so the
    fake figure is now served straight from the Windows Bluetooth API
    that bleak itself uses.)

The phone app then connects to the PC thinking it is the figure. Every
write the app sends is forwarded to the real figure; every notification
the figure sends is forwarded back to the app. EVERYTHING is logged,
timestamped, to a .log file next to this script -- including the firmware
blocks of an update, which can be carved back out of the log afterwards.

Why this works: once the relay is connected to the real figure, the
figure stops advertising, so the only figure the phone can find is the
PC. Encryption is per-link (phone<->PC and PC<->figure are separate
links), so the relay sees plain bytes -- it is an endpoint, not a crack.

RUN ORDER (it matters):
  1. Phone Bluetooth ON, LEGO app CLOSED for now.
  2. Figure ON, near the PC. Phone must not grab it first.
  3. python mario_relay.py        (wait for "RELAY IS LIVE")
  4. Open the LEGO app, connect to Mario as usual, use/update it.
  5. ENTER in this window (or Ctrl+C) stops the relay.

FIRST RUN = CONNECT-ONLY TEST. Do not run an update through the relay
until a plain session (connect, the app sees Mario, wiggle reactions)
has passed through the tunnel cleanly.

Known gaps in v1:
  * The PC advertises the right services but not LEGO's manufacturer
    data blob, and the advertised name is the PC's own Bluetooth name,
    not "LEGO Mario". The app finds figures by service, so this may
    not matter; the connection test will tell us.
  * Timing/MTU are the PC radio's, not the figure's; the OAD update is
    slow and acknowledged, so this should not matter in practice.

Needs:  pip install bleak
"""

import asyncio
import sys
import uuid as uuidlib
from datetime import datetime
from pathlib import Path

LWP_SERVICE_UUID = "00001623-1212-efde-1623-785feabcd123"
LWP_CHAR_UUID = "00001624-1212-efde-1623-785feabcd123"
OAD_SERVICE_UUID = "f000ffc0-0451-4000-b000-000000000000"
OAD_FFC1 = "f000ffc1-0451-4000-b000-000000000000"
OAD_FFC2 = "f000ffc2-0451-4000-b000-000000000000"
OAD_FFC5 = "f000ffc5-0451-4000-b000-000000000000"

# characteristic uuid -> (service uuid, label)
CHANNELS = {
    LWP_CHAR_UUID: (LWP_SERVICE_UUID, "LWP3"),
    OAD_FFC1: (OAD_SERVICE_UUID, "OAD-ffc1"),
    OAD_FFC2: (OAD_SERVICE_UUID, "OAD-ffc2"),
    OAD_FFC5: (OAD_SERVICE_UUID, "OAD-ffc5"),
}

LOG = None  # set in main()


def stamp():
    return datetime.now().strftime("%H:%M:%S.%f")[:-3]


def say(text=""):
    print(text, flush=True)
    if LOG is not None:
        LOG.write(text + "\n")
        LOG.flush()


def log_packet(direction, label, uuid, data):
    """One line per packet -- this file is the treasure afterwards."""
    say("[%s] %s %-8s %s  %s"
        % (stamp(), direction, label, uuid.split("-")[0], bytes(data).hex(" ")))


def bytes_to_buffer(data):
    """bytes -> WinRT IBuffer, using bleak's own proven idiom."""
    from winrt.windows.storage.streams import Buffer
    buf = Buffer(len(data))
    buf.length = buf.capacity
    if len(data):
        with memoryview(buf) as mv:
            mv[:] = data
    return buf


# ---------------------------------------------------------------------------
# Figure side (bleak, central)
# ---------------------------------------------------------------------------

async def find_figure(seconds=15.0):
    from bleak import BleakScanner
    say("Scanning for the real figure (%ds)..." % seconds)
    found = {}

    def cb(device, adv):
        uuids = [u.lower() for u in (adv.service_uuids or [])]
        name = (adv.local_name or device.name or "")
        if LWP_SERVICE_UUID in uuids or "mario" in name.lower():
            found[device.address] = (device, adv)

    scanner = BleakScanner(detection_callback=cb)
    await scanner.start()
    await asyncio.sleep(seconds)
    await scanner.stop()
    if not found:
        return None
    # strongest signal wins
    best = max(found.values(), key=lambda da: da[1].rssi or -999)
    return best[0]


# ---------------------------------------------------------------------------
# Relay
# ---------------------------------------------------------------------------

class Relay:
    def __init__(self, loop):
        self.loop = loop
        self.figure = None        # BleakClient (real figure)
        self.providers = []       # WinRT GattServiceProviders (fake figure)
        self.app_chars = {}       # uuid -> WinRT GattLocalCharacteristic
        self.app_values = {}      # uuid -> bytearray (last known value)
        self._write_with_response = None  # GattWriteOption enum value

    # -- figure -> app ------------------------------------------------------
    def figure_notification(self, char_uuid):
        def handler(_sender, data):
            label = CHANNELS[char_uuid][1]
            log_packet("FIG->APP", label, char_uuid, data)
            self.app_values[char_uuid] = bytearray(data)
            char = self.app_chars.get(char_uuid)
            if char is not None:
                coro = self._notify_app(char, bytes(data))
                self.loop.call_soon_threadsafe(asyncio.ensure_future, coro)
        return handler

    async def _notify_app(self, char, data):
        try:
            await char.notify_value_async(bytes_to_buffer(data))
        except Exception as exc:
            say("   !! notify to app failed (%s)" % exc)

    # -- app -> figure ------------------------------------------------------
    def _make_write_handler(self, char_uuid):
        def handler(_sender, args):
            deferral = args.get_deferral()
            self.loop.call_soon_threadsafe(
                asyncio.ensure_future,
                self._handle_write(char_uuid, args, deferral))
        return handler

    async def _handle_write(self, char_uuid, args, deferral):
        try:
            request = await args.get_request_async()
            if request is None:
                return
            data = (bytes(bytearray(request.value))
                    if request.value is not None else b"")
            log_packet("APP->FIG", CHANNELS[char_uuid][1], char_uuid, data)
            self.app_values[char_uuid] = bytearray(data)
            if self.figure is not None:
                try:
                    await self.figure.write_gatt_char(char_uuid, data,
                                                      response=False)
                except Exception as exc:
                    say("   !! forward to figure failed (%s)" % exc)
            else:
                say("   !! no figure connected -- write dropped")
            if request.option == self._write_with_response:
                request.respond()
        except Exception as exc:
            say("   !! app write handling failed (%s)" % exc)
        finally:
            deferral.complete()

    def _make_read_handler(self, char_uuid):
        def handler(_sender, args):
            deferral = args.get_deferral()
            self.loop.call_soon_threadsafe(
                asyncio.ensure_future,
                self._handle_read(char_uuid, args, deferral))
        return handler

    async def _handle_read(self, char_uuid, args, deferral):
        try:
            request = await args.get_request_async()
            if request is None:
                return
            value = bytes(self.app_values.get(char_uuid, bytearray()))
            log_packet("APP-READ", CHANNELS[char_uuid][1], char_uuid, value)
            request.respond_with_value(bytes_to_buffer(value))
        except Exception as exc:
            say("   !! app read handling failed (%s)" % exc)
        finally:
            deferral.complete()

    # -- setup --------------------------------------------------------------
    async def start_figure_side(self, device):
        from bleak import BleakClient
        say("Connecting to the real figure %s ..." % device.address)
        self.figure = BleakClient(device, timeout=25.0)
        await self.figure.connect()
        say("Connected. Pairing (like the probe does)...")
        try:
            await self.figure.pair()
            say("Paired with the figure.")
        except Exception as exc:
            say("   (pairing call failed: %s -- continuing)" % exc)
        for char_uuid in CHANNELS:
            try:
                await self.figure.start_notify(
                    char_uuid, self.figure_notification(char_uuid))
                say("Subscribed to figure %s" % CHANNELS[char_uuid][1])
            except Exception as exc:
                say("   !! could not subscribe to %s (%s)"
                    % (CHANNELS[char_uuid][1], exc))

    async def start_app_side(self):
        from winrt.windows.devices.bluetooth.genericattributeprofile import (
            GattCharacteristicProperties,
            GattLocalCharacteristicParameters,
            GattProtectionLevel,
            GattServiceProvider,
            GattServiceProviderAdvertisingParameters,
            GattWriteOption,
        )
        self._write_with_response = GattWriteOption.WRITE_WITH_RESPONSE
        P = GattCharacteristicProperties
        # property sets mirror the real figure exactly
        services = [
            (LWP_SERVICE_UUID,
             [(LWP_CHAR_UUID, P.WRITE | P.WRITE_WITHOUT_RESPONSE | P.NOTIFY)]),
            (OAD_SERVICE_UUID,
             [(OAD_FFC1, P.WRITE | P.WRITE_WITHOUT_RESPONSE | P.NOTIFY),
              (OAD_FFC2, P.WRITE | P.WRITE_WITHOUT_RESPONSE | P.NOTIFY),
              (OAD_FFC5, P.WRITE_WITHOUT_RESPONSE | P.NOTIFY)]),
        ]
        for service_uuid, chars in services:
            say("Creating fake service %s ..." % service_uuid.split("-")[0])
            result = await GattServiceProvider.create_async(
                uuidlib.UUID(service_uuid))
            if int(result.error) != 0:
                raise RuntimeError(
                    "Could not create GATT service %s (error %s)"
                    % (service_uuid, result.error))
            provider = result.service_provider
            service = provider.service
            for char_uuid, props in chars:
                params = GattLocalCharacteristicParameters()
                params.characteristic_properties = props
                params.read_protection_level = GattProtectionLevel.PLAIN
                params.write_protection_level = GattProtectionLevel.PLAIN
                cres = await service.create_characteristic_async(
                    uuidlib.UUID(char_uuid), params)
                if int(cres.error) != 0:
                    raise RuntimeError(
                        "Could not create characteristic %s (error %s)"
                        % (char_uuid, cres.error))
                char = cres.characteristic
                char.add_read_requested(self._make_read_handler(char_uuid))
                char.add_write_requested(self._make_write_handler(char_uuid))
                self.app_chars[char_uuid] = char
                self.app_values[char_uuid] = bytearray()
                say("  fake %s ready" % CHANNELS[char_uuid][1])
            adv = GattServiceProviderAdvertisingParameters()
            adv.is_discoverable = True
            adv.is_connectable = True
            provider.start_advertising(adv)
            self.providers.append(provider)
            say("  service %s is advertising" % service_uuid.split("-")[0])
        say("Fake figure is up (LWP3 + OAD services).")

    async def stop(self):
        for provider in self.providers:
            try:
                provider.stop_advertising()
            except Exception:
                pass
        try:
            if self.figure is not None:
                await self.figure.disconnect()
        except Exception:
            pass


async def wait_for_enter():
    if sys.platform.startswith("win"):
        import msvcrt
        while True:
            if msvcrt.kbhit():
                if msvcrt.getwch() in ("\r", "\n"):
                    return
            await asyncio.sleep(0.1)
    else:
        await asyncio.get_running_loop().run_in_executor(None, input)


async def async_main():
    global LOG
    script_dir = Path(__file__).resolve().parent
    log_path = script_dir / ("mario-relay-%s.log"
                             % datetime.now().strftime("%Y%m%d-%H%M%S"))
    LOG = open(log_path, "w", encoding="utf-8")
    say("=" * 70)
    say("LEGO Mario BLE relay -- %s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    say("Log file: %s" % log_path)
    say("=" * 70)

    device = await find_figure()
    if device is None:
        say("No figure found. Is it ON and near the PC, and is the phone")
        say("app closed so the figure is free?")
        return 1

    relay = Relay(asyncio.get_running_loop())
    try:
        await relay.start_figure_side(device)
        await relay.start_app_side()
        say("")
        say("*** RELAY IS LIVE ***")
        say("Open the LEGO app on the phone now and connect to Mario.")
        say("Everything the app and the figure exchange is being logged.")
        say("Press ENTER here to stop the relay.")
        await wait_for_enter()
    finally:
        say("Stopping the relay...")
        await relay.stop()
        say("Done. Full log: %s" % log_path)
        say("Send that file back to Muse.")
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
