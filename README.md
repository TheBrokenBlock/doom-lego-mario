# Doom on LEGO Mario

An attempt to run Doom (and Bad Apple) on a LEGO Mario figure, by way of
its Bluetooth firmware-update channel. Research, plans, a BLE probe, a
BLE relay ("tunnel") that logs all traffic between the LEGO app and the
figure, and the doomgeneric engine port skeleton.

## Layout

- `PLAN.md` / `RESEARCH.md` / `FINDINGS.md` — the plan, the sourced
  research, and what the probe sessions actually measured.
- `START_HERE.md` — field guide for the probe.
- `tools/mario_probe.py` — read-only BLE probe for the figure (Windows).
- `tools/mario_relay.py` — BLE tunnel, Windows version.
- `tools/mario_relay_linux.py` — BLE tunnel, Linux version (Raspberry
  Pi): the one that can advertise a convincing fake figure.
- `tools/adv_test.py` — advertisement test lab (Windows).
- `tools/linux_setup.sh` — one-time Pi/Linux setup for the relay.
- `tools/update.sh` — pull the latest code (`git pull` wrapper).
- `src/` — doomgeneric engine + the Mario platform skeleton.

## The relay on the Pi

```
cd ~ && git clone https://github.com/TheBrokenBlock/doom-lego-mario.git
cd doom-lego-mario/tools
bash linux_setup.sh
sudo python3 mario_relay_linux.py
```

Updates after that: `bash tools/update.sh`, then rerun the relay.
