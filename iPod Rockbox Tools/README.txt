iPOD ROCKBOX TOOLS (iPod Classic 6G, Apple firmware 2.0.2)
==========================================================

Install the Rockbox bootloader, choose which firmware starts by default, or remove Rockbox.
Works on Windows, Linux and macOS, and runs straight from the iPod: keep this folder on the
iPod and it is always with it. The installer on the Rockbox website refuses firmware 2.0.2;
this one works with it.

HOW TO RUN
  Windows : double-click "Rockbox Tools.bat".  Needs iTunes installed (its driver talks to DFU mode).
  macOS   : double-click "Rockbox Tools.command" (macOS 12 or newer). If macOS refuses to open it:
            right-click > Open, or in Terminal:  sh "/Volumes/<iPod>/iPod Rockbox Tools/rockbox-tools.sh"
  Linux   : in a terminal:  sh "/media/<you>/<iPod>/iPod Rockbox Tools/rockbox-tools.sh"
            (x86-64 and 64-bit ARM such as a Raspberry Pi; sudo may ask for your password,
            because USB access to DFU mode needs administrator rights).

The tool first copies itself to your computer's temporary folder and runs from there, because
the iPod's drive disappears while the iPod is in DFU mode.

THE CHOICES
  1 = Install Rockbox, Rockbox starts by default.
      Hold MENU while switching on, or set the hold switch, to start the Apple firmware.
  2 = Install Rockbox, Apple firmware starts by default.
      Hold MENU while switching on, or set the hold switch, to start Rockbox.
      For re-identified iPods (firmware 2.0.2). On an iPod that is NOT re-identified and has a
      disk over 128 GiB, a normal power-on stops at "OF does not support LBA48"; use choice 1 there.
  3 = Remove Rockbox. The iPod always starts the Apple firmware.
  Run it again any time to change your choice.

WHAT HAPPENS
  - The tool ejects the iPod's drive and asks you to put the iPod in DFU mode:
    hold SELECT + MENU about 12 seconds, until the screen stays black.
  - It sends the bootloader (or the remover). Listen: a double beep = done, then the iPod
    restarts by itself. A single low tone = refused, nothing changed.
  - DFU mode is built into the iPod's chip: a failed attempt leaves the iPod unchanged.

GOOD TO KNOW
  - Rockbox's own files are the .rockbox folder on the iPod. Installing the bootloader needs
    them there (when started from the iPod, the tool warns if they are missing). Removing Rockbox leaves them; they are harmless.
  - An iTunes RESTORE erases the iPod's disk, including this folder, and removes the bootloader.
    Keep a copy of this folder on your computer for that case.
  - Do NOT update the Apple firmware to 2.0.4 in iTunes. Stay on 2.0.2.
  - Keep the folder "ORIGINAL SYSCFG - DO NOT DELETE" on the iPod (and a copy elsewhere).

LOGS (in the logs folder next to this README, on the iPod)
  pc.log   : every run of this tool that gets past the menu: when, which computer, your choice, and mks5lboot's output.
             The iPod's drive is gone during DFU, so a run's result is added at the NEXT run
             started from the iPod (until then it waits on the computer).
  boot.log : written by the Apple-first bootloader (choice 2) each time it starts Rockbox: time,
             buttons and hold switch it saw, and why it chose Rockbox, plus any loading error.
             Normal Apple starts are not logged (that would slow every boot).
             If Rockbox starts show *PANIC* (a disk write error while logging): switch on with no
             button to start Apple, put the iPod in disk mode and delete logs\boot.log.

WHAT'S IN HERE
  bin/mks5lboot.exe, mks5lboot-macos, mks5lboot-linux-x86_64, mks5lboot-linux-arm64
      Rockbox's mks5lboot (commit 3f9b8fc) with its dual-boot installer rebuilt so it accepts
      firmware 2.0.2. Every build makes byte-identical DFU images.
  bootloaders/rockbox-first.ipod   official Rockbox iPod 6G bootloader
  bootloaders/apple-first.ipod     Rockbox 3f9b8fc bootloader with the start-up choice inverted
  SHA256SUMS.txt: checksums (sha256sum -c SHA256SUMS.txt, run in this folder). COPYING.txt: licence and source.
