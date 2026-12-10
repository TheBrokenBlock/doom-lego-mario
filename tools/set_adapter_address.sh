#!/bin/bash
# set_adapter_address.sh <hciN> <AA:BB:CC:DD:EE:FF>
#
# Set a Bluetooth adapter's public address. Used by the relay's
# --spoof-address option so the app-facing side of the Pi can
# present the figure's own identity address.
#
# v2: btmgmt's Set Public Address is REJECTED (status 0x0b) by the
# Pi's Broadcom CYW43455 -- measured. The method that works on
# this chip is the Broadcom vendor HCI command (Write BD_ADDR,
# 0xFC01, address bytes reversed), sent with hcitool while the
# interface is down; the old bdaddr utility automates the same
# thing when present. This script tries, in order: bdaddr,
# hcitool vendor command, btmgmt -- verifying by readback after
# each, and printing which tools exist so one run maps the whole
# landscape even if it fails.
#
# Must run as root. Restarts the bluetooth service. The change
# lasts until the Pi reboots (its normal serial-derived address
# is reapplied at boot) or until this script runs again with the
# original address. Exits 0 only if the address verifiably changed.

set -u
HCI="${1:?usage: set_adapter_address.sh <hciN> <address>}"
ADDR="${2:?usage: set_adapter_address.sh <hciN> <address>}"
INDEX="${HCI#hci}"
ADDR_LC="$(echo "${ADDR}" | tr 'A-F' 'a-f')"

cur_addr() {
    local a=""
    a="$(btmgmt --index "${INDEX}" info 2>/dev/null | awk '$1=="addr" {print $2}' | head -1)"
    if [ -z "${a}" ] && command -v hciconfig >/dev/null 2>&1; then
        a="$(hciconfig "${HCI}" 2>/dev/null | awk -F'BD Address: ' '/BD Address:/ {print $2}' | awk '{print $1}')"
    fi
    if [ -z "${a}" ]; then
        a="$(cat "/sys/class/bluetooth/${HCI}/address" 2>/dev/null || echo "")"
    fi
    echo "${a}"
}

matches() {
    local now_lc
    now_lc="$(echo "$1" | tr 'A-F' 'a-f')"
    [ -n "${now_lc}" ] && [ "${now_lc}" = "${ADDR_LC}" ]
}

echo "set_adapter_address: ${HCI} (index ${INDEX}) target ${ADDR}"
echo "set_adapter_address: tools present: bdaddr=$(command -v bdaddr || echo NO) hcitool=$(command -v hcitool || echo NO) hciconfig=$(command -v hciconfig || echo NO) btmgmt=$(command -v btmgmt || echo NO)"
echo "set_adapter_address: current address: $(cur_addr)"

echo "set_adapter_address: stopping the bluetooth service..."
systemctl stop bluetooth || true
sleep 1
if command -v hciconfig >/dev/null 2>&1; then
    hciconfig "${HCI}" down || true
fi

DONE=0

if command -v bdaddr >/dev/null 2>&1; then
    echo "set_adapter_address: trying bdaddr..."
    bdaddr -i "${HCI}" "${ADDR}" || true
    if command -v hciconfig >/dev/null 2>&1; then
        hciconfig "${HCI}" reset || true
        hciconfig "${HCI}" up || true
    fi
    sleep 1
    if matches "$(cur_addr)"; then DONE=1; echo "set_adapter_address: bdaddr worked"; fi
fi

if [ "${DONE}" = "0" ] && command -v hcitool >/dev/null 2>&1; then
    echo "set_adapter_address: trying the Broadcom vendor command (hcitool 0x3f 0x001, reversed bytes)..."
    REV="$(echo "${ADDR}" | awk -F: '{for (i=NF; i>0; i--) printf "0x%s%s", $i, (i>1 ? " " : "")}')"
    echo "set_adapter_address: hcitool -i ${HCI} cmd 0x3f 0x001 ${REV}"
    hcitool -i "${HCI}" cmd 0x3f 0x001 ${REV} || true
    if command -v hciconfig >/dev/null 2>&1; then
        hciconfig "${HCI}" reset || true
        hciconfig "${HCI}" up || true
    fi
    sleep 1
    if matches "$(cur_addr)"; then DONE=1; echo "set_adapter_address: vendor command worked"; fi
fi

if [ "${DONE}" = "0" ]; then
    echo "set_adapter_address: trying btmgmt public-addr (known to be rejected on this chip, kept for completeness)..."
    btmgmt --index "${INDEX}" public-addr "${ADDR}" || true
    sleep 1
    if matches "$(cur_addr)"; then DONE=1; echo "set_adapter_address: btmgmt worked"; fi
fi

echo "set_adapter_address: starting the bluetooth service..."
systemctl start bluetooth || true
sleep 2
bluetoothctl power on >/dev/null 2>&1 || true
sleep 1

NOW="$(cur_addr)"
echo "set_adapter_address: ${HCI} address is now ${NOW}"
if matches "${NOW}"; then
    echo "set_adapter_address: OK"
    exit 0
fi
echo "set_adapter_address: FAILED -- no method changed the address"
exit 1
