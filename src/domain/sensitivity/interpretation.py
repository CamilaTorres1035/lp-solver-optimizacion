from fractions import Fraction

from utils.formatting import FRACTION_MODE, latex_number, latex_var


"""
    las funciones convierten los resultados numéricos del analizador en frases con 
    números escritos en LaTeX. 
    Cada una devuelve un str; la interfaz puede mostrar esos textos como viñetas.
"""


def _latex_limit(value: Fraction | None, *, is_lower: bool, number_format: str = FRACTION_MODE) -> str:
    """ Formatea el extremo de un rango """
    if value is None:
        return r"-\infty" if is_lower else r"+\infty"
    return latex_number(value, number_format)


def _latex_interval(
    lower_limit: Fraction | None,
    upper_limit: Fraction | None,
    number_format: str = FRACTION_MODE,
) -> str:
    """ Formatea el intervalo completo usando la función anterior"""
    lower = _latex_limit(lower_limit, is_lower=True, number_format=number_format)
    upper = _latex_limit(upper_limit, is_lower=False, number_format=number_format)
    return rf"[{lower},\ {upper}]"


def interpret_variable(
    name: str,
    final_value: Fraction,
    reduced_cost: Fraction,
    objective_coefficient: Fraction,
    lower_limit: Fraction | None,
    upper_limit: Fraction | None,
    number_format: str = FRACTION_MODE,
) -> str:
    """
        Recibe los datos que analyze() calculó para una variable: 
        su nombre, valor final, costo reducido, coeficiente de costo y límites del coeficiente.

        number_format (opcional, agregado para el PDF de HU-13): "Fracción" o "Decimal". Por
        defecto es Fracción, así que las llamadas que no lo pasan (el analizador) siguen igual.
    
    """
    index = name[1:] if name.startswith("x") else name
    variable = latex_var(name)
    coefficient = rf"c_{{{index}}}"
    interval = _latex_interval(lower_limit, upper_limit, number_format)

    return (
        f"${coefficient} \\in {interval}$ sin que cambie la solución óptima. "
        f"El valor final de ${variable}$ es ${latex_number(final_value, number_format)}$; "
        f"su coeficiente actual es "
        f"${coefficient}={latex_number(objective_coefficient, number_format)}$ y su costo "
        f"reducido es ${latex_number(reduced_cost, number_format)}$."
    )


def interpret_constraint(
    name: str,
    final_value: Fraction,
    shadow_price: Fraction,
    rhs: Fraction,
    lower_limit: Fraction | None,
    upper_limit: Fraction | None,
    slack: Fraction,
    is_active: bool,
    number_format: str = FRACTION_MODE,
) -> str:

    """
        Recibe los datos calculados para una restricción: 
        actividad final, precio sombra, RHS, rango, holgura/exceso y si está activa.

        number_format (opcional, agregado para el PDF de HU-13): "Fracción" o "Decimal"; por
        defecto Fracción, como antes.
    """
    index = name[1:] if name.startswith("R") else name
    constraint = latex_var(name)
    rhs_symbol = rf"b_{{{index}}}"
    interval = _latex_interval(lower_limit, upper_limit, number_format)

    interpretation = (
        f"Si ${rhs_symbol}$ cambia dentro de ${interval}$, cada unidad "
        f"adicional cambia $Z$ en ${latex_number(shadow_price, number_format)}$ "
        f"(precio sombra). La actividad final de ${constraint}$ es "
        f"${latex_number(final_value, number_format)}$ y su lado derecho actual es "
        f"${latex_number(rhs, number_format)}$."
    )

    if is_active:
        return interpretation + f" La restricción ${constraint}$ está activa."

    return (
        interpretation
        + f" La restricción ${constraint}$ es inactiva: su holgura/exceso es "
        f"${latex_number(slack, number_format)}$, no es limitante y su precio sombra es "
        f"${latex_number(shadow_price, number_format)}$."
    )