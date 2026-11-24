"""Files the guide needs that are not in this repo: find them, or offer to download them.

  python tools\\assets.py            # check / fetch everything
  python tools\\assets.py rockbox    # just one

Every download is checked against a pinned SHA-256 before it is used. A download goes to
<file>.part and is renamed only after the hash matches; nothing existing is overwritten.
"""
import hashlib
import http.client
import sys
import urllib.request
from pathlib import Path

PROJ = Path(__file__).resolve().parent.parent

# name -> (file in the project folder, url, sha256, size in bytes, what it is)
ASSETS = {
    "rockbox": ("rockbox-ipod6g-4.0.zip",
                "https://download.rockbox.org/release/4.0/rockbox-ipod6g-4.0.zip",
                "974304b7d7fa9cd916ee15eaccb7e55707dc68c77aeb75286c4c1f62935c37ac", 9156229,
                "official Rockbox 4.0 for the iPod Classic 6G"),
    "ipsw": ("iPod_35.2.0.2.ipsw",
             "https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-6797.20090909.3uTfE/iPod_35.2.0.2.ipsw",
             "a12f25067a821850979efe8222de6e2bb98eba985ba21f61abe386355c6655b4", 61033067,
             "Apple iPod firmware 2.0.2"),
}


def path(name: str) -> Path:
    return PROJ / ASSETS[name][0]


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _ask(prompt: str) -> bool:
    return input(f"{prompt} [Y/n] ").strip().lower() in ("", "y", "yes")


def _set_aside(p: Path) -> Path:
    n = 1
    while True:
        dest = p.with_name(f"{p.name}.bad{n if n > 1 else ''}")
        if not dest.exists():
            p.rename(dest)
            return dest
        n += 1


def download(url: str, dest: Path, size: int = 0):
    part = dest.with_name(dest.name + ".part")
    if part.exists():
        _set_aside(part)
    req = urllib.request.Request(url, headers={"User-Agent": "ipod6g-reidentify"})
    with urllib.request.urlopen(req, timeout=60) as r, open(part, "xb") as out:
        total = int(r.headers.get("Content-Length") or size or 0)
        got = 0
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            out.write(chunk)
            got += len(chunk)
            if total:
                print(f"\r  {got / 1e6:6.1f} / {total / 1e6:.1f} MB", end="", flush=True)
    print()
    return part


def ensure(name: str, ask=_ask, fetch=download, required=True):
    """Return the verified file, downloading it (after asking) if missing. Exits if it can't;
    with required=False a declined download returns None instead."""
    fname, url, want, size, what = ASSETS[name]
    p = PROJ / fname
    if p.exists():
        if sha256(p) == want:
            return p
        print(f"WARNING: {fname} is here but is not the expected file (SHA-256 differs).")
        if not ask(f"Move it aside to {fname}.bad and download the right one?"):
            sys.exit(f"stopped: {fname} doesn't match; replace it with the file from {url}")
        _set_aside(p)
    elif not ask(f"{fname} ({what}, {size / 1e6:.0f} MB) is missing. Download it from "
                 f"{url.split('/')[2]}?"):
        if not required:
            print("OK, not now; it will be asked for again when it's needed.")
            return None
        sys.exit(f"stopped: put {fname} in {PROJ} (from {url}) and run again")
    print(f"Downloading {fname} ...")
    try:
        part = fetch(url, p, size)
    except (OSError, http.client.HTTPException) as e:
        sys.exit(f"download failed: {e}\nDownload it yourself from {url} into {PROJ}")
    got = sha256(part)
    if got != want:
        sys.exit(f"download of {fname} has the wrong SHA-256 ({got}); kept as {part.name}, not used")
    part.rename(p)
    print(f"{fname} downloaded and verified.")
    return p


if __name__ == "__main__":
    for n in sys.argv[1:] or ASSETS:
        print(ensure(n))
