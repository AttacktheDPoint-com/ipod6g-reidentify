"""Copy every new identity backup to extra places on this PC, including cloud-synced folders.

originals/ in the repo is the primary copy. These mirrors exist so one deleted folder,
re-cloned repo or overwritten iPod disk can't lose a unit's only original SysCFG/NOR.

Locations (each as <folder>/ipod6g-backups, created if its parent exists):
  Documents; Dropbox (found via %LOCALAPPDATA%/Dropbox/info.json); OneDrive (%OneDrive%);
  plus one extra folder per line in mirrors.txt at the project root (untracked, optional).
IPOD6G_MIRRORS (os.pathsep-separated full paths) replaces all of these if set.
A mirror failure only warns: the primary backup has already been written and verified.
"""
import hashlib
import json
import os
import shutil
from pathlib import Path

LEAF = "ipod6g-backups"
MIRRORS_TXT = Path(__file__).resolve().parent.parent / "mirrors.txt"


def _dropbox_roots() -> list:
    info = Path(os.environ.get("LOCALAPPDATA", "")) / "Dropbox" / "info.json"
    try:
        return [Path(v["path"]) for v in json.loads(info.read_text(encoding="utf-8")).values() if "path" in v]
    except (OSError, ValueError, TypeError, AttributeError):
        return [Path.home() / "Dropbox"]


def defaults() -> list:
    roots = [Path.home() / "Documents", *_dropbox_roots()]
    if os.environ.get("OneDrive"):
        roots.append(Path(os.environ["OneDrive"]))
    out = [r / LEAF for r in roots]
    try:
        out += [Path(ln.strip()) for ln in MIRRORS_TXT.read_text(encoding="utf-8").splitlines()
                if ln.strip() and not ln.lstrip().startswith("#")]
    except OSError:
        pass
    return out


def locations():
    env = os.environ.get("IPOD6G_MIRRORS")
    cands = [Path(p) for p in env.split(os.pathsep) if p] if env is not None else defaults()
    seen, out = set(), []
    for p in cands:
        k = str(p).lower()
        if k not in seen and p.parent.is_dir():
            seen.add(k); out.append(p)
    return out


def _append_sum(d: Path, path: Path):
    h = hashlib.sha256(path.read_bytes()).hexdigest()
    with open(d / "SHA256SUMS.txt", "a", encoding="ascii") as f:
        f.write(f"{h}  {path.name}\n")


def mirror(path: Path, log=print) -> list:
    """Copy `path` to every mirror; never overwrite. Returns the verified copies."""
    try:
        return _mirror(path, log)
    except Exception as e:  # contract: never abort the caller (verify() runs this after a NOR write)
        log(f"WARNING: backup mirroring failed ({e}); {path.name} is only in originals/")
        return []


def _mirror(path: Path, log) -> list:
    data = path.read_bytes()
    done = []
    for d in locations():
        try:
            d.mkdir(exist_ok=True)
            dst = d / path.name
            if dst.exists():
                if dst.read_bytes() == data:
                    done.append(dst)
                else:
                    log(f"WARNING: backup mirror {dst} exists with different content; left alone")
                continue
            shutil.copy2(path, dst)
            if dst.read_bytes() != data:
                raise IOError("verify mismatch")
            _append_sum(d, dst)
            done.append(dst)
        except OSError as e:
            log(f"WARNING: could not mirror backup to {d}: {e}")
    if done:
        log(f"Backup {path.name} also copied to: " + ", ".join(str(p.parent) for p in done))
    else:
        log("WARNING: backup is ONLY in originals/ - copy it somewhere else by hand.")
    return done


def mirror_all(src: Path, log=print) -> int:
    """Catch-up: mirror every file already in `src` (e.g. originals/)."""
    n = 0
    for p in sorted(src.iterdir()):
        if p.is_file() and not p.name.startswith("."):
            n += bool(mirror(p, log=lambda *_: None))
    log(f"{n} files mirrored to {[str(d) for d in locations()]}")
    return n


if __name__ == "__main__":
    mirror_all(Path(__file__).resolve().parent.parent / "originals")
