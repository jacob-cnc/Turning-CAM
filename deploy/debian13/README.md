# Turning-CAM offline preview · Debian 13 amd64

Use a normal graphical login with X11 or XWayland. The installer needs a desktop display. It never starts LinuxCNC, loads an INI, connects to HAL or updates the tool table. Generated NGC can command motion. Verify start positions, offsets, work coordinates and spindle behavior before use. Programs end with M5 and M2. Threading, tapping and custom blocks remain simulation only.

## Before copying to a disconnected PC

On the Debian PC, provide these Debian packages from the installation media, a local mirror or apt. This is the only step that may require administrator rights or network access. Review any proposed changes before accepting.

```sh
sudo apt install --no-install-recommends python3.13-venv ca-certificates libgl1 libegl1 libxkbcommon0 libdbus-1-3 libfontconfig1 libglib2.0-0t64 libatomic1 fonts-dejavu-core libx11-6 libx11-xcb1 libxkbcommon-x11-0 libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1 libxcb-randr0 libxcb-shape0 libxcb-render-util0 libxcb-sync1 libxcb-xfixes0 libxcb-shm0 libxcb-image0 libxcb-util1
```

## Install the supplied kit

Check the archive against the supplied SHA256 file before extracting it. Open a terminal in the extracted folder and run the following as the desktop user.

```sh
sh install.sh
```

The kit contains the CAM wheel, PySide6 Essentials, Shiboken, OCP and its proxy. The installer verifies package hashes, uses no index and checks the installed CAM source against the wheel. A journal window should appear briefly for generation, G-code replay and playback rendering. An existing release remains selected if any check fails. The desktop entry is **Turning-CAM (offline)** in Applications.

## Launch or troubleshoot

```sh
"$HOME/.local/share/turning-cam/current/launch"
"$HOME/.local/share/turning-cam/current/launch" --check-display
```

A controller button can start the first command as a **separate process**, optionally passing a project JSON path as one argument. Use the absolute path for launchers without shell expansion. Do not import CAM into the controller, activate its environment in a controller shell or install these wheels in the system or controller environment. The launcher discards inherited Python, Qt plugin and library overrides for its child only. It uses xcb, including under XWayland. A Wayland-only session without DISPLAY is outside this build.

Check `~/.local/share/turning-cam/current/check.json` for the installed interpreter, Qt plugin location, release digest and offline replay. To open the previous release use its printed absolute directory followed by `/launch`. Keep the old directory until satisfied. Each installation creates a new directory. Jobs are stored separately wherever you save them.

This is a preview for offline programming. A successful display check verifies the application, not controller or physical machine behavior.
