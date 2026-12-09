"""Cálculo de KPIs y agregados: cada función alimenta una sección del reporte."""

from collections import defaultdict
from datetime import datetime

import pandas as pd

from metricas_taller_mtto_int.carga import fmt_mes_es
from metricas_taller_mtto_int.config import (
    CONTAR_POR_ATENDER,
    COSTEO_SERVICIO,
    COSTEO_SERVICIO_GENERAL,
    HORAS_INFORME,
    HORAS_MES_PERSONA,
    INICIO_TALLER,
    MODELO_2025,
    OBS_NO_ATENDER,
    OTRAS_FUNCIONES,
    OTROS_COSTOS_ANUAL,
    PCT_INDIRECTOS,
    PERSONAL_ACTUAL,
    PRECIO_VISITA,
    PRECIOS_EXTERNOS,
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


def _inicio_conteo(corte: pd.Timestamp) -> pd.Timestamp:
    """Desde cuándo se cuenta el gasto del año: el 1 de enero o la fecha en que
    empezó a funcionar el taller, si fue después."""
    return max(pd.Timestamp(corte.year, 1, 1), pd.Timestamp(INICIO_TALLER))


def _personas_activas(fecha: pd.Timestamp) -> int:
    """Personas de PERSONAL_ACTUAL vinculadas al taller en esa fecha."""
    return sum(pd.Timestamp(p["inicio"]) <= fecha <= pd.Timestamp(p["fin"])
               for p in PERSONAL_ACTUAL)


def _meses_persona(persona: dict, desde: pd.Timestamp, hasta: pd.Timestamp) -> float:
    """Meses que una persona de PERSONAL_ACTUAL estuvo vinculada en el período."""
    return _meses_entre(max(pd.Timestamp(persona["inicio"]), desde),
                        min(pd.Timestamp(persona["fin"]), hasta))


def _gasto_partes(desde: pd.Timestamp, hasta: pd.Timestamp) -> tuple[float, float]:
    """(personal, otros costos) del taller entre dos fechas, ambas inclusive y
    con el % de indirectos: cada persona por los días que estuvo vinculada
    dentro del período y los otros costos anuales prorrateados."""
    personal = sum(p["costo_mensual"] * _meses_persona(p, desde, hasta) for p in PERSONAL_ACTUAL)
    otros = OTROS_COSTOS_ANUAL * _meses_entre(desde, hasta) / 12
    return personal * (1 + PCT_INDIRECTOS), otros * (1 + PCT_INDIRECTOS)


def _gasto_periodo(desde: pd.Timestamp, hasta: pd.Timestamp) -> float:
    """Gasto total del taller entre dos fechas, ambas inclusive."""
    return sum(_gasto_partes(desde, hasta))


def precios_externos(df: pd.DataFrame) -> pd.DataFrame:
    """Precio externo de cada orden y la regla de PRECIOS_EXTERNOS que se usó
    (la primera que cumple familia, equipo, placa y tipo de mantenimiento)."""
    equipo = df["Equipo"].fillna("").astype(str)
    placa = df["Placa"].fillna("").astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
    regla = pd.Series(-1, index=df.index)
    for i, r in enumerate(PRECIOS_EXTERNOS):
        cumple = regla.eq(-1)
        if "familia" in r:
            cumple &= df["Familia_norm"].eq(r["familia"])
        if "tipo" in r:
            cumple &= df["Tipo_norm"].eq(r["tipo"])
        if "equipo" in r:
            cumple &= equipo.str.contains(r["equipo"], case=False, regex=True)
        if "placa" in r:
            cumple &= placa.eq(r["placa"])
        regla[cumple] = i
    if regla.eq(-1).any():
        raise ValueError("PRECIOS_EXTERNOS necesita una última regla sin familia, equipo, placa ni tipo")
    return pd.DataFrame({
        "regla": regla,
        "precio_ext": regla.map(lambda i: float(PRECIOS_EXTERNOS[i]["precio"])),
        "respaldo": regla.map(lambda i: PRECIOS_EXTERNOS[i]["respaldo"]),
    })


def costeo_servicio(familia: str) -> float:
    """Costo de un servicio de la familia según el archivo de costeo (el de
    equipos de laboratorio si la familia no tiene hoja propia)."""
    return COSTEO_SERVICIO.get(familia, COSTEO_SERVICIO_GENERAL)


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


def con_costo(df: pd.DataFrame) -> pd.DataFrame:
    """Órdenes con costo registrado, sin las marcadas REPETIDO (el mismo equipo
    no se cuenta dos veces)."""
    return df[(df["Costo Total Mantenimiento"] > 0) & ~df["Estado_norm"].eq("Repetido")]


def equipos_comparativa(df: pd.DataFrame) -> pd.Series:
    """Equipos que entran en la comparación con el precio externo: todos menos los
    repetidos y los que no se pueden atender, o solo los atendidos (ver
    CONTAR_POR_ATENDER en config)."""
    if not CONTAR_POR_ATENDER:
        return equipos_atendidos(df)
    return ~df["Estado_norm"].eq("Repetido") & ~no_se_atienden(df)


def no_se_atienden(df: pd.DataFrame) -> pd.Series:
    """Equipos sin atender cuya observación dice que no se van a atender (ver
    OBS_NO_ATENDER en config)."""
    obs = df["Observaciones"].fillna("").astype(str)
    return (~equipos_atendidos(df) & ~df["Estado_norm"].eq("Repetido")
            & obs.str.contains(OBS_NO_ATENDER, case=False, regex=True))


def _fin_gasto(df: pd.DataFrame, corte: pd.Timestamp) -> pd.Timestamp:
    """Hasta cuándo se cuenta el gasto: si la comparación incluye equipos por
    atender, hasta el último contrato, porque falta pagar ese trabajo."""
    por_atender = equipos_comparativa(df) & ~equipos_atendidos(df)
    if not por_atender.any():
        return corte
    return max([corte] + [pd.Timestamp(p["fin"]) for p in PERSONAL_ACTUAL])


def costo_marginal(df: pd.DataFrame) -> pd.Series:
    """Costo marginal de cada orden: el registrado; si no tiene, el promedio de
    su familia (o el del taller, si en la familia nadie lo registró)."""
    costo = df["Costo Total Mantenimiento"].where(df["Costo Total Mantenimiento"] > 0)
    return costo.fillna(costo.groupby(df["Familia_norm"]).transform("mean")).fillna(costo.mean()).fillna(0.0)


def costo_cargado_taller(df: pd.DataFrame) -> dict:
    """Costo "totalmente cargado" por equipo en el año en curso:

    - Personal: costo mensual de cada persona por los días vinculados entre su
      fecha de inicio y el final del conteo (según PERSONAL_ACTUAL en config).
    - Otros costos (área, insumos, EPP): prorrateados por los mismos meses, más
      el % de indirectos.
    - Denominador: los equipos de la comparación (ver equipos_comparativa()). Si
      incluye equipos por atender, el gasto va hasta el último contrato
      (ver _fin_gasto()); si no, hasta la fecha de corte de los datos.

    Se compara contra el modelo 2025 ($65.192.289 / 175 = $372.527), que queda
    solo como referencia histórica.
    """
    ref_2025 = MODELO_2025["costo_anual"] / MODELO_2025["mantenimientos"]

    atendidos = df[equipos_atendidos(df)]
    n_equipos = int(equipos_comparativa(df).sum())
    fecha_max = atendidos["fecha_ref"].max()

    if atendidos.empty or pd.isna(fecha_max):
        return {"real": round(ref_2025, 0), "ref_2025": round(ref_2025, 0),
                "costo_acumulado": 0, "n_equipos": 0, "n_por_atender": 0, "hasta": "—", "delta_2025_pct": 0.0,
                "personas": _personas_activas(pd.Timestamp.today().normalize())}

    # Desde que el taller empezó a funcionar hasta el final del conteo: cada
    # persona cuenta desde su ingreso hasta su salida (o ese final, lo que
    # ocurra primero), y el último mes cuenta proporcional al día.
    hasta = _fin_gasto(df, fecha_max)
    costo_acumulado = _gasto_periodo(_inicio_conteo(fecha_max), hasta)
    real = costo_acumulado / n_equipos

    return {
        "real": round(real, 0),
        "ref_2025": round(ref_2025, 0),
        "costo_acumulado": round(costo_acumulado, 0),
        "n_equipos": n_equipos,
        "n_por_atender": n_equipos - len(atendidos),
        "hasta": hasta.strftime("%d/%m/%Y"),
        "delta_2025_pct": round((real - ref_2025) / ref_2025 * 100, 1),
        # Personas vinculadas a la fecha de corte (no el total que pasó en el año)
        "personas": _personas_activas(fecha_max),
    }


def metricas_resumen(df: pd.DataFrame) -> dict:
    # Hay solicitudes evaluadas antes de que el taller empezara (se atendieron
    # después), pero el período del reporte va desde que empezó a funcionar.
    fecha_min = df["fecha_eval"].min()
    fecha_max = df["fecha_ref"].max()
    if pd.notna(fecha_min) and pd.notna(fecha_max):
        fecha_min = max(fecha_min, _inicio_conteo(fecha_max))

    return {
        "inicio_taller": pd.Timestamp(INICIO_TALLER).strftime("%d/%m/%Y"),
        "periodo": f"{fmt_mes_es(fecha_min)} – {fmt_mes_es(fecha_max)}",
        # Corte = última fecha registrada en los datos, no el día en que se genera
        "fecha_corte": fecha_max.strftime("%d/%m/%Y") if pd.notna(fecha_max) else "—",
        "fecha_generacion": datetime.today().strftime("%d/%m/%Y"),
    }

def metricas_ejecutivas(df: pd.DataFrame) -> dict:
    """KPIs pensados para la página de resumen / justificación presupuestal:
    siempre con contexto de comparación, nunca un número aislado."""
    interv = con_costo(df).copy()
    n_total = len(interv)
    costo_total = interv["Costo Total Mantenimiento"].sum()
    costo_marginal_prom = costo_total / n_total if n_total else 0

    # Costo cargado dinámico: se compara contra el costo real acumulado
    # del taller este año y contra el modelo 2025 (que queda de referencia).
    cargado = costo_cargado_taller(df)

    # El ahorro se calcula de tres formas: contra el costo marginal de cada
    # orden (lo registrado en GESPRO), contra el costeo de servicio (que suma
    # informe, EPP e indirectos) y contra el costo cargado del taller (todo lo
    # gastado en el año / equipos de la comparación, con los salarios completos).
    # Se cuentan todos los equipos de la comparación, tengan o no costo registrado.
    comp = df[equipos_comparativa(df)]
    comp = comp.join(precios_externos(comp))
    externo = comp["precio_ext"].sum()
    n_con_benchmark = len(comp)
    ahorro_total = externo - costo_marginal(comp).sum()
    ahorro_costeo = externo - sum(costeo_servicio(f) for f in comp["Familia_norm"])
    # De ese ahorro, lo que corresponde a los equipos ya atendidos
    hechos = comp[equipos_atendidos(comp)]
    ahorro_costeo_hoy = hechos["precio_ext"].sum() - sum(costeo_servicio(f) for f in hechos["Familia_norm"])
    ahorro_cargado = externo - cargado["real"] * len(comp)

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
        "ahorro_costeo": round(ahorro_costeo, 0),
        "ahorro_costeo_hoy": round(ahorro_costeo_hoy, 0),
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
        "cargado_n_equipos": cargado["n_equipos"],
        "cargado_por_atender": cargado["n_por_atender"],
        "cargado_hasta": cargado["hasta"],
        "cargado_personas": cargado["personas"],
    }

