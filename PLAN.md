# Doom on a LEGO Mario Figure — Plan

**Status:** research + starter code done (overnight, 2026-12-07). No figure has
been opened, nothing has been flashed. Cayden does all hardware steps himself.
Full findings with sources: [RESEARCH.md](RESEARCH.md).

## Feasibility verdict (short version)

- **Doom the game is not the hard part.** doomgeneric needs only 6 platform
  functions; the vendored core is in `src/doomgeneric/`, and the Mario
  platform layer is written in `src/doomgeneric_mario.c`.
- **The hard part is that nobody has ever run custom code on this figure.**
  All public LEGO Mario homebrew is BLE-protocol level (reading sensors from
  a phone/PC). There is no published custom firmware, no published firmware
  dump, and the SoC part number isn't even confirmed in public sources.
  Step 1 of this project is therefore *board-level reverse engineering*,
  not Doom.
- **The realistic first win** is not "playable Doom on Mario" — it's
  "hello world on Mario's belly screen" (custom code driving the LCD at
  all). Doom is what we point that capability at.
- **The single biggest blocker:** getting our own code executing — the
  figure updates only through LEGO's app over BLE (signed LEGO firmware,
  LWP3 ecosystem), so the realistic entry is physical: debug pads
  (SWD/UART) found by opening the figure, *if* readout protection isn't
  fused off. Until that's answered, everything else is preparation.

## The control scheme (decided by Muse, delegated by Cayden)

The figure's real inputs, per the research — **no D-pad, no triggers, no
touchscreen, and the hat is not a button** (stock "hat press" reactions are
the accelerometer noticing a tap). It has: a 3-axis accelerometer, a
colour/barcode sensor in the feet, a pants sensor, a speaker, one big LCD —
and exactly two physical buttons (Power, Bluetooth, both on the back).

| Input | Doom action | Why |
|---|---|---|
| Tilt forward / back | Walk forward / backpedal (held) | Tilt is the only "stick" the toy has |
| Tilt forward hard | + Run | Lean into it = sprint, no extra input needed |
| Roll left/right | Turn | Turning is constant in Doom; roll is the natural axis |
| Roll hard (>~35°) | Strafe instead of turn | At that lean you mean "dodge", not "spin" |
| **Stomp** (sharp downward jolt) | **Fire** — bounce repeatedly to keep firing | It's how Mario kills Goombas; unmistakable to the sensor; can't be confused with a tilt state |
| **Hop** (lift him sharply) | **Use** — open doors, flip switches | Mario jumps, Doomguy uses |
| **Shake** | **Next weapon** | Shaking a different gun out of him |
| **Flip upside down, hold 1 s** | **Menu / pause (Esc)** | Deliberate; impossible mid-fight by accident |
| Bluetooth button, short press | Enter (menu confirm) | The one free real button; thumb-reachable while holding him |
| Bluetooth button, long press | Automap (Tab) | "Phone a friend" |
| Power button | **Not mapped** — stays power | A control that can switch the toy off mid-demon is a bad control |
| Barcode tile strip (printed) | Weapon hot-select (stand on tile = that gun) | Optional garnish: your LEGO course becomes the weapon wheel. Game is fully playable without tiles |
| Solid colour tiles | Menus only: green = confirm, red = back | Disabled in-game so walking over a brick never fires a menu key |
| Pants sensor | Reserved gag: skill select at the menu (Fire pants = Ultra-Violence) | Spare 6-bit input; not wired yet |

Implementation: `mario_input_poll()` in `src/doomgeneric_mario.c` runs the
tilt state machines (deadzone + hysteresis) and gesture detectors, and feeds
doomgeneric's event queue via `DG_GetKey()`. Every threshold is a `#define`
at the top of that file. **They will all need bench tuning with a real
figure — budget an evening for that alone.**

## What's already prepared (Muse, done)

- [x] Research dossier (`RESEARCH.md`): hardware facts, homebrew scene,
      Doom-port landscape, WAD/RAM budgets, sources.
