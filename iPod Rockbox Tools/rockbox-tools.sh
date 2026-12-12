#!/bin/sh
# iPod Rockbox Tools for Linux and macOS: install the Rockbox bootloader (Rockbox or Apple first) or
# remove it, on an iPod Classic 6G. Runs from the iPod itself or from a folder. See README.txt.
#   sh "/path/to/iPod Rockbox Tools/rockbox-tools.sh"      (on a Mac: double-click "Rockbox Tools.command")
set -u

if [ "${1:-}" != "--from-temp" ]; then
    # The iPod's drive disappears in DFU mode, and sh reads a running script from disk as it goes.
    # So copy the tools to the temp folder and carry on there (exec: this copy never comes back).
    # A fresh private folder (mktemp -d: mode 700): on Linux the binary later runs under sudo, so it
    # must not come from a shared, predictable /tmp path another user could fill first.
    KIT=$(cd "$(dirname "$0")" && pwd)
    T=$(mktemp -d "${TMPDIR:-/tmp}/ipod-rockbox-tools.XXXXXX") || { echo "Could not make a temp folder"; exit 1; }
    cp -R "$KIT/." "$T/" || { echo "Could not copy the tools to $T"; exit 1; }
    cd "$T" || exit 1
    exec sh "$T/rockbox-tools.sh" --from-temp "$KIT"
fi

HERE=$(cd "$(dirname "$0")" && pwd)
SRC=${2:-}
LOG="$HERE/last-run.log"
# Run log. The iPod's drive is gone after DFU, so each run writes to PENDING (home folder: the temp
# copies are private per run) and PENDING goes to the iPod's logs/pc.log at the next run from the iPod.
PENDING="$HOME/.ipod-rockbox-tools-pending.log"
plog() { printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*" >>"$PENDING" 2>/dev/null; }
plog "start on $(hostname 2>/dev/null) ($(uname -s) $(uname -m)), from ${SRC:-?}"
IPOD=""
[ -n "$SRC" ] && [ -d "$SRC/../iPod_Control" ] && IPOD=$(cd "$SRC/.." && pwd)

SUDO=""
case "$(uname -s)" in
    Darwin)
        MK="$HERE/bin/mks5lboot-macos"
        xattr -d com.apple.quarantine "$MK" 2>/dev/null ;;  # downloaded copies are blocked otherwise
    Linux)
        case "$(uname -m)" in
            x86_64|amd64) MK="$HERE/bin/mks5lboot-linux-x86_64" ;;
            aarch64|arm64) MK="$HERE/bin/mks5lboot-linux-arm64" ;;
            *) echo "No mks5lboot for $(uname -m) in this kit."; exit 1 ;;
        esac
        # USB access to the DFU device needs root unless a udev rule allows it
        [ "$(id -u)" -ne 0 ] && command -v sudo >/dev/null && SUDO=sudo ;;
    *) echo "Unsupported system: $(uname -s). Use Rockbox Tools.bat on Windows."; exit 1 ;;
esac
chmod +x "$MK" 2>/dev/null
[ -x "$MK" ] || { echo "Missing $MK"; exit 1; }

ask() { printf '%s' "$1"; read -r REPLY || exit 1; }

echo
echo " iPod Rockbox Tools (iPod Classic 6G)"
echo " ===================================="
if [ -n "$IPOD" ]; then echo " Started from the iPod ($IPOD)."; else echo " Started from this computer."; fi
echo
echo " 1 = Install Rockbox. Rockbox starts by default; hold MENU at power-on, or set hold, for Apple."
echo " 2 = Install Rockbox. Apple starts by default; hold MENU at power-on, or set hold, for Rockbox."
echo " 3 = Remove Rockbox. The iPod always starts the Apple firmware."
echo " Q = Quit, nothing changed."
echo
while :; do
    ask "Choose 1, 2, 3 or Q: "
    case "$REPLY" in
        1) MODE=rockbox; BL="$HERE/bootloaders/rockbox-first.ipod"; break ;;
        2) MODE=apple;   BL="$HERE/bootloaders/apple-first.ipod"; break ;;
        3) MODE=remove;  break ;;
        q|Q) exit 0 ;;
    esac
done

