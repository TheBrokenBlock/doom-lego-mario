# src/ — Doom for LEGO Mario, starter code

- `doomgeneric/` — the vendored doomgeneric engine core
  (https://github.com/ozkl/doomgeneric, GPLv2, see its `LICENSE`).
  Platform files for SDL/Windows/X11/etc. were stripped; only the
  platform-independent engine remains.
- `doomgeneric_mario.c` — the platform layer for the LEGO Mario figure.
  Implements doomgeneric's six required functions (`DG_Init`,
  `DG_DrawFrame`, `DG_SleepMs`, `DG_GetTicksMs`, `DG_GetKey`,
  `DG_SetWindowTitle`) plus `mario_main()`. Everything hardware-facing
  goes through `hal_*()` functions that are declared but **not**
  implemented — search the file for `TODO(hardware)`; those are the
  drivers to write once the board is identified (see `../PLAN.md`).

## The control scheme lives here

`mario_input_poll()` in `doomgeneric_mario.c` implements the full scheme
(tilt to move/turn/strafe, stomp = fire, hop = use, shake = next weapon,
flip = menu, Bluetooth button = Enter/automap, barcode tiles = weapon
select). The long comment block at the top of the file explains the
reasoning and lists which inputs the figure does and doesn't have.
Thresholds are `#define`s near the top — they need bench tuning.

## Host smoke test (no figure required)

The stub syntax-checks against the vendored headers:

```sh
gcc -fsyntax-only -std=c99 -Wall \
    -DDOOMGENERIC_RESX=160 -DDOOMGENERIC_RESY=100 -DCMAP256 \
    -I doomgeneric doomgeneric_mario.c
```

For a runnable host build, write a 30-line `hal_*` shim over SDL (or use
doomgeneric's own SDL platform file from upstream) and drive
`mario_input_poll()` from synthetic accelerometer data — that's the
fastest way to shake out the gesture detectors before real hardware
exists.

## Suggested target build flags

```
-DDOOMGENERIC_RESX=160 -DDOOMGENERIC_RESY=100 -DCMAP256
```

160x100 with 1-byte palette pixels keeps the framebuffer at 16 KB.
Adjust once the panel's real resolution is known; if RAM turns out
plentiful (it won't), drop CMAP256 and raise the resolution.
