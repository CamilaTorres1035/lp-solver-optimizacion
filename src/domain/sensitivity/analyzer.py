from dataclasses import dataclass
from typing import Any, Mapping, Sequence, Tuple
from src.domain.solver.solution import Solution, BasisInfo
from src.domain.model.lp_model import LPModel
from fractions import Fraction
from domain.solver.symbolic import ValorM
from domain.solver.step import Step
from .interpretation import interpret_constraint, interpret_variable
from domain.model.enums import Relation

@dataclass(frozen=True)
class VariableSensitivity:
    """
    Clase que representa los resultados de una variable de decisión: 
    su valor final, 
    costo reducido, 
    coeficiente objetivo, 
    límites del rango e 
    interpretación.
    
    """
    name: str
    final_value: Fraction
    reduced_cost: Fraction
    objective_coefficient: Fraction
    lower_limit: Fraction | None # None si el límite es infinito
    upper_limit: Fraction | None
    interpretation: str

@dataclass(frozen=True)
class ConstraintSensitivity:
    """
    Clase con los resultados de una restricción: 
    su valor final, 
    precio sombra, 
    lado derecho, 
    límites de factibilidad, 
    si está activa e interpretación.
    
    """
    name: str
    final_value: Fraction
    shadow_price: Fraction
    rhs: Fraction
    lower_limit: Fraction | None # None si el límite es infinito
    upper_limit: Fraction | None
    is_active: bool
    interpretation: str

@dataclass(frozen=True)
class SensitivityReport:
    """
    Clase del informe completo. 
    Agrupa las filas de variables, 
    las filas de restricciones y notas generales, 
    como una artificial básica en cero o degeneración.
    """
    variables: Tuple[VariableSensitivity, ...]
    constraints: Tuple[ConstraintSensitivity, ...]
    notes: Tuple


