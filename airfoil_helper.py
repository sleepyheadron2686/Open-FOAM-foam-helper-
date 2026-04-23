#!/usr/bin/env python3
"""
OpenFOAM Airfoil Helper
=======================
Tabs:
  1. Recent Downloads  — newest STL files from Downloads/Desktop
  2. Home Folder       — browse ~/home and see all STL files clearly
  3. Windows Files     — browse /mnt/c/Users (WSL only)
  4. Browse Anywhere   — full file browser
  5. Generate NACA STL — create a CLOSED watertight test airfoil STL
"""

import math
import struct
import os
import sys
import time
from pathlib import Path

R   = "\033[0;31m";  G  = "\033[0;32m";  Y  = "\033[0;33m"
B   = "\033[0;34m";  C  = "\033[0;36m";  W  = "\033[1;37m"
DIM = "\033[2m";     RST = "\033[0m"

def ok(msg):   print(f"  {G}✔  {msg}{RST}")
def warn(msg): print(f"  {Y}⚠  {msg}{RST}")
def err(msg):  print(f"  {R}✘  {msg}{RST}")
def info(msg): print(f"  {C}→  {msg}{RST}")
def hdr(text): print(f"\n{B}{'─'*56}\n  {W}{text}{RST}{B}\n{'─'*56}{RST}")

def banner():
    print(f"""
{C}╔══════════════════════════════════════════════════════╗
║       OpenFOAM Airfoil Helper                        ║
║       STL Finder + NACA Generator                    ║
╚══════════════════════════════════════════════════════╝{RST}""")


# ─────────────────────────────────────────────
#  Confirm and launch pipeline
# ─────────────────────────────────────────────
def confirm_and_use(stl_path):
    name = stl_path.name
    path_str = str(stl_path)
    short = ("..." + path_str[-46:]) if len(path_str) > 49 else path_str

    print(f"""
  {W}┌─────────────────────────────────────────────────┐
  │  {G}STL ready!{W}                                      │
  │  {name:<49} │
  │  {DIM}{short:<49}{W}  │
  └─────────────────────────────────────────────────┘{RST}""")

    print(f"\n  {W}What would you like to do?{RST}")
    print(f"  {C}1.{RST}  Launch airfoil pipeline with this STL")
    print(f"  {C}2.{RST}  Show path (copy manually)")
    print(f"  {C}0.{RST}  Go back")

    ch = input(f"\n  {C}Select [0-2]: {RST}").strip()
    if ch == "1":
        import subprocess
        pipeline = Path.home() / "OpenFOAM" / "scripts" / "airfoil_pipeline.py"
        if not pipeline.exists():
            err(f"airfoil_pipeline.py not found at {pipeline}")
            return
        env = os.environ.copy()
        env["FOAM_STL_PATH"] = str(stl_path)
        ok(f"Launching pipeline ...")
        subprocess.run([sys.executable, str(pipeline)], env=env)
    elif ch == "2":
        print(f"\n  {G}Path to paste:{RST}")
        print(f"  {W}{stl_path}{RST}\n")
        input(f"  {DIM}Press Enter to return...{RST}")


