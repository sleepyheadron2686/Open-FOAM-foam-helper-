#!/usr/bin/env python3
"""
OpenFOAM Airfoil Pipeline
=========================
Takes any STL airfoil exported from SolidWorks and:
  1. Sets up a snappyHexMesh case
  2. Runs blockMesh + snappyHexMesh
  3. Configures solver (simpleFoam or rhoSimpleFoam)
  4. Runs the simulation
  5. Opens ParaView
"""

import os
import sys
import shutil
import subprocess
import time
import threading
from pathlib import Path

# ─────────────────────────────────────────────
#  ANSI colours
# ─────────────────────────────────────────────
R  = "\033[0;31m";  G  = "\033[0;32m";  Y  = "\033[0;33m"
B  = "\033[0;34m";  C  = "\033[0;36m";  W  = "\033[1;37m"
DIM = "\033[2m";    RST = "\033[0m"

def banner():
    print(f"""
{C}╔══════════════════════════════════════════════════════╗
║        OpenFOAM Airfoil Pipeline (ESI/OpenCFD)       ║
║     STL -> Mesh -> Solve -> ParaView                 ║
╚══════════════════════════════════════════════════════╝{RST}""")

def hdr(text): print(f"\n{B}{'─'*54}\n  {W}{text}{RST}{B}\n{'─'*54}{RST}")
def ok(msg):   print(f"  {G}✔  {msg}{RST}")
def warn(msg): print(f"  {Y}⚠  {msg}{RST}")
def err(msg):  print(f"  {R}✘  {msg}{RST}")
def info(msg): print(f"  {C}→  {msg}{RST}")

def run_cmd(cmd, cwd=None):
    return subprocess.run(cmd, shell=True, cwd=cwd, text=True)

def run_logged(cmd, log_path, cwd=None):
    proc = subprocess.Popen(cmd, shell=True, cwd=cwd)
    _tail_while(log_path, proc)
    return proc.returncode

def _tail_while(log_path, proc):
    def tail():
        seen = 0
        while proc.poll() is None:
            time.sleep(0.5)
            if Path(log_path).exists():
                lines = Path(log_path).read_text().splitlines()
                for line in lines[seen:]:
                    print(f"  {DIM}{line}{RST}")
                seen = len(lines)
    t = threading.Thread(target=tail, daemon=True)
    t.start()
    proc.wait()
    t.join(timeout=2)


# ─────────────────────────────────────────────
#  Step 1 — Get STL and case settings
# ─────────────────────────────────────────────
def get_inputs():
    hdr("Airfoil Setup")

    # STL file
    stl_str = input(f"  {C}Path to your SolidWorks STL file: {RST}").strip()
    stl_path = Path(stl_str)
    if not stl_path.exists():
        err(f"File not found: {stl_path}"); sys.exit(1)
    ok(f"STL found: {stl_path.name}")

    # Flow type
    print(f"\n  {W}Flow type:{RST}")
    print(f"  1. External (air around airfoil)")
    print(f"  2. Internal (flow through channel)")
    flow_choice = input(f"  {C}Select [1-2]: {RST}").strip()
    flow_type = "external" if flow_choice != "2" else "internal"

    # Compressibility
    print(f"\n  {W}Flow regime:{RST}")
    print(f"  1. Incompressible  (subsonic, Ma < 0.3)  → simpleFoam")
    print(f"  2. Compressible    (transonic/supersonic) → rhoSimpleFoam")
    comp_choice = input(f"  {C}Select [1-2]: {RST}").strip()
    compressible = comp_choice == "2"
    solver = "rhoSimpleFoam" if compressible else "simpleFoam"

    # Freestream velocity
    u_inf = input(f"\n  {C}Freestream velocity m/s [50]: {RST}").strip()
    u_inf = float(u_inf) if u_inf else 50.0

    # Angle of attack
    aoa = input(f"  {C}Angle of attack degrees [0]: {RST}").strip()
    aoa = float(aoa) if aoa else 0.0

    # Case output directory
    case_name = stl_path.stem + "_case"
    dest_str = input(f"  {C}Case output directory [~/OpenFOAM/cases/{case_name}]: {RST}").strip()
    case_dir = Path(dest_str) if dest_str else Path.home() / "OpenFOAM" / "cases" / case_name

    return {
        "stl_path": stl_path,
        "flow_type": flow_type,
        "compressible": compressible,
        "solver": solver,
        "u_inf": u_inf,
        "aoa": aoa,
        "case_dir": case_dir,
    }


