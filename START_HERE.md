# START HERE — Tomorrow's LEGO Mario Probe

**What this is:** a read-only Bluetooth probe for your Mario figure.
It asks the figure questions — firmware version, full sensor/port map,
the mysterious DEBUG mode and port `0x55`, and whether it shows any
signs of the Bluetooth bootloader that might one day carry custom
firmware (the full reasoning is in `tools/UPDATE_PATH.md`). It runs
in a few minutes and **cannot change, erase or reprogram anything** —
it only sends documented "tell me about yourself" requests.

## Honest status box

| | |
|---|---|
| ✅ **Exists** | This probe kit; `PLAN.md` (the build plan + your hardware steps); `RESEARCH.md` (the sourced dossier); the Doom engine skeleton in `src/` (doomgeneric + the Mario platform layer with the tilt/stomp controls, syntax-checked) |
| ❌ **Doesn't exist yet** | **A flashable custom firmware.** Nobody — us included — has a firmware dump, a chip identification, or proof of any way to run custom code on this figure. Anyone who promises you a ready-to-flash Doom firmware tomorrow is lying; what *is* ready is everything needed to find the door. |
| 🔑 **The probe unlocks** | The figure's complete self-description (versions, GATT map, port/mode metadata), plus the first evidence for or against the Bluetooth-bootloader route in `tools/UPDATE_PATH.md`'s decision tree |

## Before you start

- [ ] A Windows PC with Bluetooth, and this project folder on it.
- [ ] **Python 3** installed (from https://www.python.org/downloads/ —
      tick **"Add python.exe to PATH"** during setup).
- [ ] The probe's one dependency installed — in a terminal:
      `pip install bleak`  (if that fails: `python -m pip install bleak`)
- [ ] The **spare** Mario/Luigi/Peach figure, with fresh batteries,
      within a metre or two of the PC.
- [ ] The LEGO Super Mario app on your phone **closed** (and ideally
      phone Bluetooth off) — the figure only talks to one device at a
      time, and the app will win the race if it's awake.

## Run it (the one command)

Open a terminal **in this folder** (`doom-lego-mario`) and run:

```
python tools\mario_probe.py
```

Then, when it says it's scanning: **turn the figure on and press its
Bluetooth button** (the small round one on its back).

You'll watch it connect, list everything the figure exposes, and ask
its questions — a couple of minutes of scrolling hex with plain-English
translations. At the end it prints a summary and disconnects by itself.

**Optional second run** (the bootloader hunt — do this one too if you
have five more minutes):

```
python tools\mario_probe.py --bootloader-scan
```

Same as above, plus at the end it asks you to turn the figure **off**,
then back **on while holding the Bluetooth button** — the gesture that
boots LEGO's hubs into their Bluetooth bootloader. We're testing
whether Mario does it too. It only watches and lists; it sends
nothing.

## Send back

1. **The log file.** Each run creates one next to the script, named
   like `tools\mario-probe-20261207-153000.log`. Send the **whole
   file** (both runs, if you did both) to Muse.
2. **Your own notes** on anything the *figure* did: sounds, belly
   screen pictures, blinking, anything odd — especially during the
   button-hold power-on in run 2.

## If it goes wrong

| Symptom | Fix |
|---|---|
| "the 'bleak' library is not installed" | `pip install bleak`, then run again |
| "No LEGO figure found" | Figure on? Bluetooth button pressed? Phone app fully closed? PC Bluetooth on? Move the figure closer and retry — the script's own checklist says the same |
| It connects to the wrong gadget | It prints everything LEGO-flavoured it found and picks the best match; if your other LEGO hubs are nearby, turn them off and re-run |
| Something crashes mid-run | Whatever log exists is still useful — send it anyway |

## What happens after

Muse reads the log and, per the decision tree in
`tools/UPDATE_PATH.md`, we'll know which world we're in:

- **Bootloader signs found** → next step is a careful `GetInfo`
  conversation with the bootloader on the spare figure — the fork
  between "firmware over Bluetooth is GO" and "signed-only".
- **No bootloader signs** → next step is capturing a real app update
  (the other no-screwdriver route) before anyone opens a figure.
- **Either way**, the port/DEBUG/`0x55` metadata from this probe feeds
  straight into the plan — and PLAN.md's hardware steps stay on the
  shelf until the Bluetooth questions are exhausted.

*Kit prepared 2026-12-07. Probe script: `tools/mario_probe.py`
(read-only by design — see its header). Analysis:
`tools/UPDATE_PATH.md`. Background: `RESEARCH.md`, `PLAN.md`.*
