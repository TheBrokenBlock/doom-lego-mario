#!/usr/bin/env python3
"""
mario_relay_linux.py -- BLE tunnel for the LEGO Mario figure (Linux).

Same tunnel as mario_relay.py, but the fake figure is served by the
Linux Bluetooth stack (BlueZ) through the 'bless' library -- bless's
Linux backend is its native one, and BlueZ gives us what Windows
would not:

  * working LEGACY advertisements (what the phone app can hear),
  * the adapter name set to the figure's real advertised name,
  * the LEGO service UUID in the advertisement,
  * the figure's manufacturer block in the advertisement (patched
    into bless -- see _patch_bless_advertisement; the app identifies
    WHICH character it sees from those bytes, and every fake lacking
    them was ignored).

A Linux machine with a Bluetooth radio (a Raspberry Pi is perfect)
connects to the real figure as a central (bleak), advertises and
serves the fake figure (bless), forwards everything both ways, and
logs every packet to a timestamped file -- including firmware-update
blocks, carvable afterwards.

v2 (2026-12-09, after the first successful app connection): the app
completed its whole setup interview through the tunnel, then the
link kept dropping and reconnecting. v2 adds the forensics and the
self-healing for that:

  * the figure link is SUPERVISED -- if it drops, the relay rescans
    and reconnects on its own and logs it;
  * both links report in a heartbeat line every 30 s;
  * app activity resuming after a silence is marked in the log (a
    (re)connect has a visible seam);
  * each radio role can be pinned to its own adapter
    (--app-adapter / --figure-adapter, e.g. hci1 for a USB Bluetooth
    dongle) so the two links can live on separate radios instead of
    timesharing the Pi's one chip.

v3 (same night): pairing broke -- a "does the other screen show this
code?" prompt appeared and connecting hung. Cause: the real figure
is a screenless NoInputNoOutput gadget, so pairing with it is always
silent "Just Works". The Pi is a full computer whose Bluetooth agent
claims a display, which upgrades pairing to numeric comparison --
a code check a fake figure can never answer. v3 registers the
relay's OWN BlueZ pairing agent with NoInputNoOutput capability and
auto-accepts everything, so the Pi pairs exactly like the gadget it
is impersonating, on both links. Pairing also gets a 30 s timeout so
it can never wedge the relay silently again.

v4 (same night): the update deadlock, decoded from a captured log.
Pressing update makes the app send LWP3 type 0x10 "LPF2-Boot" (enter
bootloader) and the figure replies Hub Action 0x32 "will go into
boot mode" -- then each side waits for the other: the app waits for
the figure to vanish and reappear as a bootloader, the figure waits
for its central to DISCONNECT before rebooting, and through the
tunnel its central is this relay, which was holding the link open.
v4 performs the BOOTLOADER HANDOFF: on the 0x32 ack it releases both
links, hunts for the rebooted bootloader (logging every advertiser),
connects to it, and serves a clone of it to the app so the firmware
transfer itself flows through the tunnel, fully logged. When the
bootloader link drops (update finished, figure rebooting), normal
relay mode restores itself.

v5 (same night): the v4 handoff WORKED -- the figure rebooted, the
hunt found the bootloader (same name, address = the figure's real
identity address, GATT = OAD + LWP + GAP/GATT, and a DIFFERENT
manufacturer block: 00 43 02 ff ff 00 -- byte 3 is a mode byte,
03 = app, 02 = bootloader), the relay connected, subscribed, and
cloned it. But the app never connected to the clone. Difference that
matters: the real bootloader advertises FOUR service UUIDs (LWP,
GAP, GATT, OAD) while bless clones advertise exactly one -- and the
clone led with the OAD UUID, while the app hunts for its LEGO
service (LWP) the same way it did in app mode. v5 makes the
bootloader clone advertise BOTH LEGO UUIDs (LWP + OAD), by seeding
the advertisement's UUID list before BlueZ registers it.

v6 (same night, Cayden's correction): the figure does NOT reboot
mid-update -- watching a real direct update, it shows the update
logo the whole time and reboots only at the very end. The v4
evidence agrees: the "bootloader" has the SAME name and the FULL
GATT table (LWP included) -- it is the same firmware switched into
update mode in place (manufacturer mode byte 02), not a separate
minimal bootloader. So releasing the FIGURE link was unnecessary
and possibly harmful. What the app actually waits for (v3 measured:
with both links held open, it sends nothing at all) is the end of
ITS OWN connection, after which it goes looking for the boot-mode
figure. v6's handoff therefore never touches the figure link: on
the boot ack it only hangs up on the app, re-advertises the fake
wearing the boot identity measured in the v4 hunt (name, mode byte
02, both LEGO UUIDs), and the firmware transfer flows over the
original, untouched figure connection. The v4 hunt-and-clone path
remains as a fallback if the figure drops its link on its own.

v7/v8 (same night): v7's clone was verified on the air (advertise-
ment check: LWP UUID + 00 43 02 block) and the app STILL never
connected; the v7 run also caught the figure, mid-hang, sending a
spontaneous battery-level update (75%) on the untouched link --
alive, in update mode, and ignored. A passive adv_watch of a
DIRECT update then showed the figure advertising in app mode and
never re-appearing mid-update: the real transfer rides the
original connection, with no re-advertising phase at all. That
leaves one never-matched difference between the fake and the real
figure: the ADDRESS the app is connected to. The app learned the
figure's identity address (0C:4B:EE:D1:8D:51) from the hub's
primary-MAC property; normal features demonstrably do not care
which address serves them (the relay works for everything else),
but the firmware flasher may insist on flashing THE device at
THAT address. v9 adds --spoof-address: before anything connects,
tools/set_adapter_address.sh sets the app-facing adapter's public
address to the figure's identity (btmgmt, verified by readback;
a Pi reboot restores the normal address). v8's forward-path
accounting rides along: every hop is counted and any failed
forward logs the exact packet, so loss is provable either way.

v9 (same night): the v7 run's boot clone was verified byte-perfect
on the air (Advertisement check line: LWP UUID + 00 43 02 block)
and the app STILL never connected; and a passive watch of a DIRECT
update showed the figure never re-advertising mid-update -- the
transfer rides the original connection. The one identity the clone
has never matched is the figure's ADDRESS: the real figure serves
everything from its identity address 0C:4B:EE:D1:8D:51, which the
app also learns from the hub's primary-MAC property, while the
fake serves from the Pi's address. v9 adds --spoof-address: before
starting, the app-facing adapter's public address is set to the
figure's identity address (tools/set_adapter_address.sh, btmgmt;
verified by sysfs readback; a Pi reboot restores the normal
address). With one radio the figure-side link also originates
from that address -- if the figure refuses it, the split-radio
setup (--figure-adapter on a USB dongle) is the way.

RUN ORDER:
  1. On the Linux machine, open a terminal in this folder.
  2. bash linux_setup.sh        (installs deps, sets adapter name)
  3. Phone app CLOSED, real figure ON near the computer.
  4. sudo python3 mario_relay_linux.py     (wait for RELAY IS LIVE)
  5. Open the LEGO app on the phone, connect, use/update.
  6. ENTER stops the relay. Send the mario-relay-*.log back to Muse.

FIRST RUN = CONNECT-ONLY TEST, same rule as always: no update through
the tunnel until a plain app session passes cleanly.
"""