# ─────────────────────────────────────────────
#  Step 2 — Build case directory structure
# ─────────────────────────────────────────────
def build_case(cfg):
    hdr("Building Case Structure")
    case_dir = cfg["case_dir"]

    if case_dir.exists():
        overwrite = input(f"  {Y}'{case_dir}' exists. Overwrite? [y/N]: {RST}").lower()
        if overwrite != "y":
            info("Aborted."); sys.exit(0)
        shutil.rmtree(case_dir)

    # Create folders
    for d in ["constant/triSurface", "system", "0"]:
        (case_dir / d).mkdir(parents=True, exist_ok=True)

    # Copy STL into constant/triSurface
    stl_dest = case_dir / "constant" / "triSurface" / cfg["stl_path"].name
    shutil.copy(cfg["stl_path"], stl_dest)
    ok(f"STL copied → {stl_dest}")

    # Write all config files
    write_blockmeshdict(cfg)
    write_snappyhexmeshdict(cfg)
    write_transportproperties(cfg)
    write_turbulenceproperties(cfg)
    write_controldict(cfg)
    write_fvsolution(cfg)
    write_fvschemes(cfg)
    write_initial_conditions(cfg)

    ok("Case structure built successfully.")


# ─────────────────────────────────────────────
#  blockMeshDict — outer domain
# ─────────────────────────────────────────────
def write_blockmeshdict(cfg):
    case_dir = cfg["case_dir"]
    # Domain: 20 chord lengths upstream, 30 downstream, 20 up/down
    content = """FoamFile
{
    version     2.0;
    format      ascii;
    class       dictionary;
    location    "system";
    object      blockMeshDict;
}

scale 1;

vertices
(
    (-20  -20  -0.5)
    ( 30  -20  -0.5)
    ( 30   20  -0.5)
    (-20   20  -0.5)
    (-20  -20   0.5)
    ( 30  -20   0.5)
    ( 30   20   0.5)
    (-20   20   0.5)
);

blocks
(
    hex (0 1 2 3 4 5 6 7) (100 80 1) simpleGrading (1 1 1)
);

boundary
(
    inlet
    {
        type patch;
        faces ((0 4 7 3));
    }
    outlet
    {
        type patch;
        faces ((1 2 6 5));
    }
    top
    {
        type symmetryPlane;
        faces ((3 7 6 2));
    }
    bottom
    {
        type symmetryPlane;
        faces ((0 1 5 4));
    }
    frontAndBack
    {
        type empty;
        faces
        (
            (0 3 2 1)
            (4 5 6 7)
        );
    }
);
"""
    (case_dir / "system" / "blockMeshDict").write_text(content)
    ok("blockMeshDict written")


