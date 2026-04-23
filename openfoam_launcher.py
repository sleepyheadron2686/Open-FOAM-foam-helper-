#!/usr/bin/env python3
"""
OpenFOAM Tutorial Launcher
==========================
Interactive CLI tool for ESI/OpenCFD OpenFOAM users.
Automates: browsing & copying tutorials, running blockMesh + solver,
           cleaning cases, and monitoring solver progress.
"""

import os
import sys
import shutil
import subprocess
import threading
import time
from pathlib import Path


# ─────────────────────────────────────────────
#  ANSI colour helpers
# ─────────────────────────────────────────────
R  = "\033[0;31m";  G  = "\033[0;32m";  Y  = "\033[0;33m"
B  = "\033[0;34m";  C  = "\033[0;36m";  W  = "\033[1;37m"
DIM = "\033[2m";    RST = "\033[0m"

def banner():
    print(f"""
{C}╔══════════════════════════════════════════════════════╗
║       OpenFOAM Tutorial Launcher  (ESI/OpenCFD)      ║
║         openfoam2412 · Ubuntu · Python 3             ║
╚══════════════════════════════════════════════════════╝{RST}""")

def hdr(text): print(f"\n{B}{'─'*54}\n  {W}{text}{RST}{B}\n{'─'*54}{RST}")
def ok(msg):   print(f"  {G}✔  {msg}{RST}")
def warn(msg): print(f"  {Y}⚠  {msg}{RST}")
def err(msg):  print(f"  {R}✘  {msg}{RST}")
def info(msg): print(f"  {C}→  {msg}{RST}")


# ─────────────────────────────────────────────
#  Environment detection
# ─────────────────────────────────────────────
def detect_foam_env():
    foam_root = os.environ.get("FOAM_INST_DIR") or os.environ.get("WM_PROJECT_DIR")
    tut_dir   = os.environ.get("FOAM_TUTORIALS")
    if not tut_dir:
        candidates = [
            Path("/usr/lib/openfoam/openfoam2412"),
            Path("/usr/lib/openfoam/openfoam2406"),
            Path("/usr/lib/openfoam/openfoam2312"),
        ]
        for c in candidates:
            t = c / "tutorials"
            if t.exists():
                tut_dir = str(t)
                foam_root = str(c)
                break
    if not tut_dir or not Path(tut_dir).exists():
        err("OpenFOAM tutorials not found. Please source your bashrc first:")
        err("  source /usr/lib/openfoam/openfoam2412/etc/bashrc")
        sys.exit(1)
    return foam_root, Path(tut_dir)


def run_cmd(cmd, cwd=None, capture=False):
    return subprocess.run(
        cmd, shell=True, cwd=cwd,
        capture_output=capture, text=True
    )


# ─────────────────────────────────────────────
#  Check if a directory is a valid OF case
# ─────────────────────────────────────────────
def is_case_dir(path: Path) -> bool:
    """A valid case has 0/, constant/, and system/ subdirectories."""
    return (
        (path / "0").exists() and
        (path / "constant").exists() and
        (path / "system").exists()
    )


# ─────────────────────────────────────────────
#  1. Browse & copy tutorials (recursive)
# ─────────────────────────────────────────────
def browse_tutorials(tut_root: Path):
    hdr("Browse & Copy Tutorial")
    current = tut_root

    while True:
        # If we've landed on a valid case, offer to copy it
        if is_case_dir(current):
            info(f"Found case: {current.relative_to(tut_root)}")
            dest_default = Path.home() / "OpenFOAM" / "tutorials" / current.name
            dest_str = input(f"\n  {C}Copy to [{dest_default}]: {RST}").strip()
            dest = Path(dest_str) if dest_str else dest_default

            if dest.exists():
                overwrite = input(f"  {Y}'{dest}' exists. Overwrite? [y/N]: {RST}").lower()
                if overwrite != "y":
                    info("Copy cancelled."); return None
                shutil.rmtree(dest)

            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(current, dest)
            ok(f"Copied -> {dest}")
            return dest

        # List subdirectories
        subdirs = sorted([d for d in current.iterdir() if d.is_dir()])
        if not subdirs:
            warn("No subdirectories found here."); return None

        print(f"\n  {W}Contents of: {current.relative_to(tut_root.parent)}{RST}")
        print(f"  {DIM}  0.  .. (go back){RST}")
        for i, d in enumerate(subdirs, 1):
            marker = f"{G}*{RST}" if is_case_dir(d) else " "
            print(f"  {DIM}{i:>3}.{RST} {marker} {d.name}")

        print(f"\n  {C}* = ready-to-run case{RST}")

        try:
            choice = input(f"\n  {C}Select [0-{len(subdirs)}]: {RST}").strip()
            if choice == "0":
                if current == tut_root:
                    info("Already at tutorials root."); return None
                current = current.parent
                continue
            idx = int(choice) - 1
            current = subdirs[idx]
        except (ValueError, IndexError):
            warn("Invalid selection."); continue


