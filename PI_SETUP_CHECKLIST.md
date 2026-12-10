# Raspberry Pi 4 — Mario relay setup checklist

One page, no scrolling through chat. The Pi is the current route because
Windows' Bluetooth stack refused every legacy advertisement the phone app
can hear, and the Pi's Linux stack (BlueZ) does legacy ads, the name
"Mario QpES" and the LEGO service UUID as normal settings. Your PC stays
exactly as it is — the Pi is a separate little box you talk to from a
normal Windows terminal.

The kit is verified ready: `doom-lego-mario-kit.zip` (rebuilt 2026-12-09
~20:21 CST) contains `tools/mario_relay_linux.py` and
`tools/linux_setup.sh`, and all three Python tools compile clean.
One known gap, not a surprise: the Linux relay advertises the name and
service UUID but does not yet put LEGO's manufacturer bytes in the ad —
if the app still ignores it, that's the next knob to turn, and Linux has
the knobs for it.

## Before you start — have these on the desk

- [ ] Raspberry Pi 4 + its USB-C power supply
- [ ] microSD card, 16 GB or bigger (this gets erased)
- [ ] A way to plug the card into your PC (SD slot + the adapter the card
      came with, or a USB card reader)
- [ ] Your home Wi-Fi name + password, exactly as your phone sees them
- [ ] A username + password you pick for the Pi — write them down, you
      type them again in step 2

If any of those is missing, that's the stop — nothing else below works
without them.

## Step 1 — Flash the card (on your PC)

1. Go to **raspberrypi.com/software** → **Download for Windows** → install
   and open **Raspberry Pi Imager**.
2. Put the microSD card in your PC.
3. **Choose Device** → **Raspberry Pi 4**.
4. **Choose OS** → **Raspberry Pi OS (64-bit)** (near the top, recommended).
5. **Choose Storage** → your microSD card. (This erases the card completely.
   Imager only offers removable drives, so your hard drive is safe — just
   pick the card.)
6. **Next** → it asks about OS customisation → **Edit settings**:
   - Username + password: the ones you picked above.
   - Wi-Fi: your home Wi-Fi name and password.
   - **Services** tab → tick **Enable SSH** (leave "password authentication").
   - Save.
7. **Yes** through the erase warning. Wait a few minutes for writing +
   verifying. When it says ready, take the card out.
8. Card into the Pi (slot on the underside), plug in USB-C power. No monitor
   or keyboard needed. Wait ~2 minutes — first boot is slow, it may restart
   itself once.

Most likely snag: a Wi-Fi typo in step 6 leaves the Pi unreachable. That's
a reflash, not a mystery — double-check the Wi-Fi password before clicking.

## Step 2 — Copy the kit over, log in (Windows terminal)

From a terminal in the folder where you unzipped the kit (VS Code's
terminal works — same one the probe ran from):

```
scp doom-lego-mario-kit.zip <your-pi-user>@raspberrypi.local:~/
ssh <your-pi-user>@raspberrypi.local
```

Replace `<your-pi-user>` with the username you picked. It will ask for the
password you picked. If `raspberrypi.local` doesn't resolve, the Pi isn't
on the Wi-Fi yet — recheck step 6.

## Step 3 — On the Pi, run the relay

```
unzip doom-lego-mario-kit.zip
cd doom-lego-mario/tools
bash linux_setup.sh
sudo python3 mario_relay_linux.py
```

Wait for **RELAY IS LIVE**. Ritual, same as the Windows relay: LEGO app
**closed** on the phone, real Mario **on** near the Pi, and only then open
the app and connect.

## The gate — do not skip this

First run is a **connect-only test**: connect, wiggle Mario, check the app
reacts normally. **No update through the tunnel until a plain session
passes cleanly.** There is no rush — the update already completed and a
factory reset doesn't roll firmware back, so Mario is on the current
version and there is no update sitting there to capture right now. This
rig is for the *next* update and for logging normal app traffic.

Press ENTER in the relay window to stop it. Send the
`mario-relay-*.log` it leaves in the `tools` folder back to Muse.

## If the app still doesn't see the Pi's Mario

Tell Muse exactly which step you're on and paste the relay's output —
don't re-run the Windows advertisement tests, those are closed. The
remaining roads are the same ones named before: the manufacturer bytes in
the ad, or the ~$12 nRF52840 dongle as a pure listener (phone does the
next update normally, dongle just records the air).
