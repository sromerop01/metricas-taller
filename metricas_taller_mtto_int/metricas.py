"""Cálculo de KPIs y agregados: cada función alimenta una sección del reporte."""

from collections import defaultdict
from datetime import datetime

import pandas as pd

from metricas_taller_mtto_int.carga import fmt_mes_es
from metricas_taller_mtto_int.config import (
    BENCHMARKS_EXTERNOS,
    MODELO_2025,
    OTROS_COSTOS_ANUAL,
    PCT_INDIRECTOS,
    PERSONAL_ACTUAL,
)


def _meses_entre(inicio: pd.Timestamp, fin: pd.Timestamp) -> float:
    """Meses (fraccionarios) entre dos fechas, ambas inclusive: cada mes
    calendario cuenta por la fracción de sus días que cae en el rango
    (1 al 31 de enero = 1 mes; 21 al 31 de agosto = 11/31 de mes)."""
    if pd.isna(inicio) or pd.isna(fin) or fin < inicio:
        return 0.0
    meses = 0.0
    for mes in pd.period_range(inicio, fin, freq="M"):
        desde = max(inicio, mes.start_time.normalize())
        hasta = min(fin, mes.end_time.normalize())
        meses += ((hasta - desde).days + 1) / mes.days_in_month
    return meses


def _personas_activas(fecha: pd.Timestamp) -> int:
    """Personas de PERSONAL_ACTUAL vinculadas al taller en esa fecha."""
    return sum(pd.Timestamp(p["inicio"]) <= fecha <= pd.Timestamp(p["fin"])
               for p in PERSONAL_ACTUAL)


def equipos_atendidos(df: pd.DataFrame) -> pd.Series:
    """Equipos que el taller ya atendió: tienen fecha de diagnóstico, costo
    registrado o fecha de fin de mantenimiento (basta con una, porque hay
    órdenes con costo pero sin la fecha de diagnóstico diligenciada). Las bajas
    cuentan, porque también se diagnosticaron; las órdenes marcadas REPETIDO
    no, para no contar dos veces el mismo equipo. Es el complemento de los
    "equipos sin intervenir" de datos_calidad()."""
    intervenido = (df["fecha_diag"].notna()
                   | (df["Costo Total Mantenimiento"] > 0)
                   | df["fecha_fin"].notna())
    return intervenido & ~df["Estado_norm"].eq("Repetido")


def costo_cargado_taller(df: pd.DataFrame) -> dict:
    """Costo "totalmente cargado" por equipo atendido en el año en curso,
    calculado en tiempo real con lo efectivamente gastado y trabajado a la fecha:

    - Personal: costo mensual de cada persona por los días que ha trabajado
      entre su fecha de inicio y la fecha de corte de los datos (según
      PERSONAL_ACTUAL en config), sin proyectar días futuros.
    - Otros costos (área, insumos, EPP): prorrateados por la fracción del año
      transcurrida, más el % de indirectos.
    - Denominador: equipos atendidos a la fecha de los datos (ver
      equipos_atendidos()); los que aún no se atienden no cuentan.

    Se compara contra el modelo 2025 ($65.192.289 / 175 = $372.527), que queda
    solo como referencia histórica.
    """
    ref_2025 = MODELO_2025["costo_anual"] / MODELO_2025["mantenimientos"]

    atendidos = df[equipos_atendidos(df)]
    n_atendidos = len(atendidos)
    fecha_max = atendidos["fecha_ref"].max()

    if not n_atendidos or pd.isna(fecha_max):
        return {"real": round(ref_2025, 0), "ref_2025": round(ref_2025, 0),
                "costo_acumulado": 0, "n_atendidos": 0, "delta_2025_pct": 0.0,
                "personas": _personas_activas(pd.Timestamp.today().normalize())}

    # Meses transcurridos del año de los datos (el mes en curso cuenta
    # proporcional al día), p.ej. 8 de julio → 6.26 meses.
    inicio_anio = pd.Timestamp(fecha_max.year, 1, 1)
    meses_transcurridos = _meses_entre(inicio_anio, fecha_max)

    # Cada persona cuenta desde su ingreso (o el 1 de enero) hasta su salida
    # (o la fecha de corte de los datos, lo que ocurra primero).
    costo_personal = 0.0
    for p in PERSONAL_ACTUAL:
        desde = max(pd.Timestamp(p["inicio"]), inicio_anio)
        hasta = min(pd.Timestamp(p["fin"]), fecha_max)
        costo_personal += p["costo_mensual"] * _meses_entre(desde, hasta)

    otros = OTROS_COSTOS_ANUAL * (meses_transcurridos / 12)
    costo_acumulado = (costo_personal + otros) * (1 + PCT_INDIRECTOS)
    real = costo_acumulado / n_atendidos

    return {
        "real": round(real, 0),
        "ref_2025": round(ref_2025, 0),
        "costo_acumulado": round(costo_acumulado, 0),
        "n_atendidos": n_atendidos,
        "delta_2025_pct": round((real - ref_2025) / ref_2025 * 100, 1),
        # Personas vinculadas a la fecha de corte (no el total que pasó en el año)
        "personas": _personas_activas(fecha_max),
    }


