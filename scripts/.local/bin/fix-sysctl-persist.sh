#!/usr/bin/env bash
# Ensures ZRAM & low-latency writeback sysctl settings persist across ALL tuned profiles
# (balanced-bazzite, g14-snappy, etc.) by creating a balanced-g14-snappy profile too
# and switching tuned to g14-snappy right now.
set -euo pipefail
if [ "$(id -u)" -ne 0 ]; then
  exec sudo "$0" "$@"
fi

# 1. Create a balanced variant with the same ZRAM + low-latency writeback tweaks
mkdir -p /etc/tuned/profiles/g14-snappy-balanced
cat > /etc/tuned/profiles/g14-snappy-balanced/tuned.conf << "TUNED"
[main]
summary=Bazzite balanced with ZRAM & low-latency desktop writeback tuning
include=balanced-bazzite

[vm]
dirty_ratio=0
dirty_background_ratio=0

[sysctl]
vm.swappiness=150
vm.page-cluster=0
vm.vfs_cache_pressure=100
vm.dirty_background_bytes=67108864
vm.dirty_bytes=268435456
vm.watermark_boost_factor=0
vm.watermark_scale_factor=125
TUNED

# 2. Map both balanced and performance in /etc/tuned/ppd.conf
cat > /etc/tuned/ppd.conf << "PPD"
[main]
# The default PPD profile
default=balanced
battery_detection=true
sysfs_acpi_monitor=true

[profiles]
# PPD = TuneD
power-saver=powersave-bazzite
balanced=g14-snappy-balanced
performance=g14-snappy

[battery]
# PPD = TuneD
balanced=balanced-battery-bazzite
power-saver=powersave-battery-bazzite
PPD

systemctl restart tuned-ppd.service 2>/dev/null || systemctl restart tuned.service
sleep 1
tuned-adm profile g14-snappy
echo "Active tuned profile: $(tuned-adm active)"
sysctl vm.swappiness vm.page-cluster vm.dirty_bytes vm.dirty_background_bytes vm.watermark_boost_factor vm.watermark_scale_factor
echo "CPU governor: $(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor)"
echo "NVMe scheduler: $(cat /sys/block/nvme0n1/queue/scheduler)"
