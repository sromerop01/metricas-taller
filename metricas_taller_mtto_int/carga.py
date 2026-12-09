"""Carga y limpieza de la hoja "Solicitudes 2026" del Excel de GESPRO."""

import re

import pandas as pd

from metricas_taller_mtto_int.config import FAMILIA_POR_PLACA

# ─── FORMATO DE FECHAS EN ESPAÑOL (strftime %b depende del locale del sistema) ──

MESES_ES = ("ene", "feb", "mar", "abr", "may", "jun",
            "jul", "ago", "sep", "oct", "nov", "dic")

def fmt_mes_es(f) -> str:
    if pd.isna(f):
        return "?"
    return f"{MESES_ES[f.month - 1]} {f.year}"

# ─── CARGA Y LIMPIEZA ────────────────────────────────────────────────────────

# Columnas que identifican una solicitud: la hoja trae al final filas
# pre-numeradas (solo "Orden de trabajo") que no son solicitudes reales.
COLS_IDENTIFICACION = ["Número de solicitud", "Laboratorio", "Facultad", "Placa", "Familia/Tipo", "Equipo"]

# Valores de "¿Se le realizo el informe?" que significan informe hecho
INFORME_HECHO = {"REALIZADA", "REALIZADO", "SI", "SÍ"}

def unificar_variantes(serie: pd.Series, vacio: str) -> pd.Series:
    """Agrupa textos que solo difieren en mayúsculas o espacios ("Equipos de
    Calentamiento" = "Equipos de calentamiento ") bajo la escritura más frecuente."""
    s = serie.str.strip().str.replace(r"\s+", " ", regex=True)
    s = s.mask(s.eq(""))
    clave = s.str.casefold()
    canonica = s.groupby(clave).agg(lambda g: g.value_counts().idxmax())
    return clave.map(canonica).fillna(vacio)

# Encabezados de la versión nueva de la hoja (nov 2026) → nombre que usa el código.
# Con el formato anterior no hay nada que renombrar y el mapeo no tiene efecto.
RENOMBRAR_COLUMNAS = {
    "Laboratorios": "Laboratorio",
    "Fecha de Evaluación de la solicitud (aaaa/mm/dd)": "Fecha de Evaluación de la solicitud",
    "Fecha de diagnóstico (aaaa/mm/dd)": "Fecha de diagnóstico",
    "Fecha de fin de mantenimiento (aaaa/mm/dd)": "Fecha de fin de mantenimiento",
    "Fecha de finalización de solicitud (aaaa/mm/dd)": "Fecha de finalización de solicitud",
    "Estado de Orden de trabajo": "Estado de Orden",
    "Estado del informe": "¿Se le realizo el informe?",
}

COLS_PARTES_COSTO = ["Costo diagnostico", "Costo mantenimiento M.O", "Insumos por hora", "Repuesto"]


def _texto_a_pesos(texto: str):
    """"$51.009" → 51009.0 (punto de miles, coma decimal). None si no es un valor en pesos."""
    if "$" not in texto:
        return None
    t = texto.strip().replace("$", "").replace(" ", "")
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:,\d+)?", t):
        return float(t.replace(".", "").replace(",", "."))
    return None


def cargar_datos(ruta: str) -> pd.DataFrame:
    df = pd.read_excel(ruta, sheet_name="Solicitudes 2026")
    df = df.rename(columns=lambda c: RENOMBRAR_COLUMNAS.get(str(c).strip(), c))
    df = df[df[COLS_IDENTIFICACION].notna().any(axis=1)].copy()

    # Normalizar costos y tiempos (nombres de columna tal como están en la hoja real).
    # Hay costos escritos como texto ("$51.009"): se leen como número y se marcan.
    df["costo_en_texto"] = df[COLS_PARTES_COSTO + ["Costo Total Mantenimiento"]].map(
        lambda v: isinstance(v, str) and _texto_a_pesos(v) is not None).any(axis=1)
    for col in COLS_PARTES_COSTO + ["Costo Total Mantenimiento", "Tiempo diagnostico",
                                    "Tiempo mantenimiento", "Personal"]:
        pesos = df[col].map(lambda v: _texto_a_pesos(v) if isinstance(v, str) else None)
        df[col] = pd.to_numeric(pesos.where(pesos.notna(), df[col]), errors="coerce").fillna(0)

    # El total de GESPRO no siempre suma todos los componentes (hay fórmulas que dejan
    # por fuera los insumos y filas sin fórmula): el reporte usa la suma. El total de
    # GESPRO queda en costo_total_gespro para la página de datos pendientes.
    df["costo_total_gespro"] = df["Costo Total Mantenimiento"]
    suma = df[COLS_PARTES_COSTO].sum(axis=1)
    df["Costo Total Mantenimiento"] = suma.where(suma > 0, df["costo_total_gespro"])

    # Fechas
    df["fecha_eval"]  = pd.to_datetime(df["Fecha de Evaluación de la solicitud"], errors="coerce")
    df["fecha_diag"]  = pd.to_datetime(df["Fecha de diagnóstico"], errors="coerce")
    df["fecha_fin"]   = pd.to_datetime(df["Fecha de fin de mantenimiento"], errors="coerce")
    df["fecha_cierre"]= pd.to_datetime(df["Fecha de finalización de solicitud"], errors="coerce")

    # Fecha de referencia: muchas órdenes (incluso finalizadas) no tienen fecha de
    # fin diligenciada; sin este fallback quedarían fuera del histórico y acumulados.
    df["fecha_ref"] = (df["fecha_fin"]
                       .fillna(df["fecha_cierre"])
                       .fillna(df["fecha_diag"]))

    # Año/mes para histórico
    df["anio_mes"] = df["fecha_ref"].dt.to_period("M").astype(str)
    df["anio"]     = df["fecha_ref"].dt.year

    # Normalizar texto
    # Las notas entre paréntesis ("Correctivo (se pauso)") no son parte del tipo,
    # y la obsolescencia (escrita de varias formas) es lo que el reporte llama "Baja".
    tipo = (df["Tipo de Mantenimiento"]
            .str.replace(r"\(.*?\)", "", regex=True)
            .str.strip().str.capitalize()
            .str.replace(r"^Obsol\w*$", "Baja", regex=True))
    df["Tipo_norm"]    = tipo.mask(tipo.eq("")).fillna("Sin clasificar")
    df["Familia_norm"] = unificar_variantes(df["Familia/Tipo"], "Sin clasificar")
    # Lo que GESPRO trae sin familia toma la de FAMILIA_POR_PLACA
    placa = df["Placa"].fillna("").astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
    propuesta = placa.map({p: f for f, placas in FAMILIA_POR_PLACA.items() for p in placas})
    df["familia_propuesta"] = df["Familia_norm"].eq("Sin clasificar") & propuesta.notna()
    df["Familia_norm"] = df["Familia_norm"].mask(df["familia_propuesta"], propuesta)
    df["Facultad_norm"]= unificar_variantes(df["Facultad"], "Sin facultad")
    df["Estado_norm"]  = (df["Estado de Orden"].str.strip().str.capitalize()
                          .replace({"Finalizado": "Finalizada"}))
    df["informe_ok"]   = df["¿Se le realizo el informe?"].str.strip().str.upper().isin(INFORME_HECHO)

    return df