import argparse
import asyncio
import inspect
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

LWP_SERVICE_UUID = "00001623-1212-efde-1623-785feabcd123"
LWP_CHAR_UUID = "00001624-1212-efde-1623-785feabcd123"
OAD_SERVICE_UUID = "f000ffc0-0451-4000-b000-000000000000"
OAD_FFC1 = "f000ffc1-0451-4000-b000-000000000000"
OAD_FFC2 = "f000ffc2-0451-4000-b000-000000000000"
OAD_FFC5 = "f000ffc5-0451-4000-b000-000000000000"
FAKE_NAME = "Mario QpES"   # the real figure's advertised name (measured)

# The real figure's manufacturer block (measured by adv_test mode 1).
# This is how the app knows WHICH character it is looking at before it
# connects (0x43 = Mario) -- and no fake we ever transmitted carried it
# until now: bless creates the advertisement with ManufacturerData
# empty, so the relay patches it in (see _patch_bless_advertisement).
MANUFACTURER_COMPANY_ID = 0x0397          # LEGO System A/S
MANUFACTURER_DATA = bytes([0x00, 0x43, 0x03, 0xFF, 0xFF, 0x00])
# The same block as advertised in boot/update mode (measured in the
# v4 hunt): byte 3 is a mode byte -- 03 = app mode, 02 = update mode.
BOOT_MANUFACTURER_DATA = bytes([0x00, 0x43, 0x02, 0xFF, 0xFF, 0x00])
# The figure's identity (primary MAC) address, measured from its
# hub property and its boot-mode advertisement. The --spoof-address
# option makes the app-facing adapter use it.
FIGURE_IDENTITY_ADDRESS = "0C:4B:EE:D1:8D:51"
SYSFS_BLUETOOTH = "/sys/class/bluetooth"

# What the fake currently advertises as its manufacturer block. The
# advertisement patch reads this at server-start time; the bootloader
# handoff swaps it for the bootloader's own block and back.
ADV_MFR_DATA = MANUFACTURER_DATA

# Service UUIDs the fake should advertise, or None for bless's
# default (the first registered service only). The bootloader clone
# sets this to [LWP, OAD] because the real bootloader advertises
# both and the app scans for the LWP one.
ADV_SERVICE_UUIDS = None


class _FixedUuids(list):
    """A service-UUID list that ignores appends of UUIDs it already
    holds. bless's application appends the first service's UUID to
    the advertisement right before registering it; seeding the list
    with the full set we want makes that append a no-op, so BlueZ
    registers exactly our set."""

    def append(self, item):
        if item not in self:
            super().append(item)

CHANNELS = {
    LWP_CHAR_UUID: (LWP_SERVICE_UUID, "LWP3"),
    OAD_FFC1: (OAD_SERVICE_UUID, "OAD-ffc1"),
    OAD_FFC2: (OAD_SERVICE_UUID, "OAD-ffc2"),
    OAD_FFC5: (OAD_SERVICE_UUID, "OAD-ffc5"),
}

LOG = None


def stamp():
    return datetime.now().strftime("%H:%M:%S.%f")[:-3]


def say(text=""):
    print(text, flush=True)
    if LOG is not None:
        LOG.write(text + "\n")
        LOG.flush()


def log_packet(direction, label, uuid, data):
    say("[%s] %s %-8s %s  %s"
        % (stamp(), direction, label, uuid.split("-")[0],
           bytes(data).hex(" ")))


