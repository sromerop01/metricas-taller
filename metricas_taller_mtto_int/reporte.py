"""Generación del reporte HTML a partir de la plantilla.

La estructura vive en template/reporte.html y los estilos en template/estilos.css.
La plantilla usa tokens {{NOMBRE}} que render() reemplaza por los datos; el CSS
se incrusta en el HTML final para que el reporte siga siendo un solo archivo.
"""

import json
import math
from html import escape
from pathlib import Path

import pandas as pd

from metricas_taller_mtto_int.config import (
    COLORES,
    HORAS_MES_PERSONA,
)
from metricas_taller_mtto_int.metricas import (
    datos_alcance,
    datos_calidad,
    datos_impacto_facultad,
    datos_interno_externo,
    datos_por_facultad,
    datos_por_familia,
    datos_viabilidad,
    metricas_ejecutivas,
    metricas_resumen,
    series_historico,
)

TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "template"

def fmt_cop(n):
    return f"{'-' if n < 0 else ''}${abs(n):,.0f}"

def render(plantilla: str, valores: dict) -> str:
    """Reemplaza cada token {{CLAVE}} de la plantilla por su valor."""
    for clave, valor in valores.items():
        plantilla = plantilla.replace("{{" + clave + "}}", str(valor))
    return plantilla

