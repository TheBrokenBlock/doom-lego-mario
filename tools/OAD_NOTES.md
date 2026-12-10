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