def metricas_resumen(df: pd.DataFrame) -> dict:
    fecha_min = df["fecha_eval"].min()
    fecha_max = df["fecha_ref"].max()

    return {
        "periodo": f"{fmt_mes_es(fecha_min)} – {fmt_mes_es(fecha_max)}",
        # Corte = última fecha registrada en los datos, no el día en que se genera
        "fecha_corte": fecha_max.strftime("%d/%m/%Y") if pd.notna(fecha_max) else "—",
        "fecha_generacion": datetime.today().strftime("%d/%m/%Y"),
    }

def metricas_ejecutivas(df: pd.DataFrame) -> dict:
    """KPIs pensados para la página de resumen / justificación presupuestal:
    siempre con contexto de comparación, nunca un número aislado."""
    interv = df[df["Costo Total Mantenimiento"] > 0].copy()
    n_total = len(interv)
    costo_total = interv["Costo Total Mantenimiento"].sum()
    costo_marginal_prom = costo_total / n_total if n_total else 0

    # Costo cargado dinámico: se compara contra el costo real acumulado
    # del taller este año y contra el modelo 2025 (que queda de referencia).
    cargado = costo_cargado_taller(df)

    # El ahorro se calcula de dos formas: contra el costo marginal de cada
    # orden (lo registrado en GESPRO) y contra el costo cargado del taller
    # (todo lo gastado en el año / intervenciones), que es lo que de verdad
    # se dejaría de pagar si se tercerizara.
    ahorro_total = 0.0
    ahorro_cargado = 0.0
    n_con_benchmark = 0
    # Las "Bajas" se excluyen: dar de baja un equipo no se contrataría a la
    # tarifa externa de mantenimiento, así que no generan ahorro comparable.
    interv_bench = interv[interv["Tipo_norm"] != "Baja"]
    for familia, ref_externo in BENCHMARKS_EXTERNOS.items():
        sub = interv_bench[interv_bench["Familia_norm"] == familia]
        if len(sub):
            ahorro_total += (ref_externo - sub["Costo Total Mantenimiento"]).sum()
            ahorro_cargado += (ref_externo - cargado["real"]) * len(sub)
            n_con_benchmark += len(sub)

    prev = interv[interv["Tipo_norm"] == "Preventivo"]["Costo Total Mantenimiento"]
    corr = interv[interv["Tipo_norm"] == "Correctivo"]["Costo Total Mantenimiento"]
    prom_prev = prev.mean() if len(prev) else 0
    prom_corr = corr.mean() if len(corr) else 0
    # % que el correctivo cuesta de más frente al preventivo (base = preventivo).
    delta_prom_pct = ((prom_corr - prom_prev) / prom_prev * 100) if prom_prev else 0

    return {
        "costo_total": round(costo_total, 0),
        "n_total": n_total,
        "ahorro_internalizacion": round(ahorro_total, 0),
        "ahorro_cargado": round(ahorro_cargado, 0),
        "n_con_benchmark": n_con_benchmark,
        "prom_preventivo": round(prom_prev, 0),
        "prom_correctivo": round(prom_corr, 0),
        "delta_prom_pct": round(delta_prom_pct, 1),
        "costo_marginal_prom": round(costo_marginal_prom, 0),
        "costo_cargado_real": cargado["real"],
        "costo_cargado_2025": cargado["ref_2025"],
        "cargado_delta_2025_pct": cargado["delta_2025_pct"],
        "cargado_costo_acum": cargado["costo_acumulado"],
        "cargado_n_atendidos": cargado["n_atendidos"],
        "cargado_personas": cargado["personas"],
    }

