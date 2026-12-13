"""Make the Rockbox iPod 6G bootloader start the Apple firmware by default.

Usage: python3 apply_applefirst.py <rockbox-root>

Stock: Rockbox starts; MENU (at power-on) or the hold switch starts the Apple firmware.
Patched ("Apple first"): the Apple firmware starts; MENU or the hold switch starts Rockbox.
SELECT+LEFT (diagnostics) and SELECT+PLAY (disk mode) are unchanged.

Boot log: when the disk is mounted (Rockbox path) one line is appended to
"/iPod Rockbox Tools/logs/boot.log" (else "/.rockbox/boot.log"): RTC time, buttons and hold
switch seen at the decision, HwVr if read, and why Rockbox was chosen; a second line if
rockbox.ipod fails to load. Capped at 64 KiB (then restarted). The fast Apple path starts the
Apple firmware before the disk spins up, so it is not logged (logging it would slow every boot).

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
static int of_first_btn = -1, of_first_hold = -1; /* as read at the 0.4 s decision; -1 = not read */
static long of_first_hwvr = -1;                    /* HwVr word if read, else -1 */

#include "rtc.h"
#define OF_FIRST_LOG_MAX (64 * 1024)
/* Append one line to the boot log (needs a mounted disk). A missing folder is skipped, but like any
 * Rockbox file write, a disk write error or a damaged FAT panics (screen shows *PANIC*); Rockbox itself
 * would hit the same disk moments later. Recovery: start Apple (no button) and delete logs/boot.log. */
static void of_first_log(const char *msg)
{
    static const char * const paths[] = { "/iPod Rockbox Tools/logs/boot.log", "/.rockbox/boot.log" };
    for (unsigned i = 0; i < sizeof paths / sizeof paths[0]; i++) {
        int fd = open(paths[i], O_WRONLY | O_CREAT, 0666);
        if (fd < 0)
            continue; /* folder missing: try the next place */
        if (lseek(fd, 0, SEEK_END) > OF_FIRST_LOG_MAX) {
            close(fd);
            fd = open(paths[i], O_WRONLY | O_CREAT | O_TRUNC, 0666);
            if (fd < 0)
                return;
        }
        struct tm tm;
        rtc_read_datetime(&tm);
        fdprintf(fd, "%04d-%02d-%02d %02d:%02d:%02d %s\\n", tm.tm_year + 1900, tm.tm_mon + 1,
                 tm.tm_mday, tm.tm_hour, tm.tm_min, tm.tm_sec, msg);
        close(fd);
        return;
    }
}

static void of_first_log_decision(void)
{
    char msg[160];
    const char *why = of_first_btn < 0 ? "no button read (resumed from hibernation?)"
                    : (of_first_btn & BUTTON_MENU) ? "MENU held"
                    : of_first_hold > 0 ? "hold switch on"
                    : "Apple not started (late LBA48 path or Apple launch returned)";
    snprintf(msg, sizeof msg, "bootloader " "%s" " Rockbox chosen: %s (buttons=0x%02x hold=%d hwvr=%lx)",
             rbversion, why, of_first_btn < 0 ? 0 : of_first_btn, of_first_hold,
             of_first_hwvr < 0 ? 0UL : (unsigned long)of_first_hwvr);
    of_first_log(msg);
}

/* True when the iPod's HwVr says its Apple firmware handles LBA48 (stock's own test). */
static bool of_first_lba48(void)
{
    struct SysCfg syscfg;
    if (syscfg_read(&syscfg) != -1) {
        size_t n = MIN(syscfg.header.num_entries, SYSCFG_MAX_ENTRIES);
        for (size_t i = 0; i < n; i++) {
            const uint32_t *d = (const uint32_t *)syscfg.entries[i].data;
            if (syscfg.entries[i].tag == SYSCFG_TAG_HWVR) {
                of_first_hwvr = d[1];
                return d[1] >= 0x130200;
            }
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
        of_first_btn = btn;
        of_first_hold = pmu_holdswitch_locked();
        /* Diagmode and diskmode using ONB, as stock */
        if ((btn == (BUTTON_SELECT|BUTTON_LEFT))
                || (btn == (BUTTON_SELECT|BUTTON_PLAY))) {
            rc = kernel_launch_onb();
        }
        /* Apple firmware by default; MENU or the hold switch picks Rockbox */
        else if (!(btn & BUTTON_MENU) && !of_first_hold) {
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

LOG_ANCHOR = '''    printf("Loading Rockbox...");
'''
LOG_NEW = '''#ifdef BOOT_OF_FIRST
    of_first_log_decision();
#endif
''' + LOG_ANCHOR

LOADERR_ANCHOR = '''        printf("Error!");
        printf("Can't load " BOOTFILE ": ");
'''
LOADERR_NEW = '''#ifdef BOOT_OF_FIRST
        {
            char m[96];
            snprintf(m, sizeof m, "ERROR: can't load " BOOTFILE ": %s", loader_strerror(rc));
            of_first_log(m);
        }
#endif
''' + LOADERR_ANCHOR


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
                         ("hold check", LATE_ANCHOR), ("Loading Rockbox", LOG_ANCHOR),
                         ("load error", LOADERR_ANCHOR)):
        if t.count(anchor) != 1:
            fail(f"{name} anchor found {t.count(anchor)} times (expected 1; Rockbox commit 3f9b8fc)")
    if "SYSCFG_TAG_HWVR" not in t:
        fail("SYSCFG_TAG_HWVR not used in this checkout (the stock LBA48 guard is missing)")
    t = t.replace(INC_ANCHOR, INC_ADD).replace(EARLY_ANCHOR, EARLY_NEW).replace(LATE_ANCHOR, LATE_NEW)
    t = t.replace(LOG_ANCHOR, LOG_NEW).replace(LOADERR_ANCHOR, LOADERR_NEW)
    main_c.write_text(t)
    print(f"patched {main_c} (Apple firmware first)")


if __name__ == "__main__":
    main()
