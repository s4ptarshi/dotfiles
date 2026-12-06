# Expose Homebrew (Linux) to the Plasma session.
#
# /etc/profile.d/brew.sh intentionally strips PATH from `brew shellenv`, so
# Plasma/KRunner inherit a PATH without /home/linuxbrew/.linuxbrew/bin. Adding
# it here makes brew-installed commands resolvable by app launchers, desktop
# entries (TryExec=) and KDE command shortcuts.
export HOMEBREW_PREFIX="/home/linuxbrew/.linuxbrew"
export PATH="$HOMEBREW_PREFIX/bin:$HOMEBREW_PREFIX/sbin:$PATH"

# ~/.bashrc may already export this for the session; avoid duplicates.
if [[ ":$XDG_DATA_DIRS:" != *":$HOMEBREW_PREFIX/share:"* ]]; then
  export XDG_DATA_DIRS="$HOMEBREW_PREFIX/share:${XDG_DATA_DIRS:-/usr/local/share:/usr/share}"
fi
