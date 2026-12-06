#!/usr/bin/env bash
# rclone_fix.sh -- rebuild the bisync baseline with a full resync.
# Used for the first run and whenever bisync says "must run --resync".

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
resync_stamp="$HOME/.cache/rclone/resync-needed.stamp"

# Never start while another bisync (e.g. the timer's normal sync) is running.
if pgrep -f '[r]clone bisync' >/dev/null 2>&1; then
    echo "$(date +'%Y/%m/%d %H:%M:%S') Resync skipped: another bisync is already running." >>"$log_file"
    exit 0
fi

echo "$(date +'%Y/%m/%d %H:%M:%S') Sync started" >>"$log_file"

# --drive-acknowledge-abuse lets resync read files Google flags as malware/spam.
# The retry flags keep a brief network/DNS drop from aborting a multi-hour resync.
if rclone bisync "$remote_dir" "$local_dir" \
    --filters-file "$filter_file" \
    --resync \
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
    --fix-case \
    --check-access \
    --max-lock 2m \
    --retries 10 \
    --low-level-retries 20 \
    --retries-sleep 15s \
    --drive-acknowledge-abuse \
    --stats-one-line \
    --verbose >>"$log_file" 2>&1; then
    echo "$(date +'%Y/%m/%d %H:%M:%S') Sync done" >>"$log_file"
    rm -f "$resync_stamp"
else
    echo "$(date +'%Y/%m/%d %H:%M:%S') Sync failed" >>"$log_file"
    notify-send -u critical -t 10000 "Rclone Sync" "Resync failed! Check logs." >>"$log_file" 2>&1
    exit 1
fi