class SensitivityAnalyzer:
    """
        Servicio del dominio que calcula el análisis de sensibilidad a partir del modelo y una solución.
    """

    def analyze(self, model: LPModel, solution: Solution) -> SensitivityReport:
        """Coordina el cálculo de las filas y notas del informe de sensibilidad.

        `solution` debe ser el resultado óptimo de Gran M. El caso de uso debe
        obtenerlo, aunque el usuario haya elegido otro método de solución, porque
        el método gráfico no proporciona `BasisInfo`.

        Raises:
            ValueError: si la solución no es óptima o no contiene la base final
                        necesaria para los cálculos.
        """
        if solution.status.name != "OPTIMA":
            raise ValueError("El análisis de sensibilidad requiere una solución óptima.")

        basis_info = solution.basis_info
        if basis_info is None:
            raise ValueError(
                "El análisis de sensibilidad requiere la base final de Gran M."
            )

        if not solution.steps:
            raise ValueError(
                "La solución de Gran M no contiene el tableau final."
            )

        final_step = solution.steps[-1]
        decision_values = dict(solution.values)

        # Las columnas R1, R2, ... del tableau corresponden a variables artificiales.
        artificial_names = {
            label
            for label in final_step.column_labels
            if label.startswith("R") and label[1:].isdigit()
        }

        # Obtiene el RHS de cada fila básica.
        basic_values = tuple(
            Fraction(final_step.tableau[row + 1][-1])
            for row in range(len(basis_info.basic_variables))
        )

        # Busca variables artificiales que permanezcan en la base con valor cero
        # Si hay alguna, activa ingore_m, para ignorar M en los cálculos simbólicos
        artificial_basic_zero = tuple(
            name
            for row, name in enumerate(basis_info.basic_variables)
            if name in artificial_names and basic_values[row] == 0
        )
        ignore_m = bool(artificial_basic_zero)

        notes = [
            "El precio sombra solo es válido dentro del rango reportado para el lado derecho."
        ]

        if artificial_basic_zero:
            names = ", ".join(artificial_basic_zero)
            notes.append(
                f"La(s) variable(s) artificial(es) {names} permanece(n) en la base con valor 0. "
                "se ignora(n) en los rangos según la regla de sensibilidad."
            )

        if any(value == 0 for value in basic_values):
            notes.append(
                "La solución es degenerada; los rangos de sensibilidad pueden no ser únicos."
            )

        variable_rows = []
        for variable_index in range(model.n_variables): # Recorre variables de decisión del modelo
            # Calcula costo reducido e intervalo de optimalidad del coeficiente de costo
            name = model.variable_name(variable_index) # Nombre de la variable
            final_value = decision_values[name] # Valor final de la solución

            # Costo reducido
            reduced_cost = self._reduced_cost(
                step=final_step,
                variable_name=name,
                sense_factor=basis_info.sense_factor,
                ignore_m=ignore_m,
            )
            # Rango de optimalidad de los coeficientes de costo
            lower_limit, upper_limit = self._optimality_range(
                model=model,
                step=final_step,
                variable_index=variable_index,
                sense_factor=basis_info.sense_factor,
                artificial_names=artificial_names,
                ignore_m=ignore_m,
            )
            # Coeficiente en la función objetivo
            objective_coefficient = model.objective[variable_index]
            # Formatear interpretación
            interpretation = interpret_variable(
                name,
                final_value,
                reduced_cost,
                objective_coefficient,
                lower_limit,
                upper_limit,
            )

            variable_rows.append(
                VariableSensitivity(
                    name=name,
                    final_value=final_value,
                    reduced_cost=reduced_cost,
                    objective_coefficient=objective_coefficient,
                    lower_limit=lower_limit,
                    upper_limit=upper_limit,
                    interpretation=interpretation,
                )
            )

        constraint_rows : list[ConstraintSensitivity] = []
        # Construye una fila de reporte por cada restricción
        for constraint_index, constraint in enumerate(model.constraints):
            name = model.constraint_name(constraint_index) # Nombre de la restricción

            # Valor final: significa el valor del lado izquierdo de la restricción al evaluar la solución óptima.
            final_value = sum(
                (
                    coefficient * decision_values[model.variable_name(variable_index)]
                    for variable_index, coefficient in enumerate(
                        constraint.coefficients
                    )
                ),
                Fraction(0),
            )

            # Dependiendo del tipo de restricción, calcula cuánto márgen queda hasta el límite
            if constraint.relation == Relation.LESS_EQUAL:
                slack = constraint.rhs - final_value
            elif constraint.relation == Relation.GREAT_EQUAL:
                slack = final_value - constraint.rhs
            else:
                slack = abs(final_value - constraint.rhs)

            is_active = slack == 0 # Restricción es activa si su holgura o exceso vale cero

            # Precio sombra de la restricción
            shadow_price = self._shadow_price(
                model=model,
                basis_info=basis_info,
                constraint_index=constraint_index,
                artificial_names=artificial_names,
                ignore_m=ignore_m,
            )
            # Intervalo de factibilidad del lado derecho
            lower_limit, upper_limit = self._feasibility_range(
                model=model,
                step=final_step,
                basis_info=basis_info,
                constraint_index=constraint_index,
                artificial_names=artificial_names,
            )

            # Formateo de la interpretación
            interpretation = interpret_constraint(
                name,
                final_value,
                shadow_price,
                constraint.rhs,
                lower_limit,
                upper_limit,
                slack,
                is_active,
            )

            # Añadir análisis de sensibilidad de la restricción a la lista.
            constraint_rows.append(
                ConstraintSensitivity(
                    name=name,
                    final_value=final_value,
                    shadow_price=shadow_price,
                    rhs=constraint.rhs,
                    lower_limit=lower_limit,
                    upper_limit=upper_limit,
                    is_active=is_active,
                    interpretation=interpretation,
                )
            )

        return SensitivityReport(
            variables=tuple(variable_rows),
            constraints=tuple(constraint_rows),
            notes=tuple(notes),
        )
    def _optimality_range(self, 
                          model: LPModel,
                          step: Step,
                          variable_index: int,
                          sense_factor: int,
                          artificial_names: set[str],
                        ignore_m: bool) -> Tuple[Fraction | None, Fraction | None]:
        """
            Este método calcula, para una variable de decisión, el intervalo de valores
            permitidos para su coeficiente objetivo. Corresponde al rango de optimalidad de cj.

            model: el modelo original. Sirve para obtener el coeficiente actual y nombre de variable.

            step: se usa para obtener el tablero final de Simplex.

            variable_index: índice de la variable en el modelo (contando desde cero). Ej: x1 tiene index 0.

            sense_factor: 1 para Max, -1 para Min. Gran M calcula internamente como Max; para Min transforma los coeficientes del objetivo invirtiendo el signo.

            artificial_names: sirve para excluir las columnas artificiales de las pruebas.

            ignore_m: se pasa a _row0_number, que convierte celdas posiblemente simbólicas ValorM a fracciones según la regla de las artificiales en cero.
        
            Devuelve (límite_inferior, límite_superior) en el problema original. Si un límite no existe, devuelve None: abajo representa inf negativo, arriba representa inf positivo.
        """

        variable_name = model.variable_name(variable_index) # Nombre de la variable.

        """
        Coeficiente objetivo actual en forma interna de maximización. 
        Para Max queda igual y para Min cambia de signo.
        """
        internal_coefficient = sense_factor * model.objective[variable_index]

        lower_delta, upper_delta = None, None # Límites para el cambio Delta Cj

        ## CASO 1: Variable no básica
        """
            1. Obtener el costo reducido de la variable.
            2. Determinar el rango permisible: [- inf, coef actual + costo reducido]

        """
        if variable_name not in step.basic_variables:
            reduced_cost = self._reduced_cost(
                step= step,
                variable_name= variable_name,
                sense_factor= sense_factor,
                ignore_m= ignore_m
            )

            # Costo reducido adaptado para cálculos internos del algoritmo (versión de maximización)
            reduced_cost_internal = reduced_cost * sense_factor
            upper_delta = reduced_cost_internal

        ## CASO 2: Variable básica
        else:
            # Renglón (número) de la variable
            basic_row = step.basic_variables.index(variable_name) + 1 # Se suma 1 porque los renglones de restricciones inician desde 1
            
            # Permite descartar las variables básicas, el algoritmo requiere las NO básicas
            basic_names = set(step.basic_variables)

            """
                El siguiente ciclo itera desde la columna de la primera variable no básica
                hasta la última variable no básica del tablero. Omite la columna de Z y la columna
                del lado derecho.
            """
            for k, name in enumerate(step.column_labels[1: -1], start= 1): 
                if name in basic_names or name in artificial_names:
                    continue # Omitimos cualquier variable básica o artificial

                # 1. Se obtiene el costo reducido de la variable (coeficiente del renglón 0)
                reduced_cost = self._reduced_cost(
                    step, name, sense_factor, ignore_m
                )
                # Igual al caso 1, usamos la versión maximizada dentro del algoritmo
                reduced_cost_internal = sense_factor * reduced_cost

                # 2. Obtenemos el valor de la celda [fila de la variable básica, columna de la no básica]
                row_coefficient = Fraction(step.tableau[basic_row][k])

                # Se realiza el despeje del delta Cj (Para más información, consulte análisis de sensibilidad en la carpeta docs)
                # Se combinan los límites hallados para establecer el intervalo de variación permitido.
                if row_coefficient > 0:
                    bound = - reduced_cost_internal / row_coefficient # La división entre dos objetos Fraction produce un Fraction
                    lower_delta = bound if lower_delta is None else max(lower_delta, bound)
                elif row_coefficient < 0:
                    bound = reduced_cost_internal / abs(row_coefficient)
                    upper_delta = bound if upper_delta is None else min(upper_delta, bound)

        # Se definen los límites del coeficiente
        lower_internal = None if lower_delta is None else internal_coefficient + lower_delta
        upper_internal = None if upper_delta is None else internal_coefficient + upper_delta

        if sense_factor == 1: 
            # Si el problema es de maximización, no es necesario realizar transformaciones
            return lower_internal, upper_internal
        else:
            # Si no, el intervalo se ajusta al caso original de minimización
            return (
                None if upper_internal is None else -upper_internal,
                None if lower_internal is None else -lower_internal,
                )

    def _feasibility_range(self,
                           model: LPModel,
                           step: Step,
                           basis_info: BasisInfo,
                           constraint_index: int,
                           artificial_names: set[str],
                           ) -> Tuple[Fraction | None, Fraction | None]:
        """
            Este método implementa los pasos del rango de factibilidad 
            descritos en el documento de análisis de sensibilidad:
            variar un lado derecho (b_i), 
            comprobar que las variables básicas sigan siendo no negativas y 
            expresar el intervalo final en el problema original.

            - model: el modelo tal como lo ingresó el usuario. De aquí sale el lado derecho original.
            - step:  el tablero final de Simplex. De aquí sale cuánto vale actualmente cada variable básica.
            - basis_info: la información de la base final, en particular B^-1, el orden de las restricciones y si alguna se volteó por tener RHS negativo.
            - constraint_index: cuál restricción se analiza, es un índice desde cero. El índice original que se muestra al usuario empieza en uno.
            - artificial_names: los nombres de las variables artificiales que se deben ignorar.

            Devuelve (límite_inferior, límite_superior) del RHS original. None representa un extremo sin límite: 
            en la posición inferior representa (-inf), y en la superior (+inf).
        """
        # Seleccionar la restricción y su columna en B^-1
        constraint = model.constraints[constraint_index] # Selecciona la restricción a analizar
        basis_column = basis_info.row_to_constraint.index(constraint.original_index) # Busca la columna de B^-1 asociada con esa restricción

        # Límites del cambio de delta bi
        lower_delta : Fraction | None = None
        upper_delta : Fraction | None = None

        for row , name in enumerate(basis_info.basic_variables):
            basic_value = Fraction(step.tableau[row + 1][-1]) # Obtiene el lado derecho del renglón
            if name in artificial_names and basic_value == 0:
                # Ignora la variable artificial básica en cero
                continue

            # Lee el coeficiente en la columna de B^-1
            coefficient = basis_info.basis_inverse[row][basis_column]

            # Resolver la desigualdad
            if coefficient > 0:
                # Si el coeficiente es positivo, se obtiene un límite inferior
                bound = - basic_value / coefficient
                lower_delta = bound if lower_delta is None else max(lower_delta, bound)
            elif coefficient < 0:
                # Si el coeficiente es positivo, se obtiene un límite superior
                bound = basic_value / abs(coefficient)
                upper_delta = bound if upper_delta is None else min(upper_delta, bound)

        # Intervalo permisible de la variación delta bi
        delta_min = lower_delta
        delta_max = upper_delta

        rhs_was_flipped = basis_info.rhs_sign_flipped[constraint_index]
        rhs_sign = -1 if rhs_was_flipped else 1
        rhs_internal = rhs_sign * constraint.rhs

        # Rango de factibilidad del RHS interno (el que está transformado para casos de minimización)
        rhs_internal_min = None if delta_min is None else rhs_internal + delta_min
        rhs_internal_max = None if delta_max is None else rhs_internal + delta_max

        if rhs_was_flipped:
            return (
                None if rhs_internal_max is None else - rhs_internal_max,
                None if rhs_internal_min is None else -rhs_internal_min,
            )

        return rhs_internal_min, rhs_internal_max
        
        
    def _reduced_cost(self, step: Step, variable_name: str, sense_factor: int, ignore_m: bool) -> Fraction:
        """
            Devuelve el costo reducido de una variable.
            El costo reducido de una variable básica es 0.

            - step: paso del Simplex, tomado de solution.steps

            - variable_name: el nombre de la variable que se analiza, por ejemplo "x1". 
            Se obtiene normalmente con model.variable_name(j).

            - sense_factor: el factor de sentido de optimización de solution.basis_info.sense_factor 
            1 para Maximizar y -1 para Minimizar. En minimización se usa para devolver el costo 
            reducido al sentido original del usuario.

            - ignore_m: indica si, según la regla de la artificial básica en cero, se debe ignorar el término simbólico (M)
        """
        if variable_name in step.basic_variables:
            # Variable básica tiene costo reducido 0
            return Fraction(0)

        # Variable no básica: su valor en el renglón 0 del tablero
        column = step.column_labels.index(variable_name) # índice de la columna de la variable
        internal_value = self._row0_number(step.tableau[0][column], ignore_m=ignore_m)

        return sense_factor * internal_value # Devuelve el costo reducido en el sentido original
    
    def _row0_number(self, value: Fraction | ValorM, ignore_m: bool) -> Fraction:
        """
            Toma una celda del renglón 0 y obtiene el número real que necesita el cálculo de sensibilidad.

            value: el valor de la celda, puede ser o bien una fracción o un término aM + b
            ignore_m: sirve para indicar si se ignora el valor del coeficiente de M
        """
        if isinstance(value, ValorM):
            if value.m_coeff != 0 and not ignore_m:
                raise ValueError("El renglón 0 conserva un término M inesperado.")

            return value.constant

        return Fraction(value)

    def _shadow_price(self, model: LPModel, 
                      basis_info: BasisInfo, 
                      constraint_index: int, 
                      artificial_names: set[str], 
                      ignore_m: bool) -> Fraction:
        """
            La función busca el precio sombra de una restricción, usando 
            la base final de Gran M y convirtiendo el resultado al modelo original.

            - model: es el modelo original, de aquí salen los coeficientes objetivo y las restricciones.
            - basis_info: la base final, la matriz B^-1, el sentido del objetivo y las marcas de RHS volteados.
            - constraint_index: qué restricción se analiza, es un índice desde cero.
            - artificial_names: nombres como R1 y R2, ayudan a reconocer artificiales entre las variables básicas.
            - ignore_m: indica si se puede ignorar la parte simbólica (M), según la regla para artificiales básicas en cero.
        """
        # Restricción cuyo precio sombra se desea obtener
        constraint = model.constraints[constraint_index]

        # Se busca en qué columna de la matriz B^-1 (basis_inverse) corresponde esa restricción original
        # el resultado es un índice desde cero.
        basis_column = basis_info.row_to_constraint.index(constraint.original_index)

        # Se asocia cada variable de decisión con su coeficiente interno (transformado)
        # en la F.O

        decision_costs = {model.variable_name(j): basis_info.sense_factor * model.objective[j] for j in range(model.n_variables)}

        """
            Construcción del vector fila que contiene
            los coeficientes de las variables básicas 
            que quedaron en la base óptima, tomados de la función 
            objetivo original (transformada en caso de minimización)
        """
        c_b : list[Fraction | ValorM] = []

        for name in basis_info.basic_variables:
            # Recorre las variables básicas una por una en orden
            if name in decision_costs:
                # Si la variable es de decisión, se agrega su coeficiente interno
                c_b.append(decision_costs[name])
            elif name in artificial_names:
                # Si es artificial, se agrega -M, que es su costo en la F.O interna de Gran M
                c_b.append(ValorM(0, -1))
            else:
                # Si es hogura o exceso, su coeficiente objetivo es cero.
                c_b.append(Fraction(0))

        """
            Multiplicación matricial:
            c_B multiplicado por la columna de B⁻¹ de la restricción elegida.
        """
        shadow_sum: Fraction | ValorM = Fraction(0)
        for row, basic_cost in enumerate(c_b):
            shadow_sum += basic_cost * basis_info.basis_inverse[row][basis_column]

        # Quitar el término simbólico
        shadow_internal = self._row0_number(shadow_sum, ignore_m)

        # Volver a los signos del problema original
        rhs_sign = -1 if basis_info.rhs_sign_flipped[constraint_index] else 1

        return basis_info.sense_factor * rhs_sign * shadow_internal