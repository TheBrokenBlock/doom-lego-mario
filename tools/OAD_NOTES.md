# TI OAD notes — what a firmware transfer looks like in the relay log

Researched 2026-12-09 from TI's own BLE-Stack OAD documentation
(CC13x2/CC26x2 BLE5-Stack User's Guide; CC2640R2 BLE-Stack guide;
OAD image-header page). The Mario figure exposes TI's OAD service
(f000ffc0 with ffc1/ffc2/ffc5), so if the LEGO app uses the stock
profile, a captured update will follow this shape. LEGO may still
run a custom protocol over the same characteristics — the relay
log shows the truth either way; this file is the recognition key.

## The transfer sequence

1. App enables notifications on ffc1, ffc2, ffc5 (CCCD writes —
   handled inside BlueZ/bless, may not appear as log lines).
2. App -> ffc5: `01` = Get OAD Block Size. Figure -> ffc5: the
   16-bit block size (chosen from the negotiated MTU, 20..244).
3. App -> ffc1: the 22-byte Image Identify packet:
   - bytes 0-7: image UID (magic identifying an OAD image)
   - byte 8: BIM version; byte 9: image header version
   - bytes 10-13: copy status, CRC status, image type
     (0=app, 1=stack, 2=app+stack, 3=network processor),
     image number
   - bytes 14-17: image length, little-endian
   - bytes 18-21: software version
   Figure -> ffc1: one status byte (0 = OAD_SUCCESS; the process
   aborts on anything else; repeated failed identifies can make
   the target disconnect).
4. App -> ffc5: `03` = Start OAD. Figure -> ffc5: start block
   number (normally 0).
5. Blocks, figure-driven: App -> ffc2 writes carry a 4-byte
   little-endian block number + one block of image data. After
   each block the figure notifies on ffc5 with `12 <status>
   <next block number, 4 bytes>`; the app sends the block the
   figure asked for. Wrong block number = error 3.
6. End: figure reports status 14 (OAD_DL_COMPLETE) on ffc5;
   app -> ffc5: `04` = Enable OAD Image, which triggers the
   reset/validation that installs the image.

Other ffc5 commands: 02 Set Image Count, 05 Cancel, 06 Disable
Block-Write notifications, 07 Get Software Version, 08 Get
Image Status, 09 Get Profile Version, 10 Get Device Type,
13 Erase All Bonds. Return codes worth knowing: 0 success,
1 CRC error, 8 image too big, 9 incompatible image (header /
entry-point / boundary check), 11 incompatible file (BIM or
firmware version mismatch), 12 auth fail, 15 CCCD not enabled.

## LEGO specifics — verified against Pybricks' source (2026-12-10)

Pybricks ships a working OAD flasher for the Mario figures
(`pybricksdev/ble/oad/` + `pybricksdev/cli/oad.py`, read directly
from GitHub master). Points that matter, all checked against the
code rather than summaries:

- Pybricks flashes Mario over the NORMAL connection — no
  LPF2-Boot, no reboot. Its scan filter wants LEGO manufacturer
  data + the LWP service UUID + a Mario/Luigi/Peach/Technic-Move
  hub-kind byte; then it reads the device type and refuses
  unknown devices before sending anything.
- Device type: ffc5 command `0x10`, 4-byte little-endian reply.
  Mario & friends = `0xFF150409`; Technic Move = `0xFF160409`.
  Together with block size (cmd `0x01`), software version
  (`0x07`), profile version (`0x09`) and image status (`0x08`),
  this is a set of READ-ONLY probes the Pi can run directly
  against the figure to prove the OAD door answers — no app
  involved.
- The command enum in the code matches the TI stock values in
  this file (block size 0x01, set image count 0x02, start 0x03,
  enable 0x04, cancel 0x05, get SW version 0x07, get status
  0x08, get profile version 0x09, get device type 0x10, block
  response 0x12, erase bonds 0x13), and Start OAD takes NO
  payload — just the command byte. (An AI research summary of
  these files misstated several of these; the code wins.)
- Identify framing confirmed byte-for-byte: struct
  `<8s2B4sI4s` — exactly the layout the carver parses. The image
  ID must be `" OAD IMG"` (TI) or `"LEGO 132"` (LEGO); the
  figure answers one status byte on ffc1 and the flasher aborts
  unless it is SUCCESS.
- Block writes confirmed: 4-byte little-endian block number +
  data, as the carver assumes. Per-block figure responses are
  6 bytes on ffc5: `12 <status> <next block, 4 bytes LE>`.
- The firmware file format (pybricksdev/ble/oad/firmware.py):
  the first 4 bytes of the file are a CRC32 computed over the
  rest (header + data).
- The OTHER bootloader in LEGO's docs (service 0x1625, char
  0x1626, GET_INFO 0x55 / ERASE 0x11 / PROGRAM 0x22 / START_APP
  0x33, plus a Secondary MAC property 0x0E "used for the Boot
  Loader task") is the Powered Up HUB path. The Mario figure's
  measured update mode does not match it: same address, same
  services, only the manufacturer mode byte flips to 02. The
  LEGO phone app's Mario flow (LPF2-Boot, then silence in our
  relay captures) is its own thing — still to be observed.

## Identity checks — what the profile does NOT do

Stock OAD never checks the distributor's Bluetooth address or
identity; the identify packet contains no peer address at all.
Acceptance is about the image: UID, BIM/header versions, type,
length, CRC, program-entry/boundary checks. The optional extras
are separate: Secure OAD authenticates the *image* with ECDSA
signatures (not the sender), and a build-time option can require
the distributor to be *paired/bonded* — bonding, not an address
whitelist.

Implication for the relay: if the app's update flow stalls before
any ffc5/ffc1 traffic, the gate is in LEGO's own app/bootloader
logic (e.g. the LWP side), not in TI's profile. If OAD traffic
starts flowing, nothing in the profile itself should care that
the sender is the Pi.

## Carving the image out of a log

`tools/oad_carve.py <relay-log> [out.bin]` — extracts the
APP->FIG OAD traffic, prints the identify header, block size and
start block, verifies block numbers are sequential, strips the
4-byte block-number prefixes, writes the reassembled image, and
checks its length against the identify packet. Verified against
a synthetic log (byte-identical reassembly, retransmissions
handled). If LEGO's framing differs, the script reports what it
found rather than producing a silent bad image.

## Sources

- https://software-dl.ti.com/simplelink/esd/simplelink_cc13x2_26x2_sdk/3.30.00.03/exports/docs/ble5stack/ble_user_guide/html/ble-stack-oad/oad-profile.html
- https://software-dl.ti.com/simplelink/esd/simplelink_cc2640r2_sdk/2.20.00.49/exports/docs/blestack/ble_user_guide/html/ble3-stack-oad/oad-profile.html
- https://software-dl.ti.com/simplelink/esd/simplelink_cc13x2_26x2_sdk/3.30.00.03/exports/docs/ble5stack/ble_user_guide/html/oad-secure/oad-types.html
- https://software-dl.ti.com/simplelink/esd/simplelink_cc13x2_26x2_sdk/4.40.04.04/exports/docs/proprietary-rf/proprietary-rf-users-guide/proprietary-rf-oad/image-header.html
