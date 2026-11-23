"""Métricas del Taller de Mantenimiento Interno: carga de datos de GESPRO, métricas y generación del reporte HTML.

Módulos:
- config:   referencias de costeo y paleta de colores (lo que se edita a mano)
- carga:    lectura y limpieza del Excel de GESPRO
- metricas: cálculo de KPIs y agregados para cada página del reporte
- reporte:  relleno de la plantilla (template/) y escritura del HTML final
- correlacion: correlación entre variables (Spearman/Pearson, η) y mapa de calor
"""

from metricas_taller_mtto_int.carga import cargar_datos
from metricas_taller_mtto_int.reporte import generar_html

__all__ = ["cargar_datos", "generar_html"]