# ─────────────────────────────────────────────
#  2. Auto-run blockMesh + solver
# ─────────────────────────────────────────────
def detect_solver(case_dir: Path):
    ctrl = case_dir / "system" / "controlDict"
    if not ctrl.exists():
        return None
    for line in ctrl.read_text().splitlines():
        stripped = line.strip()
        if stripped.startswith("application"):
            parts = stripped.split()
            if len(parts) >= 2:
                return parts[1].rstrip(";")
    return None


def run_case(case_dir=None):
    hdr("Auto-Run blockMesh + Solver")

    if case_dir is None:
        default = Path.cwd()
        path_str = input(f"  {C}Case directory [{default}]: {RST}").strip()
        case_dir = Path(path_str) if path_str else default

    if not case_dir.exists():
        err(f"Directory not found: {case_dir}"); return

    if not is_case_dir(case_dir):
        err("This doesn't look like a valid OpenFOAM case (missing 0/, constant/, or system/).")
        return

    solver = detect_solver(case_dir)
    if not solver:
        warn("Could not auto-detect solver from controlDict.")
        solver = input(f"  {C}Enter solver name (e.g. icoFoam): {RST}").strip()
    if not solver:
        err("No solver specified."); return

    info(f"Case  : {case_dir}")
    info(f"Solver: {solver}")

    bmd = case_dir / "system" / "blockMeshDict"
    run_blockmesh = bmd.exists()
    if not run_blockmesh:
        warn("No blockMeshDict found - skipping blockMesh.")

    confirm = input(f"\n  {C}Proceed? [Y/n]: {RST}").lower()
    if confirm == "n":
        info("Aborted."); return

    log_dir = case_dir / "logs"
    log_dir.mkdir(exist_ok=True)

    # blockMesh
    if run_blockmesh:
        info("Running blockMesh ...")
        bm_log = log_dir / "blockMesh.log"
        result = run_cmd(f"blockMesh > '{bm_log}' 2>&1", cwd=case_dir)
        if result.returncode != 0:
            err(f"blockMesh failed. See {bm_log}"); return
        ok(f"blockMesh done  (log -> {bm_log})")

    # Parallel decompose
    decomposeDict = case_dir / "system" / "decomposeParDict"
    n_procs = 1
    if decomposeDict.exists():
        for line in decomposeDict.read_text().splitlines():
            if "numberOfSubdomains" in line:
                parts = line.split()
                try: n_procs = int(parts[1].rstrip(";"))
                except: pass
                break
        if n_procs > 1:
            info(f"Decomposing for {n_procs} cores ...")
            dc_log = log_dir / "decomposePar.log"
            r = run_cmd(f"decomposePar > '{dc_log}' 2>&1", cwd=case_dir)
            if r.returncode != 0:
                err(f"decomposePar failed. See {dc_log}"); return
            ok(f"decomposePar done  (log -> {dc_log})")

    # Solver
    solver_log = log_dir / f"{solver}.log"
    if n_procs > 1:
        cmd = f"mpirun -np {n_procs} {solver} -parallel > '{solver_log}' 2>&1"
    else:
        cmd = f"{solver} > '{solver_log}' 2>&1"

    info(f"Launching {solver} ... (log -> {solver_log})")
    proc = subprocess.Popen(cmd, shell=True, cwd=case_dir)
    _tail_log_while(solver_log, proc)

    if proc.returncode == 0:
        ok(f"{solver} finished successfully.")
        ok(f"To visualise: cd {case_dir} && paraFoam")
    else:
        err(f"{solver} exited with code {proc.returncode}. Check {solver_log}")


def _tail_log_while(log_path: Path, proc: subprocess.Popen):
    def tail():
        seen = 0
        while proc.poll() is None:
            time.sleep(0.5)
            if log_path.exists():
                lines = log_path.read_text().splitlines()
                for line in lines[seen:]:
                    print(f"  {DIM}{line}{RST}")
                seen = len(lines)
    t = threading.Thread(target=tail, daemon=True)
    t.start()
    proc.wait()
    t.join(timeout=2)