# ─────────────────────────────────────────────
#  snappyHexMeshDict
# ─────────────────────────────────────────────
def write_snappyhexmeshdict(cfg):
    case_dir = cfg["case_dir"]
    stl_name = cfg["stl_path"].name
    surface_name = cfg["stl_path"].stem

    content = f"""FoamFile
{{
    version     2.0;
    format      ascii;
    class       dictionary;
    location    "system";
    object      snappyHexMeshDict;
}}

castellatedMesh true;
snap            true;
addLayers       true;

geometry
{{
    {stl_name}
    {{
        type triSurfaceMesh;
        name {surface_name};
    }}
}};

castellatedMeshControls
{{
    maxLocalCells       1000000;
    maxGlobalCells      2000000;
    minRefinementCells  10;
    maxLoadUnbalance    0.10;
    nCellsBetweenLevels 3;

    features
    (
        {{
            file "{surface_name}.eMesh";
            level 3;
        }}
    );

    refinementSurfaces
    {{
        {surface_name}
        {{
            level (3 5);
            patchInfo
            {{
                type wall;
            }}
        }}
    }}

    resolveFeatureAngle 30;

    refinementRegions
    {{
        {surface_name}
        {{
            mode inside;
            levels ((1E15 4));
        }}
    }}

    locationInMesh (10 5 0);
    allowFreeStandingZoneFaces true;
}}

snapControls
{{
    nSmoothPatch        3;
    tolerance           2.0;
    nSolveIter          30;
    nRelaxIter          5;
    nFeatureSnapIter    10;
    implicitFeatureSnap false;
    explicitFeatureSnap true;
    multiRegionFeatureSnap false;
}}

addLayersControls
{{
    relativeSizes       true;
    layers
    {{
        {surface_name}
        {{
            nSurfaceLayers 5;
        }}
    }}
    expansionRatio          1.2;
    finalLayerThickness     0.3;
    minThickness            0.1;
    nGrow                   0;
    featureAngle            60;
    slipFeatureAngle        30;
    nRelaxIter              3;
    nSmoothSurfaceNormals   1;
    nSmoothNormals          3;
    nSmoothThickness        10;
    maxFaceThicknessRatio   0.5;
    maxThicknessToMedialRatio 0.3;
    minMedialAxisAngle      90;
    nBufferCellsNoExtrude   0;
    nLayerIter              50;
}}

meshQualityControls
{{
    maxNonOrtho         65;
    maxBoundarySkewness 20;
    maxInternalSkewness 4;
    maxConcave          80;
    minVol              1e-13;
    minTetQuality       1e-30;
    minArea             -1;
    minTwist            0.02;
    minDeterminant      0.001;
    minFaceWeight       0.05;
    minVolRatio         0.01;
    minTriangleTwist    -1;
    nSmoothScale        4;
    errorReduction      0.75;
    relaxed
    {{
        maxNonOrtho 75;
    }}
}}

writeFlags
(
    scalarLevels
    layerSets
    layerFields
);

mergeTolerance 1e-6;
"""
    (case_dir / "system" / "snappyHexMeshDict").write_text(content)
    ok("snappyHexMeshDict written")


# ─────────────────────────────────────────────
#  transportProperties
# ─────────────────────────────────────────────
def write_transportproperties(cfg):
    case_dir = cfg["case_dir"]
    if cfg["compressible"]:
        content = """FoamFile
{
    version     2.0;
    format      ascii;
    class       dictionary;
    location    "constant";
    object      thermophysicalProperties;
}

thermoType
{
    type            hePsiThermo;
    mixture         pureMixture;
    transport       sutherland;
    thermo          janaf;
    equationOfState perfectGas;
    specie          specie;
    energy          sensibleEnthalpy;
}

mixture
{
    specie
    {
        nMoles      1;
        molWeight   28.9;
    }
    thermodynamics
    {
        Tlow        200;
        Thigh       5000;
        Tcommon     1000;
        highCpCoeffs ( 3.57304 -4.3e-04 6.5e-07 -3.9e-10 8.5e-14 -1047 3.12 );
        lowCpCoeffs  ( 3.09589  1.22e-03 -4.0e-07 1.3e-10 -1.3e-14 -983  5.34 );
    }
    transport
    {
        As          1.458e-06;
        Ts          110.4;
    }
}
"""
        (case_dir / "constant" / "thermophysicalProperties").write_text(content)
    else:
        content = """FoamFile
{
    version     2.0;
    format      ascii;
    class       dictionary;
    location    "constant";
    object      transportProperties;
}

transportModel  Newtonian;
nu              1.5e-05;
"""
        (case_dir / "constant" / "transportProperties").write_text(content)
    ok("Transport properties written")


# ─────────────────────────────────────────────
#  turbulenceProperties
# ─────────────────────────────────────────────
def write_turbulenceproperties(cfg):
    case_dir = cfg["case_dir"]
    content = """FoamFile
{
    version     2.0;
    format      ascii;
    class       dictionary;
    location    "constant";
    object      turbulenceProperties;
}

simulationType  RAS;

RAS
{
    RASModel        kOmegaSST;
    turbulence      on;
    printCoeffs     on;
}
"""
    (case_dir / "constant" / "turbulenceProperties").write_text(content)
    ok("turbulenceProperties written")


