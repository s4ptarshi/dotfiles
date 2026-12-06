# kde_kiri

Kiri (niri-style scrolling tiling for KWin) configured to feel like
[`dms_hypr`](../dms_hypr) on Bazzite KDE.

## Install

1. Install Kiri from its release tarball on the **Bazzite host** (not inside the
   Arch distrobox). On this atomic host the installer builds the effects in its
   own `kiri-build` Distrobox container:

   ```bash
   cd ~/.cache/kiri-install/kiri_1_3
   ./install.sh --yes --updates
   ```

   `--updates` keeps the daily release check and the post-KWin-update effect
   rebuild on; `kiri-update disable` turns them off later.

2. Stow this package and apply the profile:

   ```bash
   stow kde_kiri
   kiri-profile apply
   ```

   If `stow` aborts because of the absolute `python3.12` link in `~/.local/bin`
   (from the `scripts` package), scope the ignore to this package:
   `stow --ignore='python3\.12' kde_kiri`.

3. Log out and back in once. That login reloads KWin's effects and KGlobalAccel
   (the installer also needs one new login for `~/.config/environment.d`).

4. Run the installer once more after that login:

   ```bash
   cd ~/.cache/kiri-install/kiri_1_3
   ./install.sh --yes --updates
   ```

   KWin only finds the compiled `kcm_kiri` module after the login, so this
   second pass points Kiri's settings page (the one with the reset buttons) at
   it. Without it System Settings falls back to KWin's generic scripted-effect
   page.

## What it changes

`kiri-profile` edits only the entries it owns:

- **`[kiri]`** in `~/.config/kglobalshortcutsrc`: the DMS key chords.
- **`[kwin]` / `[plasmashell]`** in the same file: the conflicting Plasma
  bindings are set to `none` so both actions do not fire at once. The sweep
  compares against every chord Kiri holds, so it also catches KWin's
  `Switch to Desktop N` entries as desktops appear, and application shortcuts.
- **`[Script-kiri]`** in `~/.config/kwinrc`: gaps, borders, rounding, column
  width, and single-column maximize, mirroring `dms_hypr/.config/hypr/dms/layout.lua`.

Every run backs up `kglobalshortcutsrc` and `kwinrc` to
`~/.local/state/kde-kiri/` first.

## Keybinds

| Chord | Kiri action |
|---|---|
| `Meta+H` / `Meta+L` | focus column left / right |
| `Meta+J` / `Meta+K` | focus window down / up |
| `Meta+Shift+H` / `Meta+Shift+L` | move column left / right |
| `Meta+Shift+J` / `Meta+Shift+K` | move window down / up |
| `Meta+Ctrl+H` / `Meta+Ctrl+L` | pan the view, keep focus |
| `Meta+R` / `Meta+Shift+R` | next / previous width preset |
| `Meta+=` / `Meta+-` | grow / shrink the column |
| `Meta+C` | bring the focused column into view |
| `Meta+Ctrl+W` | expand column to available space |
| `Meta+Ctrl+F` | toggle full-width column |
| `Meta+[` / `Meta+]` | consume or expel window |
| `Meta+F` | fullscreen |
| `Meta+T` | toggle floating |
| `Meta+Q`, `Alt+F4`, `F4` | close window |
| `Meta+1…0`, `Meta+Shift+1…0` | go to / send window to desktop 1–10 |
| `F1` / `F2` | focus left / right monitor |
| `Meta+Shift+Arrows` | move window to that monitor |
| `Meta+Tab` | Kiri overview |
| `Meta+/` | Kiri shortcut overlay |
| `Meta+Shift+W` | Kiri settings (extra, free chord) |
| `Meta+W` | toggle tabbed column (extra) |
| `Meta+Shift+E` | maximize window to edges (extra) |
| `Meta+Shift+O` | switch focus between floating and tiled (extra) |

Application launchers, screenshots, clipboard, lock, audio, media, and
brightness stay on Plasma's shortcuts, which already match the DMS chords.

## Deliberate differences from DMS