def datos_interno_externo(df: pd.DataFrame) -> dict:
    # Todos los equipos de la comparación, tengan o no costo registrado
    interv = df[equipos_comparativa(df)]
    atendidos = equipos_atendidos(interv)
    interv = interv.assign(atendido=atendidos, marginal=costo_marginal(interv))
    # Promedio de todo el taller (no hay forma de repartir los gastos fijos
    # por familia), así que es el mismo valor en todas las filas.
    costo_cargado = costo_cargado_taller(df)["real"]
    interv = interv.join(precios_externos(interv))
    filas = []
    for familia in interv["Familia_norm"].value_counts().index:
        sub = interv[interv["Familia_norm"] == familia]
        costo_interno_prom = sub["marginal"].mean()
        n = len(sub)
        ref_externo = float(sub["precio_ext"].mean())
        costeo = costeo_servicio(familia)
        ahorro_unit = ref_externo - costeo
        filas.append({
            "familia": familia,
            "n": int(n),
            "por_atender": int((~sub["atendido"]).sum()),
            "costo_interno": round(float(costo_interno_prom), 0),
            "costo_externo": round(ref_externo, 0),
            "respaldo": {k: int(v) for k, v in sub["respaldo"].value_counts().items()},
            "ahorro_unit": round(float(ahorro_unit), 0),
            "ahorro_pct": round(float(ahorro_unit) / ref_externo * 100, 1) if ref_externo else 0,
            "ahorro_total": round(float(ahorro_unit) * n, 0),
            "ahorro_total_marginal": round(float(ref_externo - costo_interno_prom) * n, 0),
            "costeo": costeo,
            "costo_cargado": costo_cargado,
            "ahorro_total_cargado": round(float(ref_externo - costo_cargado) * n, 0),
        })
    return {
        "filas": filas,
        "n": int(len(interv)),
        "por_atender": int((~interv["atendido"]).sum()),
        "sin_costo": int((~(interv["Costo Total Mantenimiento"] > 0)).sum()),
        "respaldo": {k: int(v) for k, v in interv["respaldo"].value_counts().items()},
    }