# ─────────────────────────────────────────────
#  controlDict
# ─────────────────────────────────────────────
def write_controldict(cfg):
    case_dir = cfg["case_dir"]
    solver = cfg["solver"]
    content = f"""FoamFile
{{
    version     2.0;
    format      ascii;
    class       dictionary;
    location    "system";
    object      controlDict;
}}

application     {solver};
startFrom       startTime;
startTime       0;
stopAt          endTime;
endTime         500;
deltaT          1;
writeControl    timeStep;
writeInterval   50;
purgeWrite      0;
writeFormat     ascii;
writePrecision  6;
writeCompression off;
timeFormat      general;
timePrecision   6;
runTimeModifiable true;

functions
{{
    forces
    {{
        type            forceCoeffs;
        libs            (forces);
        writeControl    timeStep;
        writeInterval   10;
        patches         (airfoil);
        rho             rhoInf;
        rhoInf          1.225;
        liftDir         (0 1 0);
        dragDir         (1 0 0);
        CofR            (0 0 0);
        pitchAxis       (0 0 1);
        magUInf         {cfg["u_inf"]};
        lRef            1;
        Aref            1;
    }}
}}
"""
    (case_dir / "system" / "controlDict").write_text(content)
    ok("controlDict written")


# ─────────────────────────────────────────────
#  fvSolution
# ─────────────────────────────────────────────
def write_fvsolution(cfg):
    case_dir = cfg["case_dir"]
    if cfg["compressible"]:
        content = """FoamFile
{
    version     2.0;
    format      ascii;
    class       dictionary;
    location    "system";
    object      fvSolution;
}

solvers
{
    p
    {
        solver          GAMG;
        smoother        GaussSeidel;
        tolerance       1e-7;
        relTol          0.01;
    }
    "(U|e|k|omega)"
    {
        solver          smoothSolver;
        smoother        symGaussSeidel;
        tolerance       1e-7;
        relTol          0.1;
    }
}

SIMPLE
{
    nNonOrthogonalCorrectors 0;
    consistent      yes;
    residualControl
    {
        p               1e-4;
        U               1e-4;
        e               1e-4;
        k               1e-4;
        omega           1e-4;
    }
}

relaxationFactors
{
    fields  { p 0.3; rho 0.05; }
    equations
    {
        U       0.7;
        e       0.7;
        k       0.7;
        omega   0.7;
    }
}
"""
    else:
        content = """FoamFile
{
    version     2.0;
    format      ascii;
    class       dictionary;
    location    "system";
    object      fvSolution;
}

solvers
{
    p
    {
        solver          GAMG;
        smoother        GaussSeidel;
        tolerance       1e-7;
        relTol          0.01;
    }
    "(U|k|omega)"
    {
        solver          smoothSolver;
        smoother        symGaussSeidel;
        tolerance       1e-7;
        relTol          0.1;
    }
}

SIMPLE
{
    nNonOrthogonalCorrectors 0;
    consistent      yes;
    residualControl
    {
        p               1e-4;
        U               1e-4;
        k               1e-4;
        omega           1e-4;
    }
}

relaxationFactors
{
    fields  { p 0.3; }
    equations
    {
        U       0.7;
        k       0.7;
        omega   0.7;
    }
}
"""
    (case_dir / "system" / "fvSolution").write_text(content)
    ok("fvSolution written")


# ─────────────────────────────────────────────
#  fvSchemes
# ─────────────────────────────────────────────
def write_fvschemes(cfg):
    case_dir = cfg["case_dir"]
    content = """FoamFile
{
    version     2.0;
    format      ascii;
    class       dictionary;
    location    "system";
    object      fvSchemes;
}

ddtSchemes      { default steadyState; }
gradSchemes     { default Gauss linear; }
divSchemes
{
    default         none;
    div(phi,U)      bounded Gauss linearUpwind grad(U);
    div(phi,k)      bounded Gauss upwind;
    div(phi,omega)  bounded Gauss upwind;
    div(phi,e)      bounded Gauss upwind;
    div((nuEff*dev2(T(grad(U))))) Gauss linear;
    div(((rho*nuEff)*dev2(T(grad(U))))) Gauss linear;
}
laplacianSchemes { default Gauss linear corrected; }
interpolationSchemes { default linear; }
snGradSchemes   { default corrected; }
"""
    (case_dir / "system" / "fvSchemes").write_text(content)
    ok("fvSchemes written")


