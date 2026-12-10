# The Bluetooth Update Path — Can Custom Firmware Ride LEGO's Own Update Feature?

**Question (Cayden's):** the figure already accepts new firmware over
Bluetooth from LEGO's app. Can *our* firmware eventually go in the same
way — no screwdriver, no debug pads?

**Short answer:** on LEGO's *hubs*, exactly this trick already works —
it's how Pybricks exists. Whether it works on *Mario* depends on a
handful of questions nobody has answered yet. Some of them the probe
(`mario_probe.py`) answers tomorrow; the rest need an update capture or
a sacrificial figure. This doc is the map. The honest caveat from
[../RESEARCH.md](../RESEARCH.md) still stands: no firmware dump, no
identified SoC, no custom code ever run on this figure — so there is
**no flashable firmware today**, by any route. This is about which
route we *prepare* for.

---

## 1. How the LEGO app updates Mario today (what's actually known)

- The **only** update channel is the LEGO Super Mario app over BLE.
  An update takes "a little more than three minutes"; the app also has
  a **Restore** function that rewrites the figure back to a known-good
  state in ~20–30 minutes. A restore that can recover a figure implies
  a **bootloader that lives outside the application image** and
  survives it being broken — the single most encouraging documented
  fact about this device.
  (LEGO Support, *LEGO Super Mario troubleshooting* —
  https://www.lego.com/en-us/service/help-topics/article/lego-super-mario-troubleshooting)
- Out of the box the firmware only contains Starter Course data;
  updates deliver new sets' data as well as code — so update payloads
  are substantial and content-bearing, not tiny patches. (Same source.)
- **Nobody has published** what the app downloads, from where, in what
  container, or what it says to the figure during those three minutes.
  No capture, no APK teardown, no update-file analysis exists in the
  public record (RESEARCH.md §2.5, §3.1). Everything in §3–§4 below is
  therefore precedent and protocol archaeology, not Mario fact.

## 2. The update machinery the LWP3 spec itself documents

Mario speaks LEGO Wireless Protocol 3, and LEGO's own published spec
for that protocol contains a firmware-update chapter — written for the
hub family, present in the shared protocol the figure implements
(LEGO, *LEGO Wireless Protocol 3.0.00* —
https://lego.github.io/lego-ble-wireless-protocol-docs/):

- **"Go Into Boot Mode" (message `0x10`)**: the application firmware
  can be *asked over BLE* to reboot into the boot loader. The only
  guard is a fixed, published safety string — the 9 ASCII bytes
  `LPF2-Boot`. It is an anti-accident catch, not a secret and not a
  signature (§3.11 of the spec).
- **A separate boot loader task is assumed by the design**: Hub
  Property `0x0E` is the *Secondary MAC Address*, documented as "the
  MAC address used for the Boot Loader task" — different from the
  app's Primary MAC (`0x0D`) — and the spec notes the System Type ID
  "is also advertised by both the normal application and the Boot
  Loader" (§3.5.5). I.e. in this protocol family, the bootloader is a
  second BLE citizen with its own address and its own GATT service.
- **Lock Memory (`0x11`)** exists so production can lock the chip so
  that "the FirmWare can still be updated, but only via the
  application itself — NOT via a debugger tool" (safety string
  `Lock-Mem`; §3.12). Two lessons: LEGO anticipated the debug-port
  route and built a way to close it; and even a locked chip is still
  expected to accept firmware *through the update path*. Its status
  can be queried with **Lock Status Request (`0x12`) → Lock Status
  (`0x13`)** (§3.13–3.14). (The probe deliberately does **not** send
  `0x10`, `0x11` or `0x12` — see §6.)
- The spec's user-interface notes add that on hubs, "the button
  pressed from powerup is also used for detecting 'Go into bootloader
  mode'" (§2.4.1) — a physical entry gesture exists alongside the
  software one.

Whether *Mario's* firmware implements any of §3.11–3.14 is unknown.
The messages are part of the shared spec; the figure is under no
obligation to honour them, and its app has never been observed sending
them.

## 3. The Pybricks precedent — this exact trick, working, on LEGO hubs

Pybricks is a third-party MicroPython firmware that **completely
replaces the stock firmware on retail LEGO hubs**, installed by
ordinary users, over Bluetooth, using LEGO's own bootloader. It has
worked for years, at scale, which makes it the strongest evidence
available about how LEGO bootloaders of this era behave.

**How it works** (from the Pybricks source, which is the protocol
documentation that matters):

- Supported for this route: the Powered Up **Move Hub (type `0x40`),
  City Hub (`0x41`) and Technic Hub (`0x80`)** — the bootloader
  protocol's own source comments call these "the subset of hubs that
  actually support this bootloader protocol".
- **Entry:** hold the hub's button while powering on until the light
  blinks multicolour (or the LEGO app sends the `0x10` message from
  §2). The hub then advertises a **separate bootloader GATT service**:
  service `00001625-1212-efde-1623-785feabcd123`, characteristic
  `00001626-1212-efde-1623-785feabcd123`.
- **The bootloader command set is tiny**: `InitLoader (0x44)`,
  `GetInfo (0x55)`, `EraseFlash (0x11)`, `ProgramFlash (0x22)` —
  firmware in chunks of at most 14–32 bytes — `GetChecksum (0x66)`,
  `GetFlashState (0x77)`, `StartApp (0x33)`, `Disconnect (0x88)`.
  `GetInfo` hands back the bootloader version, the **flash start and
  end addresses** it will accept writes to, and the hub type.
- **There is no signature verification.** The only integrity check in
  the entire flow is the checksum returned by `ProgramFlash` /
  `GetChecksum` — a **single byte** (an XOR-style running checksum in
  the reference tooling). That catches line noise. It cannot tell a
  LEGO image from a Pybricks image, and demonstrably doesn't:
  Pybricks images are accepted, run, and can later be replaced by the
  official image again through the same path ("Restore official LEGO
  firmware" is a menu item in Pybricks Code).
- Sources: Pybricks Code, `src/lwp3-bootloader/protocol.ts` —
  https://raw.githubusercontent.com/pybricks/pybricks-code/master/src/lwp3-bootloader/protocol.ts ;
  Pybricks flashing-tools overview (LWP3 BLE bootloader path, the
  request set, and the separate USB-DFU path below) —
  https://deepwiki.com/pybricks/pybricks-micropython/7.4-firmware-flashing-tools ;
  a real over-Bluetooth flash log ("Searching for LEGO Bootloader",
  button held until it flashes multicolour) —
  https://github.com/pybricks/pybricksdev/issues/7

**The contrast case:** the newer SPIKE Prime / Essential hubs are
*not* flashed this way — Pybricks installs there over **USB**, using
the STM32's ROM DFU bootloader. Also unsigned, but wired, and those
hubs have a USB port. Mario has no port at all: for this figure,
Bluetooth-or-nothing is a hardware fact, which is why the BLE
bootloader question is the whole ballgame.

**What the precedent does *not* prove:** that Mario's bootloader is
the same code. Mario is a different product line (system type `0x43`,
not one of the three hub types above), updated by a different app
(Super Mario, not Powered Up / Pybricks Code). LEGO may have reused
the hub bootloader wholesale, adapted it, or replaced it with
something signed and proprietary. All three are live possibilities;
§4 is about telling them apart.

## 4. What would have to be true for the same trick to work on Mario

1. **A bootloader exists as a separate, BLE-reachable entity.**
   (Strong prior: the app Restore function implies one; the LWP3
   design assumes one. Unproven for this figure.)
2. **We can get into it**: by button-hold at power-on (hub-style), by
   the `0x10` message, or by the app asking on our behalf. At least
   one door must open from outside.
3. **It speaks something we can implement**: ideally the documented
   1625-service protocol of §3; workable if it's a close variant;
   a research project if it's wholly proprietary.
4. **It accepts unsigned images** (checksum-only, like the hubs). If
   it verifies a LEGO signature, this route is dead unless the
   signing key or a signing oracle (e.g. tricking the app) turns up —
   neither is a plan.
5. **We know enough to build an image it can run**: flash layout
   (the hub bootloader *tells* you via `GetInfo`; Mario's may too),
   plus the SoC/toolchain/memory facts that today are still behind
   PLAN.md step 4 (opening a figure). Note the sting: even a fully
   open bootloader doesn't remove the need to know what chip we're
   compiling for. It removes the *debug-access* blocker, not the
   *identification* one — although a bootloader `GetInfo`-style reply
   or the update file itself might leak exactly those facts.
6. **Recovery survives**: after a bad experimental image, the app
   Restore (or re-entering the bootloader) must still work. This is
   testable only by risking it — on the spare figure, last, with
   everything else already known.

## 5. Who can answer what

| Question | The probe (tomorrow) | App-traffic / app-file analysis | A second (spare) figure | Screwdriver (PLAN.md) |
|---|---|---|---|---|
| Standard LWP3 service + full GATT map | ✅ enumerates everything, incl. any 1625/1626 sighting | — | — | — |
| FW / HW / radio versions, system type | ✅ Hub Property queries | — | — | — |
| Does it report a **bootloader (secondary) MAC**? | ✅ Property `0x0E` query | — | — | — |
| Full port map; DEBUG mode + port `0x55` metadata | ✅ 0x21/0x22 requests | — | — | — |
| Does a **bootloader device appear** on a button-hold power-on? | ✅ `--bootloader-scan` phase (scan + list only) | — | helpful (keep your good figure stock) | — |
| What does the app actually send during an update? Format of the update file? Signed? | ❌ | ✅ **the** source: capture an update; pull the app apart | ✅ needed to capture against (updates change state) | — |
| Does the bootloader accept an **unsigned** image? | ❌ (probe sends no firmware commands, ever) | ◐ strong hints if the file is unsigned-looking | ✅ the eventual test — a minimal known-answer image, attempted only with a recovery plan | — |
| Bootloader flash layout (start/end addresses) | ❌ from the app firmware | ◐ maybe, from the update file | ✅ via bootloader `GetInfo`, once we're in | ◐ from a flash dump |
| SoC / RAM / LCD identity | ❌ | ◐ the update file may leak all three | — | ✅ definitive (PLAN.md step 4) |
| Is debug (SWD/UART) fused off? (`0x11` Lock-Mem world) | ◐ Lock *status* is queryable in principle (`0x12`) — the probe doesn't ask; see §6 | — | — | ✅ definitive |

## 6. Safety rules for this route (non-negotiable)

- The probe sends **no** firmware-family messages. `0x10` (Go Into
  Boot Mode) is a state change we schedule deliberately, on the
  spare figure, with a plan — never a probe default.
- **`0x11` (Lock Memory) is never sent, by anything, ever.** It is a
  one-way production command that can permanently close the debug
  route. It appears in this doc only so nobody mistakes it for a
  tool.
- Update-path experiments happen **only on the spare figure**, on
  fresh batteries, with the stock app installed and the Restore
  function confirmed working *before* the experiment.
- Until question 4 (signatures) is answered, assume the answer might
  be "signed" and don't build anything that depends on "unsigned".

## 7. Decision tree

```
Probe results + (later) update capture
│
├─ Bootloader service (1625) found, or button-hold scan finds a
│  bootloader device, or the update file is plainly an unsigned
│  raw image
│    └─► Next: talk to the bootloader (GetInfo) on the SPARE figure.
│        │
│        ├─ GetInfo answers, flash range disclosed, and a test
│        │  image is accepted (checksum-only, hub-style)
│        │    └─► **FIRMWARE PROJECT IS GO over Bluetooth.**
│        │        PLAN.md's physical route becomes the fallback.
│        │        Remaining work: SoC/image format (from GetInfo,
│        │        the update file, or one opened figure), then the
│        │        Doom skeleton in ../src/ becomes the payload.
│        │
│        └─ Bootloader present but rejects unsigned images /
│           demands signed ones
│             └─► **SIGNED-ONLY.** BLE route dead for custom code.
│                 Go to PLAN.md's physical debug route (steps 4–6).
│                 (Side-quest, optional: understand the signing from
│                 the app — keys in an app are a finding, not a plan.)
│
├─ No bootloader surface found anywhere, and the app update turns
│  out to be a proprietary app-level protocol
│    └─► Next project: reverse the app protocol (capture + app
│        analysis) BEFORE opening anything. If it is signed or
│        hopeless → PLAN.md physical route.
│
└─ Probe finds the figure won't even answer standard queries
     └─► Fix the basics first (connection, app competing for the
         figure, firmware state). No route decisions on bad data.
```

## Sources

- LEGO, *LEGO Wireless Protocol 3.0.00* (GATT UUIDs §3; Hub
  Properties incl. bootloader Secondary MAC §3.5; F/W Update messages
  §3.11–3.14; button-at-power-on boot mode §2.4.1) —
  https://lego.github.io/lego-ble-wireless-protocol-docs/
- LEGO Support, *LEGO Super Mario troubleshooting* (update time,
  Restore function, factory reset, test modes) —
  https://www.lego.com/en-us/service/help-topics/article/lego-super-mario-troubleshooting
- bricklife, *LEGO-Mario-Reveng* (figure port map, system types,
  firmware-version property sightings) —
  https://github.com/bricklife/LEGO-Mario-Reveng
- Pybricks Code, *LWP3 bootloader protocol* (service/characteristic
  UUIDs, command set, 1-byte checksum, supported hub types) —
  https://raw.githubusercontent.com/pybricks/pybricks-code/master/src/lwp3-bootloader/protocol.ts
- Pybricks, *Firmware Flashing Tools* (BLE bootloader vs USB DFU
  paths) — https://deepwiki.com/pybricks/pybricks-micropython/7.4-firmware-flashing-tools
- Pybricks, *Firmware Operations* (install + restore-official flows) —
  https://deepwiki.com/pybricks/pybricks-code/7.1-firmware-operations
- pybricksdev issue #7 (real-world BLE flash to the LEGO Bootloader) —
  https://github.com/pybricks/pybricksdev/issues/7
- This project's dossier — [../RESEARCH.md](../RESEARCH.md) (§3.1 the
  official update path, §3.3 the BLE-visible leads, §3.4 the physical
  precedent)
