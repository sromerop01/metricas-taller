"""Referencias de costeo y constantes del reporte.

Este es el único módulo pensado para editarse a mano a medida que se
consigan más datos (cotizaciones externas, actualización del modelo anual).
"""

# Costo de referencia por intervención si se contratara con un proveedor externo.
# Agregar una entrada por familia cuando se consiga una cotización externa confiable.
BENCHMARKS_EXTERNOS = {
    "Instrumentos Ópticos": 240000,
    # Hoja "Equipos de calentamiento" de GESPRO
    "Equipos de calentamiento": 150000,
}

# Precio externo con el que la página de Viabilidad valora los servicios de las
# familias que no tienen cotización propia en BENCHMARKS_EXTERNOS. Es la
# cotización de "Equipos generales" (hoja "Generales" de GESPRO) y el dato más
# incierto del índice: reemplazarlo en cuanto haya cotizaciones por familia.
PRECIO_EXTERNO_GENERAL = 559_128

# ─── MODELO 2025 (histórico, solo para comparar) ────────────────────────────
# Hoja "Mantenimiento taller 2025" de Costeo_Familia_equipos_MTTO_PREVENTIVO.xlsx:
# $65.192.289 de costo total (1 auxiliar + área + insumos + EPP + 5% indirectos)
# repartido entre los 175 mantenimientos realizados ese año.
MODELO_2025 = {
    "costo_anual": 65_192_289,
    "mantenimientos": 175,
}

# ─── MODELO DEL AÑO EN CURSO (se calcula en tiempo real) ────────────────────
# El costo cargado 2026 NO es una constante: metricas.py acumula el costo del
# personal por los días realmente trabajados + los otros costos prorrateados,
# y lo divide entre los equipos atendidos a la fecha de los datos.

# Personal del taller: costo mensual y período de vinculación, con fechas
# "aaaa-mm-dd" y ambas inclusive. Solo se cuenta lo trabajado hasta la fecha
# de corte de los datos, así que "fin" puede ser la fecha de terminación del
# contrato aunque aún no haya llegado. Si alguien se queda más tiempo, basta
# con cambiar su "fin"; si entra una persona nueva, se agrega una línea.
PERSONAL_ACTUAL = [
    # Equipo inicial: 5 personas desde febrero; 2 salieron al terminar julio
    {"rol": "Persona 1", "costo_mensual": 1_750_000, "inicio": "2026-02-01", "fin": "2026-12-15"},
    {"rol": "Persona 2", "costo_mensual": 1_750_000, "inicio": "2026-02-01", "fin": "2026-12-15"},
    {"rol": "Persona 3", "costo_mensual": 1_750_000, "inicio": "2026-02-01", "fin": "2026-12-15"},
    {"rol": "Persona 4", "costo_mensual": 1_750_000, "inicio": "2026-02-01", "fin": "2026-07-31"},
    {"rol": "Persona 5", "costo_mensual": 1_750_000, "inicio": "2026-02-01", "fin": "2026-07-31"},
    # Ingresos de agosto (la fecha de la tercera persona se asumió igual a
    # la de las otras dos: 21 de agosto) y de septiembre
    {"rol": "Persona 6", "costo_mensual": 1_750_000, "inicio": "2026-08-21", "fin": "2026-12-15"},
    {"rol": "Persona 7", "costo_mensual": 1_750_000, "inicio": "2026-08-21", "fin": "2026-12-15"},
    {"rol": "Persona 8", "costo_mensual": 1_750_000, "inicio": "2026-08-21", "fin": "2026-12-15"},
    {"rol": "Persona 9", "costo_mensual": 1_750_000, "inicio": "2026-09-10", "fin": "2026-12-15"},
]

# Otros costos anuales del taller (área $241.667 + insumos $9.000.000 + EPP
# $66.228, tomados del modelo 2025 mientras se actualiza el costeo 2026).
# Se prorratean por la fracción del año transcurrida.
OTROS_COSTOS_ANUAL = 9_307_895

# Indirectos por reglamentación de extensión (5% de los costos directos)
PCT_INDIRECTOS = 0.05

# Paleta de las gráficas del reporte
COLORES = ["#378ADD","#1D9E75","#EF9F27","#E24B4A","#7F77DD","#D85A30","#B4B2A9","#BA7517","#3B8BD4","#0C447C"]