def datos_interno_externo(df: pd.DataFrame) -> dict:
    # Sin "Bajas": la comparación contra tarifa externa solo aplica a
    # mantenimientos que de verdad se tercerizarían.
    interv = df[(df["Costo Total Mantenimiento"] > 0) & (df["Tipo_norm"] != "Baja")]
    # Promedio de todo el taller (no hay forma de repartir los gastos fijos
    # por familia), así que es el mismo valor en todas las filas.
    costo_cargado = costo_cargado_taller(df)["real"]
    filas = []
    for familia, ref_externo in BENCHMARKS_EXTERNOS.items():
        sub = interv[interv["Familia_norm"] == familia]
        if len(sub) == 0:
            continue
        costo_interno_prom = sub["Costo Total Mantenimiento"].mean()
        n = len(sub)
        ahorro_unit = ref_externo - costo_interno_prom
        filas.append({
            "familia": familia,
            "n": int(n),
            "costo_interno": round(float(costo_interno_prom), 0),
            "costo_externo": ref_externo,
            "ahorro_unit": round(float(ahorro_unit), 0),
            "ahorro_pct": round(float(ahorro_unit) / ref_externo * 100, 1) if ref_externo else 0,
            "ahorro_total": round(float(ahorro_unit) * n, 0),
            "costo_cargado": costo_cargado,
            "ahorro_total_cargado": round((ref_externo - costo_cargado) * n, 0),
        })
    familias_todas = sorted(interv["Familia_norm"].unique().tolist())
    familias_pendientes = [f for f in familias_todas if f not in BENCHMARKS_EXTERNOS]
    return {"filas": filas, "pendientes": familias_pendientes}

def datos_alcance(df: pd.DataFrame) -> dict:
    """Indicador normalizado de 'fuera de alcance'. El campo original tiene
    valores inconsistentes (SI/si/No/Fuera del alcance/Fuera del alcance del
    taller/vacío) y solo se diligencia en una fracción de las solicitudes,
    así que el resultado se reporta sobre la base de solicitudes con dato,
    no sobre el total."""
    raw = df["Dentro del alcance"].str.strip().str.casefold()
    fuera_set = {"no", "fuera del alcance", "fuera del alcance del taller"}
    dentro_set = {"si", "sí", "dentro del alcance del taller"}

    def clasificar(v):
        if v in fuera_set:
            return "Fuera"
        if v in dentro_set:
            return "Dentro"
        return None

    clase = raw.map(clasificar)
    especificadas = int(clase.notna().sum())
    fuera_n = int((clase == "Fuera").sum())
    pct_fuera = round(fuera_n / especificadas * 100, 0) if especificadas else 0

    tmp = pd.DataFrame({"Facultad": df["Facultad_norm"], "clase": clase})
    por_facultad = []
    for facu, sub in tmp.groupby("Facultad"):
        n_esp = int(sub["clase"].notna().sum())
        if n_esp == 0:
            continue
        n_fuera = int((sub["clase"] == "Fuera").sum())
        por_facultad.append({
            "facultad": facu,
            "n_especificadas": n_esp,
            "n_fuera": n_fuera,
            "pct_fuera": round(n_fuera / n_esp * 100, 0),
        })
    por_facultad.sort(key=lambda r: -r["pct_fuera"])

    return {
        "total_especificadas": especificadas,
        "total_solicitudes": int(len(df)),
        "n_fuera": fuera_n,
        "pct_fuera": pct_fuera,
        "por_facultad": por_facultad,
    }


# Fechas que usa el reporte: (nombre corto, columna en la hoja, columna convertida en carga.py)
COLS_FECHA = [
    ("F. evaluación", "Fecha de Evaluación de la solicitud", "fecha_eval"),
    ("F. diagnóstico", "Fecha de diagnóstico", "fecha_diag"),
    ("F. fin", "Fecha de fin de mantenimiento", "fecha_fin"),
    ("F. finalización", "Fecha de finalización de solicitud", "fecha_cierre"),
]
COLS_COSTO = ["Costo diagnostico", "Costo mantenimiento M.O", "Insumos por hora", "Repuesto"]