def generar_html(df: pd.DataFrame, ruta_out: str):
    m    = metricas_resumen(df)
    ejec = metricas_ejecutivas(df)
    ie   = datos_interno_externo(df)
    alc  = datos_alcance(df)
    cal  = datos_calidad(df)
    hist = series_historico(df)
    fac  = datos_por_facultad(df)
    fam  = datos_por_familia(df)
    imp  = datos_impacto_facultad(df)
    viab = datos_viabilidad(df)

    # "</" escapado para que un texto con </script> no cierre el bloque de datos
    J = lambda x: json.dumps(x, ensure_ascii=False).replace("</", "<\\/")
    # Los textos de la hoja (facultad, familia, placa…) se escapan antes de ir al HTML
    E = lambda x: escape(str(x))

    signo_prom  = "+" if ejec["delta_prom_pct"] >= 0 else "-"

    # ── Fragmentos repetitivos (filas de tablas, opciones, tarjetas) ──

    opciones_facultades = ''.join(f'<option value="{E(f)}">{E(f)}</option>' for f in imp["facultades"])

    tarjetas_top_fam = ''.join(f"""
    <div class="card top-fam-card">
      <div class="card-title">{E(fac_name)}</div>
      <div style="font-size:13px;color:#5f5e5a;margin-bottom:8px">Familia más impactada:</div>
      <div style="font-size:15px;font-weight:500;color:#185fa5;margin-bottom:4px">{E(imp['top_fam'][fac_name]['familia'])}</div>
      <div style="font-size:13px;color:#5f5e5a">{imp['top_fam'][fac_name]['n']} intervenciones con costo &nbsp;·&nbsp; ${imp['top_fam'][fac_name]['costo']:,.0f} COP</div>
    </div>""" for fac_name in imp["facultades"] if fac_name in imp["top_fam"])

    filas_resumen_facultad = ''.join(f"""
        <tr>
          <td><strong>{E(r['Facultad_norm'])}</strong></td>
          <td style="text-align:right"><span class="badge badge-blue">{int(r['cantidad'])}</span></td>
          <td style="text-align:right">${r['costo_diag']:,.0f}</td>
          <td style="text-align:right">${r['costo_mtto']:,.0f}</td>
          <td style="text-align:right">${r['costo_insumos']:,.0f}</td>
          <td style="text-align:right">${r['costo_rep']:,.0f}</td>
          <td style="text-align:right"><strong>${r['costo_total']:,.0f}</strong></td>
          <td style="text-align:right"><span class="badge badge-green">${r['costo_prom']:,.0f}</span></td>
        </tr>""" for r in imp["resumen"])

    barras_alcance = ''.join(f"""
    <div style="display:flex;align-items:center;gap:10px;margin-bottom:8px">
      <span style="font-size:12px;color:#5f5e5a;width:150px;flex-shrink:0">{E(r['facultad'])}</span>
      <div style="flex:1;background:#f4f3ef;border-radius:4px;height:16px;overflow:hidden">
        <div style="width:{r['pct_fuera']:.0f}%;height:100%;background:#EF9F27"></div>
      </div>
      <span style="font-size:12px;color:#5f5e5a;width:90px;text-align:right">{r['pct_fuera']:.0f}% ({r['n_fuera']}/{r['n_especificadas']})</span>
    </div>""" for r in alc["por_facultad"])

    filas_ie = ''.join(f"""
        <tr>
          <td><strong>{E(r['familia'])}</strong></td>
          <td style="text-align:right"><span class="badge badge-blue">{r['n']}</span></td>
          <td style="text-align:right">{r['por_atender']}</td>
          <td style="text-align:right">${r['costo_externo']:,.0f}</td>
          <td style="text-align:right">${r['costo_interno']:,.0f}</td>
          <td style="text-align:right">${r['costeo']:,.0f}</td>
          <td style="text-align:right">{fmt_cop(r['costo_cargado'])}</td>
          <td style="text-align:right"><span class="badge badge-green">{r['ahorro_pct']:.0f}%</span></td>
          <td style="text-align:right">{fmt_cop(r['ahorro_total_marginal'])}</td>
          <td style="text-align:right"><strong>{fmt_cop(r['ahorro_total'])}</strong></td>
          <td style="text-align:right"><strong>{fmt_cop(r['ahorro_total_cargado'])}</strong></td>
        </tr>""" for r in ie["filas"])

    # A qué equipos aplica el ahorro
    if ie["filas"]:
        ahorro_alcance = f"{ie['n']} equipos"
        if ie["por_atender"]:
            ahorro_alcance += (f": {ie['n'] - ie['por_atender']} atendidos ({fmt_cop(ejec['ahorro_costeo_hoy'])} con costeo)"
                               f" y {ie['por_atender']} por atender")
        ahorro_alcance += " · precios externos en parte supuestos"
    else:
        ahorro_alcance = "aún no hay equipos para comparar"

    # ── Viabilidad: tabla mensual con el índice en verde si el mes se pagó solo ──
    def fmt_ind(x):
        return "—" if x is None else f"{x:.2f}"

    def badge_ind(x):
        clase = "badge-green" if x is not None and x >= 1 else "badge-amber"
        return f'<span class="badge {clase}">{fmt_ind(x)}</span>'

    def fila_viab(mes, personas, servicios, terminados, gasto, valor, indice, negrita=False):
        b = (lambda t: f"<strong>{t}</strong>") if negrita else (lambda t: t)
        return f"""
        <tr>
          <td>{b(mes)}</td>
          <td style="text-align:right">{personas}</td>
          <td style="text-align:right">{b(servicios)}</td>
          <td style="text-align:right">{terminados}</td>
          <td style="text-align:right">{b(gasto)}</td>
          <td style="text-align:right">{b(valor)}</td>
          <td style="text-align:right">{indice}</td>
        </tr>"""

    filas_viab = ''.join(
        fila_viab(m["mes"] + m["nota"], m["personas"],
                  m["servicios"], m["terminados"], fmt_cop(m["gasto"]), fmt_cop(m["valor"]),
                  badge_ind(m["indice"]))
        for m in viab["meses"])
    if viab.get("sin_fecha_n"):
        filas_viab += fila_viab("Sin ninguna fecha", "—", viab["sin_fecha_n"], viab["sin_fecha_terminados"],
                                "—", fmt_cop(viab["sin_fecha_valor"]), "—")
    falta = viab.get("por_atender", {"n": 0})
    if falta["n"]:
        filas_viab += fila_viab("Por atender (hasta el " + viab["fin"] + ")", falta["personas"], falta["n"], 0,
                                fmt_cop(falta["gasto"]), fmt_cop(falta["valor"]), badge_ind(falta["indice"]))
    if viab["servicios"]:
        filas_viab += fila_viab("Total", "—", viab["servicios"], viab["terminados"],
                                fmt_cop(viab["gasto"]), fmt_cop(viab["valor"]), badge_ind(viab["indice"]),
                                negrita=True)

    # De dónde sale cada precio externo
    RESPALDO = {"cotizacion": ("Cotización", "badge-green"), "parecido": ("Supuesto, por parecido", "badge-amber"),
                "costeo": ("Costeo, sin cotización", "badge-amber")}
    filas_precios = ''.join(f"""
        <tr>
          <td><strong>{E(r['grupo'])}</strong></td>
          <td style="text-align:right">{r['n']}</td>
          <td style="text-align:right">{fmt_cop(r['precio'])}</td>
          <td><span class="badge {RESPALDO[r['respaldo']][1]}">{RESPALDO[r['respaldo']][0]}</span></td>
          <td style="font-size:12px;color:#5f5e5a">{E(r['fuente'])}</td>
        </tr>""" for r in viab.get("precios", []))
    resp = lambda k: viab.get("respaldo", {}).get(k, {"n": 0, "valor": 0})

    # Costeo de servicio contra precio externo, por familia
    filas_costeo = ''.join(f"""
        <tr>
          <td><strong>{E(r['familia'])}</strong></td>
          <td style="text-align:right">{r['n']}</td>
          <td style="text-align:right">{fmt_cop(r['costeo'])}{' *' if r['costeo_general'] else ''}</td>
          <td style="text-align:right">{fmt_cop(r['precio'])}</td>
          <td style="text-align:right">{fmt_cop(r['costeo_total'])}</td>
          <td style="text-align:right">{fmt_cop(r['valor_total'])}</td>
        </tr>""" for r in viab.get("familias", []))
    if viab["servicios"]:
        filas_costeo += f"""
        <tr>
          <td><strong>Total</strong></td>
          <td style="text-align:right"><strong>{viab['servicios']}</strong></td>
          <td></td><td></td>
          <td style="text-align:right"><strong>{fmt_cop(viab['costeo_total'])}</strong></td>
          <td style="text-align:right"><strong>{fmt_cop(viab['valor'])}</strong></td>
        </tr>"""

    # Reparto del tiempo: índice según la parte que ocupa el mantenimiento
    tiempo = viab.get("tiempo", {})
    pct = lambda x: f"{x * 100:.0f}%"
    filas_tiempo = ''.join(f"""
        <tr>
          <td>{pct(r['parte'])}{' (así se calcula hoy)' if r['parte'] == 1 and not tiempo['real'] else ''}</td>
          <td style="text-align:right">{fmt_cop(r['gasto'])}</td>
          <td style="text-align:right">{badge_ind(r['indice'])}</td>
          <td style="text-align:right">{badge_ind(r['indice_bajo'])}</td>
        </tr>""" for r in tiempo.get("filas", []))
    if tiempo.get("real"):
        r = tiempo["real"]
        filas_funciones = ''.join(f"<li>{E(f['funcion'])}: {pct(f['pct'])}</li>" for f in tiempo["funciones"])
        funciones_html = (f"<strong>Otras funciones del personal:</strong><ul style=\"padding-left:18px\">{filas_funciones}</ul>"
                          f"Con ese reparto, mantenimiento ocupa el {pct(r['parte'])} del tiempo y el índice es "
                          f"<strong>{fmt_ind(r['indice'])}</strong> ({fmt_ind(r['indice_bajo'])} en el escenario bajo).")
    else:
        funciones_html = ("<strong>Falta un dato:</strong> todavía no se ha registrado qué otras funciones tiene el "
                          "personal ni cuánto tiempo les dedica. Por eso la tabla muestra varios repartos posibles y el "
                          "índice del año sigue cargando todo el tiempo a mantenimiento.")

    # Tablas de "Intervenciones y datos pendientes": comparten el mismo juego de
    # columnas, pero cada tabla omite las que no tienen ningún dato en sus filas
    # (p.ej. "F. diagnóstico" en equipos sin intervenir, "Tipo" en sin tipo,
    # "Detalle" en las tablas que no explican cada fila).
    COLS_CALIDAD = [
        ("solicitud", "Solicitud"),
        ("placa", "Placa"),
        ("familia", "Familia"),
        ("facultad", "Facultad"),
        ("tipo", "Tipo"),
        ("estado", "Estado"),
        ("fecha_eval", "F. evaluación"),
        ("fecha_diag", "F. diagnóstico"),
        ("detalle", "Detalle"),
    ]
    SIN_DATO = {"—", "Sin clasificar", "Sin facultad"}

    def _celda(r, campo):
        v = E(r[campo])
        if campo == "placa":
            return f"<td><strong>{v}</strong></td>"
        if campo == "estado" and v != "—":
            return f'<td><span class="badge badge-amber">{v}</span></td>'
        return f"<td>{v}</td>"

    def tabla_calidad(filas):
        if not filas:
            return '<div style="font-size:13px;color:#888780">No hay órdenes en esta categoría 🎉</div>'
        cols = [(campo, titulo) for campo, titulo in COLS_CALIDAD
                if any(r[campo] not in SIN_DATO for r in filas)]
        thead = ''.join(f'<th>{titulo}</th>' for _, titulo in cols)
        tbody = ''.join(
            '\n        <tr>' + ''.join(_celda(r, campo) for campo, _ in cols) + '</tr>'
            for r in filas)
        return f'<table>\n      <thead><tr>{thead}</tr></thead>\n      <tbody>{tbody}\n      </tbody>\n    </table>'

    # ── Valores para los tokens de la plantilla ──

    valores = {
        "ESTILOS": (TEMPLATE_DIR / "estilos.css").read_text(encoding="utf-8").strip(),

        # Encabezado y resumen ejecutivo
        "FECHA_CORTE": m["fecha_corte"],
        "FECHA_GENERACION": m["fecha_generacion"],
        "PERIODO": m["periodo"],
        "INICIO_TALLER": m["inicio_taller"],
        "N_TOTAL": ejec["n_total"],
        "COSTO_TOTAL": fmt_cop(ejec["costo_total"]),
        "AHORRO_COSTEO": fmt_cop(ejec["ahorro_costeo"]),
        "AHORRO_CARGADO": fmt_cop(ejec["ahorro_cargado"]),
        # Verde solo si internalizar también ahorra con el costo cargado
        "AHORRO_CLASE": "metric-success" if ejec["ahorro_cargado"] >= 0 else "metric-warning",
        "AHORRO_ALCANCE": ahorro_alcance,
        "DELTA_PROM": f"{signo_prom}{abs(ejec['delta_prom_pct']):.0f}%",
        "PROM_CORR": fmt_cop(ejec["prom_correctivo"]),
        "PROM_PREV": fmt_cop(ejec["prom_preventivo"]),
        "COSTO_MARGINAL": fmt_cop(ejec["costo_marginal_prom"]),
        "COSTO_CARGADO": fmt_cop(ejec["costo_cargado_real"]),
        "COSTO_CARGADO_2025": fmt_cop(ejec["costo_cargado_2025"]),
        "COSTO_ACUM_TALLER": fmt_cop(ejec["cargado_costo_acum"]),
        "PERSONAS_TALLER": ejec["cargado_personas"],
        "DELTA_CARGADO_2025": f"{'+' if ejec['cargado_delta_2025_pct'] >= 0 else '-'}{abs(ejec['cargado_delta_2025_pct']):.0f}%",
        "N_EQUIPOS": ejec["cargado_n_equipos"],
        "N_POR_ATENDER": ejec["cargado_por_atender"],
        "CARGADO_HASTA": ejec["cargado_hasta"],
        "N_ATEND_SIN_COSTO": cal["atendidos_sin_costo_n"],
        "HIST_SIN_FECHA": (f" {hist['n_sin_fecha']} equipos atendidos sin ninguna fecha no aparecen."
                           if hist["n_sin_fecha"] else ""),
        "N_CON_COSTO": cal["n_con_costo"],

        # Por familia (alturas dinámicas según número de barras)
        "H_FAM_BAR": max(300, len(fam["all_fam_labels"]) * 36),
        "H_FAM_COSTO": max(260, len(fam["labels"]) * 38),

        # Por facultad
        "OPCIONES_FACULTADES": opciones_facultades,
        "TARJETAS_TOP_FAM": tarjetas_top_fam,
        "NOTA_ACUM": (f"No incluye {imp['sin_fecha_n']} intervenciones con costo pero sin ninguna fecha "
                      f"({fmt_cop(imp['sin_fecha_costo'])}); por eso puede terminar por debajo del costo total."
                      if imp["sin_fecha_n"] else ""),
        "FILAS_RESUMEN_FACULTAD": filas_resumen_facultad,
        "ALC_ESPECIFICADAS": alc["total_especificadas"],
        "ALC_TOTAL": alc["total_solicitudes"],
        "ALC_PCT": f"{alc['pct_fuera']:.0f}",
        "ALC_N_FUERA": alc["n_fuera"],
        "BARRAS_ALCANCE": barras_alcance,

        # Interno vs externo (secciones ocultas si no hay datos)
        "IE_MENSAJE_VACIO": "" if ie["filas"] else
            '<div class="card" style="color:#5f5e5a">Todavía no hay equipos para comparar.</div>',
        "IE_OCULTAR": "" if ie["filas"] else ' style="display:none"',
        "NOTA_FAMILIAS": (f"{n_prop} equipos no tienen familia en GESPRO; aquí se les puso una según su nombre."
                          if (n_prop := int(df["familia_propuesta"].sum())) else ""),
        "H_IE_BAR": max(220, len(ie["filas"]) * 95),
        "FILAS_IE": filas_ie,
        "IE_N": ie["n"],
        "IE_POR_ATENDER": ie["por_atender"],
        "IE_SIN_COSTO": ie["sin_costo"],
        "IE_R_COT": ie["respaldo"].get("cotizacion", 0),
        "IE_R_PAR": ie["respaldo"].get("parecido", 0),
        "IE_R_COS": ie["respaldo"].get("costeo", 0),

        # Viabilidad
        "VIAB_INDICE": fmt_ind(viab.get("indice")),
        "VIAB_CLASE": "metric-success" if (viab.get("indice") or 0) >= 1 else "metric-warning",
        "VIAB_VALOR": fmt_cop(viab.get("valor", 0)),
        "VIAB_GASTO": fmt_cop(viab.get("gasto", 0)),
        "VIAB_N_MESES_OK": len(viab.get("meses_viables", [])),
        "VIAB_N_MESES": viab.get("n_meses_personal", 0),
        "VIAB_MESES_OK": ", ".join(viab.get("meses_viables", [])) or "ninguno todavía",
        # Hacia arriba: con 44,5 servicios de equilibrio hacen falta 45
        "VIAB_EQUILIBRIO": math.ceil(viab["equilibrio_mes"]) if viab.get("equilibrio_mes") else "—",
        "VIAB_EQ_PERSONA": f"{viab['equilibrio_persona']:.1f}" if viab.get("equilibrio_persona") else "—",
        "VIAB_PERSONAS": viab.get("personas_corte", 0),
        "VIAB_COSTO_MES": fmt_cop(viab.get("costo_mes", 0)),
        "VIAB_PROM_MES": f"{viab.get('prom_mes', 0):.0f}",
        "VIAB_SERVICIOS": viab["servicios"],
        "VIAB_ATENDIDOS": viab.get("atendidos", 0),
        "VIAB_POR_ATENDER": falta["n"],
        "VIAB_NO_ATENDER": viab.get("no_se_atienden", 0),
        "VIAB_FIN": viab.get("fin", "—"),
        "VIAB_CORTE": viab.get("corte", "—"),
        "VIAB_INDICE_HOY": fmt_ind(viab.get("indice_hoy")),
        "VIAB_SIN_TERMINAR": viab.get("atendidos", 0) - viab.get("terminados", 0),
        "VIAB_BAJAS": viab.get("bajas", 0),
        "FILAS_PRECIOS": filas_precios,
        "RESP_N_COT": resp("cotizacion")["n"],
        "RESP_N_PAR": resp("parecido")["n"],
        "RESP_N_COS": resp("costeo")["n"],
        "RESP_V_COT": fmt_cop(resp("cotizacion")["valor"]),
        "RESP_V_PAR": fmt_cop(resp("parecido")["valor"]),
        "RESP_V_COS": fmt_cop(resp("costeo")["valor"]),
        "VIAB_SIN_HORAS": viab.get("sin_horas_mtto", 0),
        "VIAB_PRECIO_VISITA": fmt_cop(viab.get("precio_visita", 0)),
        "VIAB_INDICE_BAJO": fmt_ind(viab.get("indice_bajo")),
        "VIAB_VALOR_PROM": fmt_cop(viab.get("valor_prom", 0)),
        "FILAS_VIAB": filas_viab,
        "FILAS_COSTEO": filas_costeo,
        "COSTEO_TOTAL": fmt_cop(viab.get("costeo_total", 0)),
        "COSTEO_FALTANTE": fmt_cop(viab.get("gasto", 0) - viab.get("costeo_total", 0)),
        "COSTEO_N_GENERAL": viab.get("n_costeo_general", 0),
        "COSTEO_N_OTROS_TIPOS": viab["servicios"] - viab.get("n_preventivo", 0),
        "FILAS_TIEMPO": filas_tiempo,
        "FUNCIONES": funciones_html,
        "H_PAGADAS": f"{tiempo.get('horas_pagadas', 0):,.0f}",
        "H_MES": HORAS_MES_PERSONA,
        "H_REGISTRADAS": f"{tiempo.get('horas_registradas', 0):,.0f}",
        "H_PCT_REG": pct(tiempo.get("pct_registradas", 0)),
        "H_ESTIMADAS": f"{tiempo.get('horas_estimadas', 0):,.0f}",
        "H_PCT_EST": pct(tiempo.get("pct_estimadas", 0)),
        "H_SIN_HORAS": tiempo.get("n_sin_horas", 0),
        # Hacia abajo: con 73,65% de equilibrio, 74% ya no alcanza
        "PARTE_MAX": f"{math.floor(tiempo.get('parte_max', 0) * 100)}%",
        "PARTE_MAX_BAJO": f"{math.floor(tiempo.get('parte_max_bajo', 0) * 100)}%",

        # Datos pendientes
        "CAL_N_TOTAL": cal["n_total"],
        "CAL_N_ATENDIDOS": cal["n_atendidos"],
        "CAL_DIAG_SIN_COSTO_N": cal["diag_sin_costo_n"],
        "CAL_FIN_SIN_FECHA_N": cal["fin_sin_fecha_n"],
        "CAL_FIN_SIN_COSTO_N": cal["fin_sin_costo_n"],
        "CAL_FIN_SIN_INFORME_N": cal["fin_sin_informe_n"],
        "CAL_SIN_TIPO_N": cal["sin_tipo_n"],
        "CAL_NO_INTERV_N": cal["no_intervenidos_n"],
        "CAL_FECHAS_INV_N": cal["fechas_invalidas_n"],
        "CAL_TOTAL_DESC_N": cal["total_descuadrado_n"],
        "CAL_REPETIDAS_N": cal["repetidas_n"],
        "TABLA_NO_INTERV": tabla_calidad(cal["no_intervenidos"]),
        "TABLA_DIAG_SIN_COSTO": tabla_calidad(cal["diag_sin_costo"]),
        "TABLA_FIN_SIN_FECHA": tabla_calidad(cal["fin_sin_fecha"]),
        "TABLA_FIN_SIN_COSTO": tabla_calidad(cal["fin_sin_costo"]),
        "TABLA_FIN_SIN_INFORME": tabla_calidad(cal["fin_sin_informe"]),
        "TABLA_SIN_TIPO": tabla_calidad(cal["sin_tipo"]),
        "TABLA_FECHAS_INV": tabla_calidad(cal["fechas_invalidas"]),
        "TABLA_TOTAL_DESC": tabla_calidad(cal["total_descuadrado"]),
        "TABLA_REPETIDAS": tabla_calidad(cal["repetidas"]),

        # Datos para las gráficas (JS)
        "JSON_COLORES": J(COLORES),
        "JSON_HIST": J(hist),
        "JSON_FAC": J(fac),
        "JSON_FAM": J(fam),
        "JSON_IMP": J(imp),
        "JSON_EJEC": J(ejec),
        "JSON_IE": J(ie),
        "JSON_VIAB": J(viab["meses"]),
    }

    base = (TEMPLATE_DIR / "reporte.html").read_text(encoding="utf-8")
    html = render(base, valores)

    Path(ruta_out).write_text(html, encoding="utf-8")
    print(f"✅ Reporte generado: {ruta_out}")