def _patch_bless_advertisement():
    """Put LEGO's manufacturer block into bless's BlueZ advertisement.

    bless ships the advertisement with ManufacturerData empty and
    offers no switch for it. The LEGO app identifies which character
    it is looking at from those bytes (company 0x0397, system type
    0x43 = Mario), so a fake without them is invisible to it. Patch
    the class before the server creates its advertisement.
    """
    try:
        from dbus_next import Variant
        from bless.backends.bluezdbus.dbus.advertisement import (
            BlueZLEAdvertisement)
    except Exception as exc:
        say("!! manufacturer-data patch unavailable: %s" % exc)
        return
    orig_init = BlueZLEAdvertisement.__init__

    def patched(self, *args, **kwargs):
        orig_init(self, *args, **kwargs)
        self._manufacturer_data = {
            MANUFACTURER_COMPANY_ID: Variant("ay", ADV_MFR_DATA),
        }
        if ADV_SERVICE_UUIDS:
            self._service_uuids = _FixedUuids(ADV_SERVICE_UUIDS)

    BlueZLEAdvertisement.__init__ = patched
    say("Advertisement patch applied (manufacturer data will be cloned).")


try:
    from dbus_next.service import ServiceInterface, method as _dbus_method
    _HAVE_DBUS_SERVICE = True
except Exception:  # pragma: no cover - dbus_next ships with bless
    ServiceInterface = object
    _HAVE_DBUS_SERVICE = False


if _HAVE_DBUS_SERVICE:

    class _PairingAgent(ServiceInterface):
        """A BlueZ pairing agent that behaves like a screenless gadget:
        NoInputNoOutput, and every request auto-accepted. This is what
        makes pairing with the Pi identical to pairing with the real
        figure -- silent, no codes, no prompts, on either link."""

        def __init__(self):
            super().__init__("org.bluez.Agent1")

        @_dbus_method()
        def Release(self):
            pass

        @_dbus_method()
        def RequestPinCode(self, device: "o") -> "s":
            return "0000"

        @_dbus_method()
        def RequestPasskey(self, device: "o") -> "u":
            return 0

        @_dbus_method()
        def DisplayPasskey(self, device: "o", passkey: "u",
                           entered: "q"):
            pass

        @_dbus_method()
        def RequestConfirmation(self, device: "o", passkey: "u"):
            say("Pairing: auto-confirmed code %06u for %s"
                % (passkey, device))

        @_dbus_method()
        def RequestAuthorization(self, device: "o"):
            say("Pairing: auto-authorized %s" % device)

        @_dbus_method()
        def AuthorizeService(self, device: "o", uuid: "s"):
            pass

        @_dbus_method()
        def Cancel(self):
            pass


def adapter_address(adapter):
    """The adapter's current public address, or None. Primary
    source is `btmgmt info` (the management interface always
    knows; the sysfs read returned nothing in the first v9 run),
    with sysfs as a fallback."""
    index = "".join(ch for ch in adapter if ch.isdigit()) or "0"
    try:
        out = subprocess.run(["btmgmt", "--index", index, "info"],
                             capture_output=True, text=True,
                             timeout=10).stdout
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0] == "addr":
                return parts[1].upper()
    except Exception:
        pass
    try:
        return Path(SYSFS_BLUETOOTH, adapter,
                    "address").read_text().strip().upper()
    except Exception:
        return None


def apply_address_spoof(app_adapter, target, script=None):
    """Set the app-facing adapter's Bluetooth address to the
    figure's identity address, via tools/set_adapter_address.sh.
    Returns True only when the address verifiably changed. Runs
    before any BLE work starts (the helper restarts bluetoothd)."""
    adapter = app_adapter or "hci0"
    target = target.upper()
    before = adapter_address(adapter)
    say("Address spoof: %s is currently %s; setting it to the "
        "figure's identity address %s ..."
        % (adapter, before or "?", target))
    if script is None:
        script = Path(__file__).resolve().parent \
            / "set_adapter_address.sh"
    try:
        proc = subprocess.run(["bash", str(script), adapter, target],
                              capture_output=True, text=True,
                              timeout=90)
        for line in (proc.stdout + proc.stderr).splitlines():
            say("   " + line)
    except Exception as exc:
        say("!! address spoof helper failed to run: %s" % exc)
        return False
    after = adapter_address(adapter)
    if after == target:
        say("Address spoof ACTIVE: the app will meet the fake at "
            "%s, the figure's own address." % target)
        say("The adapter keeps that address until the Pi reboots "
            "(a reboot restores its normal address, %s)."
            % (before or "unknown"))
        return True
    say("!! address spoof FAILED: %s is still %s."
        % (adapter, after or "?"))
    return False


async def find_figure(seconds=15.0, adapter=None):
    from bleak import BleakScanner
    say("Scanning for the real figure (%ds)..." % seconds)
    found = {}

    def cb(device, adv):
        uuids = [u.lower() for u in (adv.service_uuids or [])]
        name = (adv.local_name or device.name or "")
        if LWP_SERVICE_UUID in uuids or "mario" in name.lower():
            found[device.address] = (device, adv)

    kwargs = {"adapter": adapter} if adapter else {}
    try:
        scanner = BleakScanner(detection_callback=cb, **kwargs)
    except TypeError:
        scanner = BleakScanner(detection_callback=cb)
    await scanner.start()
    await asyncio.sleep(seconds)
    await scanner.stop()
    if not found:
        return None
    best = max(found.values(), key=lambda da: da[1].rssi or -999)
    return best[0]


