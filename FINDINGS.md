# Findings from the probe runs (2026-12-09)

Everything below was measured from Cayden's own figure with tools/mario_probe.py.
Logs: mario-probe-20261209-172001.log (v1, auth wall), -172435.log and
-172902.log (v2, full interview), -173759.log (v4, Step 3 play session).

## Figure identity

- Firmware 6.2.00.0000, hardware 0.4.00.0000, radio firmware 1.2.0, LWP 3.00.
- Firmware build stamp (from the DEBUG stream): "LEAF 0x62000000 Nov  7 2024
  15:10:16" and "Game identifier: LEAFGAMEFILE". LEAF is the firmware
  codename — a search key for hunting the firmware image inside the LEGO app.
- BLE address rotates per session (privacy); the hub property reports the
  real primary MAC 0C:4B:EE:D1:8D:51. BOOT LOADER MAC field reads all zeros.
- Battery reported 84%; the voltage mode reports a raw value of 2270 on a
  0..2705 raw scale (the "mV" label does not fit AAA math — treat as raw).

## Radio / update surface

- Exposes TI's OAD service f000ffc0-0451-4000-b000-000000000000 with
  characteristics ffc1/ffc2/ffc5 — the documented firmware-update channel
  for TI BLE chips. It never volunteers data; it only speaks when spoken to.
- The LWP3 channel refuses notification subscriptions until the connection
  is paired (GATT error 5). Pairing (Just Works, no PIN) fixes it.

## Port map (confirmed from the figure itself)

- Port 0 — accelerometer (0x47): mode 0 RAW (3x int8), mode 1 GEST
  (2x int16, always-equal pair; values look like a bitmask: 0x0000 idle,
  bursts of 0x8000 / 0x0100 / 0x2100 / 0x0041 / 0x0010 / 0x0008 / 0x0004
  while handled — bit meanings not yet mapped).
- Port 1 — colour/barcode (0x49): mode 0 TAG (2x int16; -1,-1 = nothing
  seen), mode 1 RGB (3x uint8; streams freely when the view changes).
- Port 2 — pants (0x4A): mode 0 PANT, one byte; reported 0x21, matching the
  known stock pants code.
- Port 3 — system device (0x46): modes CHAL / VERS / EVENTS / DEBUG.
  DEBUG (mode 3) streams a continuous binary record flow in 16-byte
  notifications (~5.7 KB in a 2-minute session, only 18% printable; the two
  embedded strings are the build stamp and game identifier above).
- Port 4 — mystery device (0x55): mode 0 "Events", the only output-capable
  port. Subscribed cleanly in the play session and sent NOTHING. It likely
  speaks only after being commanded, or on rare internal events.
- Port 6 — battery voltage (0x14): modes VLT L / VLT S.
- Ports 5, 7-10 do not exist (clean protocol rejections).

## Protocol lesson (important for future runs)

One active mode per port: with several modes subscribed on the same port,
only the LAST one set actually streams values; the earlier ones send a
single initial sample and go silent. Observed on ports 0 (GEST beat RAW),
1 (RGB beat TAG) and 3 (DEBUG beat EVENTS). To hear the other modes, run
with them as the final subscription per port (probe v5 --modes alt), or
look at CombinedMode setup (0x42) later.
