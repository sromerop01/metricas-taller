"""
GESPRO 2026 — Correlación de variables de las intervenciones
Uso: python gespro_correlacion.py [ruta_archivo.xlsx]
Salida: <archivo>_correlacion.png y <archivo>_correlacion.xlsx (mismo directorio)

El cálculo vive en metricas_taller_mtto_int/correlacion.py.
"""

import sys
from pathlib import Path

from metricas_taller_mtto_int import cargar_datos
from metricas_taller_mtto_int.correlacion import analizar_correlacion

if __name__ == "__main__":
    entrada = sys.argv[1] if len(sys.argv) > 1 else "GESPRO-2026.xlsx"
    base = str(Path(entrada).with_name(Path(entrada).stem))
    df = cargar_datos(entrada)
    analizar_correlacion(df, base)
