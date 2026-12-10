#!/bin/bash
# set_adapter_address.sh <hciN> <AA:BB:CC:DD:EE:FF>
#
# Set a Bluetooth adapter's public address via btmgmt (the same
# mechanism Raspberry Pi OS's own bthelper uses at boot). Used by
# the relay's --spoof-address option so the app-facing side of the
# Pi can present the figure's own identity address.
#
# Must run as root. Restarts the bluetooth service. The change
# lasts until the Pi reboots (bthelper reapplies the Pi's normal
# serial-derived address at boot) or until this script is run
# again with the original address.
#
# Prints every step; exits 0 only if the address verifiably changed.

set -u
HCI="${1:?usage: set_adapter_address.sh <hciN> <address>}"
ADDR="${2:?usage: set_adapter_address.sh <hciN> <address>}"
INDEX="${HCI#hci}"

read_addr() { cat "/sys/class/bluetooth/${HCI}/address" 2>/dev/null || echo "?"; }

echo "set_adapter_address: ${HCI} (index ${INDEX}) is currently $(read_addr), target ${ADDR}"

echo "set_adapter_address: stopping the bluetooth service..."
systemctl stop bluetooth || true
sleep 1

echo "set_adapter_address: btmgmt public-addr ${ADDR}..."
btmgmt --index "${INDEX}" public-addr "${ADDR}"
echo "set_adapter_address: btmgmt exit code $?"

echo "set_adapter_address: starting the bluetooth service..."
systemctl start bluetooth || true
sleep 2
bluetoothctl power on >/dev/null 2>&1 || true
sleep 1

NOW="$(read_addr)"
echo "set_adapter_address: ${HCI} address is now ${NOW}"
NOW_LC="$(echo "${NOW}" | tr 'A-F' 'a-f')"
ADDR_LC="$(echo "${ADDR}" | tr 'A-F' 'a-f')"
if [ "${NOW_LC}" = "${ADDR_LC}" ]; then
    echo "set_adapter_address: OK"
    exit 0
fi
echo "set_adapter_address: FAILED -- the address did not change"
exit 1