# ─────────────────────────────────────────────
#  Initial conditions (0/ folder)
# ─────────────────────────────────────────────
def write_initial_conditions(cfg):
    case_dir = cfg["case_dir"]
    u = cfg["u_inf"]
    import math
    aoa_rad = math.radians(cfg["aoa"])
    ux = u * math.cos(aoa_rad)
    uy = u * math.sin(aoa_rad)

    # U
    u_content = f"""FoamFile
{{
    version     2.0;
    format      ascii;
    class       volVectorField;
    location    "0";
    object      U;
}}

dimensions      [0 1 -1 0 0 0 0];
internalField   uniform ({ux:.4f} {uy:.4f} 0);

boundaryField
{{
    inlet       {{ type freestream; freestreamValue uniform ({ux:.4f} {uy:.4f} 0); }}
    outlet      {{ type freestream; freestreamValue uniform ({ux:.4f} {uy:.4f} 0); }}
    top         {{ type symmetryPlane; }}
    bottom      {{ type symmetryPlane; }}
    airfoil     {{ type noSlip; }}
    frontAndBack {{ type empty; }}
}}
"""
    (case_dir / "0" / "U").write_text(u_content)

    # p
    p_content = """FoamFile
{
    version     2.0;
    format      ascii;
    class       volScalarField;
    location    "0";
    object      p;
}

dimensions      [0 2 -2 0 0 0 0];
internalField   uniform 0;

boundaryField
{
    inlet       { type freestreamPressure; }
    outlet      { type freestreamPressure; }
    top         { type symmetryPlane; }
    bottom      { type symmetryPlane; }
    airfoil     { type zeroGradient; }
    frontAndBack { type empty; }
}
"""
    (case_dir / "0" / "p").write_text(p_content)

    # k and omega (turbulence)
    i = 0.05  # 5% turbulence intensity
    k_val = 1.5 * (u * i) ** 2
    omega_val = k_val ** 0.5 / (0.09 ** 0.25 * 0.1)

    k_content = f"""FoamFile
{{
    version     2.0;
    format      ascii;
    class       volScalarField;
    location    "0";
    object      k;
}}

dimensions      [0 2 -2 0 0 0 0];
internalField   uniform {k_val:.6f};

boundaryField
{{
    inlet       {{ type freestream; freestreamValue uniform {k_val:.6f}; }}
    outlet      {{ type freestream; freestreamValue uniform {k_val:.6f}; }}
    top         {{ type symmetryPlane; }}
    bottom      {{ type symmetryPlane; }}
    airfoil     {{ type kqRWallFunction; value uniform {k_val:.6f}; }}
    frontAndBack {{ type empty; }}
}}
"""
    (case_dir / "0" / "k").write_text(k_content)

    omega_content = f"""FoamFile
{{
    version     2.0;
    format      ascii;
    class       volScalarField;
    location    "0";
    object      omega;
}}

dimensions      [0 0 -1 0 0 0 0];
internalField   uniform {omega_val:.4f};

boundaryField
{{
    inlet       {{ type freestream; freestreamValue uniform {omega_val:.4f}; }}
    outlet      {{ type freestream; freestreamValue uniform {omega_val:.4f}; }}
    top         {{ type symmetryPlane; }}
    bottom      {{ type symmetryPlane; }}
    airfoil     {{ type omegaWallFunction; value uniform {omega_val:.4f}; }}
    frontAndBack {{ type empty; }}
}}
"""
    (case_dir / "0" / "omega").write_text(omega_content)
    ok("Initial conditions written (U, p, k, omega)")


# ─────────────────────────────────────────────
#  Step 3 — Extract surface features
# ─────────────────────────────────────────────
def extract_features(cfg):
    hdr("Extracting Surface Features")
    case_dir = cfg["case_dir"]
    stl_name = cfg["stl_path"].stem

    surf_feat_content = f"""FoamFile
{{
    version     2.0;
    format      ascii;
    class       dictionary;
    location    "system";
    object      surfaceFeatureExtractDict;
}}

{cfg["stl_path"].name}
{{
    extractionMethod    extractFromSurface;
    extractFromSurfaceCoeffs
    {{
        includedAngle   150;
    }}
    writeObj    yes;
}}
"""
    (case_dir / "system" / "surfaceFeatureExtractDict").write_text(surf_feat_content)

    log = case_dir / "logs" / "surfaceFeatureExtract.log"
    (case_dir / "logs").mkdir(exist_ok=True)
    info("Running surfaceFeatureExtract ...")
    r = run_cmd(f"surfaceFeatureExtract > '{log}' 2>&1", cwd=case_dir)
    if r.returncode != 0:
        warn(f"surfaceFeatureExtract had issues. See {log}")
    else:
        ok("Surface features extracted")


