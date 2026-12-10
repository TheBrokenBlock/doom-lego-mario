# Doom on a LEGO Mario Figure — Research Dossier

**Compiled:** 2026-12-07, from public sources only. No figure was opened,
sniffed, or harmed in the making of this document.
**Companion doc:** [PLAN.md](PLAN.md) — the build plan and control scheme
that this dossier feeds. Where PLAN.md and this file could be read
differently, PLAN.md's *plan* wins and this file's *facts* win.

**Confidence labels used throughout:**

- **[Confirmed]** — stated by a primary source (LEGO itself, the
  reverse-engineering repo, a datasheet-grade writeup) or by several
  independent sources.
- **[Reported]** — a single secondary source; plausible, not cross-checked.
- **[Speculation]** — our inference. Labelled so nobody mistakes it for a
  fact at 1 a.m. with a screwdriver in hand.

**The one-sentence summary:** the figure is a BLE peripheral speaking
LEGO's standard Wireless Protocol, its entire sensor set has been mapped
at the protocol level since 2020 — and nobody, in any public source we
could find, has dumped its firmware, identified its SoC, or run a single
instruction of their own code on it.

---

## 1. Hardware

### 1.1 Which figures, which electronics

- The interactive figures ship in the Starter Courses: Mario in set
  **71360** *Adventures with Mario* (launched 1 August 2020), Luigi in
  **71387**, Peach in **71403**. LEGO's own copy describes the Mario
  figure as having "color sensors, plus LCD screens in his eyes, mouth
  and belly" and a speaker
  (https://www.lego.com/en-us/product/adventures-with-mario-starter-course-71360).
- The three figures are one electronics platform with different shells
  and sound/graphics packs. The most complete protocol study covers all
  three and treats them as the same device family; over BLE they differ
  only in the system-type byte of their advertising data — `0x43` Mario,
  `0x44` Luigi, `0x45` Peach
  (https://github.com/bricklife/LEGO-Mario-Reveng). **[Confirmed]**
- LEGO element inventories list the electronic core as a single part,
  "CREATURE W/ FUNCTION" (design 49242 / 58101 family), i.e. LEGO treats
  the whole torso as one sealed functional unit
  (https://brickset.com/inventories/71360-1/rebrickable). **[Confirmed]**

### 1.2 SoC / MCU — the big unknown

- **No public source names the main processor.** Not the teardowns, not
  the protocol RE, not LEGO's own materials. This is the single most
  consequential gap in the dossier: until the chip is identified we
  don't know the CPU core, the toolchain, the debug protocol, or the
  memory map. PLAN.md step 4 (photograph the chip markings) exists
  precisely because the internet cannot answer this. **[Confirmed —
  by absence, across every source cited here]**
- What can be said from behaviour: the figure is a **BLE SoC-class
  device** — one chip plausibly runs the radio, the game logic, both
  displays, the speaker and all sensors. A University of Waikato course
  workbook (which teaches with this figure) describes a single
  "microcontroller" that "controls everything; what to display on the
  screens, what audio to play through the speaker, Bluetooth
  connectivity, the camera, detecting what pants the figurine is
  wearing and processing the data from the camera and the
  accelerometer"
  (https://wucomputing-tga.github.io/levels/l4/Session_5.pdf).
  **[Reported — educational source, but consistent with the protocol
  evidence]**
- The radio speaks **LEGO Wireless Protocol (LWP / "LWP3")**, LEGO's
  standard BLE protocol — the same protocol family as the Powered Up
  hubs, documented by LEGO at
  https://lego.github.io/lego-ble-wireless-protocol-docs/ and mapped
  for this figure by bricklife (see §2.1). The BLE service UUID seen in
  the wild is the standard LWP one, `00001623-1212-efde-1623-785feabcd123`,
  and figures advertise under names like "Mario asr5"
  (https://www.hackster.io/maxxlife/interactive-remote-controlled-car-with-lego-super-mario-bf8e15).
  **[Confirmed]**
- **Flash and RAM sizes are likewise unpublished.** The stock firmware
  carries voice clips, music and "over 100 different instant reactions"
  of animation (https://www.lego.com/en-us/product/adventures-with-mario-starter-course-71360),
  so *somewhere* on the board there are multiple megabytes of storage —
  whether that is on-die flash or a separate SPI flash chip is unknown.
  **[Speculation — sizing inference from the asset count]**
- A cautionary sibling data point: LEGO's 2026 SMART Brick (a different,
  newer product) was torn down to reveal a **custom LEGO ASIC** plus a
  separate Bluetooth SoC (EM Microelectronic EM9305) and a **16 Mb
  Winbond SPI flash** — i.e. LEGO's current design pattern is
  custom-silicon + external asset flash, and the die markings told
  investigators almost nothing
  (https://hackaday.com/2026/03/18/teardown-of-a-2026-lego-smart-brick/).
  The Mario figure predates that design by six years, but it is a
  warning that "read the part number off the chip" may not end the
  mystery. **[Confirmed for the SMART Brick; relevance to Mario is
  Speculation]**

### 1.3 Displays

- **[Confirmed]** There are displays behind **three** windows: eyes,
  mouth, and belly. LEGO's design lead Jonathan Bennink: "Mario has LCD
  displays in his eyes, mouth and belly screen. He also houses a
  speaker…"
  (https://htxt.co.za/2020/04/lego-dimensions-brought-toys-to-life-lego-super-mario-brings-life-to-toys/).
  LEGO's product copy says the same
  (https://brickipedia.fandom.com/wiki/Mario_(Super_Mario)).
- **[Confirmed]** The belly display is the information screen: score,
  reactions, the Bluetooth pairing animation, a "device image" when the
  firmware wants an app update, and the factory test-mode codes
  (see §3.2) (https://www.lego.com/en-au/service/help-topics/article/lego-super-mario-troubleshooting?age-gate=grown_up).
- **Resolution, panel count, controller part, and bus (SPI/RGB/MIPI)
  are not published anywhere we could find.** Whether eyes+mouth share
  one physical panel is also unpublished. Every number in PLAN.md and
  the starter code (160×100 render target) is therefore a *rendering*
  choice, not a panel fact. Measuring the panel — or reading its flex
  cable printing — is an opening-the-figure job (see §6). This is the
  second-biggest gap after the SoC.

### 1.4 Power

- **[Confirmed]** 2 × AAA batteries; LEGO's design lead quotes "around
  20 hours of play" per set
  (https://htxt.co.za/2020/04/lego-dimensions-brought-toys-to-life-lego-super-mario-brings-life-to-toys/).
  No rechargeable cell, no USB port — which also means no wired data
  path of any kind on the outside of the toy.
- **[Confirmed]** Battery voltage is itself a BLE-readable sensor:
  LWP port 6, I/O type `0x14` (Voltage)
  (https://github.com/bricklife/LEGO-Mario-Reveng).

### 1.5 Buttons and sensors (the complete, sourced input inventory)

This is the inventory the control scheme in PLAN.md is built on. Every
item is **[Confirmed]** via the bricklife protocol map unless noted —
these are the figure's own LWP ports, i.e. the firmware's own view of
its hardware:

| LWP port | I/O type | What it is | Modes / format |
|---|---|---|---|
| 0 | `0x47` | **3-axis accelerometer** (+ gestures) | RAW: 3 × 8-bit axes; GEST: 2 × 16-bit gesture values |
| 1 | `0x49` | **Colour + barcode sensor** (feet) | TAG: scanned barcode value; RGB: 3 × 8-bit colour |
| 2 | `0x4a` | **Pants sensor** | PANT: one byte, 0–63 (6-bit code) |
| 3 | `0x46` | Events / version / **debug** | CHAL, VERS (4 × 32-bit), EVENTS, DEBUG (4 × 32-bit) |
| 4 | `0x55` | **Unknown I/O device** | Input+output; modes named "FS Code" and "Events" |
| 6 | `0x14` | Battery voltage | — |

Source for the whole table: https://github.com/bricklife/LEGO-Mario-Reveng
(README, "Port Information [0x43]" and "Port Mode Information [0x44]").

Details worth pinning down:

- **Accelerometer.** A real 3-axis part; the stock firmware recognises
  jump / shake / fall / stomp-style gestures from it (the toy's whole
  reaction set depends on it), and the GEST mode on port 0 suggests
  gesture classification happens *on the figure*, not in the app
  (https://github.com/bricklife/LEGO-Mario-Reveng). Some retail copy
  also claims a "gyroscope" (e.g.
  https://www.hackster.io/news/this-hacker-converted-a-lego-mario-figure-into-an-actual-controller-for-super-mario-bros-8d208d120761) —
  but no gyro appears in the firmware's own port map, so treat "gyro"
  as marketing shorthand for the IMU/accelerometer unless the board
  says otherwise. **[Reported, and doubted]**
- **Colour/barcode sensor.** An optical sensor between the feet
  ("an optical sensor beneath his feet that reads a selection of the
  LEGO colour palette and specially-decorated LEGO tiles", Bennink,
  https://htxt.co.za/2020/04/lego-dimensions-brought-toys-to-life-lego-super-mario-brings-life-to-toys/).
  Barcodes are **five printed lines**: the first two are always green
  and red (header), the remaining three are data, giving values
  **`0x01`–`0xD2` = 210 codes** (= 7 × 6 × 5 combinations)
  (https://github.com/bricklife/LEGO-Mario-Reveng). Solid colours come
  back as RGB triples in the sensor's RGB mode.
- **Pants sensor.** Purely mechanical: each pair of pants carries a
  unique **6-bit code** read by a physical sensor at the figure's
  bottom; stock Mario pants are `100001` = `0x21`
  (https://github.com/bricklife/LEGO-Mario-Reveng). Removing the pants
  is itself a detectable event (the stock figure yelps when his
  overalls come off).
- **Buttons: exactly two.** Power and Bluetooth, both on the back.
  LEGO's support docs use only these two for every procedure (pairing,
  factory reset, test-mode recovery)
  (https://www.lego.com/en-au/service/help-topics/article/lego-super-mario-troubleshooting?age-gate=grown_up),
  and every BLE library's connection instructions are "turn Mario on,
  then press the Bluetooth Button"
  (https://pypi.org/project/pyLegoMario/0.9/). **No other physical
  buttons exist. There is no touchscreen** — the screens are output
  only in every source. **The hat is not a button**; "press the hat"
  reactions are the accelerometer feeling the tap, which is why PLAN.md
  implements hat-taps as a gesture, not a switch.
- **Speaker.** Plays voice, music and sound effects, including
  simultaneously-layered sounds per the design interviews
  (https://htxt.co.za/2020/04/lego-dimensions-brought-toys-to-life-lego-super-mario-brings-life-to-toys/).
  Sample format / DAC path: unpublished (see §6).

---

## 2. The reverse-engineering scene

Everything public falls into two piles: **protocol-level work** (talking
*to* the stock firmware over BLE — mature, well documented) and
**teardowns** (opening the shell — rare, shallow). The pile that does
not exist is firmware-level work. Project by project:

### 2.1 bricklife — LEGO-Mario-Reveng (the foundational work)

- Repo: https://github.com/bricklife/LEGO-Mario-Reveng — "Reverse
  Engineering of LEGO Mario, Luigi, and Peach", started 2020-07-16
  (before the figures even shipped in some regions), ~145 stars,
  still the reference everyone else builds on.
- Achieved: the complete LWP port map (§1.5), the barcode encoding
  scheme and its decoder, the pants code table, the advertising
  manufacturer-data format (system types `0x43/0x44/0x45`), and the
  hub-property set — including that **firmware version is readable
  over BLE** (Hub Property `0x03`, e.g. "5.0.00.0000").
- Did not attempt (in anything published): firmware extraction, the
  update protocol, or code execution.

### 2.2 r1ckp — Mario as a game controller (Sept 2020)

- Hardware hacker Rick (@r1ckp) reverse-engineered enough of the BLE
  stream in "about 4 hours" to use the figure as a controller for the
  original *Super Mario Bros.* in an emulator: tilt to run (steeper =
  run faster), lift to jump, red tile = fireball, pipe tile = enter
  pipe (https://nerdist.com/article/lego-mario-super-mario-bros-controller/,
  https://www.tomshardware.com/news/super-lego-mario-bros-controller).
- Code was later published as `RickP/lego_mario_controller` on GitHub
  and is the base other projects cite (e.g. the kart project in §2.4).
  **[Reported — via the citing project]**
- Significance for us: this is the direct ancestor of PLAN.md's control
  scheme (tilt + whole-body gestures), and it proved the sensor stream
  is rich enough for real-time game input years before we needed it.

### 2.3 pyLegoMario — the friendly Python library

- https://github.com/Jackomatrus/pyLegoMario (also on PyPI:
  https://pypi.org/project/pyLegoMario/0.9/) — connects from a PC over
  BLE and exposes the accelerometer, tile sensor and pants data, with
  hooks per event and a live GUI window.
- Popularised by Jamin Kauf's video "Using Code to Unleash Lego Mario"
  (https://www.youtube.com/watch?v=Zi-3scHOR1Q), who built a Mario 64
  controller and a barcode-triggered soundboard on top of it
  (https://wucomputing-tga.github.io/levels/l4/Session_7.pdf).
- The University of Waikato now teaches an entire course module
  ("Bricks, Barks & Binary") around this figure + pyLegoMario — the
  best-structured beginner documentation of the BLE behaviour that
  exists (https://wucomputing-tga.github.io/levels/l4/Session_5.pdf,
  https://wucomputing-tga.github.io/levels/l4/Session_7.pdf).

### 2.4 The long tail

- **mutesplash/legomario** — a generator for printing your own working
  barcode tiles from the reverse-engineered encoding; the practical
  source for PLAN.md's printed weapon-select strip
  (https://brosprintables.org/free-printable-printable-lego-mario-barcodes/).
- **maxxlife's interactive Mario Kart** (2025) — the figure's IMU
  streamed via a Python/Bleak bridge to a micro:bit-driven kart; a
  good modern worked example of consuming the LWP stream, and the
  source of the "Mario asr5" advertising sighting in §1.2
  (https://www.hackster.io/maxxlife/interactive-remote-controlled-car-with-lego-super-mario-bf8e15).
- **Teardowns.** The best-known is Beyond the Brick's (Boone Langston
  opened a figure that had a software fault; the shell needed screws
  *and* prying, and went back together with glue)
  (https://interestingengineering.com/videos/guy-takes-lego-mario-apart-to-see-whats-inside).
  The Waikato workbook also assigns an "IoT Hardware Teardown Series"
  video of the figure's internals
  (https://wucomputing-tga.github.io/levels/l4/Session_5.pdf).
  Neither published chip markings, board scans, or test-point maps —
  which is why §1.2 and §1.3 have the gaps they do.

### 2.5 The verdict, stated carefully

Across all of the above — and wider searching on firmware dumping,
custom firmware, DFU analysis, and SoC identification — **we found no
published firmware dump, no custom firmware, no update-file analysis,
and no claim of arbitrary code execution on this figure.** Every
project treats the stock firmware as a black box with a BLE API. That
is a statement about the public record as of 2026-12-07, not a proof
that nobody has done it privately — but it means this project cannot
stand on anyone's shoulders past the BLE layer. PLAN.md's framing
("Step 1 is board-level reverse engineering, not Doom") follows
directly from this.

---

## 3. Debug & programming entry points

Split into what LEGO documents, what the BLE layer exposes, and what is
honest speculation. **Nothing in this section has been demonstrated on
a Mario figure by anyone, publicly.** The precedents are from other
devices (§3.4).

### 3.1 The official path: BLE firmware update via the app

- **[Confirmed]** The only software update channel is the LEGO Super
  Mario app over Bluetooth. Updates take "a little more than three
  minutes"; a figure that shows a device image on its belly is asking
  for one, and the app additionally has a **"Restore your LEGO
  Mario / Luigi / Peach"** function that performs a full restore in
  ~20–30 minutes — i.e. the BLE path can rewrite the device back to a
  known-good state, which strongly implies a bootloader that survives
  a bad application image
  (https://www.lego.com/en-au/service/help-topics/article/lego-super-mario-troubleshooting?age-gate=grown_up).
- **[Confirmed]** Out of the box, the firmware only contains the
  Starter Course action-brick data; updates are how new sets' data
  arrives — so update payloads carry content as well as code
  (https://www.lego.com/en-au/service/help-topics/article/lego-super-mario-troubleshooting?age-gate=grown_up).
- **Unknown:** the update file format, whether images are signed, and
  whether the app downloads firmware from LEGO's servers in a form
  that can be captured and studied. No public analysis exists
  (§2.5). This is investigable *without opening the figure* — sniffing
  an update or pulling apart the app package — and is listed as
  pre-opening homework in §6.2. PLAN.md assumes signatures (LEGO's
  other BLE products sign their update images), so it plans around
  the physical route; if the update path turned out to be unsigned,
  the whole project gets much easier. **[Speculation — in both
  directions, which is the point of checking]**

### 3.2 Documented built-in modes (no tools required)

From LEGO's own troubleshooting page
(https://www.lego.com/en-au/service/help-topics/article/lego-super-mario-troubleshooting?age-gate=grown_up),
all **[Confirmed]**:

- **Factory reset:** hold **Power + Bluetooth for 10 seconds** while
  disconnected from the app. The figure blinks and shows a device
  image on its belly.
- **Factory test modes:** if the belly display shows **WTM, ATM or
  STM**, "the figure has entered testing mode". LEGO's exit procedure
  is: turn off, **remove its clothing** (i.e. the pants), turn back
  on; if that fails, the 10-second two-button hold, then an app
  firmware restore. Two deductions worth recording: (a) the firmware
  ships with factory test modes that can surface on a retail unit;
  (b) the pants code plausibly participates in entering/exiting them,
  since removing the pants is part of the documented exit. (b) is
  **[Speculation]** — but it's a cheap thing to probe from the
  outside, and a test mode that can be entered by button/pants
  combinations would be a very interesting place to meet the firmware.

### 3.3 BLE-visible leads (no screwdriver required)

- **Port 3 (I/O `0x46`) has a mode literally named DEBUG** (alongside
  CHAL, VERS and EVENTS), formatted as 4 × 32-bit values
  (https://github.com/bricklife/LEGO-Mario-Reveng). What it outputs —
  counters, error codes, something juicier — has not been published.
- **Port 4 (I/O `0x55`) is an unidentified input+output device** whose
  modes are named "FS Code" and "Events". It is the only output-capable
  port besides the speaker/display path and nobody has publicly said
  what it is. "FS" invites guesses (file system? factory settings?)
  and all of them are **[Speculation]** until someone subscribes to it
  and pokes it.
- Both are reachable with pyLegoMario-class tooling and a spare
  afternoon, *before* any figure is opened. See §6.2.

### 3.4 The physical route, and the precedent that says it can work

**For the Mario figure itself: nothing is documented.** No test-point
map, no pad labels, no confirmed debug header. Everything below is
precedent and inference, labelled as such.

- **[Speculation — but standard practice]** A mass-produced BLE toy
  with factory test modes (§3.2) was programmed and tested somehow:
  expect unpopulated pads or a small header footprint on the PCB for
  the SoC's debug interface (SWD if it's an Arm part, which the BLE
  SoC class almost always is), plus possibly a UART. Finding them is
  PLAN.md step 5.
- **[Speculation]** Expect readout protection to be enabled on a
  Nintendo-licensed product. The question is whether it can be worked
  around — and the closest precedent says "sometimes, yes":
- **Precedent — Nintendo Game & Watch (2020).** STM32H7B0 board with
  **unpopulated SWD headers** on the PCB
  (https://www.nme.com/news/gaming-news/one-owner-has-already-hacked-the-mario-game-watch-2816339).
  Nintendo had set the STM32's readout-protection flags, blocking
  direct firmware reads — so stacksmashing and Konrad Beckmann got
  code running from the board's **external SPI flash** instead and
  used it to offload the internal firmware from RAM/flash
  (https://www.makeuseof.com/emulation-on-nintendo-game-and-watch/,
  https://wololo.net/2020/11/24/stacksmashing-ports-doom-to-nintendos-newly-released-game-watch-paving-the-way-for-further-hacks/).
  Lessons that transfer directly: (1) dump before you write;
  (2) an external asset flash, if Mario has one, is both a target and
  a tool; (3) a locked debug port is a detour, not always a wall.
- If Mario's SoC turns out to have debug permanently fused off *and*
  no exploitable external flash, the remaining option is the one
  PLAN.md names: it's no longer this project (see §5).

---

## 4. Doom on constrained hardware — the precedents

Doom's engine wants, in its 1993 desktop form, roughly **4 MB of RAM**
("well below the 4MB usually required" is the framing every constrained
port starts from —
https://www.hackster.io/news/graham-sanderson-s-chocolate-doom-port-brings-the-classic-1993-shooter-to-the-raspberry-pi-pico-ae418be3fa1d)
and a **4,194,532-byte** shareware WAD (`DOOM1.WAD` is 4098K —
https://kilograham.github.io/rp2040-doom/flash.html). Every port below
is a different answer to "so what do we cut?" These are the budgets
PLAN.md's WAD strategy is copied from.

### 4.1 doomgeneric — why the engine is the easy part

- doomgeneric (ozkl) reduces a Doom port to implementing **five
  required functions** — `DG_Init`, `DG_DrawFrame`, `DG_SleepMs`,
  `DG_GetTicksMs`, `DG_GetKey` — plus the optional `DG_SetWindowTitle`
  (upstream README, vendored at `src/doomgeneric/README-upstream.md`;
  project: https://github.com/ozkl/doomgeneric). Sound is explicitly
  out of scope unless you bolt on the SDL sound modules.
- The framebuffer is handed to you (`DG_ScreenBuffer`), the main loop
  is `doomgeneric_Create()` + repeated `doomgeneric_Tick()`. Our
  platform layer (`src/doomgeneric_mario.c`) is exactly this contract
  with the hardware calls stubbed as `hal_*()`.
- Consequence: **100% of this project's difficulty is below the
  `hal_*()` line** — SoC, LCD, memory — and 0% is "can Doom be
  ported". That has been true of every target since 1997.

### 4.2 The budget table

| Port | CPU | RAM available | Flash/storage for WAD | WAD used | Result |
|---|---|---|---|---|---|
| Vanilla Doom (1993) | 386/486 | ~4 MB | 4 MB file | doom1.wad, 4098K | The reference point |
| STM32Doom (upstream) | STM32-class | **8 MB** assumed | FAT32 USB drive | full WADs | The port the G&W work started from (https://wololo.net/2020/11/24/stacksmashing-ports-doom-to-nintendos-newly-released-game-watch-paving-the-way-for-further-hacks/) |
| STM32F429I-DISC1 port (brzi, 2021) | Cortex-M4, 256 KB SRAM **+ 64-Mbit SDRAM** | ~8 MB (SDRAM) | USB flash drive listed in build | doom1/doom/doom2/plutonia/tnt tested | Playable showcase on a dev board (https://www.itechguides.com/doom-2-on-stm32-what-the-stm32f429i-disc1-port-actually-supports/) |
| **Game & Watch Doom** (stacksmashing + kbeckmann, 2020) | STM32H7B0 Cortex-M7 @ up to 280 MHz | **~1.3 MB total** (1 MB internal per most specs) | 128 KB internal + **1 MB SPI flash** | **Minimal DOOM + wadptr → < 0.25 MB** | Runs; sound stripped, static allocation, early builds "abysmal" framerate (https://wololo.net/2020/11/24/stacksmashing-ports-doom-to-nintendos-newly-released-game-watch-paving-the-way-for-further-hacks/, https://en.wikibooks.org/wiki/History_of_video_games/Platforms/Game_%26_Watch:_Super_Mario_Bros.) |
| **rp2040-doom** (Graham "kilograham" Sanderson) | RP2040 Cortex-M0+ @ **270 MHz** (overclocked) | **264 KB SRAM** | **2 MB** total flash: ≤256 KB code+static, rest WAD | DOOM1.WAD → **WXD 1758K** (57% smaller, near-lossless; SFX ADPCM) | ≥30 fps, full shareware episode, sound+music (https://kilograham.github.io/rp2040-doom/flash.html) |
| **DOOMBUDS** (PineBuds Pro earbuds) | Cortex-M4F 100 MHz → **300 MHz** overclock | 768 KB (Doom squeezed into **< 992 KB** total footprint) | 4 MB flash | **Squashware, 1.7 MB** | Playable Doom *in an earbud*, streamed controls (https://news.lavx.hu/article/doombuds-running-doom-on-internet-connected-earbuds) |
| **LEGO Mario (this project)** | **unknown** | **unknown** | **unknown** | TBD at PLAN step 4 | The empty row is the project |

Read the table bottom-up for the lesson that matters: the two most
constrained successes (rp2040-doom, DOOMBUDS) run on **264 KB–1 MB of
RAM** — exactly the range a BLE SoC plausibly has — but both paid for
it with serious engine surgery (rp2040-doom rewrote data structures
across the whole engine; DOOMBUDS pre-generated tables, made data
const-in-flash, and disabled Doom's caching). Nobody gets Doom into
this RAM class by just compiling it.

### 4.3 The WAD-shrinking toolbox

Four proven ways to make 4 MB of WAD smaller, in the order PLAN.md
considers them:

1. **Minimal DOOM + wadptr → under 0.25 MB.** The Game & Watch
   recipe. Minimal DOOM strips the shareware WAD's content down;
   wadptr (below) squeezes what's left. Ugly, complete, fits
   anywhere (https://wololo.net/2020/11/24/stacksmashing-ports-doom-to-nintendos-newly-released-game-watch-paving-the-way-for-further-hacks/).
2. **wadptr** (Simon "fraggle" Howard —
   https://soulsphere.org/projects/wadptr/manual.html,
   https://doomwiki.org/w/index.php?title=Simon_Howard_(Fraggle)&oldid=464646).
   Exploits redundancy *inside* the WAD format: merges duplicate
   lumps, packs sidedefs, squashes graphics columns, stacks blockmaps.
   The output is still an ordinary playable WAD — no engine changes
   needed, which is why it composes with everything else on this list.
3. **Squashware** (fraggle, 2024 —
   https://doomwiki.org/w/index.php?title=Simon_Howard_(Fraggle)&oldid=464646):
   a pre-shrunk shareware WAD at **~1.7 MB** with quality kept —
   the middle option, used by DOOMBUDS
   (https://news.lavx.hu/article/doombuds-running-doom-on-internet-connected-earbuds).
4. **rp2040-doom's WHD/WXD formats** (whd_gen tool): a ground-up
   re-encoding of the WAD for random access *in flash* — lump names
   become 2-byte IDs, structures are bit-packed, graphics re-compressed,
   SFX ADPCM'd. 4098K → **1758K**, essentially lossless, but it needs
   rp2040-doom's modified engine to read it
   (https://kilograham.github.io/rp2040-doom/flash.html). The most
   work, the best result, and the approach whose *techniques* (const
   data in flash, no runtime decompression buffers) transfer even if
   the format doesn't.
5. **Streaming** — don't shrink the WAD, page it: STM32Doom assumes a
   FAT32 USB drive; brzi's F429 build lists a USB flash drive in its
   parts. On Mario the equivalent would be paging lumps from external
   SPI flash on demand — viable *only if* the figure has external
   flash (§1.2, §6), and it's what the `hal_*` stdio shim in the
   starter code is shaped for.

### 4.4 What this means for Mario specifically

- If the figure's RAM lands in the BLE-SoC-typical **256 KB–1 MB**,
  we are in rp2040-doom/DOOMBUDS territory: minimised or Squashware
  WAD, tiny zone allocator, static allocation, low render resolution,
  no sound in v1. PLAN.md's defaults (160×100, CMAP256, 16 KB
  framebuffer) are chosen for the pessimistic end of that range.
- If RAM turns out to be **< 256 KB**, playable Doom on the stock
  board is very likely off the table and the honest deliverable
  becomes the hello-world/LCD work plus as much of the engine as
  fits (title screen, demo loop) — worth knowing before the WAD
  work starts, which is why PLAN.md sequences memory questions at
  step 4, before any porting.
- CPU speed is the least worrying unknown: Doom has been made
  playable on a 48 MHz Cortex-M0 (§5, first brick) and runs at
  270 MHz in rp2040-doom; any BLE SoC of the last decade is in the
  right order of magnitude, especially at 160×100.

---

## 5. The comparison point: James Brown's Doom brick

The other famous "Doom in LEGO" is not a modified LEGO product at all,
and the contrast is the whole point of this short section.

- James "Ancient" Brown (Weta Workshop graphics engineer) builds
  **custom computers shaped like classic LEGO slope bricks**: a
  PCB-frame brick cast in resin, with a **0.42″ OLED, 72 × 40 pixels**,
  in the sloped face
  (https://www.raspberrypi.com/news/doom-on-a-lego-brick-the-magpi-129/,
  https://www.itechguides.com/doom-ported-to-a-single-lego-brick-how-the-tiny-rp2040-computer-works/).
- Generation one ran an STM32 (Cortex-M0) and could only *stream*
  Doom as video from a PC over its debug wires. Generation two
  replaced the guts with an **RP2040 + 4 MB flash** and runs Graham
  Sanderson's rp2040-doom (§4.2) **on the brick**, using the RP2040's
  second core to drive the OLED fast enough for sub-frame greyscale
  (three grey levels), with **tilt (accelerometer) + capacitive-touch
  studs** as the controls — shooting via touch was, in his words,
  "a bit shooty" because the touch tuning was off
  (https://www.raspberrypi.com/news/doom-on-a-lego-brick-the-magpi-129/,
  https://www.hackster.io/news/james-brown-s-tiny-lego-brick-computer-is-now-truly-self-contained-with-a-playable-doom-port-b015077f8337).
- **Why it's in this dossier:** (1) It proves the *control philosophy*
  PLAN.md uses — tilt to move, tap/stomp to shoot works on a toy with
  no buttons worth the name, because Brown shipped exactly that.
  (2) It is the fallback definition of success: Brown's route —
  replace the electronics entirely — is always available if Mario's
  board refuses to run our code (§3.4). But then the Mario figure is
  a *case*, not a computer, and the interesting problem (Doom on
  LEGO's own silicon) is the one this project is actually about.

---

## 6. Open questions

### 6.1 Only answerable by opening the figure

These gate PLAN.md steps 4–6, in the order they'd be answered:

1. **SoC part number, vendor, and core.** → toolchain, debug probe,
   memory map. The project's master question.
2. **Flash size and topology.** On-die only, or a separate SPI flash
   (and how big)? → decides the WAD strategy (§4.3) and whether the
   Game & Watch external-flash trick (§3.4) is even available.
3. **RAM size.** → decides whether we're in rp2040-doom territory or
   below the floor (§4.4).
4. **Display details, per panel:** physical count (are eyes+mouth one
   panel?), resolution, controller part number (check the flex
   cable for print), bus type and pin count. → the LCD driver and
   the real render resolution.
5. **Debug access:** are there test pads / a header footprint? SWD,
   UART, or something proprietary? Is readout protection on? Can the
   core be halted at all?
6. **Accelerometer part number and bus address** (and whether the
   GEST-mode classification is done by the sensor, the SoC, or both).
   → the input driver.
7. **Audio path:** DAC/amp arrangement and the stock clips' sample
   format (from the firmware dump, once one exists). → whether SFX
   is a stretch goal or a fantasy.
8. **Power tree:** regulated rails and their voltages (needed to
   power the board safely on the bench without AAA springs in the
   loop), and what the voltage sensor on port 6 is actually tied to.
9. **What the WTM/ATM/STM test modes do** when deliberately entered —
   do they expose a UART console, a pad-test screen, a DFU prompt?
   (Partially probeable from outside, §3.2; fully answerable only
   with a sacrificial unit.)
10. **Board revision differences** between a 2020 Mario and a later
    Luigi/Peach — the protocol is identical, the PCB may not be.

### 6.2 Answerable *without* opening anything (pre-opening homework)

Worth doing first, because two of them could change the whole plan:

1. **Subscribe to port 3's DEBUG mode and port 4 (`0x55`)** over BLE
   and record what comes out during play, pairing, and an update
   (§3.3). Cost: an afternoon, zero screwdrivers.
2. **Capture a firmware update**: what the app downloads, from where,
   in what container, and what it sends the figure. If images are
   unsigned, §3.1 stops being a dead end. Cost: a proxy/sniffer and
   one update cycle.
3. **Probe the test-mode entry conditions** (button holds, pants
   on/off, battery pulls in sequence) against LEGO's documented exit
   procedure (§3.2) — on the *spare* figure, in case one of them is
   sticky.
4. **Measure the belly panel from outside**: macro photos of the
   powered display under magnification can sometimes resolve the
   pixel grid (and hence the resolution) without opening anything.
   **[Speculation that this will work — the diffuser may defeat it,
   but it's free to try]**

---

## 7. Sources

LEGO Mario hardware & protocol:

1. bricklife, *LEGO-Mario-Reveng* — https://github.com/bricklife/LEGO-Mario-Reveng
2. LEGO, *LEGO Wireless Protocol docs* — https://lego.github.io/lego-ble-wireless-protocol-docs/
3. LEGO, *Adventures with Mario Starter Course 71360* — https://www.lego.com/en-us/product/adventures-with-mario-starter-course-71360
4. LEGO Support, *LEGO Super Mario troubleshooting* (firmware updates, factory reset, WTM/ATM/STM test modes, Restore function) — https://www.lego.com/en-au/service/help-topics/article/lego-super-mario-troubleshooting?age-gate=grown_up
5. Hypertext, interview with Jonathan Bennink (displays, speaker, optical sensor, 2×AAA ≈ 20 h) — https://htxt.co.za/2020/04/lego-dimensions-brought-toys-to-life-lego-super-mario-brings-life-to-toys/
6. University of Waikato, *Bricks, Barks & Binary* workbooks — https://wucomputing-tga.github.io/levels/l4/Session_5.pdf and https://wucomputing-tga.github.io/levels/l4/Session_7.pdf
7. Brickset, *Inventory for 71360-1* — https://brickset.com/inventories/71360-1/rebrickable
8. Interesting Engineering, *Guy Takes LEGO Mario Apart* (Beyond the Brick teardown) — https://interestingengineering.com/videos/guy-takes-lego-mario-apart-to-see-whats-inside

The BLE scene:

9. pyLegoMario — https://github.com/Jackomatrus/pyLegoMario and https://pypi.org/project/pyLegoMario/0.9/
10. Nerdist, *Hacker Turns LEGO Mario into SUPER MARIO BROS. Controller* (r1ckp) — https://nerdist.com/article/lego-mario-super-mario-bros-controller/
11. Tom's Hardware, *Super Lego Mario Bros Controller* — https://www.tomshardware.com/news/super-lego-mario-bros-controller
12. Hackster, *This Hacker Converted a LEGO Mario Figure Into an Actual Controller* — https://www.hackster.io/news/this-hacker-converted-a-lego-mario-figure-into-an-actual-controller-for-super-mario-bros-8d208d120761
13. Hackster, *Interactive Remote Controlled Car with LEGO Super Mario* (maxxlife; LWP service UUID sighting) — https://www.hackster.io/maxxlife/interactive-remote-controlled-car-with-lego-super-mario-bf8e15
14. BrosPrintables, *Free Printable Lego Mario Barcodes* (mutesplash generator) — https://brosprintables.org/free-printable-printable-lego-mario-barcodes/

Doom on constrained hardware:

15. ozkl, *doomgeneric* — https://github.com/ozkl/doomgeneric (also vendored: `src/doomgeneric/README-upstream.md`)
16. Wololo, *Stacksmashing ports DOOM to the Game & Watch* (specs, STM32Doom's 8 MB/USB assumptions, Minimal DOOM + wadptr < 0.25 MB) — https://wololo.net/2020/11/24/stacksmashing-ports-doom-to-nintendos-newly-released-game-watch-paving-the-way-for-further-hacks/
17. MakeUseOf, *You Can Now Emulate NES and Game Boy Games on the Game and Watch* (SWD headers, readout protection, SPI-flash firmware dump) — https://www.makeuseof.com/emulation-on-nintendo-game-and-watch/
18. NME, *The Mario Game & Watch has been hacked* (STM32H7B0VBT6, SWD headers) — https://www.nme.com/news/gaming-news/one-owner-has-already-hacked-the-mario-game-watch-2816339
19. Wikibooks, *Game & Watch: Super Mario Bros.* (hardware specs) — https://en.wikibooks.org/wiki/History_of_video_games/Platforms/Game_%26_Watch:_Super_Mario_Bros.
20. iTechGuides, *DOOM (2) on STM32: the F429I-DISC1 port* (brzi) — https://www.itechguides.com/doom-2-on-stm32-what-the-stm32f429i-disc1-port-actually-supports/
21. Graham Sanderson, *RP2040 Doom — Making It All Fit In Flash* (WXD 1758K, ≤256K code, 2 MB budget) — https://kilograham.github.io/rp2040-doom/flash.html
22. Hackster, *Graham Sanderson's Chocolate Doom Port…* (264 KB RAM framing, 270 MHz overclock, ≥30 fps) — https://www.hackster.io/news/graham-sanderson-s-chocolate-doom-port-brings-the-classic-1993-shooter-to-the-raspberry-pi-pico-ae418be3fa1d
23. LavX News, *DOOMBUDS: Running DOOM on Internet-Connected Earbuds* (Cortex-M4F, <992 KB footprint, Squashware 1.7 MB) — https://news.lavx.hu/article/doombuds-running-doom-on-internet-connected-earbuds
24. Simon Howard, *wadptr manual* — https://soulsphere.org/projects/wadptr/manual.html
25. Doom Wiki, *Simon Howard (Fraggle)* (wadptr, Squashware Doom 2024) — https://doomwiki.org/w/index.php?title=Simon_Howard_(Fraggle)&oldid=464646

James Brown's brick & LEGO silicon context:

26. The MagPi / Raspberry Pi, *Doom on a LEGO brick* — https://www.raspberrypi.com/news/doom-on-a-lego-brick-the-magpi-129/
27. Hackster, *James Brown's Tiny LEGO Brick Computer Is Now Truly Self-Contained* — https://www.hackster.io/news/james-brown-s-tiny-lego-brick-computer-is-now-truly-self-contained-with-a-playable-doom-port-b015077f8337
28. iTechGuides, *DOOM Ported To A Single LEGO Brick* (72 × 40 OLED spec) — https://www.itechguides.com/doom-ported-to-a-single-lego-brick-how-the-tiny-rp2040-computer-works/
29. Hackaday, *Teardown Of A 2026 LEGO SMART Brick* (custom ASIC + EM9305 + Winbond flash — different product, design-pattern evidence only) — https://hackaday.com/2026/03/18/teardown-of-a-2026-lego-smart-brick/

*End of dossier. If a claim here matters for a decision and carries no
label, treat it as [Reported] and check the source before betting a
figure on it.*