def datos_calidad(df: pd.DataFrame) -> dict:
    """Vacíos y errores de registro en GESPRO que afectan las métricas del reporte:
    órdenes diagnosticadas sin costos, finalizadas sin fecha de fin, fechas mal
    digitadas, totales que no cuadran, etc. Explica la brecha entre
    intervenciones diagnosticadas y con costo."""
    estado = df["Estado_norm"]
    finalizada = estado.eq("Finalizada")
    sin_costo = df["Costo Total Mantenimiento"] == 0
    diagnosticada = df["fecha_diag"].notna()

    def _fmt_solicitud(v):
        if pd.isna(v):
            return "—"
        try:
            return str(int(float(v)))
        except (TypeError, ValueError):
            return str(v)

    def _filas(sub, notas=None):
        """notas: {índice de fila: [textos]} para la columna "Detalle"."""
        out = []
        for idx, r in sub.iterrows():
            est = estado.loc[idx]
            out.append({
                "solicitud": _fmt_solicitud(r["Número de solicitud"]),
                "placa": "—" if pd.isna(r["Placa"]) else str(r["Placa"]).replace("\n", " · "),
                "familia": r["Familia_norm"],
                "facultad": r["Facultad_norm"],
                "tipo": r["Tipo_norm"],
                "estado": "—" if (pd.isna(est) or est == "") else est,
                "fecha_diag": r["fecha_diag"].strftime("%d/%m/%Y") if pd.notna(r["fecha_diag"]) else "—",
                "fecha_eval": r["fecha_eval"].strftime("%d/%m/%Y") if pd.notna(r["fecha_eval"]) else "—",
                "detalle": "; ".join(notas[idx]) if notas else "—",
            })
        return out

    diag_sin_costo  = df[diagnosticada & sin_costo]
    fin_sin_fecha   = df[finalizada & df["fecha_fin"].isna()]
    fin_sin_costo   = df[finalizada & sin_costo]
    fin_sin_informe = df[finalizada & ~df["informe_ok"]]
    sin_tipo        = df[df["Tipo_norm"].eq("Sin clasificar")]
    # Sin intervenir: ni diagnóstico ni rastro de mantenimiento (costo o fecha de fin)
    no_intervenidos = df[~diagnosticada & sin_costo & df["fecha_fin"].isna()]

    # Fechas mal digitadas: texto que no se pudo leer como fecha (p.ej. "2026/20/10"),
    # costo de diagnóstico sin fecha de diagnóstico (p.ej. una celda con error en
    # Excel) o diagnóstico anterior a la evaluación. Estas órdenes no cuentan como
    # diagnosticadas o quedan mal ubicadas en el histórico.
    notas_fecha = defaultdict(list)
    for nombre, col_hoja, col in COLS_FECHA:
        for idx in df.index[df[col_hoja].notna() & df[col].isna()]:
            notas_fecha[idx].append(f"{nombre} «{df.at[idx, col_hoja]}» no es una fecha")
    con_diag = (df["Costo diagnostico"] > 0) | (df["Tiempo diagnostico"] > 0)
    for idx in df.index[con_diag & df["Fecha de diagnóstico"].isna()]:
        notas_fecha[idx].append("tiene costo de diagnóstico pero no fecha de diagnóstico")
    for idx in df.index[df["fecha_diag"] < df["fecha_eval"]]:
        notas_fecha[idx].append(f"F. diagnóstico ({df.at[idx, 'fecha_diag']:%d/%m/%Y}) anterior "
                                f"a F. evaluación ({df.at[idx, 'fecha_eval']:%d/%m/%Y})")
    fechas_invalidas = df.loc[sorted(notas_fecha)]

    # Costo total que no es la suma de sus componentes (p.ej. una fórmula que
    # deja por fuera los insumos): las métricas usan el total tal como está.
    suma_componentes = df[COLS_COSTO].sum(axis=1)
    total_descuadrado = df[(df["Costo Total Mantenimiento"] - suma_componentes).abs() > 1]
    notas_total = {idx: [f"total ${df.at[idx, 'Costo Total Mantenimiento']:,.0f} · "
                         f"suma de componentes ${suma_componentes[idx]:,.0f}"]
                   for idx in total_descuadrado.index}

    # Órdenes repetidas: marcadas REPETIDO o con una placa que aparece en otra
    # orden (puede ser legítimo si el equipo volvió al taller; queda para revisar).
    placa = df["Placa"].dropna().astype(str).str.split().str.join(" ")
    placa = placa[placa.str.contains(r"\d")]  # ignora textos como "Sin placa"
    placa_dup = placa[placa.duplicated(keep=False)]
    notas_rep = defaultdict(list)
    for idx in df.index[estado.eq("Repetido")]:
        notas_rep[idx].append("marcada REPETIDO")
    for idx, p in placa_dup.items():
        otras = [_fmt_solicitud(df.at[j, "Número de solicitud"])
                 for j in placa_dup.index[placa_dup.eq(p)] if j != idx]
        notas_rep[idx].append(f"placa también en {'la solicitud' if len(otras) == 1 else 'las solicitudes'} "
                              + ", ".join(otras))
    repetidas = df.loc[sorted(notas_rep)]

    return {
        "n_total": int(len(df)),
        "n_diagnosticadas": int(diagnosticada.sum()),
        "n_atendidos": int(equipos_atendidos(df).sum()),
        "atendidos_sin_costo_n": int((equipos_atendidos(df) & sin_costo).sum()),
        "n_con_costo": int((~sin_costo).sum()),
        "no_intervenidos_n": int(len(no_intervenidos)),
        "no_intervenidos": _filas(no_intervenidos),
        "diag_sin_costo_n": int(len(diag_sin_costo)),
        "diag_sin_costo": _filas(diag_sin_costo),
        "fin_sin_fecha_n": int(len(fin_sin_fecha)),
        "fin_sin_fecha": _filas(fin_sin_fecha),
        "fin_sin_costo_n": int(len(fin_sin_costo)),
        "fin_sin_costo": _filas(fin_sin_costo),
        "fin_sin_informe_n": int(len(fin_sin_informe)),
        "fin_sin_informe": _filas(fin_sin_informe),
        "sin_tipo_n": int(len(sin_tipo)),
        "sin_tipo": _filas(sin_tipo),
        "fechas_invalidas_n": int(len(fechas_invalidas)),
        "fechas_invalidas": _filas(fechas_invalidas, notas_fecha),
        "total_descuadrado_n": int(len(total_descuadrado)),
        "total_descuadrado": _filas(total_descuadrado, notas_total),
        "repetidas_n": int(len(repetidas)),
        "repetidas": _filas(repetidas, notas_rep),
    }