# ─────────────────────────────────────────────
#  Step 4 — Run meshing
# ─────────────────────────────────────────────
def run_meshing(cfg):
    hdr("Running Mesh Generation")
    case_dir = cfg["case_dir"]
    logs = case_dir / "logs"
    logs.mkdir(exist_ok=True)

    # blockMesh
    info("Running blockMesh ...")
    bm_log = logs / "blockMesh.log"
    r = run_cmd(f"blockMesh > '{bm_log}' 2>&1", cwd=case_dir)
    if r.returncode != 0:
        err(f"blockMesh failed. See {bm_log}"); sys.exit(1)
    ok("blockMesh done")

    # snappyHexMesh
    info("Running snappyHexMesh (this may take a few minutes) ...")
    shm_log = logs / "snappyHexMesh.log"
    rc = run_logged(f"snappyHexMesh -overwrite > '{shm_log}' 2>&1", shm_log, cwd=case_dir)
    if rc != 0:
        err(f"snappyHexMesh failed. See {shm_log}"); sys.exit(1)
    ok("snappyHexMesh done")

    # checkMesh
    info("Checking mesh quality ...")
    cm_log = logs / "checkMesh.log"
    run_cmd(f"checkMesh > '{cm_log}' 2>&1", cwd=case_dir)
    ok(f"Mesh check complete. See {cm_log}")


# ─────────────────────────────────────────────
#  Step 5 — Run solver
# ─────────────────────────────────────────────
def run_solver(cfg):
    hdr(f"Running Solver: {cfg['solver']}")
    case_dir = cfg["case_dir"]
    logs = case_dir / "logs"
    solver = cfg["solver"]

    solver_log = logs / f"{solver}.log"
    info(f"Launching {solver} ...")
    info("Watch residuals below (Ctrl+C to stop monitoring but keep solver running)")

    rc = run_logged(f"{solver} > '{solver_log}' 2>&1", solver_log, cwd=case_dir)

    if rc == 0:
        ok(f"{solver} completed successfully!")
    else:
        err(f"{solver} exited with errors. Check {solver_log}")


# ─────────────────────────────────────────────
#  Step 6 — Open ParaView
# ─────────────────────────────────────────────
def open_paraview(cfg):
    hdr("Opening ParaView")
    case_dir = cfg["case_dir"]

    info("Creating ParaView foam file ...")
    foam_file = case_dir / f"{case_dir.name}.foam"
    foam_file.touch()
    ok(f"Created {foam_file}")

    info("Launching ParaView ...")
    print(f"""
  {W}ParaView tips for airfoil analysis:{RST}
  {C}1.{RST} Click {W}Apply{RST} in the Properties panel
  {C}2.{RST} Change {W}Solid Color{RST} dropdown to {W}U{RST} (velocity) or {W}p{RST} (pressure)
  {C}3.{RST} Use {W}Filters → Contour{RST} to see streamlines
  {C}4.{RST} Use {W}Filters → Stream Tracer{RST} for flow visualisation
  {C}5.{RST} Change colormap to {W}Rainbow{RST} for best visualisation
""")
    subprocess.Popen(f"paraview '{foam_file}'", shell=True, cwd=case_dir)
    ok("ParaView launched!")


# ─────────────────────────────────────────────
#  Main
# ─────────────────────────────────────────────
def main():
    banner()

    # Check OpenFOAM is sourced
    if not shutil.which("blockMesh"):
        err("OpenFOAM not found. Please source your bashrc first:")
        err("  source /usr/lib/openfoam/openfoam2412/etc/bashrc")
        sys.exit(1)
    ok("OpenFOAM environment detected")

    print(f"""
{W}  Pipeline steps:{RST}
  {C}1.{RST} Enter STL file path + simulation settings
  {C}2.{RST} Build case directory structure
  {C}3.{RST} Extract surface features
  {C}4.{RST} Run blockMesh + snappyHexMesh
  {C}5.{RST} Run solver
  {C}6.{RST} Open ParaView
""")

    confirm = input(f"  {C}Ready to begin? [Y/n]: {RST}").lower()
    if confirm == "n":
        sys.exit(0)

    # Run pipeline
    cfg = get_inputs()
    build_case(cfg)
    extract_features(cfg)
    run_meshing(cfg)
    run_solver(cfg)
    open_paraview(cfg)

    print(f"\n  {G}Pipeline complete! Your airfoil case is at:{RST}")
    print(f"  {W}{cfg['case_dir']}{RST}\n")


if __name__ == "__main__":
    main()