# ─────────────────────────────────────────────
#  Tab 1 — Recent downloads
# ─────────────────────────────────────────────
def tab_recent():
    hdr("Recent STL Files — Downloads & Desktop")
    info("Scanning Downloads, Desktop, Documents ...")

    search_dirs = []
    wsl_base = Path("/mnt/c/Users")
    if wsl_base.exists():
        for user_dir in wsl_base.iterdir():
            if user_dir.is_dir():
                for sub in ["Downloads", "Desktop", "Documents",
                            "OneDrive/Downloads", "OneDrive/Desktop"]:
                    search_dirs.append(user_dir / sub)
    home = Path.home()
    for sub in ["Downloads", "Desktop", "Documents", "OpenFOAM/airfoils"]:
        search_dirs.append(home / sub)

    found = []
    for d in search_dirs:
        if d.exists():
            try:
                for f in d.iterdir():
                    if f.is_file() and f.suffix.lower() == ".stl":
                        found.append(f)
            except PermissionError:
                continue

    found.sort(key=lambda f: f.stat().st_mtime, reverse=True)
    found = found[:20]

    if not found:
        warn("No STL files found in Downloads, Desktop, or Documents.")
        input(f"\n  {DIM}Press Enter to return...{RST}")
        return

    print(f"\n  {W}Found {len(found)} STL file(s) — newest first:{RST}\n")
    for i, f in enumerate(found, 1):
        age_sec = time.time() - f.stat().st_mtime
        age_str = (f"{int(age_sec//60)}m ago" if age_sec < 3600
                   else f"{int(age_sec//3600)}h ago" if age_sec < 86400
                   else f"{int(age_sec//86400)}d ago")
        size_kb = max(1, f.stat().st_size // 1024)
        loc = str(f.parent)
        if len(loc) > 45: loc = "..." + loc[-42:]
        print(f"  {DIM}{i:>2}.{RST}  {G}{W}{f.name}{RST}")
        print(f"        {DIM}{loc}{RST}")
        print(f"        {C}{age_str}{RST}  {DIM}·  {size_kb} KB{RST}\n")

    try:
        ch = input(f"  {C}Select [1-{len(found)}] or 0 to go back: {RST}").strip()
        if ch == "0": return
        confirm_and_use(found[int(ch) - 1])
    except (ValueError, IndexError):
        warn("Invalid selection.")


# ─────────────────────────────────────────────
#  Tab 2 — Home folder
# ─────────────────────────────────────────────
def tab_home():
    hdr("Home Folder — STL Files")
    home = Path.home()
    info(f"Scanning {home} for STL files ...")

    stl_files = []
    def scan(path, depth=0):
        if depth > 4: return
        try:
            for item in sorted(path.iterdir()):
                if item.is_file() and item.suffix.lower() == ".stl":
                    stl_files.append(item)
                elif item.is_dir() and not item.name.startswith("."):
                    scan(item, depth + 1)
        except PermissionError:
            pass
    scan(home)

    if not stl_files:
        warn("No STL files found in home folder.")
        input(f"\n  {DIM}Press Enter to return...{RST}")
        return

    print(f"\n  {W}STL files in {home}:{RST}\n")
    by_folder = {}
    for f in stl_files:
        folder = str(f.parent).replace(str(home), "~")
        by_folder.setdefault(folder, []).append(f)

    entries = []
    for folder, files in sorted(by_folder.items()):
        print(f"  {B}{folder}/{RST}")
        for f in files:
            size_kb = max(1, f.stat().st_size // 1024)
            mtime = time.strftime("%d %b %Y", time.localtime(f.stat().st_mtime))
            print(f"  {DIM}{len(entries)+1:>3}.{RST}  {G}{f.name:<35}{RST}  {DIM}{size_kb:>5} KB  {mtime}{RST}")
            entries.append(f)
        print()

    try:
        ch = input(f"  {C}Select [1-{len(entries)}] or 0 to go back: {RST}").strip()
        if ch == "0": return
        confirm_and_use(entries[int(ch) - 1])
    except (ValueError, IndexError):
        warn("Invalid selection.")


# ─────────────────────────────────────────────
#  Tab 3 — Windows files
# ─────────────────────────────────────────────
def tab_windows():
    hdr("Windows Files (WSL)")
    wsl_base = Path("/mnt/c/Users")
    if not wsl_base.exists():
        warn("Windows files not accessible. This only works on WSL.")
        input(f"\n  {DIM}Press Enter to return...{RST}")
        return
    file_browser(start=wsl_base)


# ─────────────────────────────────────────────
#  Tab 4 — Full browser
# ─────────────────────────────────────────────
def tab_browse():
    hdr("Browse Anywhere")
    print(f"\n  {C}1.{RST}  Home folder")
    print(f"  {C}2.{RST}  Windows Downloads (WSL)")
    print(f"  {C}3.{RST}  Type a path")
    ch = input(f"\n  {C}Select [1-3]: {RST}").strip()
    if ch == "1":
        file_browser(start=Path.home())
    elif ch == "2":
        wsl = Path("/mnt/c/Users")
        file_browser(start=wsl if wsl.exists() else Path.home())
    elif ch == "3":
        p = Path(input(f"  {C}Enter path: {RST}").strip()).expanduser()
        if p.exists(): file_browser(start=p)
        else: err(f"Not found: {p}")


def file_browser(start):
    current = start
    while True:
        try:
            items = sorted(current.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
        except PermissionError:
            warn("Permission denied."); current = current.parent; continue

        dirs  = [i for i in items if i.is_dir() and not i.name.startswith(".")]
        stls  = [i for i in items if i.is_file() and i.suffix.lower() == ".stl"]
        others = [i for i in items if i.is_file() and i.suffix.lower() != ".stl"]

        print(f"\n  {W}📁 {current}{RST}")
        print(f"  {DIM}  0.  .. (go up){RST}\n")

        entries = []
        idx = 1
        if dirs:
            print(f"  {B}Folders:{RST}")
            for d in dirs:
                print(f"  {DIM}{idx:>3}.{RST}  {B}[DIR]{RST}  {d.name}")
                entries.append(d); idx += 1
            print()
        if stls:
            print(f"  {G}STL Files:{RST}")
            for s in stls:
                size_kb = max(1, s.stat().st_size // 1024)
                mtime = time.strftime("%d %b", time.localtime(s.stat().st_mtime))
                print(f"  {DIM}{idx:>3}.{RST}  {G}[STL]{RST}  {W}{s.name:<35}{RST}  {DIM}{size_kb} KB  {mtime}{RST}")
                entries.append(s); idx += 1
            print()
        else:
            warn("No STL files here — navigate into a folder\n")
        if others:
            print(f"  {DIM}({len(others)} other files hidden){RST}\n")

        try:
            ch = input(f"  {C}Select [0-{len(entries)}]: {RST}").strip()
            if ch == "0":
                if current.parent != current: current = current.parent
                continue
            selected = entries[int(ch) - 1]
            if selected.is_dir(): current = selected
            elif selected.suffix.lower() == ".stl":
                confirm_and_use(selected); return
            else: warn("Please select an STL file.")
        except (ValueError, IndexError): warn("Invalid selection.")
        except KeyboardInterrupt: print(f"\n  {Y}Cancelled.{RST}"); return


# ─────────────────────────────────────────────
#  Tab 5 — NACA STL generator (FIXED - watertight)
# ─────────────────────────────────────────────
def naca4_points(naca="0012", n_points=150, chord=1.0):
    t = int(naca[2:]) / 100.0
    beta = [math.pi * i / (n_points - 1) for i in range(n_points)]
    x = [(1 - math.cos(b)) / 2 for b in beta]

    def yt(xc):
        if xc <= 0: return 0.0
        return 5*t*chord*(
            0.2969 * math.sqrt(xc / chord)
          - 0.1260 * (xc / chord)
          - 0.3516 * (xc / chord)**2
          + 0.2843 * (xc / chord)**3
          - 0.1015 * (xc / chord)**4
        )

    upper = [(xc * chord,  yt(xc * chord)) for xc in x]
    lower = [(xc * chord, -yt(xc * chord)) for xc in x]
    # Closed loop: upper LE→TE then lower TE→LE (skip duplicate endpoints)
    return upper + lower[-2:0:-1]


def write_closed_stl(profile, extrude, path):
    """Write a fully closed watertight binary STL with correct normals."""
    n = len(profile)
    z0, z1 = 0.0, extrude
    triangles = []

    def tri_normal(v1, v2, v3):
        ax, ay, az = v2[0]-v1[0], v2[1]-v1[1], v2[2]-v1[2]
        bx, by, bz = v3[0]-v1[0], v3[1]-v1[1], v3[2]-v1[2]
        nx = ay*bz - az*by
        ny = az*bx - ax*bz
        nz = ax*by - ay*bx
        mag = math.sqrt(nx*nx + ny*ny + nz*nz) or 1.0
        return (nx/mag, ny/mag, nz/mag)

    def add(v1, v2, v3):
        triangles.append((tri_normal(v1, v2, v3), v1, v2, v3))

    cx = sum(p[0] for p in profile) / n
    cy = sum(p[1] for p in profile) / n

    for i in range(n):
        p1 = profile[i]
        p2 = profile[(i + 1) % n]

        # Front face (z=z0) — normal points -Z
        add((cx, cy, z0), (p2[0], p2[1], z0), (p1[0], p1[1], z0))
        # Back face (z=z1) — normal points +Z
        add((cx, cy, z1), (p1[0], p1[1], z1), (p2[0], p2[1], z1))
        # Side strip — 2 triangles with outward normals
        add((p1[0], p1[1], z0), (p2[0], p2[1], z0), (p2[0], p2[1], z1))
        add((p1[0], p1[1], z0), (p2[0], p2[1], z1), (p1[0], p1[1], z1))

    with open(path, "wb") as f:
        header = b"NACA airfoil - closed watertight STL for OpenFOAM"
        f.write(header + b" " * (80 - len(header)))
        f.write(struct.pack("<I", len(triangles)))
        for tri in triangles:
            f.write(struct.pack("<fff", *tri[0]))
            for v in tri[1:]:
                f.write(struct.pack("<fff", *v))
            f.write(struct.pack("<H", 0))

    return len(triangles)


def tab_generate_naca():
    hdr("Generate NACA Airfoil STL  (Watertight)")
    print(f"\n  {W}Common profiles:{RST}")
    print(f"  {DIM}0012{RST} — symmetric, ideal for testing")
    print(f"  {DIM}2412{RST} — cambered, like a Cessna wing")
    print(f"  {DIM}4412{RST} — higher lift cambered")
    print(f"  {DIM}6412{RST} — high camber, low speed\n")

    naca = input(f"  {C}NACA profile [0012]: {RST}").strip() or "0012"
    chord_str = input(f"  {C}Chord length metres [1.0]: {RST}").strip()
    chord = float(chord_str) if chord_str else 1.0

    out_dir = Path.home() / "OpenFOAM" / "airfoils"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"NACA{naca}.stl"

    info(f"Generating NACA {naca} — closed watertight mesh ...")
    profile = naca4_points(naca=naca, chord=chord)
    n_tris = write_closed_stl(profile, 0.1, out_path)
    ok(f"STL saved → {out_path}")
    ok(f"Triangles : {n_tris}  (fully closed, watertight)")

    confirm_and_use(out_path)


# ─────────────────────────────────────────────
#  Main menu
# ─────────────────────────────────────────────
def main():
    banner()
    while True:
        print(f"""
{W}  ┌──────────────────────────────────────────┐
  │                                          │
  │   1.  Recent Downloads & Desktop         │
  │   2.  Home Folder  (browse ~/home)       │
  │   3.  Windows Files  (WSL only)          │
  │   4.  Browse Anywhere                    │
  │   5.  Generate NACA Test STL             │
  │   0.  Exit                               │
  │                                          │
  └──────────────────────────────────────────┘{RST}""")

        ch = input(f"  {C}Select [0-5]: {RST}").strip()
        if   ch == "1": tab_recent()
        elif ch == "2": tab_home()
        elif ch == "3": tab_windows()
        elif ch == "4": tab_browse()
        elif ch == "5": tab_generate_naca()
        elif ch == "0": print(f"\n  {G}Goodbye!{RST}\n"); break
        else: warn("Please enter 0-5.")

if __name__ == "__main__":
    main()
