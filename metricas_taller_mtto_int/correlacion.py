"""Correlación entre las variables de las intervenciones del taller.

- Numéricas vs numéricas: Spearman (por rangos, robusto a los costos sesgados
  y a los valores atípicos) y Pearson (lineal), con el n de cada par.
- Categóricas vs numéricas: razón de correlación η (eta), que mide qué tanto
  de la variación de una variable numérica explica el grupo (tipo de
  mantenimiento, familia, facultad). Va de 0 (nada) a 1 (todo).

Se trabaja sobre las intervenciones con costo (> 0), igual que metricas.py:
las órdenes sin intervenir tienen todo en 0 y crearían correlaciones falsas.
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # sin ventana: solo se escribe el PNG
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap

# Variables numéricas tal como están en la hoja (ya limpiadas en carga.py)
VARIABLES_NUMERICAS = [
    "Personal",
    "Tiempo diagnostico",
    "Tiempo mantenimiento",
    "Costo diagnostico",
    "Costo mantenimiento M.O",
    "Insumos por hora",
    "Repuesto",
    "Costo Total Mantenimiento",
    "# equipos en la solicitud",
]

VARIABLES_CATEGORICAS = {
    "Tipo de mantenimiento": "Tipo_norm",
    "Familia": "Familia_norm",
    "Facultad": "Facultad_norm",
}
SIN_DATO = {"Sin clasificar", "Sin facultad"}

# Pares que están correlacionados por construcción en la hoja (no son hallazgos):
# Costo diagnostico = Tiempo diagnostico × Personal × tarifa hora, igual para
# M.O; los insumos = Tiempo mantenimiento × tarifa de insumos de la familia;
# y el costo total es la suma de sus componentes.
RELACIONES_POR_FORMULA = {
    "Costo diagnostico": {"Tiempo diagnostico", "Personal"},
    "Costo mantenimiento M.O": {"Tiempo mantenimiento", "Personal"},
    "Insumos por hora": {"Tiempo mantenimiento", "Costo mantenimiento M.O"},
    "Costo Total Mantenimiento": {"Costo diagnostico", "Costo mantenimiento M.O",
                                  "Insumos por hora", "Repuesto"},
}

# Una variable con menos datos distintos de 0 que esto (p.ej. Repuesto, que casi
# nunca se diligencia) daría una correlación decidida por un par de órdenes.
MIN_DATOS = 10
# Grupos categóricos más pequeños que esto inflan η artificialmente.
MIN_GRUPO = 3

# Divergente azul (positiva) ↔ rojo (negativa) con gris neutro en 0
CMAP_CORR = LinearSegmentedColormap.from_list(
    "corr", ["#a8302f", "#e34948", "#f0efec", "#3987e5", "#104281"])


def fuerza(r: float) -> str:
    a = abs(r)
    if a >= 0.7:
        return "Fuerte"
    if a >= 0.5:
        return "Moderada"
    if a >= 0.3:
        return "Débil"
    return "Muy débil / nula"


def es_por_formula(a: str, b: str) -> bool:
    return b in RELACIONES_POR_FORMULA.get(a, set()) or a in RELACIONES_POR_FORMULA.get(b, set())


def tabla_numerica(df: pd.DataFrame) -> pd.DataFrame:
    """Intervenciones con costo y sus variables numéricas, más los tiempos de
    ciclo en días calculados a partir de las fechas."""
    interv = df[df["Costo Total Mantenimiento"] > 0]
    datos = interv[VARIABLES_NUMERICAS].copy()

    datos["Días evaluación → diagnóstico"] = (interv["fecha_diag"] - interv["fecha_eval"]).dt.days
    datos["Días diagnóstico → fin"] = (interv["fecha_fin"] - interv["fecha_diag"]).dt.days
    # Un intervalo negativo es un error de digitación en las fechas
    for col in ["Días evaluación → diagnóstico", "Días diagnóstico → fin"]:
        datos.loc[datos[col] < 0, col] = np.nan

    utiles = [c for c in datos.columns if (datos[c].fillna(0) != 0).sum() >= MIN_DATOS]
    descartadas = [c for c in datos.columns if c not in utiles]
    if descartadas:
        print(f"⚠️  Sin datos suficientes (< {MIN_DATOS} valores ≠ 0), se excluyen: {', '.join(descartadas)}")
    return datos[utiles]


def matrices_correlacion(datos: pd.DataFrame) -> dict:
    """Matrices de Spearman y Pearson (pares completos) y el n de cada par."""
    presentes = datos.notna().astype(int)
    return {
        "spearman": datos.corr(method="spearman"),
        "pearson": datos.corr(method="pearson"),
        "n": presentes.T @ presentes,
    }


def pares_ordenados(mats: dict) -> pd.DataFrame:
    """Cada par de variables una sola vez, ordenado por |Spearman|."""
    sp, pe, n = mats["spearman"], mats["pearson"], mats["n"]
    cols = sp.columns
    filas = []
    for i, a in enumerate(cols):
        for b in cols[i + 1:]:
            if pd.isna(sp.loc[a, b]):
                continue
            filas.append({
                "Variable 1": a,
                "Variable 2": b,
                "Spearman": round(sp.loc[a, b], 3),
                "Pearson": round(pe.loc[a, b], 3),
                "n": int(n.loc[a, b]),
                "Fuerza": fuerza(sp.loc[a, b]),
                "Por fórmula": "Sí" if es_por_formula(a, b) else "",
            })
    pares = pd.DataFrame(filas)
    return pares.reindex(pares["Spearman"].abs().sort_values(ascending=False).index).reset_index(drop=True)


def razon_correlacion(grupos: pd.Series, valores: pd.Series) -> tuple[float, int]:
    """η = √(varianza entre grupos / varianza total). Devuelve (η, n usado)."""
    d = pd.DataFrame({"g": grupos, "v": valores}).dropna()
    d = d[~d["g"].isin(SIN_DATO)]
    d = d[d.groupby("g")["g"].transform("size") >= MIN_GRUPO]
    if d["g"].nunique() < 2:
        return np.nan, len(d)
    media = d["v"].mean()
    ss_total = ((d["v"] - media) ** 2).sum()
    if ss_total == 0:
        return np.nan, len(d)
    por_grupo = d.groupby("g")["v"].agg(["mean", "size"])
    ss_entre = (por_grupo["size"] * (por_grupo["mean"] - media) ** 2).sum()
    return float(np.sqrt(ss_entre / ss_total)), len(d)


def asociacion_categorica(df: pd.DataFrame, datos: pd.DataFrame) -> pd.DataFrame:
    interv = df.loc[datos.index]
    filas = []
    for nombre, col in VARIABLES_CATEGORICAS.items():
        for var in datos.columns:
            eta, n = razon_correlacion(interv[col], datos[var])
            if pd.isna(eta):
                continue
            filas.append({"Categoría": nombre, "Variable": var, "η": round(eta, 3),
                          "n": n, "Fuerza": fuerza(eta)})
    return pd.DataFrame(filas).sort_values("η", ascending=False).reset_index(drop=True)


def graficar_heatmap(matriz: pd.DataFrame, titulo: str, ruta_png: str):
    """Mapa de calor del triángulo inferior (la matriz es simétrica)."""
    k = len(matriz)
    mascara = np.triu(np.ones((k, k), dtype=bool))
    valores = np.ma.array(matriz.values, mask=mascara)

    fig, ax = plt.subplots(figsize=(1.0 * k + 3, 0.8 * k + 2))
    fig.patch.set_facecolor("#fcfcfb")
    ax.set_facecolor("#fcfcfb")
    im = ax.imshow(valores, cmap=CMAP_CORR, vmin=-1, vmax=1)

    for i in range(k):
        for j in range(i):
            r = matriz.iat[i, j]
            if pd.isna(r):
                continue
            color = "#ffffff" if abs(r) >= 0.6 else "#0b0b0b"
            ax.text(j, i, f"{r:.2f}", ha="center", va="center", fontsize=9, color=color)

    # Separación de 2px entre celdas, del color del fondo
    ax.set_xticks(np.arange(k + 1) - 0.5, minor=True)
    ax.set_yticks(np.arange(k + 1) - 0.5, minor=True)
    ax.grid(which="minor", color="#fcfcfb", linewidth=2)
    ax.tick_params(which="minor", length=0)

    ax.set_xticks(range(k))
    ax.set_xticklabels(matriz.columns, rotation=40, ha="right", fontsize=9, color="#52514e")
    ax.set_yticks(range(k))
    ax.set_yticklabels(matriz.index, fontsize=9, color="#52514e")
    ax.tick_params(length=0)
    for borde in ax.spines.values():
        borde.set_visible(False)
    # La primera fila y la última columna quedan vacías por la máscara
    ax.set_xlim(-0.5, k - 1.5)
    ax.set_ylim(k - 0.5, 0.5)

    cbar = fig.colorbar(im, ax=ax, fraction=0.04, pad=0.02)
    cbar.outline.set_visible(False)
    cbar.ax.tick_params(labelsize=8, colors="#52514e", length=0)
    cbar.set_label("Correlación (−1 a 1)", fontsize=9, color="#52514e")

    ax.set_title(titulo, fontsize=12, color="#0b0b0b", loc="left", pad=12)
    fig.tight_layout()
    fig.savefig(ruta_png, dpi=150)
    plt.close(fig)


def analizar_correlacion(df: pd.DataFrame, ruta_base: str):
    """Calcula todo, lo imprime y escribe <ruta_base>_correlacion.png / .xlsx."""
    datos = tabla_numerica(df)
    mats = matrices_correlacion(datos)
    pares = pares_ordenados(mats)
    cat = asociacion_categorica(df, datos)

    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", 20)
    print(f"\nIntervenciones analizadas: {len(datos)}")

    print("\n── Pares más correlacionados (Spearman) ──")
    hallazgos = pares[pares["Por fórmula"] == ""]
    print(hallazgos.head(15).to_string(index=False))
    print(f"\n(Se omiten {len(pares) - len(hallazgos)} pares relacionados por fórmula; están en el Excel.)")

    print("\n── Variables categóricas vs numéricas (η) ──")
    print(cat.head(15).to_string(index=False))

    ruta_png = f"{ruta_base}_correlacion.png"
    ruta_xlsx = f"{ruta_base}_correlacion.xlsx"
    graficar_heatmap(mats["spearman"], f"Correlación de Spearman · {len(datos)} intervenciones", ruta_png)

    with pd.ExcelWriter(ruta_xlsx) as xw:
        pares.to_excel(xw, sheet_name="Pares", index=False)
        mats["spearman"].round(3).to_excel(xw, sheet_name="Spearman")
        mats["pearson"].round(3).to_excel(xw, sheet_name="Pearson")
        mats["n"].to_excel(xw, sheet_name="n por par")
        cat.to_excel(xw, sheet_name="Categóricas (eta)", index=False)

    print(f"\n✅ Mapa de calor: {ruta_png}")
    print(f"✅ Tablas:       {ruta_xlsx}")
    return {"datos": datos, **mats, "pares": pares, "categoricas": cat}