def series_historico(df: pd.DataFrame) -> dict:
    # Intervención = equipo atendido (aunque aún no tenga costos registrados,
    # p.ej. pendientes de la campaña de microscopios). Las pendientes suman 0 al costo.
    # Los atendidos sin ninguna fecha no se pueden ubicar en un mes.
    atendidos = df[equipos_atendidos(df)]
    interv = atendidos[atendidos["fecha_ref"].notna()]
    hist = interv.groupby("anio_mes").agg(
        cantidad=("Costo Total Mantenimiento","count"),
        costo=("Costo Total Mantenimiento","sum"),
    ).reset_index().sort_values("anio_mes")
    return {
        "labels": [fmt_mes_es(pd.Period(s).to_timestamp()) for s in hist["anio_mes"]],
        "cantidad": hist["cantidad"].tolist(),
        "costo": hist["costo"].round(0).tolist(),
        "n_sin_fecha": int(len(atendidos) - len(interv)),
    }

def datos_por_facultad(df: pd.DataFrame) -> dict:
    interv = df[df["Costo Total Mantenimiento"] > 0]
    fac = interv.groupby("Facultad_norm").agg(
        costo=("Costo Total Mantenimiento","sum"),
        cantidad=("Costo Total Mantenimiento","count"),
        costo_prom=("Costo Total Mantenimiento","mean"),
    ).reset_index().sort_values("costo", ascending=False)

    dist = df.groupby("Facultad_norm").size().reset_index(name="n").sort_values("n", ascending=False)

    # Total de equipos atendidos por facultad, sin filtrar por costo — misma
    # definición que en datos_por_familia().
    realizadas = (df[equipos_atendidos(df)]
                  .groupby("Facultad_norm").size().reset_index(name="n")
                  .sort_values("n", ascending=False))

    return {
        "labels": fac["Facultad_norm"].tolist(),
        "costos": fac["costo"].round(0).tolist(),
        "cantidades": fac["cantidad"].tolist(),
        "promedios": fac["costo_prom"].round(0).tolist(),
        "dist_labels": dist["Facultad_norm"].tolist(),
        "dist_n": dist["n"].tolist(),
        "realizadas_labels": realizadas["Facultad_norm"].tolist(),
        "realizadas_n": realizadas["n"].tolist(),
    }

