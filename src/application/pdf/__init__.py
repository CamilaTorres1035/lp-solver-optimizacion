"""
Exportación del procedimiento a PDF (HU-13; decisiones 11, 16 y 17 del Notion).

Cómo se arma un PDF, de arriba hacia abajo:

    export_tab (botón)  ->  use_cases/export_pdf.export_pdf()
                                 |
                                 |-- document.build_document()   QUÉ va en el PDF (lista de bloques)
                                 |
                                 '-- renderer.render_pdf()       CÓMO se dibuja cada bloque con fpdf2
                                         |-- rich_text      párrafos y viñetas con negrita y fórmulas
                                         |-- math_layout    fórmulas LaTeX -> glifos de la fuente de LaTeX
                                         |-- tableau_pdf    tableau partido en bloques de columnas
                                         '-- plot_pdf       figura del método gráfico (SVG con matplotlib)

Módulos:
- document.py    : QUÉ va en el PDF (bloques de contenido). Puro: no usa fpdf2 ni matplotlib, por eso se
                   prueba sin generar ningún PDF.
- renderer.py    : dibuja los bloques con fpdf2 (A4 horizontal, encabezados, tablas, figura, pie de página).
- rich_text.py   : escribe una línea con texto, **negrita** y $fórmulas$, partiéndola en renglones y
                   alineando todo por la línea base.
- math_layout.py : convierte LaTeX en glifos (cada símbolo con su posición) usando matplotlib, y LaTeX en
                   texto plano para cuando matplotlib no está.
- tableau_pdf.py : dibuja el tableau; si no cabe a lo ancho lo parte en bloques que repiten "Ec #" y "VB".
- plot_pdf.py    : dibuja la figura del método gráfico a partir del GraphicalResult ya calculado.

fpdf2 y matplotlib se importan solo dentro de estas funciones (importación perezosa): el resto de la app
arranca y funciona aunque no estén instalados.
"""
