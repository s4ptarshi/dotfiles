#!/usr/bin/env bash
set -euo pipefail
if [ "$(id -u)" -ne 0 ]; then
  exec sudo "$0" "$@"
fi
systemctl disable --now nvidia-oc.service 2>/dev/null || true
rm -f /etc/systemd/system/nvidia-oc.service /usr/local/bin/nv-oc.py
systemctl daemon-reload
scxctl stop 2>/dev/null || true
systemctl disable --now scx_loader.service 2>/dev/null || true
rm -f /etc/scx_loader/config.toml
rm -f /etc/udev/rules.d/60-nvme-scheduler.rules
udevadm control --reload-rules
tuned-adm profile throughput-performance-bazzite || true
rm -rf /etc/tuned/profiles/g14-snappy
rpm-ostree kargs --delete-if-present=amd_pstate=guided || true
echo "Reverted all system tweaks."
