"""Referencias de costeo y constantes del reporte.

Este es el único módulo pensado para editarse a mano a medida que se
consigan más datos (cotizaciones externas, actualización del modelo anual).
"""

# ─── PRECIOS EXTERNOS ───────────────────────────────────────────────────────
# Lo que cobraría un proveedor externo por cada servicio, sin IVA. Se usa la primera
# regla que cumpla: "familia" y "tipo" deben ser iguales; "equipo" es un texto que se
# busca en el nombre del equipo (expresión regular); "placa" es la de un solo equipo,
# para cuando la cotización es de ese mismo equipo. Las dos últimas reglas aplican a
# todo lo que no entró antes. Al conseguir una cotización, agregar o corregir su regla.
#
# "respaldo" dice de dónde sale el precio:
#   "cotizacion" hay una cotización de ese tipo de equipo
#   "parecido"   supuesto: se usa el precio cotizado de un trabajo parecido
#   "costeo"     está en el archivo de costeo, sin cotización
PRECIO_VISITA = 151_261  # una visita de diagnóstico: $180.000 con IVA (Yamata, 31/07/2026)

PRECIOS_EXTERNOS = [
    # Dar de baja también exige diagnosticar el equipo: vale lo que una visita
    {"grupo": "Bajas (visita de diagnóstico)", "tipo": "Baja",
     "precio": PRECIO_VISITA, "respaldo": "parecido", "fuente": "Yamata, 31/07/2026 (visita)"},
    {"grupo": "Instrumentos ópticos", "familia": "Instrumentos Ópticos",
     "precio": 240_000, "respaldo": "costeo", "fuente": "Archivo de costeo, hoja de equipos ópticos"},
    {"grupo": "Microscopios anotados en otra familia", "equipo": r"microscop|estereosc",
     "precio": 240_000, "respaldo": "costeo", "fuente": "Archivo de costeo, hoja de equipos ópticos"},
    # GESPRO lo anota como preventivo; FIXLAB lo cotizó como correctivo
    {"grupo": "Destilador de placa 628921", "placa": "628921",
     "precio": 680_000, "respaldo": "cotizacion", "fuente": "FIXLAB 319, 03/08/2026 (el mismo equipo, correctivo)"},
    # Para estas máquinas se usa la cotización más cara que hay de cada tipo de equipo.
    # Las de láser y prensa incluyen repuestos; una visita sola vale PRECIO_VISITA.
    # Las máquinas con cotización propia (por placa) van primero y usan la suya.
    {"grupo": "Cortadora láser de placa 146607 (con repuestos)", "placa": "146607",
     "precio": 3_193_277, "respaldo": "cotizacion", "fuente": "Yamata, 28/09/2026 (el mismo equipo: $3.800.000 con IVA)"},
    # Yamata la llama centro de mecanizado CNC; la placa es la misma de GESPRO
    {"grupo": "Ruteadora de placa 142952 (con repuestos)", "placa": "142952",
     "precio": 689_076, "respaldo": "cotizacion", "fuente": "Yamata, 28/09/2026 (el mismo equipo: $820.000 con IVA)"},
    {"grupo": "Cortadora láser (la más cara, con repuestos)", "familia": "Modelado 3D", "equipo": r"l[aá]ser",
     "precio": 4_033_613, "respaldo": "cotizacion",
     "fuente": "Yamata, 28/09/2026 (láser de placa 130632: $4.800.000 con IVA)"},
    {"grupo": "Centro de mecanizado", "familia": "Modelado 3D",
     "equipo": r"centro (?:de )?mecanizado",
     "precio": 3_000_000, "respaldo": "cotizacion",
     "fuente": "Haas 00134161, 25/09/2026 (preventivo de un centro de mecanizado VF-1, sin repuestos)"},
    # La de GESPRO es de 60.000 libras (unas 27 toneladas, laboratorio de Estructuras);
    # la cotizada es otra, de 60 toneladas. Su subtotal no suma el aceite ($430.000).
    {"grupo": "Prensa (otra parecida, con repuestos)", "familia": "Equipos Mecánicos", "equipo": r"prensa",
     "precio": 3_325_000, "respaldo": "parecido",
     "fuente": "Elkapa 20260703-2, 03/07/2026 (prensa de 60 toneladas, de otro laboratorio)"},
    {"grupo": "Motoventilador de extracción", "equipo": r"motoventilador",
     "precio": 1_989_000, "respaldo": "parecido",
     "fuente": "Efiaire 26-1352, 31/07/2026 (ventilador de extracción de otro laboratorio)"},
    {"grupo": "Balanza, correctivo", "equipo": r"balanza", "tipo": "Correctivo",
     "precio": 700_000, "respaldo": "cotizacion", "fuente": "FIXLAB 319, 03/08/2026 (limpieza de celda de carga)"},
    {"grupo": "Balanza, preventivo o sin clasificar", "equipo": r"balanza",
     "precio": 320_000, "respaldo": "cotizacion", "fuente": "FIXLAB 319, 03/08/2026"},
    {"grupo": "Autoclave (la más cara)", "equipo": r"autoclave",
     "precio": 750_000, "respaldo": "cotizacion", "fuente": "Centricol 26-20730, 28/07/2026 (preventivo, la Magna)"},
    {"grupo": "Horno o estufa, correctivo", "familia": "Equipos de calentamiento",
     "equipo": r"^\s*(?:horno|estufa)", "tipo": "Correctivo",
     "precio": 720_000, "respaldo": "cotizacion", "fuente": "FIXLAB 319, 03/08/2026 (estufa)"},
    {"grupo": "Otros de calentamiento, correctivo", "familia": "Equipos de calentamiento", "tipo": "Correctivo",
     "precio": 650_000, "respaldo": "cotizacion", "fuente": "FIXLAB 319, 03/08/2026 (plancha con agitación)"},
    {"grupo": "Calentamiento, preventivo", "familia": "Equipos de calentamiento",
     "precio": 270_000, "respaldo": "parecido", "fuente": "Preventivo más bajo de FIXLAB (centrífuga)"},
    {"grupo": "Los demás equipos, correctivo", "tipo": "Correctivo",
     "precio": 650_000, "respaldo": "parecido", "fuente": "Correctivo más bajo de FIXLAB (plancha)"},
    {"grupo": "Los demás equipos, preventivo o sin clasificar",
     "precio": 270_000, "respaldo": "parecido", "fuente": "Preventivo más bajo de FIXLAB (centrífuga)"},
]

