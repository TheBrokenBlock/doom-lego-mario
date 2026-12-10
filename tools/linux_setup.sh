#!/usr/bin/env bash
# One-time setup for the Linux Mario relay (Raspberry Pi or live USB).
# Run from this folder:   bash linux_setup.sh
set -e

echo "== Installing Python packages (bleak + bless) =="
# System-wide with sudo: the relay runs as root, so the packages must
# live where root's Python can see them. A plain --user install hides
# them from sudo and the relay dies with "No module named 'bleak'".
sudo pip3 install --break-system-packages bleak bless || sudo pip3 install bleak bless

echo "== Enabling BlueZ experimental features (bless needs them"
echo "   on many builds for its GATT server + advertising) =="
SVC=/lib/systemd/system/bluetooth.service
if [ -f "$SVC" ] && ! grep -q -- "--experimental" "$SVC"; then
  sudo cp "$SVC" "$SVC.mario-backup"
  sudo sed -i 's|^ExecStart=/usr/libexec/bluetooth/bluetoothd|ExecStart=/usr/libexec/bluetooth/bluetoothd --experimental|' "$SVC"
  sudo sed -i 's|^ExecStart=/usr/lib/bluetooth/bluetoothd|ExecStart=/usr/lib/bluetooth/bluetoothd --experimental|' "$SVC"
  sudo systemctl daemon-reload || true
  echo "   bluetooth.service patched (backup at $SVC.mario-backup)"
else
  echo "   already enabled or service file not found -- skipping"
fi

echo "== Making sure Bluetooth is up =="
sudo systemctl restart bluetooth || sudo service bluetooth restart || true
sleep 2
sudo bluetoothctl power on || true

echo "== Setting the adapter's advertised name to the figure's =="
# The real figure advertises as "Mario QpES" (measured). BlueZ uses the
# adapter alias as the local name in advertisements.
sudo bluetoothctl system-alias "Mario QpES" || true

echo ""
echo "Setup done. Now run:"
echo "    sudo python3 mario_relay_linux.py"
echo "(sudo is needed so BlueZ lets the script advertise and serve GATT.)"