- [x] doomgeneric core vendored at `src/doomgeneric/` (ozkl/doomgeneric,
      GPLv2 — see its LICENSE; other platforms' files stripped).
- [x] `src/doomgeneric_mario.c`: complete platform skeleton — all six
      `DG_*` functions, the full input scheme above implemented against
      `hal_*()` stubs, display blit with RGB565 conversion and palette
      path, WAD stdio-shim notes. Syntax-checked with gcc in both pixel
      modes (CMAP256 and XRGB).
- [x] This plan.

## Cayden's hardware steps (in order — do not skip ahead)

1. **Sacrifice the right figure.** Use a spare/used Mario (they go for
   ~$8–15 loose). Not the good one. Luigi/Peach are electrically identical
   for our purposes.
2. **Before opening anything:** update the figure to the latest stock
   firmware via the official app, and confirm it still works. This is your
   known-good baseline — and note the app is also the *only* recovery
   path if a later step soft-bricks the BLE side.
3. **Open it.** Beyond the Brick's teardown shows the shell is screwed
   *and* snap-fit/gluey in places — expect to pry, expect cosmetic damage.
   Photograph everything, both sides of the board, macro shots.
4. **Identify the silicon.** Read and photograph the markings on: the main
   SoC, any separate flash chip (the stock voice/graphics assets have to
   live somewhere — look for a Winbond-style SPI flash), the LCD flex
   (any printed part number). This answers the questions RESEARCH.md
   couldn't: SoC family, flash size, LCD controller.
5. **Find the debug interface.** Look for test pads / an unpopulated
   header: SWD (SWCLK/SWDIO/GND/3V3) or UART (TX/RX) are the usual finds.
   Continuity-test candidates against the SoC pins from its datasheet
   (step 4 tells you which datasheet).
6. **Try to talk to it** with an ST-Link / J-Link / cheap CMSIS-DAP
   (SWD) or a USB-UART adapter, *read-only first*: can you halt the core?
   Can you read flash? **Dump the stock firmware before writing anything,
   twice, and diff the dumps.** That dump is your unbrick insurance and
   your datasheet for the LCD init sequence.
7. **Only then:** hello-world — blink something, then initialise the LCD
   using the stock firmware's init sequence (from the dump) and push a
   solid colour to the belly window.
8. **Then Doom:** wire `hal_*()` to the real drivers, build the engine
   with `-DDOOMGENERIC_RESX=160 -DDOOMGENERIC_RESY=100 -DCMAP256` (adjust
   to the real panel), sort the memory budget (static arena instead of
   malloc; reduced zone allocator), and solve WAD storage (below).
9. **Tune the controls** with the game running (threshold #defines in the
   stub). Expect the stomp/hop detectors to need the most work.

## The WAD problem (decide at step 4, once flash size is known)

doom1.wad (shareware) is ~4 MB. Constrained ports' answers, all proven
elsewhere (details in RESEARCH.md):

- **Minimise the WAD** — wadptr/Minimal DOOM-style: ~250 KB, uglier but
  complete. Fits almost anywhere. *Default plan.*
- **Compress it** — rp2040-doom's WHX format gets the full shareware WAD
  to ~1.6 MB and streams from flash. Better looking; more code.
- **Stream it** — keep the WAD in external flash and page lumps in on
  demand (what STM32Doom does with a USB drive; we'd do it over SPI
  flash). Needs the stdio shim in the stub.
- RAM is the other wall: stock Doom wants ~4 MB; Game & Watch Doom runs
  in ~1.3 MB with a minimised WAD and a cut-down zone allocator. If the
  figure's SoC is a typical BLE part (256 KB–1 MB RAM), expect to be at
  the aggressive end of that work — low render resolution, small zone,
  no sound. **Sound is a stretch goal, full stop.**

## Risks, plainly

- **Bricking is a real possibility.** If debug access is fused off, or a
  bad flash lands before we have a stock dump, the figure may be
  permanently dead or stuck as a sensor-only BLE toy. That's why: spare
  figure, dump first, write later.
- **Opening the figure will mark it.** The shell wasn't designed to come
  apart; Beyond the Brick's teardown unit needed snapping and glue.
- **The LCD is custom.** No datasheet; its init sequence has to come
  from the stock firmware dump or from probing the flex with a logic
  analyser while the stock firmware runs. This can eat a whole weekend.
- **Readout protection may end the project at step 6.** If the SoC's
  debug port is locked, the remaining routes are the BLE DFU path
  (signed — very unlikely) or swapping the SoC/board (at which point it's
  James Brown's project, not this one). We find out cheaply and early.
- **GPL:** doomgeneric is GPLv2. Fine for a personal hack; if this ever
  gets published, publish the source with it.

## Milestones

1. ✅ Dossier + starter kit (this folder)
2. ⬜ Board identified (SoC / flash / LCD part numbers photographed)
3. ⬜ Debug connection: core halts, stock firmware dumped ×2 and diffed
4. ⬜ Hello world: custom code running, solid colour on the belly screen
5. ⬜ Bad Apple!! playing on the belly screen (added 2026-12-09 at Cayden's request — pure black-and-white silhouettes are ideal for a tiny LCD, and a frame player is far simpler than the Doom engine, so this doubles as the first real display-pipeline proof; audio through the speaker is a stretch on top)
6. ⬜ Doom engine ticking on-device with a minimised WAD (title screen)
7. ⬜ E1M1 playable with tilt + stomp controls, tuned thresholds
8. ⬜ Stretch: SFX through the speaker; barcode weapon strip printed
