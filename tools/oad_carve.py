#!/usr/bin/env python3
"""oad_carve.py -- extract a firmware image from a relay log.

Usage: python3 oad_carve.py <relay-log> [output.bin]

The relay logs every packet as lines like:

    [23:03:03.564] APP->FIG OAD-ffc2 f000ffc2 <spaced hex>
    [23:03:03.900] FIG->APP OAD-ffc5 f000ffc5 <spaced hex>

If the LEGO app transfers firmware with TI's OAD profile, the
image travels like this (TI BLE-Stack OAD profile, CC13x2/CC26x2
and CC2640R2 guides):

  1. App -> ffc5: command 0x01 (Get OAD Block Size).
     Figure -> ffc5: the 16-bit block size it picked.
  2. App -> ffc1: the 22-byte Image Identify packet:
     8-byte image UID, BIM version, header version, 4 bytes of
     image info (copy status, CRC status, image type, image
     number), 4-byte image length, 4-byte software version.
  3. App -> ffc5: command 0x03 (Start OAD). Figure -> ffc5:
     the block number to start from (normally 0).
  4. App -> ffc2: one write per block, each = 4-byte block
     number (little-endian) followed by block-size bytes of
     image data. The figure drives flow control with ffc5
     notifications (command 0x12: status + next block wanted).
  5. When the image is complete the figure reports
     OAD_DL_COMPLETE (status 14) on ffc5; the app then sends
     Enable OAD Image (ffc5 command 0x04).

This script pulls the APP->FIG ffc1/ffc2/ffc5 traffic out of a
relay log, reports the identify header and block-size/start
commands, checks the ffc2 block numbers are sequential, strips
the 4-byte block-number prefixes, and writes the reassembled
image. It verifies the total against the identify packet's
image length when one was seen. If the framing in the log is
not the modern TI layout, it says what it found instead of
guessing silently.
"""

import re
import sys

LINE = re.compile(
    r"^\[[^\]]+\]\s+(APP->FIG|FIG->APP)\s+(OAD-ffc1|OAD-ffc2|OAD-ffc5)\s+"
    r"f000ffc[0-9a-f]\s+([0-9a-f ]+)$")


def parse_log(path):
    events = []  # (direction, channel, bytes)
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            m = LINE.match(raw.strip())
            if not m:
                continue
            direction, channel, hexpart = m.groups()
            try:
                data = bytes(int(b, 16) for b in hexpart.split())
            except ValueError:
                continue
            events.append((direction, channel, data))
    return events


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    log_path = sys.argv[1]
    out_path = sys.argv[2] if len(sys.argv) > 2 else "oad-image.bin"
    events = parse_log(log_path)
    if not events:
        print("No OAD traffic found in %s." % log_path)
        print("Either the update never reached the OAD phase, or "
              "the log format differs from what the relay writes.")
        return 1

    identify = None
    block_size = None
    start_block = None
    blocks = {}       # block number -> payload bytes (prefix stripped)
    raw_writes = 0
    odd_writes = []   # ffc2 writes too short for the modern layout

    for direction, channel, data in events:
        if direction == "APP->FIG" and channel == "OAD-ffc1" \
                and len(data) >= 22 and identify is None:
            identify = data
        elif direction == "FIG->APP" and channel == "OAD-ffc5" \
                and len(data) >= 3 and data[0] == 0x01 \
                and block_size is None:
            # Get Block Size response: cmd + 16-bit size. Some
            # stacks answer on ffc5 with just the size bytes; the
            # relay log will show which.
            block_size = data[1] | (data[2] << 8)
        elif direction == "FIG->APP" and channel == "OAD-ffc5" \
                and len(data) >= 5 and data[0] == 0x03 \
                and start_block is None:
            start_block = int.from_bytes(data[1:5], "little")
        elif direction == "APP->FIG" and channel == "OAD-ffc2":
            raw_writes += 1
            if len(data) > 4:
                num = int.from_bytes(data[:4], "little")
                blocks[num] = data[4:]
            else:
                odd_writes.append(data)

    print("OAD traffic: %d events, %d ffc2 block writes"
          % (len(events), raw_writes))

    img_len = None
    if identify is not None:
        uid = identify[:8]
        img_len = int.from_bytes(identify[14:18], "little")
        swver = identify[18:22]
        uid_ascii = "".join(
            chr(b) if 32 <= b < 127 else "." for b in uid)
        print("Identify packet: image ID %s (\"%s\")"
              % (uid.hex(" "), uid_ascii))
        if uid_ascii.strip() in ("LEGO 132", "OAD IMG"):
            print("  (recognised image ID -- the value Pybricks' "
                  "flasher accepts for these devices)")
        print("  BIM version %d, header version %d"
              % (identify[8], identify[9]))
        print("  copy status %d, CRC status %d, image type %d, "
              "image number %d"
              % (identify[10], identify[11], identify[12],
                 identify[13]))
        print("  image length %d bytes, software version %s"
              % (img_len, swver.hex(" ")))
    else:
        print("No 22-byte identify packet seen on ffc1 -- the "
              "transfer may use a different (older or custom) "
              "framing.")

    if block_size is not None:
        print("Figure's OAD block size: %d bytes" % block_size)
    if start_block is not None:
        print("Start block number: %d" % start_block)
    if odd_writes:
        print("WARNING: %d ffc2 writes were <= 4 bytes and could "
              "not be parsed as numbered blocks."
              % len(odd_writes))

    if not blocks:
        print("No parseable blocks -- nothing to carve.")
        return 1

    nums = sorted(blocks)
    expected = list(range(nums[0], nums[0] + len(nums)))
    missing = [n for n in expected if n not in blocks]
    print("Blocks: %d unique, numbers %d..%d"
          % (len(nums), nums[0], nums[-1]))
    if missing:
        print("MISSING block numbers: %s" % missing[:20])
    dupes = raw_writes - len(odd_writes) - len(blocks)
    if dupes:
        print("Note: %d block writes were retransmissions "
              "(same number sent more than once); kept the last."
              % dupes)

    image = b"".join(blocks[n] for n in nums)
    with open(out_path, "wb") as fh:
        fh.write(image)
    print("Wrote %s: %d bytes" % (out_path, len(image)))
    if img_len is not None:
        if len(image) == img_len:
            print("Length MATCHES the identify packet exactly.")
        else:
            print("Length differs from the identify packet "
                  "(%d vs %d) -- capture may be incomplete or "
                  "the framing differs." % (len(image), img_len))
    if missing:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
