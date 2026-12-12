"""Make the Rockbox iPod 6G bootloader start the Apple firmware by default.

Usage: python3 apply_applefirst.py <rockbox-root>

Stock: Rockbox starts; MENU (at power-on) or the hold switch starts the Apple firmware.
Patched ("Apple first"): the Apple firmware starts; MENU or the hold switch starts Rockbox.
SELECT+LEFT (diagnostics) and SELECT+PLAY (disk mode) are unchanged.

Safety kept from stock: the Apple firmware is started early (before the disk spins up) only
when the iPod's HwVr says that firmware handles large disks (LBA48, HwVr >= 0x130200: the
7th-gen identity used with firmware 2.0.2). Otherwise the decision waits for the disk and
goes through stock's own LBA48 guard, exactly as the stock hold-switch path does.

Edits bootloader/ipod-s5l87xx.c only, under #ifdef BOOT_OF_FIRST, and defines BOOT_OF_FIRST
at the top of that file. All anchors are validated before anything is written.
"""
import sys
from pathlib import Path

MARK = "#define BOOT_OF_FIRST 1"

INC_ANCHOR = '#include "norboot-target.h"\n'
INC_ADD = INC_ANCHOR + '''
/* Apple firmware first (rockbox-patches/apply_applefirst.py): MENU or hold -> Rockbox */
''' + MARK + '''
#ifdef BOOT_OF_FIRST
static bool of_first_late; /* Apple chosen, but its LBA48 support is decided after HDD spin-up */

/* True when the iPod's HwVr says its Apple firmware handles LBA48 (stock's own test). */
static bool of_first_lba48(void)
{
    struct SysCfg syscfg;
    if (syscfg_read(&syscfg) != -1) {
        size_t n = MIN(syscfg.header.num_entries, SYSCFG_MAX_ENTRIES);
        for (size_t i = 0; i < n; i++) {
            const uint32_t *d = (const uint32_t *)syscfg.entries[i].data;
            if (syscfg.entries[i].tag == SYSCFG_TAG_HWVR)
                return d[1] >= 0x130200;
        }
    }
    return false;
}
#endif
'''

EARLY_ANCHOR = '''        /* Enter OF, diagmode and diskmode using ONB */
        if ((btn == BUTTON_MENU)
                || (btn == (BUTTON_SELECT|BUTTON_LEFT))
                || (btn == (BUTTON_SELECT|BUTTON_PLAY))) {
            rc = kernel_launch_onb();
        }
'''
EARLY_NEW = '''#ifdef BOOT_OF_FIRST
        /* Diagmode and diskmode using ONB, as stock */
        if ((btn == (BUTTON_SELECT|BUTTON_LEFT))
                || (btn == (BUTTON_SELECT|BUTTON_PLAY))) {
            rc = kernel_launch_onb();
        }
        /* Apple firmware by default; MENU or the hold switch picks Rockbox */
        else if (!(btn & BUTTON_MENU) && !pmu_holdswitch_locked()) {
            if (of_first_lba48())
                rc = kernel_launch_onb();
            else
                of_first_late = true; /* stock LBA48 guard after HDD spin-up */
        }
#else
''' + EARLY_ANCHOR + '''#endif
'''

LATE_ANCHOR = '''        /* We wait until HDD spins up to check for hold button */
        if (button_hold()) {
'''
LATE_NEW = '''        /* We wait until HDD spins up to check for hold button */
#ifdef BOOT_OF_FIRST
        if (of_first_late) {  /* hold means Rockbox here; Apple was chosen early */
#else
        if (button_hold()) {
#endif
'''


def fail(msg):
    sys.exit(f"apply_applefirst: {msg}; nothing written")


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main_c = Path(sys.argv[1]) / "bootloader" / "ipod-s5l87xx.c"
    t = main_c.read_text()
    if MARK in t:
        fail("already applied")
    for name, anchor in (("include", INC_ANCHOR), ("early button check", EARLY_ANCHOR),
                         ("hold check", LATE_ANCHOR)):
        if t.count(anchor) != 1:
            fail(f"{name} anchor found {t.count(anchor)} times (expected 1; Rockbox commit 3f9b8fc)")
    if "SYSCFG_TAG_HWVR" not in t:
        fail("SYSCFG_TAG_HWVR not used in this checkout (the stock LBA48 guard is missing)")
    t = t.replace(INC_ANCHOR, INC_ADD).replace(EARLY_ANCHOR, EARLY_NEW).replace(LATE_ANCHOR, LATE_NEW)
    main_c.write_text(t)
    print(f"patched {main_c} (Apple firmware first)")


if __name__ == "__main__":
    main()