class Relay:
    def __init__(self, loop, figure_adapter=None, app_adapter=None):
        self.loop = loop
        self.figure = None
        self.server = None
        self.figure_adapter = figure_adapter
        self.app_adapter = app_adapter
        self.running = True
        self.figure_gone = asyncio.Event()
        self.app_writes = 0
        self.fig_notes = 0
        # Forward-path accounting (v8): every packet the relay moves
        # is counted, and every failed forward is logged loudly, so a
        # log can PROVE whether anything was lost instead of anyone
        # having to take the relay's word for it.
        self.fwd_ok = 0          # app writes confirmed written to the figure
        self.fwd_failed = 0      # app writes whose forward raised
        self.appbound_failed = 0  # figure notifications the fake failed to pass on
        self.dropped_no_app = 0  # figure notifications arrived while no app side was up
        # Identity consistency (v10): the app-adapter's own address
        # as bytes, once known. The fake presents THIS as the hub's
        # primary MAC (see _maybe_rewrite), so the identity the app
        # learns from the figure's own property matches the address
        # it is actually connected to.
        self.app_mac_bytes = None
        self._mac_rewrite_noted = False
        self.last_app_write = 0.0
        self.tasks = []
        self._agent_bus = None
        self._agent_mgr = None
        self._agent_path = "/org/muse/marioagent"
        self.mode = "app"            # app | handoff | boot
        self._boot_requested = False
        self._handoff_started = False
        self._restore_started = False

    # ------------------------------------------------------------ figure
    def _figure_disconnected(self, _client):
        say("!! FIGURE LINK DOWN -- the connection to the real figure "
            "dropped.")
        self.figure_gone.set()
        if self.mode == "boot" and not self._restore_started:
            self._restore_started = True
            say("The bootloader link is down -- the figure should be "
                "rebooting; restoring normal relay mode...")
            try:
                asyncio.ensure_future(self._restore_normal_mode())
            except RuntimeError:
                self.loop.call_soon_threadsafe(
                    asyncio.ensure_future, self._restore_normal_mode())

    def _maybe_rewrite(self, char_uuid, data):
        """Identity consistency (v10): if this is the figure's Hub
        Property answer for the primary MAC (type 0x01, property
        0x0D, op 0x06 Update), present the app adapter's own
        address instead of the figure's real one. The app learns
        'the hub's MAC' from this very answer; making it match the
        address the app is actually connected to keeps the
        presented identity self-consistent. The relay log always
        shows the figure's original bytes -- only what the fake
        forwards to the app is rewritten. Everything else passes
        through untouched."""
        if char_uuid != LWP_CHAR_UUID or not self.app_mac_bytes:
            return data
        raw = bytes(data)
        if (len(raw) >= 11 and raw[2] == 0x01 and raw[3] == 0x0D
                and raw[4] == 0x06
                and raw[5:11] != self.app_mac_bytes):
            if not self._mac_rewrite_noted:
                self._mac_rewrite_noted = True
                say("   ** identity consistency: presenting this "
                    "adapter's address (%s) as the hub primary MAC "
                    "(the figure reported %s)"
                    % (":".join("%02X" % b
                                for b in self.app_mac_bytes),
                       ":".join("%02X" % b for b in raw[5:11])))
            return raw[:5] + self.app_mac_bytes + raw[11:]
        return data

    def figure_notification(self, char_uuid):
        def handler(_sender, data):
            self.fig_notes += 1
            log_packet("FIG->APP", CHANNELS[char_uuid][1], char_uuid, data)
            if (char_uuid == LWP_CHAR_UUID and self.mode == "app"
                    and self._boot_requested
                    and not self._handoff_started):
                raw = bytes(data)
                if len(raw) >= 4 and raw[2] == 0x02 and raw[3] == 0x32:
                    self._handoff_started = True
                    say(">> Boot ack received (the figure WILL go "
                        "into boot mode). Starting the bootloader "
                        "handoff in 2 s...")
                    self.loop.call_later(2.0, self._schedule_handoff)
            if self.server is None:
                self.dropped_no_app += 1
                return
            fwd = self._maybe_rewrite(char_uuid, data)
            try:
                ch = self.server.get_characteristic(char_uuid)
                if ch is not None:
                    ch.value = bytearray(fwd)
                    res = self.server.update_value(CHANNELS[char_uuid][0],
                                                   char_uuid)
                    if inspect.isawaitable(res):
                        self.loop.call_soon_threadsafe(
                            asyncio.ensure_future, res)
            except Exception as exc:
                self.appbound_failed += 1
                say("   !! forward to app failed (%s)" % exc)
        return handler

    # ------------------------------------------------------- pairing agent
    async def start_pairing_agent(self):
        """Register our own BlueZ pairing agent (NoInputNoOutput,
        auto-accept) and make it the default, so pairing on BOTH
        links is silent Just Works -- exactly like the real figure.
        Without this, the Pi's desktop Bluetooth agent claims a
        display and pairing stalls on a code-confirmation prompt."""
        if not _HAVE_DBUS_SERVICE:
            say("!! dbus_next.service unavailable -- cannot register "
                "the pairing agent; pairing prompts may appear.")
            return
        try:
            from dbus_next.aio import MessageBus
            from dbus_next import BusType
            self._agent_bus = await MessageBus(
                bus_type=BusType.SYSTEM).connect()
            self._agent_bus.export(self._agent_path, _PairingAgent())
            intro = await self._agent_bus.introspect("org.bluez",
                                                     "/org/bluez")
            proxy = self._agent_bus.get_proxy_object("org.bluez",
                                                     "/org/bluez", intro)
            self._agent_mgr = proxy.get_interface(
                "org.bluez.AgentManager1")
            await self._agent_mgr.call_register_agent(
                self._agent_path, "NoInputNoOutput")
            await self._agent_mgr.call_request_default_agent(
                self._agent_path)
            say("Pairing agent ready: the Pi now pairs like a "
                "screenless gadget (no code prompts).")
        except Exception as exc:
            self._agent_mgr = None
            say("!! could not register the pairing agent (%s) -- "
                "pairing prompts may appear." % exc)

    async def stop_pairing_agent(self):
        try:
            if self._agent_mgr is not None:
                await self._agent_mgr.call_unregister_agent(
                    self._agent_path)
        except Exception:
            pass
        try:
            if self._agent_bus is not None:
                self._agent_bus.disconnect()
        except Exception:
            pass
        self._agent_mgr = None
        self._agent_bus = None

    async def connect_figure(self, device):
        from bleak import BleakClient
        say("Connecting to the real figure %s ..." % device.address)
        kwargs = {"timeout": 25.0,
                  "disconnected_callback": self._figure_disconnected}
        if self.figure_adapter:
            kwargs["adapter"] = self.figure_adapter
        try:
            self.figure = BleakClient(device, **kwargs)
        except TypeError:
            kwargs.pop("adapter", None)
            self.figure = BleakClient(device, **kwargs)
        await self.figure.connect()
        try:
            say("Figure link MTU: %s (max write payload %s bytes)"
                % (self.figure.mtu_size, self.figure.mtu_size - 3))
        except Exception:
            pass
        say("Connected. Pairing (like the probe does)...")
        try:
            await asyncio.wait_for(self.figure.pair(), timeout=30)
            say("Paired with the figure.")
        except asyncio.TimeoutError:
            say("!! pairing TIMED OUT after 30 s. If a code prompt is "
                "sitting somewhere, pairing is stuck on it. A stale "
                "half-bond can also cause this: on the Pi run "
                "'bluetoothctl remove %s' and start the relay again."
                % device.address)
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

    async def figure_supervisor(self):
        """If the figure link drops, get it back without human help."""
        while self.running:
            await self.figure_gone.wait()
            self.figure_gone.clear()
            if not self.running:
                break
            if self.mode != "app":
                continue
            say("Reconnecting to the figure in 3 s...")
            await asyncio.sleep(3)
            while self.running:
                try:
                    device = await find_figure(
                        adapter=self.figure_adapter)
                    if device is None:
                        raise RuntimeError("figure not found in scan")
                    await self.connect_figure(device)
                    say("Figure link restored.")
                    break
                except Exception as exc:
                    say("   reconnect attempt failed (%s); "
                        "retrying in 5 s..." % exc)
                    await asyncio.sleep(5)

    async def start_figure_side(self, device):
        await self.connect_figure(device)
        self.tasks.append(asyncio.ensure_future(self.figure_supervisor()))

    # --------------------------------------------------------------- app
    def app_write(self, characteristic, value, **_kwargs):
        char_uuid = str(characteristic.uuid).lower()
        label = CHANNELS.get(char_uuid, (None, "?"))[1]
        now = time.monotonic()
        if self.last_app_write and now - self.last_app_write >= 10:
            say("-- app active again after %.0f s of silence "
                "(likely a (re)connect) --" % (now - self.last_app_write))
        self.last_app_write = now
        self.app_writes += 1
        log_packet("APP->FIG", label, char_uuid, value)
        if char_uuid == LWP_CHAR_UUID and self.mode == "app":
            raw = bytes(value)
            if len(raw) >= 4 and raw[2] == 0x10 \
                    and b"LPF2-Boot" in raw:
                self._boot_requested = True
                say(">> UPDATE SEQUENCE STARTED: the app just told "
                    "the figure to enter its bootloader (LPF2-Boot).")
        if self.figure is None or not self.figure.is_connected:
            self.fwd_failed += 1
            say("   !! figure link is down -- app write #%d dropped"
                % self.app_writes)
            return
        self.loop.call_soon_threadsafe(
            asyncio.ensure_future,
            self._forward_to_figure(char_uuid, bytes(value),
                                    self.app_writes))

    async def _forward_to_figure(self, char_uuid, data, seq):
        """The actual app->figure hop, with accounting. Before v8
        this was a bare fire-and-forget task: if the write to the
        figure raised, the exception died inside the task and the
        log said nothing -- a lost packet would have been invisible.
        Now a failure names the exact packet it took with it."""
        try:
            await self.figure.write_gatt_char(char_uuid, data,
                                              response=False)
            self.fwd_ok += 1
        except Exception as exc:
            self.fwd_failed += 1
            say("   !! FORWARD TO FIGURE FAILED for app write #%d "
                "(%s, %d bytes, starts %s): %s"
                % (seq, CHANNELS[char_uuid][1], len(data),
                   data[:8].hex(" "), exc))

    def app_read(self, characteristic, **_kwargs):
        char_uuid = str(characteristic.uuid).lower()
        label = CHANNELS.get(char_uuid, (None, "?"))[1]
        log_packet("APP-READ", label, char_uuid,
                   characteristic.value or bytearray())
        return characteristic.value

    async def heartbeat(self):
        while self.running:
            await asyncio.sleep(30)
            if self.running:
                up = (self.figure is not None
                      and self.figure.is_connected)
                say(".. heartbeat: figure link %s, app writes so far "
                    "%d (forwarded ok %d, FAILED %d), figure "
                    "notifications so far %d (to-app failures %d, "
                    "dropped no-app %d)"
                    % ("UP" if up else "DOWN", self.app_writes,
                       self.fwd_ok, self.fwd_failed, self.fig_notes,
                       self.appbound_failed, self.dropped_no_app))

    async def start_app_side(self, name=FAKE_NAME, boot_first=False):
        if self.app_mac_bytes is None:
            addr = adapter_address(self.app_adapter or "hci0")
            if addr:
                try:
                    self.app_mac_bytes = bytes(
                        int(part, 16) for part in addr.split(":"))
                    say("Identity consistency: this adapter is %s; "
                        "the fake presents that as the hub's "
                        "primary MAC." % addr)
                except Exception:
                    self.app_mac_bytes = None
        _patch_bless_advertisement()
        from bless import (BlessServer, GATTAttributePermissions,
                           GATTCharacteristicProperties)
        W = GATTCharacteristicProperties.write
        WNR = GATTCharacteristicProperties.write_without_response
        N = GATTCharacteristicProperties.notify
        RW = (GATTAttributePermissions.readable
              | GATTAttributePermissions.writeable)

        kwargs = {"name": name, "loop": self.loop}
        if self.app_adapter:
            kwargs["adapter"] = self.app_adapter
        try:
            server = BlessServer(**kwargs)
        except TypeError:
            kwargs.pop("adapter", None)
            server = BlessServer(**kwargs)
        server.write_request_func = self.app_write
        server.read_request_func = self.app_read

        # bless advertises the FIRST service registered, so in the
        # bootloader phase the OAD service goes first when the real
        # bootloader advertised it.
        layout = [
            (LWP_SERVICE_UUID, [(LWP_CHAR_UUID, W | WNR | N)]),
            (OAD_SERVICE_UUID, [(OAD_FFC1, W | WNR | N),
                                (OAD_FFC2, W | WNR | N),
                                (OAD_FFC5, WNR | N)]),
        ]
        if boot_first:
            layout.reverse()
        for svc_uuid, chars in layout:
            await server.add_new_service(svc_uuid)
            for char_uuid, props in chars:
                await server.add_new_characteristic(
                    svc_uuid, char_uuid, props, None, RW)
        await server.start()
        self.server = server
        say("Fake figure '%s' is advertising (legacy, BlueZ)." % name)
        # Prove what the advertisement actually carries, from the object
        # BlueZ registered -- not from what we hope it carries.
        try:
            adv = server.app.advertisements[0]
            mfr = {hex(k): bytes(v.value).hex(" ")
                   for k, v in adv._manufacturer_data.items()}
            say("Advertisement check: name=%r uuids=%s manufacturer=%s"
                % (adv._local_name, adv._service_uuids, mfr))
        except Exception as exc:
            say("   (could not read back the advertisement: %s)" % exc)

    # ------------------------------------------------- bootloader handoff
    def _schedule_handoff(self):
        task = asyncio.ensure_future(self._boot_handoff())
        self.tasks.append(task)

    async def _boot_handoff(self):
        if self.mode != "app" or not self.running:
            return
        say("=" * 60)
        if self.figure is not None and self.figure.is_connected:
            # v6 primary path (Cayden's correction): do NOT touch
            # the figure link. The figure switches into update mode
            # in place -- screen logo on, manufacturer mode byte
            # flips to 02 -- and only reboots at the very end of
            # the update. What the app waits for is the end of ITS
            # OWN connection (v3 measured: with both links held
            # open it sends nothing at all); then it goes looking
            # for the boot-mode figure. So hang up on the app only,
            # and come back wearing the boot identity measured in
            # the v4 hunt. The transfer then flows over the
            # original, untouched figure connection.
            self.mode = "boot"
            say("BOOT HANDOFF (app side only): the figure link "
                "stays UP -- the figure is already in update "
                "mode. Re-presenting the fake in its boot "
                "identity...")
            try:
                if self.server is not None:
                    await self.server.stop()
            except Exception:
                pass
            self.server = None
            boot_adv = SimpleNamespace(
                local_name=FAKE_NAME,
                manufacturer_data={
                    MANUFACTURER_COMPANY_ID: BOOT_MANUFACTURER_DATA},
                service_uuids=[LWP_SERVICE_UUID, OAD_SERVICE_UUID])
            try:
                await self._start_boot_fake(boot_adv)
            except Exception as exc:
                say("!! boot clone failed (%s) -- restoring "
                    "normal mode." % exc)
                await self._restore_normal_mode()
                return
            self._restore_started = False
            say("*** BOOTLOADER TUNNEL LIVE ***")
            say("The app should now reconnect and start sending "
                "the firmware over the original figure link. "
                "Every block is being logged.")
            return
        # Fallback (the v4 path): the figure link is already down,
        # so hunt its boot-mode advertisement and clone it.
        self.mode = "handoff"
        say("BOOT HANDOFF: the figure link is down, hunting for "
            "its boot-mode advertisement...")
        try:
            if self.figure is not None:
                await self.figure.disconnect()
        except Exception:
            pass
        self.figure = None
        try:
            if self.server is not None:
                await self.server.stop()
        except Exception:
            pass
        self.server = None
        await asyncio.sleep(2)
        if not self.running:
            return
        try:
            found = await self._hunt_bootloader(seconds=30)
        except Exception as exc:
            say("!! bootloader hunt failed (%s)" % exc)
            found = None
        if not self.running:
            return
        if found is None:
            say("!! no bootloader found -- restoring normal mode.")
            await self._restore_normal_mode()
            return
        device, adv = found
        try:
            await self._connect_bootloader(device, adv)
            await self._start_boot_fake(adv)
        except Exception as exc:
            say("!! bootloader setup failed (%s) -- restoring "
                "normal mode." % exc)
            await self._restore_normal_mode()
            return
        self.mode = "boot"
        self._restore_started = False
        say("*** BOOTLOADER TUNNEL LIVE ***")
        say("The app should now find the 'figure' again and start "
            "sending the firmware. Every block is being logged.")

    async def _hunt_bootloader(self, seconds=30):
        from bleak import BleakScanner
        say("Hunting for the bootloader for %d s -- logging every "
            "advertiser I see:" % seconds)
        seen = {}

        def cb(device, adv):
            if device.address in seen:
                return
            seen[device.address] = (device, adv)
            uuids = [u.lower() for u in (adv.service_uuids or [])]
            mfr = {hex(k): bytes(v).hex(" ")
                   for k, v in (adv.manufacturer_data or {}).items()}
            say("   adv: name=%r addr=%s uuids=%s manufacturer=%s"
                % (adv.local_name or device.name, device.address,
                   uuids, mfr))

        kwargs = {"adapter": self.figure_adapter} \
            if self.figure_adapter else {}
        try:
            scanner = BleakScanner(detection_callback=cb, **kwargs)
        except TypeError:
            scanner = BleakScanner(detection_callback=cb)
        await scanner.start()
        await asyncio.sleep(seconds)
        await scanner.stop()
        for want, why in (
                (OAD_SERVICE_UUID, "advertises the OAD service"),
                (LWP_SERVICE_UUID, "advertises the LWP service")):
            for device, adv in seen.values():
                uuids = [u.lower() for u in (adv.service_uuids or [])]
                if want in uuids:
                    say("Bootloader candidate (%s): %r at %s"
                        % (why, adv.local_name or device.name,
                           device.address))
                    return device, adv
        for device, adv in seen.values():
            name = (adv.local_name or device.name or "").lower()
            if "boot" in name or "lpf2" in name:
                say("Bootloader candidate (name): %r at %s"
                    % (adv.local_name, device.address))
                return device, adv
        return None

    async def _connect_bootloader(self, device, adv):
        from bleak import BleakClient
        say("Connecting to the bootloader %s ..." % device.address)
        kwargs = {"timeout": 25.0,
                  "disconnected_callback": self._figure_disconnected}
        if self.figure_adapter:
            kwargs["adapter"] = self.figure_adapter
        try:
            self.figure = BleakClient(device, **kwargs)
        except TypeError:
            kwargs.pop("adapter", None)
            self.figure = BleakClient(device, **kwargs)
        await self.figure.connect()
        try:
            say("Bootloader link MTU: %s (max write payload %s bytes)"
                % (self.figure.mtu_size, self.figure.mtu_size - 3))
        except Exception:
            pass
        say("Connected to the bootloader. Its GATT table:")
        try:
            for svc in self.figure.services:
                say("   service %s" % svc.uuid)
                for ch in svc.characteristics:
                    say("      char %s props=%s"
                        % (ch.uuid, ",".join(ch.properties)))
        except Exception as exc:
            say("   (could not dump the GATT table: %s)" % exc)

        async def subscribe_all():
            done = []
            for char_uuid in CHANNELS:
                try:
                    await self.figure.start_notify(
                        char_uuid,
                        self.figure_notification(char_uuid))
                    done.append(CHANNELS[char_uuid][1])
                except Exception as exc:
                    say("   (boot: cannot subscribe to %s: %s)"
                        % (CHANNELS[char_uuid][1], exc))
            return done

        done = await subscribe_all()
        if not done:
            say("No subscriptions worked -- trying pairing with "
                "the bootloader, then subscribing again...")
            try:
                await asyncio.wait_for(self.figure.pair(),
                                       timeout=20)
                done = await subscribe_all()
            except Exception as exc:
                say("   (boot pairing attempt failed: %s)" % exc)
        say("Bootloader subscriptions: %s"
            % (", ".join(done) or "NONE"))

    async def _start_boot_fake(self, adv):
        global ADV_MFR_DATA, ADV_SERVICE_UUIDS
        mfr = adv.manufacturer_data or {}
        if mfr:
            ADV_MFR_DATA = bytes(next(iter(mfr.values())))
            say("Cloning the bootloader's manufacturer block: %s"
                % ADV_MFR_DATA.hex(" "))
        # Advertise EXACTLY like the proven app-mode fake -- the LWP
        # service UUID only -- with just the manufacturer mode byte
        # flipped to 02. Do NOT advertise both LEGO UUIDs: v5/v6
        # tried, and BlueZ rejected the registration outright
        # ("Failed to register advertisement", measured in the v6
        # run). The arithmetic: a legacy advertisement holds 31
        # bytes; flags 3 + one 128-bit UUID 18 + the manufacturer
        # block 10 = exactly 31 (why app mode works), but TWO
        # 128-bit UUIDs make 47 -- physically impossible in one
        # legacy packet. The real figure gets its extra UUIDs in
        # via the scan-response packet, which bless cannot fill.
        # The OAD service does not need advertising anyway: it sits
        # in the fake's GATT table for the app to find after it
        # connects, same as in app mode.
        ADV_SERVICE_UUIDS = None
        name = adv.local_name or FAKE_NAME
        await self.start_app_side(name=name, boot_first=False)
        say("Bootloader clone is advertising as %r." % name)

    async def _restore_normal_mode(self):
        global ADV_MFR_DATA, ADV_SERVICE_UUIDS
        self.mode = "handoff"
        say("Restoring normal relay mode...")
        try:
            if self.server is not None:
                await self.server.stop()
        except Exception:
            pass
        self.server = None
        try:
            if self.figure is not None:
                await self.figure.disconnect()
        except Exception:
            pass
        self.figure = None
        ADV_MFR_DATA = MANUFACTURER_DATA
        ADV_SERVICE_UUIDS = None
        self._boot_requested = False
        self._handoff_started = False
        device = await find_figure(adapter=self.figure_adapter)
        if device is None:
            say("!! figure not found for normal mode -- press "
                "ENTER and start the relay again.")
            self.mode = "app"
            self._restore_started = False
            return
        await self.connect_figure(device)
        await self.start_app_side()
        self.figure_gone.clear()
        self.mode = "app"
        self._restore_started = False
        say("Normal relay mode restored.")

    async def stop(self):
        self.running = False
        self.figure_gone.set()
        for task in self.tasks:
            task.cancel()
        try:
            if self.server is not None:
                await self.server.stop()
        except Exception:
            pass
        try:
            if self.figure is not None:
                await self.figure.disconnect()
        except Exception:
            pass
        await self.stop_pairing_agent()


