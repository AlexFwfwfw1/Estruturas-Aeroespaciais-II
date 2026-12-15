
# Fuselage Composite Structural Analysis and Optimization

This project is a composite structural analysis of a fixed-geometry aircraft tail cone using partial structural idealization. It is a university project from Aerospace Structures II, originally done in Excel and extended in functionality and precision with a Python implementation, including parametric, evolutionary, genetic (`pymoo`), and decomposed lamination-parameter optimization algorithms.


## Python environment

Use Python 3.12 or 3.13. From the repository directory, create and activate a virtual environment, then install the dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows, activate with `.venv\Scripts\activate` instead. The local `.venv` directory is ignored by Git.

Run the analysis or optimizers from the source directory:

```bash
cd "Source Code"
python Main.py
python Otimizacao_Decomposta.py
python Otimizacao.py
```

## Autores
- [Alexandre Oliveira](https://www.github.com/AlexFwfwfw1)
- Filipe Soares 
- Manuel Alves 

## Description
The engine can:
- Calculate the equivalent properties of composite laminates for a set of materials and ply orientations.
- Calculate section inertial and elastic properties along the tapered tail cone.
- Analyze direct stresses, shear flows, failure indices (Maximum Stress, Tsai-Hill, and Hoffman), and safety factors using partial structural idealization.
- Calculate bending deflection, bending slope, and tip torsion.

The optimization algorithms implemented are:
- Decomposed optimization (`Otimizacao_Decomposta.py`): enumerates skin ply counts by objective value, applies lamination-parameter stiffness relaxation (`SLSQP`), searches continuous balanced angles (`Nelder-Mead`), and bisects longeron area.
- Mixed-variable genetic algorithm (`Otimizacao.py`): continuous or discrete balanced ply angles with `pymoo`.
- Legacy parametric and custom evolutionary studies (`Estudo_Parametrico.py`, `Estudo_Parametrico_Espessura.py`, `Altoritmo_(R)Evolucionario.py`).


The theory is described from the book:
01. Gamboa. P.V., Apontamentos da unidade curricular - Estruturas Aeroespaciais II, 390
acetatos, UBI, 2022.
02. T. Megson; “Aircraft Structures for Engineering Students”; 6th Edition; Butterworth-
Heinemann; 2017.
03. Bruce K. Donaldson; “Analysis of Aircraft Structures: An Introduction”; McGraw-Hill;
1993.
04. David Peery; “Aircraft Structures, (2nd ed.)”; McGraw-Hill; 1982.
05. Sun, C.T.; “Mechanics of Aircraft Structures”; Wiley-Interscience; 1998.
06. Dowling, N.E.; “Mechanical Behavior of Materials: Engineering Methods for
Deformation, Fracture and Fatigue – 2nd Edition”; Prentice Hall; New Jersey, USA;
1999.
07. Suresh, S.; “Fatigue of Materials – 2nd Edition”; Cambridge University Press;
Cambridge, U.K.; 1998.
08. Baker, A., Stuart, D., Kelly, D. (Editors); “Composite Materials for Aircraft Structures –
2nd Edition”; AIAA Education Series; 2004.
09. Carlos A. G. Moura Branco; Mecânica dos Materiais (3ª ed.); Fund. Calouste
Gulbenkian; 1998.
