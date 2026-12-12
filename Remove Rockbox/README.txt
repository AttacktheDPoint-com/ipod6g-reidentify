REMOVE ROCKBOX (iPod Classic 6G)
================================

Use this if you don't want Rockbox: afterwards the iPod always starts the Apple firmware.
No need to go through the Rockbox website or restore in iTunes.

You need: Windows, Python 3, iTunes installed (for its DFU driver), a USB cable.

1. Double-click "Remove Rockbox.bat" and confirm.
2. Put the iPod in DFU mode when asked: hold SELECT + MENU about 12 seconds until the
   screen stays black. The tool removes the Rockbox bootloader; the iPod restarts into
   the Apple firmware.
3. Optional: let it rename Rockbox's files on the iPod (.rockbox) out of the way. They are
   renamed, not deleted, and are harmless if left.

Not touched: your music, firmware 2.0.2, the iPod's identity, and the folder
"ORIGINAL SYSCFG - DO NOT DELETE" (keep that folder).

DFU mode is built into the iPod's chip: a failed attempt leaves the iPod unchanged.
To get Rockbox back: "Install Rockbox".