def _reparto_tiempo(equipos: pd.DataFrame, inicio: pd.Timestamp, hasta: pd.Timestamp,
                    valor: float, valor_bajo: float) -> dict:
    """Horas pagadas contra horas registradas en mantenimiento, e índice de
    viabilidad según la parte del tiempo que ocupa el mantenimiento. Solo se
    reparten los salarios (con sus indirectos): área, insumos y EPP siempre se
    le cargan completos a mantenimiento.
    """
    horas_pagadas = HORAS_MES_PERSONA * sum(_meses_persona(p, inicio, hasta) for p in PERSONAL_ACTUAL)
    # Una orden con 2 personas ocupa el doble de horas (0 = sin dato, se toma 1)
    horas = equipos["Tiempo diagnostico"].fillna(0) + equipos["Tiempo mantenimiento"].fillna(0)
    horas = horas * equipos["Personal"].fillna(1).clip(lower=1)
    con_horas = horas > 0
    registradas = float(horas.sum())
    # Estimación: los equipos sin horas al promedio de los demás, más el informe de cada uno
    estimadas = (registradas + float((~con_horas).sum()) * (horas[con_horas].mean() if con_horas.any() else 0)
                 + HORAS_INFORME * len(equipos))

    personal, otros = _gasto_partes(inicio, hasta)

    def fila(parte):
        gasto = personal * parte + otros
        return {"parte": parte, "gasto": round(gasto, 0),
                "indice": round(valor / gasto, 2) if gasto else None,
                "indice_bajo": round(valor_bajo / gasto, 2) if gasto else None}

    def maxima(v):
        """Mayor parte del tiempo en mantenimiento con la que el índice llega a 1."""
        return min(max((v - otros) / personal, 0.0), 1.0) if personal else 1.0

    otras = sum(f["pct"] for f in OTRAS_FUNCIONES)
    if not 0 <= otras < 1:
        raise ValueError("OTRAS_FUNCIONES debe sumar menos de 1 (100% del tiempo)")

    return {
        "horas_pagadas": round(horas_pagadas, 0),
        "horas_registradas": round(registradas, 0),
        "horas_estimadas": round(estimadas, 0),
        "n_sin_horas": int((~con_horas).sum()),
        "pct_registradas": registradas / horas_pagadas if horas_pagadas else 0,
        "pct_estimadas": estimadas / horas_pagadas if horas_pagadas else 0,
        "filas": [fila(p / 100) for p in range(100, 30, -10)],
        "parte_max": maxima(valor),
        "parte_max_bajo": maxima(valor_bajo),
        "funciones": OTRAS_FUNCIONES,
        # Con las funciones registradas; None mientras no haya ninguna
        "real": fila(1 - otras) if OTRAS_FUNCIONES else None,
    }