# Qué equipos entran en la comparación con el precio externo (ahorro, costo cargado y
# viabilidad). True: todos los de GESPRO menos los marcados REPETIDO; como los que faltan
# se van a atender antes de que terminen los contratos, el gasto se cuenta hasta el
# último "fin" de PERSONAL_ACTUAL. False: solo los ya atendidos, con el gasto al corte.
CONTAR_POR_ATENDER = True

# Equipos sin atender que no entran en la comparación porque no se van a poder atender:
# se reconocen por la columna Observaciones de GESPRO (expresión regular).
OBS_NO_ATENDER = r"no se encontr[oó] el equipo|no se revis[oó] porque"

# ─── FAMILIA DE EQUIPOS SIN CLASIFICAR ──────────────────────────────────────
# Familia de los equipos que no la tienen en GESPRO, por placa. Si GESPRO ya trae una
# familia, se usa la de GESPRO.
FAMILIA_POR_PLACA = {
    "Equipos de Medición y Control": [
        "139529", "139530", "139531", "123483",  # analizadores de gases
        "122779", "46614", "143753",             # medidores de área foliar
        "55087", "80783", "640388",              # refractómetros
        "143973", "143972",                      # medidores de fotosíntesis
        "55494",   # balanza
        "56172",   # clorofilómetro
        "116999",  # detector de fluorescencia
        "56174",   # radiómetros
        "136011",  # dinamómetro
        "136070",  # GPS
        "143773",  # registrador de laboratorio
        "149107",  # "medidor": por confirmar qué mide
        "152187",  # lector de microplacas
    ],
    "Otros equipos de laboratorio": [
        "134801",  # autoclave
        "128875",  # equipo de ósmosis: por confirmar si purifica agua o mide
    ],
    "Equipos de calentamiento": [
        "129965",  # horno
    ],
}

