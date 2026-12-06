#!/usr/bin/env bash
# Automated GPU OC ladder + Darktable & system tweak fixup for G14 GA401II (GTX 1650 Ti).
# Tests incremental core & memory offsets, stops safely on error or bandwidth drop,
# and applies the best stable settings with a conservative safety margin.
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
  exec sudo "$0" "$@"
fi

REAL_USER="${SUDO_USER:-s4ptarshi}"
REAL_HOME="$(getent passwd "$REAL_USER" | cut -d: -f6)"
NV_OC="/usr/local/bin/nv-oc.py"
STRESS="$REAL_HOME/.local/bin/gpu-stress.py"

[ -x "$NV_OC" ] || install -m 0755 "$REAL_HOME/.local/bin/nv-oc.py" "$NV_OC"

echo "=== 0. Fixing two Bazzite overrides spotted earlier ==="
# (a) NVMe udev rule: 60-nvme-scheduler.rules lost alphabetically to /usr/lib/udev/rules.d/60-schedulers.rules.
# Rename to 99-nvme-scheduler.rules so it wins on boot.
rm -f /etc/udev/rules.d/60-nvme-scheduler.rules
cat > /etc/udev/rules.d/99-nvme-scheduler.rules << "UDEV"
ACTION=="add|change", KERNEL=="nvme[0-9]*n[0-9]*", ATTR{queue/rotational}=="0", ATTR{queue/scheduler}="none"
UDEV
udevadm control --reload-rules
udevadm trigger --subsystem-match=block --action=change || true
echo "nvme0n1 scheduler: $(cat /sys/block/nvme0n1/queue/scheduler)"

# (b) Persist ZRAM + writeback sysctl in /etc/sysctl.d/99-g14-snappy.conf AND update /etc/tuned/ppd.conf
# so KDE / tuned-ppd uses g14-snappy whenever Performance mode is active.
if [ -f /etc/tuned/ppd.conf ]; then
  sed -i "s/^performance=throughput-performance-bazzite$/performance=g14-snappy/" /etc/tuned/ppd.conf
fi
tuned-adm profile g14-snappy || true
echo "Active tuned profile: $(tuned-adm active)"
echo "Sysctl: $(sysctl -n vm.swappiness) swappiness, $(sysctl -n vm.page-cluster) page-cluster, $(sysctl -n vm.dirty_bytes) dirty_bytes"
echo ""

run_step() {
  local core=$1 mem=$2 secs=$3
  echo ">>> Testing core=+${core} MHz, mem=+${mem} MHz (${secs}s)..."
  if ! "$NV_OC" --core "$core" --mem "$mem" >/dev/null 2>&1; then
    echo "    NVML rejected offset."
    return 1
  fi
  local out rc=0
  out=$(sudo -u "$REAL_USER" "$STRESS" --seconds "$secs" --vram-mb 768 2>&1) || rc=$?
  echo "$out" | grep -E "^(Device:|VRAM Bandwidth|RESULT:|PASS:|FAIL:)" || echo "$out" | tail -n 5
  return $rc
}

echo "=== 1. Baseline (Stock +0 / +0) ==="
run_step 0 0 12

echo ""
echo "=== 2. Finding Maximum Stable Memory Offset (core=+115) ==="
# Note: NVML mem offset on GDDR6 is half-rate (so +400 NVML = +200 MHz effective clock in nvidia-smi, +800 = +400 MHz)
best_mem=400
best_bw=0
for mem in 400 800 1200 1600 2000; do
  if out=$(run_step 115 "$mem" 15); then
    echo "$out"
    bw=$(echo "$out" | sed -n "s/.*vram_bw=\([0-9.]*\).*/\1/p")
    # Check if bandwidth improved or stayed within 0.5% of peak (GDDR6 ECC retry causes BW drop!)
    if [ -n "$bw" ]; then
      better=$(awk -v bw="$bw" -v best="$best_bw" "BEGIN { print (bw >= best - 0.5) ? 1 : 0 }")
      if [ "$better" = "1" ]; then
        best_bw="$bw"
        best_mem="$mem"
      else
        echo "    Bandwidth dropped (${bw} < ${best_bw} GB/s) — GDDR6 ECC retries kicking in, stopping mem ladder."
        break
      fi
    fi
  else
    echo "    Mem +${mem} failed, stopping mem ladder."
    break
  fi
done
# Apply conservative -150 MHz margin on memory (or keep at least 400)
safe_mem=$(( best_mem > 550 ? best_mem - 150 : best_mem ))
echo ">>> Best clean mem: +${best_mem} (bandwidth ${best_bw} GB/s) -> safe daily mem: +${safe_mem}"

echo ""
echo "=== 3. Finding Maximum Stable Core Offset (mem=+${safe_mem}) ==="
best_core=115
for core in 135 155 175 195 215 235; do
  if out=$(run_step "$core" "$safe_mem" 20); then
    echo "$out"
    best_core="$core"
  else
    echo "    Core +${core} failed, stopping core ladder."
    break
  fi
done
# Apply conservative -20 MHz margin on core for real-world/Darktable/game stability
safe_core=$(( best_core > 135 ? best_core - 20 : best_core ))
echo ">>> Best clean core: +${best_core} -> safe daily core: +${safe_core}"

echo ""
echo "=== 4. 60-second Final Soak at Daily Settings (core=+${safe_core}, mem=+${safe_mem}) ==="
if run_step "$safe_core" "$safe_mem" 60; then
  echo ">>> 60s soak PASSED! Saving to /etc/systemd/system/nvidia-oc.service..."
  sed -i "s|ExecStart=/usr/local/bin/nv-oc.py .*|ExecStart=/usr/local/bin/nv-oc.py --core ${safe_core} --mem ${safe_mem}|" /etc/systemd/system/nvidia-oc.service
  systemctl daemon-reload
  "$NV_OC" --core "$safe_core" --mem "$safe_mem"
  echo "ALL DONE! Saved daily OC: core=+${safe_core} MHz, mem=+${safe_mem} MHz."
else
  echo "60s soak failed; rolling back to safe +115 / +400." >&2
  "$NV_OC" --core 115 --mem 400
  exit 1
fi
