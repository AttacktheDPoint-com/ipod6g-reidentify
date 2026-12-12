INSTALL ROCKBOX (iPod Classic 6G on Apple firmware 2.0.2)
=========================================================

Use this when your iPod starts straight into the Apple firmware and you want Rockbox:
for example after an iTunes restore, which always removes the Rockbox bootloader.
The installer on the Rockbox website refuses firmware 2.0.2; this one works with it.

You need: Windows, Python 3, iTunes installed (for its DFU driver), a USB cable.

1. Double-click "Install Rockbox.bat".
2. Choose which firmware starts when you switch the iPod on:
     1 = Rockbox      (hold MENU while switching on, or set the hold switch, for Apple)
     2 = Apple        (hold MENU while switching on, or set the hold switch, for Rockbox)
3. Follow the boxes on screen. The tool:
     - copies Rockbox 4.0 onto the iPod (it must show up as a drive: in iTunes tick
       "Enable disk use", or use disk mode),
     - puts the iPod's original identity file back in "ORIGINAL SYSCFG - DO NOT DELETE"
       if this PC has a backup of it,
     - asks you to put the iPod in DFU mode (hold SELECT + MENU about 12 seconds until
       the screen stays black) and installs the bootloader,
     - checks that Rockbox starts.

DFU mode is built into the iPod's chip: a failed install leaves the iPod unchanged.
To change the start-up choice later, run this again. To take Rockbox off: "Remove Rockbox".

Do NOT update the Apple firmware to 2.0.4 in iTunes.
