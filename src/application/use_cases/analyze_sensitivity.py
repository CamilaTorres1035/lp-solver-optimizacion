from domain.model.lp_model import LPModel
from domain.sensitivity.analyzer import SensitivityAnalyzer, SensitivityReport
from domain.solver.big_m_simplex import BigMSimplexSolver
from domain.solver.solution import SolutionStatus


def analyze_sensitivity(model: LPModel) -> SensitivityReport:
    """Calcula sensibilidad usando siempre la base final de Gran M."""
    solution = BigMSimplexSolver().solve(model)

    if solution.status != SolutionStatus.OPTIMA:
        raise ValueError("El modelo no tiene una solución óptima.")

    return SensitivityAnalyzer().analyze(model, solution)