if [ "$MODE" != remove ]; then
    if [ -n "$IPOD" ] && [ ! -f "$IPOD/.rockbox/rockbox.ipod" ]; then
        echo
        echo " Rockbox's files (.rockbox) are not on this iPod. Without them the bootloader shows"
        echo " \"Can't load rockbox.ipod\" when Rockbox is chosen. Copy Rockbox 4.0 onto the iPod first"
        echo " (unzip rockbox-ipod6g-4.0.zip onto the iPod's drive), or carry on anyway."
        ask "Carry on anyway? y/N: "
        case "$REPLY" in y|Y) ;; *) exit 0 ;; esac
    elif [ -z "$IPOD" ]; then
        echo
        echo " Make sure Rockbox 4.0 (the .rockbox folder) is on the iPod's drive."
    fi
fi

plog "chose $MODE"
if [ -n "$IPOD" ]; then
    mkdir -p "$IPOD/iPod Rockbox Tools/logs" 2>/dev/null
    cat "$PENDING" >>"$IPOD/iPod Rockbox Tools/logs/pc.log" 2>/dev/null && : >"$PENDING"
fi

if [ -n "$SUDO" ]; then
    echo
    echo " USB access to DFU mode needs administrator rights; sudo may ask for your password."
    $SUDO -v || exit 1
fi

if [ -n "$IPOD" ]; then
    echo
    echo " Unmounting the iPod drive $IPOD ..."
    if [ "$(uname -s)" = Darwin ]; then
        diskutil unmount "$IPOD" >/dev/null 2>&1
    else
        sync
        # only ever the iPod's own mount (never a parent file system the folder happens to sit on)
        if [ "$(findmnt -n -o TARGET --target "$IPOD" 2>/dev/null)" = "$IPOD" ]; then
            DEV=$(findmnt -n -o SOURCE --target "$IPOD")
            udisksctl unmount -b "$DEV" >/dev/null 2>&1 || umount "$IPOD" 2>/dev/null
        fi
    fi
fi

echo
echo " NOW, ON THE iPOD:"
echo "  1. If the iPod still shows as a drive, eject it. Keep the cable in."
echo "  2. Hold SELECT + MENU about 12 seconds, until the screen stays black (DFU mode)."
echo " DFU mode is in the iPod's chip: a failed attempt leaves the iPod unchanged."
echo
echo " Waiting for DFU (up to 5 minutes) ..."
n=0
until $SUDO "$MK" --dfuscan 2>&1 | grep -q "DFU device state"; do
    n=$((n + 1))
    if [ "$n" -ge 150 ]; then
        echo
        echo " No iPod in DFU mode within 5 minutes. Nothing changed. Run this again to retry."
        plog "$MODE: no DFU device within 5 minutes, nothing sent"
        exit 1
    fi
    sleep 2
done

echo " DFU found. Sending ..."
if [ "$MODE" = remove ]; then
    $SUDO "$MK" --bl-uninst ipod6g >"$LOG" 2>&1
else
    $SUDO "$MK" --bl-inst "$BL" >"$LOG" 2>&1
fi
RC=$?
if [ "$RC" -ne 0 ] || ! grep -q "sent successfully" "$LOG"; then
    echo
    echo " FAILED, nothing changed. mks5lboot said:"
    cat "$LOG"
    plog "$MODE: FAILED (exit $RC)"; cat "$LOG" >>"$PENDING" 2>/dev/null
    exit 1
fi

plog "$MODE: sent OK"; cat "$LOG" >>"$PENDING" 2>/dev/null
echo
echo " Sent. LISTEN: a double beep = done (then the iPod restarts by itself)."
echo " A single low tone = refused, nothing changed."
echo
case "$MODE" in
    rockbox) echo " The iPod now starts Rockbox. Hold MENU at power-on, or set hold, for the Apple firmware." ;;
    apple)   echo " The iPod now starts the Apple firmware. Hold MENU at power-on, or set hold, for Rockbox."
             echo " To try it: hold MENU + SELECT until the screen goes off, let go, then hold MENU alone." ;;
    remove)  echo " Rockbox's bootloader is gone; the iPod starts the Apple firmware every time."
             echo " Rockbox's files (.rockbox) are still on the iPod and harmless; delete them if you like." ;;
esac
echo " Do NOT update the Apple firmware to 2.0.4 in iTunes."
