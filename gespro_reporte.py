"""
GESPRO 2026 — Generador de reporte interactivo HTML
Uso: python gespro_reporte.py [ruta_archivo.xlsx]
Salida: <archivo>_reporte.html (mismo directorio)

El código vive en el paquete metricas_taller_mtto_int/
(config, carga, metricas, reporte) y la plantilla del HTML en template/.
"""

import sys
from pathlib import Path

from metricas_taller_mtto_int import cargar_datos, generar_html

if __name__ == "__main__":
    entrada = sys.argv[1] if len(sys.argv) > 1 else "GESPRO-2026.xlsx"
    salida  = str(Path(entrada).with_name(Path(entrada).stem + "_reporte.html"))
    df = cargar_datos(entrada)
    generar_html(df, salida)