# ─── COSTEO DE SERVICIO ─────────────────────────────────────────────────────
# Costo de un servicio según el archivo de costeo por familias
# (Costeo_Familia_equipos_MTTO.xlsx, "Total Costo de mantenimiento" de cada hoja):
# mano de obra con informe, insumos, EPP, depreciación y 5% de indirectos, sin repuestos. Está
# hecho para mantenimiento preventivo; el reporte lo aplica también al correctivo.
COSTEO_SERVICIO = {
    "Instrumentos Ópticos": 40_561,
    "Equipos de calentamiento": 61_160,
    "Equipos Mecánicos": 66_754,
    "Equipos de refigeración": 103_040,  # escrito así en GESPRO
    "Otros equipos de laboratorio": 72_639,
    "Modelado 3D": 81_825,
}

# Familias sin hoja propia en el archivo de costeo: se usa la de "equipos de laboratorios"
COSTEO_SERVICIO_GENERAL = 72_639

# Horas que el costeo le suma a cada servicio por el informe (30 minutos)
HORAS_INFORME = 0.5

# ─── TIEMPO DEL PERSONAL ────────────────────────────────────────────────────
# Horas pagadas al mes por persona: $1.750.000 ÷ $21.875 por hora (GESPRO)
HORAS_MES_PERSONA = 80

# Otras funciones del personal, aparte del mantenimiento, con la parte del tiempo
# que ocupa cada una (0.15 = 15%). El resto se le carga a mantenimiento. Mientras
# esté vacía, el reporte muestra el índice con distintos repartos posibles, sin
# escoger ninguno. Llenarla con datos que se puedan respaldar (horarios, actas):
#     {"funcion": "Inventario de equipos", "pct": 0.15},
OTRAS_FUNCIONES = []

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

# Fecha (aproximada) en que el taller empezó a funcionar este año. Antes de ella
# no se cuenta ningún gasto, ni de personal ni de otros costos. En un año
# posterior se cuenta desde el 1 de enero.
INICIO_TALLER = "2026-02-15"

# Personal del taller: costo mensual y período de vinculación, con fechas
# "aaaa-mm-dd" y ambas inclusive. Solo se cuenta lo trabajado hasta la fecha
# de corte de los datos, así que "fin" puede ser la fecha de terminación del
# contrato aunque aún no haya llegado. Si alguien se queda más tiempo, basta
# con cambiar su "fin"; si entra una persona nueva, se agrega una línea.
PERSONAL_ACTUAL = [
    # Equipo inicial: 5 personas desde que empezó el taller; 2 salieron al terminar julio
    {"rol": "Persona 1", "costo_mensual": 1_750_000, "inicio": INICIO_TALLER, "fin": "2026-12-15"},
    {"rol": "Persona 2", "costo_mensual": 1_750_000, "inicio": INICIO_TALLER, "fin": "2026-12-15"},
    {"rol": "Persona 3", "costo_mensual": 1_750_000, "inicio": INICIO_TALLER, "fin": "2026-12-15"},
    {"rol": "Persona 4", "costo_mensual": 1_750_000, "inicio": INICIO_TALLER, "fin": "2026-07-31"},
    {"rol": "Persona 5", "costo_mensual": 1_750_000, "inicio": INICIO_TALLER, "fin": "2026-07-31"},
    # Ingresos de agosto (la fecha de la tercera persona se asumió igual a
    # la de las otras dos: 21 de agosto) y de septiembre
    {"rol": "Persona 6", "costo_mensual": 1_750_000, "inicio": "2026-08-21", "fin": "2026-12-15"},
    {"rol": "Persona 7", "costo_mensual": 1_750_000, "inicio": "2026-08-21", "fin": "2026-12-15"},
    {"rol": "Persona 8", "costo_mensual": 1_750_000, "inicio": "2026-08-21", "fin": "2026-12-15"},
    {"rol": "Persona 9", "costo_mensual": 1_750_000, "inicio": "2026-09-10", "fin": "2026-12-15"},
]

# Otros costos anuales del taller (área $241.667 + insumos $9.000.000 + EPP
# $66.228, tomados del modelo 2025 mientras se actualiza el costeo 2026).
# Se prorratean por los meses transcurridos desde INICIO_TALLER.
OTROS_COSTOS_ANUAL = 9_307_895

# Indirectos por reglamentación de extensión (5% de los costos directos)
PCT_INDIRECTOS = 0.05

# Paleta de las gráficas del reporte
COLORES = ["#378ADD","#1D9E75","#EF9F27","#E24B4A","#7F77DD","#D85A30","#B4B2A9","#BA7517","#3B8BD4","#0C447C"]
