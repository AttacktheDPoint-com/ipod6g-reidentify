"""Copy "iPod Rockbox Tools" (install/switch/remove the Rockbox bootloader; Windows, macOS, Linux)
onto the iPod's drive, so the tools travel with the iPod.

  python tools\\rockbox_kit.py G:\\
"""
import os
import sys
from pathlib import Path

PROJ = Path(__file__).resolve().parent.parent
KIT = PROJ / "iPod Rockbox Tools"
SKIP_NAMES = ("last-run.log",)  # only ever exists in the temp copy


def kit_files(kit: Path = KIT):
    return sorted(p for p in kit.rglob("*") if p.is_file() and p.name not in SKIP_NAMES)


def copy_kit(drive: Path, kit: Path = KIT, log=print) -> Path:
    """Copy the kit to drive/<kit name>/, verifying every file. Only the kit's own files are written
    (they are regenerable copies of this repo's); anything else in that folder is left alone."""
    dest = drive / kit.name
    files = kit_files(kit)
    if not files:
        raise FileNotFoundError(f"no kit files in {kit}")
    for src in files:
        out = dest / src.relative_to(kit)
        data = src.read_bytes()
        if out.is_file() and out.read_bytes() == data:
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_name(out.name + ".partial")
        tmp.write_bytes(data)
        if tmp.read_bytes() != data:
            raise OSError(f"verify failed: {tmp}")
        os.replace(tmp, out)  # a half-written file never takes the real name
    (dest / "logs").mkdir(exist_ok=True)  # boot.log (Apple-first bootloader) and pc.log land here
    log(f"'{kit.name}' ({len(files)} files) -> {dest}")
    return dest


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    d = sys.argv[1]
    copy_kit(Path(d + "\\" if len(d) == 2 and d[1] == ":" else d))  # 'G:' alone means G's current dir