def datos_viabilidad(df: pd.DataFrame) -> dict:
    """Índice de viabilidad: valor de los servicios a precio externo ÷ gasto
    del taller, por mes y en el año. Mayor que 1 = el taller produjo más de lo
    que habría costado tercerizar esos mismos servicios.

    - Servicios: los equipos de la comparación (ver equipos_comparativa()). Los
      atendidos van en el mes de su fecha de referencia (fin, finalización o
      diagnóstico); los atendidos sin fecha y los que están por atender suman
      al total pero no a un mes.
    - Gasto: el mismo cálculo del costo cargado, mes por mes. El total llega hasta
      el último contrato si hay equipos por atender (ver _fin_gasto()).
    - Punto de equilibrio: costo de un mes con el personal vinculado al corte
      ÷ valor promedio por servicio.
    """
    atendidos = equipos_atendidos(df)
    serv = df[equipos_comparativa(df)].copy()
    serv["atendido"] = atendidos[serv.index]
    corte = df.loc[atendidos, "fecha_ref"].max()
    if serv.empty or pd.isna(corte):
        return {"meses": [], "servicios": 0}

    serv = serv.join(precios_externos(serv))
    serv["valor"] = serv["precio_ext"]
    serv["costeo"] = serv["Familia_norm"].map(costeo_servicio)
    # Escenario bajo: lo que no tiene horas de mantenimiento vale solo una visita
    sin_horas_mtto = ~(serv["Tiempo mantenimiento"] > 0)
    serv["valor_bajo"] = serv["valor"].mask(sin_horas_mtto, serv["valor"].clip(upper=PRECIO_VISITA))
    serv["terminado"] = serv["atendido"] & (serv["fecha_fin"].notna() | (serv["Tiempo mantenimiento"] > 0)
                                            | serv["Estado_norm"].eq("Finalizada"))
    serv["mes"] = serv["fecha_ref"].dt.to_period("M")

    inicio = _inicio_conteo(corte)
    meses = []
    for mes in pd.period_range(inicio, corte, freq="M"):
        desde = max(mes.start_time.normalize(), inicio)
        hasta = min(mes.end_time.normalize(), corte)
        # Aclaración para los meses que no se cuentan completos
        nota = ""
        if desde > mes.start_time.normalize():
            nota = f" (desde el {desde.day})"
        elif hasta < mes.end_time.normalize():
            nota = f" (al {hasta.day})"
        s = serv[serv["atendido"] & (serv["mes"] == mes)]
        gasto = _gasto_periodo(desde, hasta)
        valor = float(s["valor"].sum())
        meses.append({
            "mes": fmt_mes_es(desde),
            "nota": nota,
            "personas": _personas_activas(hasta),
            "servicios": int(len(s)),
            "terminados": int(s["terminado"].sum()),
            "gasto": round(gasto, 0),
            "valor": round(valor, 0),
            "indice": round(valor / gasto, 2) if gasto else None,
        })

    sin_fecha = serv[serv["atendido"] & serv["fecha_ref"].isna()]
    # Lo que falta: equipos por atender y el gasto desde el corte hasta el final
    por_atender = serv[~serv["atendido"]]
    fin = _fin_gasto(df, corte)
    gasto_hoy = _gasto_periodo(inicio, corte)
    valor_hoy = float(serv.loc[serv["atendido"], "valor"].sum())
    gasto_total = _gasto_periodo(inicio, fin)
    gasto_falta, valor_falta = gasto_total - gasto_hoy, float(por_atender["valor"].sum())
    valor_total = float(serv["valor"].sum())
    valor_prom = valor_total / len(serv)
    valor_bajo = float(serv["valor_bajo"].sum())

    # Costeo de servicio contra precio externo, familia por familia
    costeo_total = float(serv["costeo"].sum())
    familias = []
    for f, n in serv["Familia_norm"].value_counts().items():
        sub = serv[serv["Familia_norm"] == f]
        familias.append({
            "familia": f,
            "n": int(n),
            "costeo": costeo_servicio(f),
            "costeo_general": f not in COSTEO_SERVICIO,
            "precio": round(float(sub["valor"].mean()), 0),
            "costeo_total": costeo_servicio(f) * int(n),
            "valor_total": float(sub["valor"].sum()),
        })

    # De dónde sale cada precio (solo las reglas que se usaron)
    precios = []
    for i, sub in serv.groupby("regla"):
        r = PRECIOS_EXTERNOS[i]
        precios.append({"grupo": r["grupo"], "n": int(len(sub)), "precio": r["precio"],
                        "respaldo": r["respaldo"], "fuente": r["fuente"], "total": float(sub["valor"].sum())})
    por_respaldo = serv.groupby("respaldo")["valor"].agg(["size", "sum"])
    respaldo = {k: {"n": int(x["size"]), "valor": float(x["sum"])} for k, x in por_respaldo.iterrows()}

    personas_corte = _personas_activas(corte)
    costo_mes = (sum(p["costo_mensual"] for p in PERSONAL_ACTUAL
                     if pd.Timestamp(p["inicio"]) <= corte <= pd.Timestamp(p["fin"]))
                 + OTROS_COSTOS_ANUAL / 12) * (1 + PCT_INDIRECTOS)
    equilibrio = costo_mes / valor_prom if valor_prom else None
    con_personal = [m for m in meses if m["personas"] > 0]

    return {
        "meses": meses,
        "servicios": int(len(serv)),
        "terminados": int(serv["terminado"].sum()),
        "sin_fecha_n": int(len(sin_fecha)),
        "sin_fecha_terminados": int(sin_fecha["terminado"].sum()),
        "sin_fecha_valor": round(float(sin_fecha["valor"].sum()), 0),
        "bajas": int(serv["Tipo_norm"].eq("Baja").sum()),
        "no_se_atienden": int(no_se_atienden(df).sum()),
        "atendidos": int(serv["atendido"].sum()),
        "fin": fin.strftime("%d/%m/%Y"),
        "corte": corte.strftime("%d/%m/%Y"),
        "por_atender": {"n": int(len(por_atender)), "gasto": round(gasto_falta, 0), "valor": round(valor_falta, 0),
                        "personas": _personas_activas(fin),
                        "indice": round(valor_falta / gasto_falta, 2) if gasto_falta else None},
        "valor_hoy": round(valor_hoy, 0),
        "gasto_hoy": round(gasto_hoy, 0),
        "indice_hoy": round(valor_hoy / gasto_hoy, 2) if gasto_hoy else None,
        "gasto": round(gasto_total, 0),
        "valor": round(valor_total, 0),
        "indice": round(valor_total / gasto_total, 2) if gasto_total else None,
        "precio_visita": PRECIO_VISITA,
        "sin_horas_mtto": int(sin_horas_mtto.sum()),
        "precios": precios,
        "respaldo": respaldo,
        "valor_bajo": round(valor_bajo, 0),
        "indice_bajo": round(valor_bajo / gasto_total, 2) if gasto_total else None,
        "familias": familias,
        "costeo_total": round(costeo_total, 0),
        "n_costeo_general": sum(f["n"] for f in familias if f["costeo_general"]),
        "n_preventivo": int(serv["Tipo_norm"].eq("Preventivo").sum()),
        "tiempo": _reparto_tiempo(serv, inicio, fin, valor_total, valor_bajo),
        "meses_viables": [m["mes"] for m in meses if m["indice"] is not None and m["indice"] >= 1],
        "n_meses_personal": len(con_personal),
        # Los meses incompletos (el de inicio y el del corte) cuentan por sus días
        "prom_mes": round(sum(m["servicios"] for m in meses) / _meses_entre(inicio, corte), 1) if meses else 0,
        "valor_prom": round(valor_prom, 0),
        "personas_corte": personas_corte,
        "costo_mes": round(costo_mes, 0),
        "equilibrio_mes": round(equilibrio, 1) if equilibrio else None,
        "equilibrio_persona": round(equilibrio / personas_corte, 1) if equilibrio and personas_corte else None,
    }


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

    # Costo total de GESPRO que no es la suma de sus componentes (p.ej. una fórmula
    # que deja por fuera los insumos) o costos escritos como texto: el reporte usa la
    # suma, pero hay que corregirlos en GESPRO.
    suma_componentes = df[COLS_COSTO].sum(axis=1)
    descuadre = (df["costo_total_gespro"] - suma_componentes).abs() > 1
    total_descuadrado = df[descuadre | df["costo_en_texto"]]
    notas_total = defaultdict(list)
    for idx in total_descuadrado.index:
        if df.at[idx, "costo_en_texto"]:
            notas_total[idx].append("costos escritos como texto")
        if descuadre[idx]:
            notas_total[idx].append(f"total en GESPRO ${df.at[idx, 'costo_total_gespro']:,.0f} · "
                                    f"suma de componentes ${suma_componentes[idx]:,.0f}")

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
    interv = con_costo(df)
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
    interv = con_costo(df)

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
    interv = con_costo(df).copy()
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

    sin_fecha = interv[interv["fecha_ref"].isna()]
    return {
        "facultades": facultades,
        "acumulados": acumulados,
        "sin_fecha_n": int(len(sin_fecha)),
        "sin_fecha_costo": round(float(sin_fecha["Costo Total Mantenimiento"].sum()), 0),
        "top_fam": top_fam,
        "resumen": resumen_fac.to_dict(orient="records"),
    }
