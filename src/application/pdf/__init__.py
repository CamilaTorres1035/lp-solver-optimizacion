"""
Exportación del procedimiento a PDF (HU-13, decisiones 11, 16 y 17).

- document.py    : QUÉ va en el PDF (bloques de contenido). Puro, sin fpdf2 ni matplotlib
- math_layout.py : LaTeX -> mathtext -> glifos vectoriales alineados por línea base (caché LRU) y LaTeX -> texto plano (respaldo)
- rich_text.py   : líneas con texto, negrita y fórmulas, alineadas por línea base
- tableau_pdf.py : tableau en bloques de columnas con Ec # y VB repetidas y los colores del pivote
- plot_pdf.py    : figura del método gráfico a partir de GraphicalResult (sin recalcular geometría)
- renderer.py    : dibuja los bloques con fpdf2

fpdf2 y matplotlib se importan solo aquí (perezosamente): el resto de la app funciona sin ellos.
"""