async def wait_for_enter():
    try:
        await asyncio.get_running_loop().run_in_executor(None, input)
    except EOFError:
        # Headless run (stdin closed or /dev/null): there is no
        # ENTER to wait for -- just run until killed.
        await asyncio.Event().wait()


async def async_main():
    global LOG
    parser = argparse.ArgumentParser(description="Mario BLE relay (Linux)")
    parser.add_argument("--figure-adapter", default=None,
                        help="adapter for the link TO the figure, "
                             "e.g. hci1 (default: system default)")
    parser.add_argument("--app-adapter", default=None,
                        help="adapter for the fake figure the app "
                             "connects to, e.g. hci0 (default: system "
                             "default)")
    parser.add_argument("--spoof-address", nargs="?",
                        const=FIGURE_IDENTITY_ADDRESS, default=None,
                        metavar="ADDR",
                        help="before starting, set the app-side "
                             "adapter's Bluetooth address to the "
                             "figure's identity address (a bare "
                             "--spoof-address uses %s). The app's "
                             "firmware-update flow appears to key on "
                             "that address; normal app features do "
                             "not. Restarts the bluetooth service; "
                             "a Pi reboot restores the normal address."
                             % FIGURE_IDENTITY_ADDRESS)
    args = parser.parse_args()

    script_dir = Path(__file__).resolve().parent
    log_path = script_dir / ("mario-relay-%s.log"
                             % datetime.now().strftime("%Y%m%d-%H%M%S"))
    LOG = open(log_path, "w", encoding="utf-8")
    say("=" * 70)
    say("LEGO Mario BLE relay (Linux) v2 -- %s"
        % datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    say("Log file: %s" % log_path)
    if args.figure_adapter or args.app_adapter:
        say("Adapters: figure=%s, app=%s"
            % (args.figure_adapter or "default",
               args.app_adapter or "default"))
    say("=" * 70)

    if args.spoof_address:
        if not apply_address_spoof(args.app_adapter,
                                   args.spoof_address):
            say("Aborting: --spoof-address was requested but the "
                "address did not change, so this run would not be "
                "the experiment you asked for.")
            LOG.close()
            return 1
        if (args.figure_adapter or "hci0") \
                == (args.app_adapter or "hci0"):
            say("NOTE: one adapter is doing both jobs, so the link "
                "TO the figure also originates from the figure's "
                "own address now. If the figure refuses that "
                "connection, the log will show it -- the cure is a "
                "second radio (a USB Bluetooth dongle) for the "
                "figure side via --figure-adapter.")

    device = await find_figure(adapter=args.figure_adapter)
    if device is None:
        say("No figure found. Is it ON and near the computer, and is the")
        say("phone app closed so the figure is free?")
        LOG.close()
        return 1

    relay = Relay(asyncio.get_running_loop(),
                  figure_adapter=args.figure_adapter,
                  app_adapter=args.app_adapter)
    try:
        await relay.start_pairing_agent()
        await relay.start_figure_side(device)
        await relay.start_app_side()
        relay.tasks.append(asyncio.ensure_future(relay.heartbeat()))
        say("")
        say("*** RELAY IS LIVE ***")
        say("Open the LEGO app on the phone now and connect to Mario.")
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
