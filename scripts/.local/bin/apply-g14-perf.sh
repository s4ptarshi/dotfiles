#!/usr/bin/env bash
# Applies system-wide snappiness, ZRAM, NVMe, scx_lavd, GPU OC, and amd_pstate=guided
# on ASUS ROG Zephyrus G14 (GA401II) running Bazzite. Fully reversible.
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
  exec sudo "$0" "$@"
fi

REAL_USER="${SUDO_USER:-s4ptarshi}"
REAL_HOME="$(getent passwd "$REAL_USER" | cut -d: -f6)"

echo "== 1/6 Installing custom tuned profile (ZRAM + low-latency writeback) =="
mkdir -p /etc/tuned/profiles/g14-snappy
cat > /etc/tuned/profiles/g14-snappy/tuned.conf << "TUNED"
[main]
summary=Bazzite performance with ZRAM & low-latency desktop writeback tuning
include=throughput-performance-bazzite

[vm]
# Override throughput-performance 40%/10% dirty ratios with fixed byte caps
dirty_ratio=0
dirty_background_ratio=0

[sysctl]
# ZRAM-optimal swapping & zero swap readahead
vm.swappiness=150
vm.page-cluster=0
vm.vfs_cache_pressure=100
# Prevent multi-GB writeback stalls during Darktable exports
vm.dirty_background_bytes=67108864
vm.dirty_bytes=268435456
# Smoother memory reclaim
vm.watermark_boost_factor=0
vm.watermark_scale_factor=125
TUNED
tuned-adm profile g14-snappy
echo "Active tuned profile: $(tuned-adm active)"

echo "== 2/6 Setting NVMe I/O scheduler to none =="
cat > /etc/udev/rules.d/60-nvme-scheduler.rules << "UDEV"
ACTION=="add|change", KERNEL=="nvme[0-9]*n[0-9]*", ATTR{queue/rotational}=="0", ATTR{queue/scheduler}="none"
UDEV
udevadm control --reload-rules
udevadm trigger --subsystem-match=block --action=change || true
echo "nvme0n1 scheduler: $(cat /sys/block/nvme0n1/queue/scheduler)"

echo "== 3/6 Enabling scx_lavd (sched_ext interactive/gaming scheduler) =="
mkdir -p /etc/scx_loader
cat > /etc/scx_loader/config.toml << "SCX"
default_sched = "scx_lavd"
default_mode = "Auto"
SCX
systemctl enable --now scx_loader.service
scxctl switch --sched lavd --mode auto || scxctl start --sched lavd --mode auto || true
scxctl get || true

echo "== 4/6 Installing & applying NVIDIA GTX 1650 Ti OC (+115 MHz core / +400 MHz mem) =="
install -m 0755 "$REAL_HOME/.local/bin/nv-oc.py" /usr/local/bin/nv-oc.py
cat > /etc/systemd/system/nvidia-oc.service << "UNIT"
[Unit]
Description=Apply conservative NVIDIA GTX 1650 Ti clock offsets (+115 core / +400 mem)
After=multi-user.target

[Service]
Type=oneshot
ExecStart=/usr/local/bin/nv-oc.py --core 115 --mem 400
ExecStop=/usr/local/bin/nv-oc.py --reset
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now nvidia-oc.service
/usr/local/bin/nv-oc.py --status

echo "== 5/6 Checking Ryzen 4800HS undervolt (Curve Optimizer) support via ryzenadj =="
# Note: Zen 2 (Renoir / Ryzen 4000 mobile) does not support AMD Curve Optimizer (--set-coall).
# We probe safely without forcing unsafe fixed VIDs (--oc-volt disables boost).
if ryzenadj --info >/dev/null 2>&1; then
  ryzenadj --info | grep -E "STAPM|PPT|TCTL|THM" || true
  echo "Note: Ryzen 7 4800HS (Zen 2 Renoir) has no Curve Optimizer support in SMU."
  echo "      Using amd_pstate=guided instead for lower idle voltage/temps and faster boost."
else
  echo "ryzenadj --info unavailable (likely blocked by Secure Boot kernel lockdown on /dev/mem)."
fi

echo "== 6/6 Queuing amd_pstate=guided kernel argument (takes effect on next reboot) =="
if ! grep -qw "amd_pstate=guided" /proc/cmdline; then
  rpm-ostree kargs --append-if-missing=amd_pstate=guided
else
  echo "amd_pstate=guided already active."
fi

echo ""
echo "Done! Everything except amd_pstate=guided is active immediately."
echo "Reboot when convenient to activate amd_pstate=guided."