- Kiri centers the focused column on `Meta+C`; Hyprland fits it into view.
- `Meta+I` (scroll inhibit), `Meta+Ctrl+W` fit-all, and `Meta+Alt+P` promote have
  no direct Kiri action. `Meta+Ctrl+W` is used for column expand instead.
- Kiri's own extras stay bound where DMS has no equivalent: tabbed columns
  (`Meta+W`), settings (`Meta+Shift+W`), maximize-to-edges (`Meta+Shift+E`), and
  the floating/tiled focus switch (`Meta+Shift+O`). The last one moved off `Meta+Shift+V` so your System Settings
  shortcut keeps that chord.
- `Meta+/` goes to Kiri's shortcut overlay instead of the old Kitty cheatsheet
  launcher. That launcher is still on `Meta+Alt+Return` and `Meta+Alt+T`.
- `Meta+Ctrl+Arrow` keeps Kiri's move-column-to-monitor. DMS uses those for
  `hyprsplit` workspace swaps, which Kiri's shared desktop list cannot express.
- Kiri manages a separate column strip per monitor; desktops are still shared.

## Optional: Better Blur DX

Kiri's rounded corners pair with [Better Blur DX](https://github.com/xarblu/kwin-effects-better-blur-dx)
v2.6.0, the first release with Plasma 6.8 support. It replaces KWin's stock
blur (the two must not run together) and has to be built for the exact KWin in
use. Build it in `kiri-build`, whose `kwin-devel 6.8.4` matches the host:

```bash
mkdir -p ~/.cache/better-blur-dx
curl -fL -o ~/.cache/better-blur-dx/v2.6.0.tar.gz \
  https://github.com/xarblu/kwin-effects-better-blur-dx/archive/refs/tags/v2.6.0.tar.gz
tar -xzf ~/.cache/better-blur-dx/v2.6.0.tar.gz \
  -C ~/.cache/better-blur-dx --strip-components=1 --one-top-level=src

distrobox enter kiri-build -- bash -lc '
  sudo dnf install -y kf6-ki18n-devel
  cd ~/.cache/better-blur-dx/src
  rm -rf build stage
  cmake -B build -S . -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX=/usr -DBBDX_X11=OFF
  cmake --build build -j"$(nproc)"
  DESTDIR="$PWD/stage" cmake --install build
'

install -Dm755 ~/.cache/better-blur-dx/src/stage/usr/lib64/qt6/plugins/kwin/effects/plugins/better_blur_dx.so \
  ~/.local/lib/qt6/plugins/kwin/effects/plugins/better_blur_dx.so
install -Dm755 ~/.cache/better-blur-dx/src/stage/usr/lib64/qt6/plugins/kwin/effects/configs/kwin_better_blur_dx_config.so \
  ~/.local/lib/qt6/plugins/kwin/effects/configs/kwin_better_blur_dx_config.so

kwriteconfig6 --file kwinrc --group Plugins --key blurEnabled false
kwriteconfig6 --file kwinrc --group Plugins --key better_blur_dxEnabled true
kwriteconfig6 --file kwinrc --group Effect-better-blur-dx --key CornerRadius 20
qdbus-qt6 org.kde.KWin /Effects org.kde.kwin.Effects.unloadEffect blur
qdbus-qt6 org.kde.KWin /Effects org.kde.kwin.Effects.loadEffect better_blur_dx
qdbus-qt6 org.kde.KWin /KWin org.kde.KWin.reconfigure
```

`CornerRadius=20` matches `cornerRadius` in `[Script-kiri]`. Rebuild inside
`kiri-build` whenever `kwin-devel` moves (for example after a Bazzite update);
the effect only works for the KWin version it was built for.

## Revert

```bash
kiri-profile restore          # newest automatic backup
kiri-profile restore ~/.local/state/kde-kiri/pre-kiri-<timestamp>
kiri-mode plasma              # leave Kiri mode (does not undo the shortcut edits)
```

The `pre-kiri-*` backups taken before the Kiri install hold the untouched
pre-migration files. The `pre-bbdx-*` backups hold `kwinrc` from before Better
Blur DX; to remove it instead, delete the two `*better_blur_dx*.so` files, set
`better_blur_dxEnabled=false` and `blurEnabled=true`, then reconfigure KWin.