def datos_por_familia(df: pd.DataFrame) -> dict:
    interv = df[df["Costo Total Mantenimiento"] > 0]

    fam = interv.groupby("Familia_norm").agg(
        costo=("Costo Total Mantenimiento","sum"),
        cantidad=("Costo Total Mantenimiento","count"),
        costo_prom=("Costo Total Mantenimiento","mean"),
    ).reset_index().sort_values("cantidad", ascending=False)

    cross = interv.groupby(["Familia_norm","Facultad_norm"]).size().reset_index(name="n")
    familias = fam["Familia_norm"].tolist()
    facultades = sorted(interv["Facultad_norm"].unique().tolist())
    cross_matrix = {}
    for fac in facultades:
        row = []
        for familia in familias:
            val = cross[(cross["Familia_norm"]==familia)&(cross["Facultad_norm"]==fac)]["n"]
            row.append(int(val.iloc[0]) if len(val) else 0)
        cross_matrix[fac] = row

    all_fam = df.groupby("Familia_norm").size().reset_index(name="n").sort_values("n",ascending=False)

    # Equipos atendidos por familia, sin filtrar por costo: para la torta, que
    # debe reflejar toda la intervención hecha aunque aún no tenga costos
    # registrados (misma definición que series_historico()).
    realizadas = (df[equipos_atendidos(df)]
                  .groupby("Familia_norm").size().reset_index(name="n")
                  .sort_values("n", ascending=False))

    return {
        "labels": fam["Familia_norm"].tolist(),
        "costos": fam["costo"].round(0).tolist(),
        "cantidades": fam["cantidad"].tolist(),
        "promedios": fam["costo_prom"].round(0).tolist(),
        "facultades": facultades,
        "cross_matrix": cross_matrix,
        "all_fam_labels": all_fam["Familia_norm"].tolist(),
        "all_fam_n": all_fam["n"].tolist(),
        "realizadas_labels": realizadas["Familia_norm"].tolist(),
        "realizadas_n": realizadas["n"].tolist(),
    }

def datos_impacto_facultad(df: pd.DataFrame) -> dict:
    interv = df[df["Costo Total Mantenimiento"] > 0].copy()
    interv = interv.sort_values("fecha_ref")

    facultades = sorted(interv["Facultad_norm"].unique())
    acumulados = {}
    for fac in facultades:
        sub = interv[interv["Facultad_norm"]==fac].copy()
        sub = sub[sub["fecha_ref"].notna()].sort_values("fecha_ref")
        sub["costo_acum"] = sub["Costo Total Mantenimiento"].cumsum()
        acumulados[fac] = {
            "fechas": sub["fecha_ref"].dt.strftime("%Y-%m-%d").tolist(),
            "acum": sub["costo_acum"].round(0).tolist(),
        }

    familia_top = (
        interv.groupby(["Facultad_norm","Familia_norm"])
        .agg(costo=("Costo Total Mantenimiento","sum"), n=("Costo Total Mantenimiento","count"))
        .reset_index()
    )
    top_fam = {}
    for fac in facultades:
        sub = familia_top[familia_top["Facultad_norm"]==fac].sort_values("costo",ascending=False)
        if len(sub):
            r = sub.iloc[0]
            top_fam[fac] = {"familia": r["Familia_norm"], "costo": round(float(r["costo"]),0), "n": int(r["n"])}

    resumen_fac = interv.groupby("Facultad_norm").agg(
        costo_total=("Costo Total Mantenimiento","sum"),
        cantidad=("Costo Total Mantenimiento","count"),
        costo_prom=("Costo Total Mantenimiento","mean"),
        costo_diag=("Costo diagnostico","sum"),
        costo_mtto=("Costo mantenimiento M.O","sum"),
        costo_insumos=("Insumos por hora","sum"),
        costo_rep=("Repuesto","sum"),
    ).reset_index()

    return {
        "facultades": facultades,
        "acumulados": acumulados,
        "top_fam": top_fam,
        "resumen": resumen_fac.to_dict(orient="records"),
    }