# ─────────────────────────────────────────────
#  3. Clean & reset cases
# ─────────────────────────────────────────────
def clean_case():
    hdr("Clean & Reset Case")

    default = Path.cwd()
    path_str = input(f"  {C}Case directory [{default}]: {RST}").strip()
    case_dir = Path(path_str) if path_str else default

    if not case_dir.exists():
        err(f"Not found: {case_dir}"); return

    time_dirs = [
        d for d in case_dir.iterdir()
        if d.is_dir()
        and d.name not in ("0", "constant", "system", "logs")
        and not d.name.startswith("processor")
        and d.name.replace(".", "").isdigit()
    ]
    processor_dirs = sorted(case_dir.glob("processor*"))
    log_files = list(case_dir.glob("log.*")) + list(case_dir.glob("logs"))

    print(f"\n  {W}Will remove:{RST}")
    print(f"    Time dirs      : {len(time_dirs)}")
    print(f"    Processor dirs : {len(processor_dirs)}")
    print(f"    Log files      : {len(log_files)}")

    if not any([time_dirs, processor_dirs, log_files]):
        ok("Case is already clean!"); return

    confirm = input(f"\n  {C}Confirm clean? [y/N]: {RST}").lower()
    if confirm != "y":
        info("Cancelled."); return

    removed = 0
    for d in time_dirs + list(processor_dirs):
        shutil.rmtree(d, ignore_errors=True); removed += 1
    for f in log_files:
        if f.is_dir(): shutil.rmtree(f, ignore_errors=True)
        else: f.unlink(missing_ok=True)
        removed += 1

    ok(f"Removed {removed} items. Case reset to t=0.")


# ─────────────────────────────────────────────
#  4. Monitor solver progress
# ─────────────────────────────────────────────
def monitor_progress():
    hdr("Monitor Solver Progress")

    default = Path.cwd()
    path_str = input(f"  {C}Case directory [{default}]: {RST}").strip()
    case_dir = Path(path_str) if path_str else default

    logs = list(case_dir.glob("log.*")) + list(case_dir.glob("logs/*.log"))
    if not logs:
        warn("No log files found. Run the solver first."); return

    print(f"\n  {W}Available logs:{RST}")
    for i, l in enumerate(logs, 1):
        print(f"  {DIM}{i:>3}.{RST}  {l.name}")

    try:
        lc = int(input(f"\n  {C}Select log [1-{len(logs)}]: {RST}")) - 1
        log_path = logs[lc]
    except (ValueError, IndexError):
        warn("Invalid selection."); return

    print(f"\n  {C}Monitoring {log_path.name}  (Ctrl+C to stop){RST}\n")

    seen_lines = 0
    try:
        while True:
            if log_path.exists():
                lines = log_path.read_text().splitlines()
                for line in lines[seen_lines:]:
                    _print_monitor_line(line)
                seen_lines = len(lines)
            time.sleep(1)
    except KeyboardInterrupt:
        print(f"\n  {Y}Monitoring stopped.{RST}")


def _print_monitor_line(line: str):
    keywords_green  = ("ExecutionTime", "End", "ClockTime")
    keywords_yellow = ("SIMPLE", "PISO", "PIMPLE", "Time =")
    keywords_red    = ("FOAM FATAL", "floating point", "diverged")
    keywords_cyan   = ("Solving for", "residual", "continuity")

    stripped = line.strip()
    if not stripped: return

    if any(k in stripped for k in keywords_red):
        print(f"  {R}{stripped}{RST}")
    elif any(k in stripped for k in keywords_green):
        print(f"  {G}{stripped}{RST}")
    elif any(k in stripped for k in keywords_yellow):
        print(f"  {Y}{stripped}{RST}")
    elif any(k in stripped for k in keywords_cyan):
        print(f"  {C}{stripped}{RST}")
    else:
        print(f"  {DIM}{stripped}{RST}")


# ─────────────────────────────────────────────
#  Main menu
# ─────────────────────────────────────────────
def main():
    banner()
    try:
        foam_root, tut_root = detect_foam_env()
        ok(f"OpenFOAM detected  ->  {foam_root}")
        ok(f"Tutorials          ->  {tut_root}")
    except SystemExit:
        raise

    last_copied = None

    while True:
        print(f"""
{W}  +-----------------------------------------+
  |  1.  Browse & Copy Tutorial             |
  |  2.  Run blockMesh + Solver             |
  |  3.  Clean & Reset Case                 |
  |  4.  Monitor Solver Progress            |
  |  0.  Exit                               |
  +-----------------------------------------+{RST}""")

        choice = input(f"  {C}Select [0-4]: {RST}").strip()

        if choice == "1":
            last_copied = browse_tutorials(tut_root)

        elif choice == "2":
            if last_copied and last_copied.exists():
                use_last = input(
                    f"\n  {C}Run last copied case '{last_copied.name}'? [Y/n]: {RST}"
                ).lower()
                run_case(last_copied if use_last != "n" else None)
            else:
                run_case()

        elif choice == "3":
            clean_case()

        elif choice == "4":
            monitor_progress()

        elif choice == "0":
            print(f"\n  {G}Goodbye! Happy simulating.{RST}\n")
            break

        else:
            warn("Please enter 0-4.")


if __name__ == "__main__":
    main()
