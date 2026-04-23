# OpenFOAM CFD Automation Pipeline

Automated Python pipeline for running airfoil CFD simulations in OpenFOAM 2412 on Ubuntu.

## What it does
- Browse and copy OpenFOAM tutorials via interactive menu
- Import any SolidWorks STL and run a full CFD simulation automatically
- Generate NACA 4-digit airfoil STL files for testing
- Monitor solver residuals live in terminal
- Opens results in ParaView automatically

## Scripts
- `openfoam_launcher.py` — Tutorial browser and solver launcher
- `airfoil_pipeline.py` — Full STL to simulation pipeline
- `airfoil_helper.py` — STL file finder and NACA STL generator

## Requirements
- OpenFOAM 2412 (ESI/OpenCFD)
- Ubuntu 24
- Python 3
- ParaView 5.11

## Setup
```bash
source /usr/lib/openfoam/openfoam2412/etc/bashrc
echo 'alias foam-launch="python3 ~/OpenFOAM/scripts/openfoam_launcher.py"' >> ~/.bashrc
echo 'alias foam-airfoil="python3 ~/OpenFOAM/scripts/airfoil_pipeline.py"' >> ~/.bashrc
echo 'alias foam-helper="python3 ~/OpenFOAM/scripts/airfoil_helper.py"' >> ~/.bashrc
source ~/.bashrc
```

## Usage
```bash
foam-launch    # Tutorial launcher menu
foam-airfoil   # Airfoil pipeline  
foam-helper    # STL file finder + NACA generator
```

## Research
Built to support a computational study comparing NACA 0012, 2412, and 4412
airfoils at Re = 2×10⁵ using k-omega SST turbulence model in OpenFOAM.

## Acknowledgements
Python automation scripts developed with AI assistance (Claude by Anthropic).
CFD methodology, simulation setup, and research direction by khanr.
