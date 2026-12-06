#!/bin/bash
# rclone_sync.sh

# 1. Environment Setup for Cron
export PATH=/usr/local/bin:/usr/bin:/bin:$PATH
export XDG_RUNTIME_DIR=/run/user/$(id -u)
export DBUS_SESSION_BUS_ADDRESS=unix:path=${XDG_RUNTIME_DIR}/bus
export DISPLAY=:0
export WAYLAND_DISPLAY=wayland-1

# 2. Script Variables
local_dir=$HOME/gdrive
remote_dir=gdrive:/
log_file="$HOME/.config/rclone/rclone.log"
filter_file="$HOME/.config/rclone/filters.txt"

# Never start while another bisync (e.g. a --resync) is already using the same paths.
if pgrep -f '[r]clone bisync' >/dev/null 2>&1; then
    echo "$(date +'%Y/%m/%d %H:%M:%S') Sync skipped: another bisync is already running." >>"$log_file"
    exit 0
fi

echo "$(date +'%Y/%m/%d %H:%M:%S') Sync started" >>"$log_file"

# Run rclone and capture output
output=$(rclone bisync \
    "$remote_dir" "$local_dir" \
    --filters-file "$filter_file" \
    --fast-list \
    --transfers 16 \
    --checkers 32 \
    --drive-chunk-size 64M \
    --compare size,modtime \
    --modify-window 1s \
    --create-empty-src-dirs \
    --drive-skip-gdocs \
    --drive-skip-shortcuts \
    --drive-skip-dangling-shortcuts \
    --metadata \
    --track-renames \
    --fix-case \
    --resilient \
    --recover \
    --max-lock 2m \
    --check-access \
    --retries 10 \
    --low-level-retries 20 \
    --retries-sleep 15s \
    --drive-acknowledge-abuse \
    --stats-one-line 2>&1 | tee -a "$log_file")

# Capture the exit code of rclone
result=${PIPESTATUS[0]}

# 1. SILENT EXIT FOR LOCK FILES
if echo "$output" | grep -q "prior lock file found"; then
    echo "$(date +'%Y/%m/%d %H:%M:%S') Sync skipped: Lock file exists." >>"$log_file"
    exit 0
fi

# A missing baseline (interrupted/failed --resync) cannot fix itself by retrying.
# Notify instead of failing silently every 10 minutes; remind at most every 6 hours.
if echo "$output" | grep -Eiq -e 'must run --resync' \
    -e 'cannot find prior Path1 or Path2' \
    -e 'filters file md5 hash not found'; then
    echo "$(date +'%Y/%m/%d %H:%M:%S') Sync failed: resync required (baseline missing)." >>"$log_file"

    stamp="$HOME/.cache/rclone/resync-needed.stamp"
    mkdir -p "$(dirname "$stamp")"
    now=$(date +%s)
    last=$(cat "$stamp" 2>/dev/null)
    [[ $last =~ ^[0-9]+$ ]] || last=0
    if (( now - last >= 21600 )); then
        notify-send -u critical -t 10000 "Rclone Sync" \
            "Bisync baseline missing. Run rclone_fix.sh (--resync)." >>"$log_file" 2>&1
        printf '%s\n' "$now" >"$stamp"
    fi
    exit 1
fi

# --resilient makes bisync exit 0 even on critical errors, so treat them as failures.
if echo "$output" | grep -q "Bisync critical error"; then
    result=1
fi

# 2. NORMAL SUCCESS LOGIC
if [ $result -eq 0 ]; then
    echo "$(date +'%Y/%m/%d %H:%M:%S') Sync done" >>"$log_file"
    rm -f "$HOME/.cache/rclone/resync-needed.stamp"

    if echo "$output" | grep -Eq "Transferred:[[:space:]]+[1-9]|Deleted:[[:space:]]+[1-9]"; then
        notify-send -u normal -t 10000 "Rclone Sync" "Files were updated." >>"$log_file" 2>&1
    else
        echo "$(date +'%Y/%m/%d %H:%M:%S') No changes detected." >>"$log_file"
    fi
# 3. ACTUAL FAILURE LOGIC
else
    echo "$(date +'%Y/%m/%d %H:%M:%S') Sync failed" >>"$log_file"
    notify-send -u critical -t 10000 "Rclone Sync" "Sync failed! Check logs." >>"$log_file" 2>&1
fi
