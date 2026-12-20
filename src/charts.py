"""
charts.py
=========
Gráficos con matplotlib. Cada función recibe datos ya calculados y devuelve una
figura (matplotlib.figure.Figure), que la app muestra con st.pyplot().

Criterios de diseño aplicados:
    - Cada zona tiene SIEMPRE el mismo color (el color sigue a la zona, no a su
      posición), para que el usuario lo reconozca en todos los gráficos.
    - Paleta categórica validada para daltonismo; magnitudes en una sola tonalidad.
    - Ejes y grilla discretos, títulos que dicen qué muestra el gráfico, unidades visibles.
"""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")  # backend sin ventana: necesario en servidores (Streamlit Cloud)

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap, PowerNorm

from src.data_processing import NOMBRES_MESES, ORDEN_ZONAS

COLOR_TEXTO = "#191919"
COLOR_TEXTO_SEC = "#666666"
COLOR_GRILLA = "#e6e6e6"

COLORES_ZONA = {
    "Norte Grande": "#f2a600",
    "Norte Chico": "#ee7fac",
    "Centro": "#257de0",
    "Sur": "#00b894",
    "Austral": "#6a4ce2",
    "Insular": "#f47230",
    "Antártica": "#8c8c8c",
}
# Forma de marcador por zona: segunda codificación (no depender solo del color).
MARCADORES_ZONA = {"Norte Grande": "^", "Norte Chico": "v", "Centro": "o", "Sur": "s",
                   "Austral": "D", "Insular": "P", "Antártica": "X"}
PALETA_SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
MAPA_AZULES = LinearSegmentedColormap.from_list("azules", ["#f4f8fd", "#9cc3f0", "#257de0", "#0b3d7a"])

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 11,
    "axes.edgecolor": COLOR_GRILLA,
    "axes.labelcolor": COLOR_TEXTO_SEC,
    "axes.titlecolor": COLOR_TEXTO,
    "axes.titlesize": 12,
    "axes.titleweight": "bold",
    "axes.titlelocation": "left",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "xtick.color": COLOR_TEXTO_SEC,
    "ytick.color": COLOR_TEXTO_SEC,
    "legend.frameon": False,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
})


def _grilla(ax, eje: str = "y") -> None:
    ax.grid(axis=eje, color=COLOR_GRILLA, linewidth=0.8)
    ax.set_axisbelow(True)


def _leyenda_zonas(ax, zonas) -> None:
    from matplotlib.patches import Patch
    presentes = [z for z in ORDEN_ZONAS if z in set(zonas)]
    ax.legend(handles=[Patch(color=COLORES_ZONA[z], label=z) for z in presentes],
              loc="lower right", fontsize=9, title="Zona", title_fontsize=9)


def grafico_ranking(tabla: pd.DataFrame, top_n: int = 15) -> plt.Figure:
    """Barras horizontales: estaciones con mayor precipitación acumulada."""
    datos = tabla.nlargest(top_n, "total_mm").iloc[::-1]
    fig, ax = plt.subplots(figsize=(7.2, 0.36 * len(datos) + 1.4))
    colores = [COLORES_ZONA.get(z, "#999999") for z in datos["zona"]]
    barras = ax.barh(datos["estacion"], datos["total_mm"], color=colores, height=0.7)
    for barra, valor in zip(barras, datos["total_mm"]):
        ax.text(barra.get_width() + datos["total_mm"].max() * 0.01, barra.get_y() + barra.get_height() / 2,
                f"{valor:,.0f}".replace(",", "."), va="center", fontsize=8.5, color=COLOR_TEXTO)
    ax.set_xlabel("Precipitación acumulada (mm)")
    ax.set_title(f"Top {len(datos)} estaciones por precipitación acumulada")
    ax.set_xlim(0, datos["total_mm"].max() * 1.12)
    _grilla(ax, "x")
    _leyenda_zonas(ax, datos["zona"])
    fig.tight_layout()
    return fig


def grafico_mensual_zonas(pivote: pd.DataFrame) -> plt.Figure:
    """Líneas: promedio del acumulado mensual de las estaciones de cada zona."""
    fig, ax = plt.subplots(figsize=(9, 4.4))
    meses = list(pivote.index)
    etiquetas = [NOMBRES_MESES[m][:3] for m in meses]
    for zona in [z for z in ORDEN_ZONAS if z in pivote.columns]:
        serie = pivote[zona]
        ax.plot(etiquetas, serie, marker=MARCADORES_ZONA[zona], markersize=6, linewidth=2,
                color=COLORES_ZONA[zona], label=zona)
    ax.set_ylabel("mm por mes (promedio de estaciones)")
    ax.set_title("Evolución mensual de la precipitación por zona")
    _grilla(ax)
    ax.legend(loc="upper left", fontsize=9, ncol=2)
    fig.tight_layout()
    return fig


def grafico_perfil_latitudinal(tabla: pd.DataFrame, etiquetar: int = 6) -> plt.Figure:
    """Dispersión latitud vs. acumulado: muestra el gradiente norte-sur de Chile."""
    fig, ax = plt.subplots(figsize=(9, 4.6))
    for zona in [z for z in ORDEN_ZONAS if z in set(tabla["zona"])]:
        sub = tabla[tabla["zona"] == zona]
        ax.scatter(sub["latitud"].abs(), sub["total_mm"], s=85, color=COLORES_ZONA[zona],
                   marker=MARCADORES_ZONA[zona],
                   edgecolor="white", linewidth=1.5, label=zona, zorder=3)
    # Etiquetas directas en las estaciones más lluviosas. Para cada una se prueban
    # cuatro posiciones y se elige la primera que no choca con etiquetas ya puestas.
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    ocupadas = []
    posiciones = [((7, 4), "left"), ((-7, 4), "right"), ((7, -13), "left"), ((-7, -13), "right")]
    for _, fila in tabla.nlargest(etiquetar, "total_mm").iterrows():
        nombre = fila["estacion"].split(",")[0].replace(" Ad.", "").replace(" Ap.", "")
        punto = (abs(fila["latitud"]), fila["total_mm"])
        for desplazamiento, alineacion in posiciones:
            texto = ax.annotate(nombre, punto, xytext=desplazamiento, ha=alineacion,
                                textcoords="offset points", fontsize=8.5, color=COLOR_TEXTO_SEC)
            caja = texto.get_window_extent(renderer).expanded(1.05, 1.15)
            if not any(caja.overlaps(otra) for otra in ocupadas):
                ocupadas.append(caja)
                break
            texto.remove()
    ax.set_xlabel("Latitud sur (°)  ←  norte · sur  →")
    ax.set_ylabel("Precipitación acumulada (mm)")
    ax.set_title("Perfil latitudinal: más al sur, más lluvia… hasta la Patagonia oriental")
    _grilla(ax)
    ax.legend(loc="upper left", fontsize=8.5, ncol=2)
    fig.tight_layout()
    return fig


def grafico_serie_diaria(serie: pd.DataFrame, acumulada: bool) -> plt.Figure:
    """Serie de tiempo diaria (barras finas) o acumulada (líneas) para estaciones elegidas."""
    fig, ax = plt.subplots(figsize=(9, 4.4))
    columnas = list(serie.columns)[: len(PALETA_SERIES)]
    if acumulada or len(columnas) > 1:
        for i, col in enumerate(columnas):
            ax.plot(serie.index, serie[col], linewidth=2, color=PALETA_SERIES[i], label=col,
                    drawstyle="default" if acumulada else "steps-mid")
    else:
        col = columnas[0]
        ax.bar(serie.index, serie[col].fillna(0), width=0.8, color=PALETA_SERIES[0], label=col)
    ax.set_ylabel("mm acumulados" if acumulada else "mm por día")
    ax.set_title("Precipitación acumulada en el período" if acumulada else "Precipitación diaria")
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    _grilla(ax)
    if len(columnas) > 1 or acumulada:
        ax.legend(loc="upper left", fontsize=8.5)
    fig.tight_layout()
    return fig


def grafico_mapa_calor(df: pd.DataFrame, codigos: list[int] | None = None) -> plt.Figure:
    """Mapa de calor estación × día (estaciones de norte a sur). Gris = dato faltante."""
    datos = df if codigos is None else df[df["codigo"].isin(codigos)]
    orden = datos.drop_duplicates("codigo").sort_values("latitud", ascending=False)["estacion"].tolist()
    # pivot (y no pivot_table con suma) para conservar los NaN: un día sin dato no es un día seco.
    matriz = datos.pivot(index="estacion", columns="fecha", values="precipitacion_mm").reindex(orden)
    alto = max(3.2, 0.24 * len(orden) + 1.4)
    fig, ax = plt.subplots(figsize=(10, alto))
    cmap = MAPA_AZULES.copy()
    cmap.set_bad("#d9d9d9")
    valores = np.ma.masked_invalid(matriz.to_numpy(dtype=float))
    imagen = ax.imshow(valores, aspect="auto", cmap=cmap, interpolation="nearest",
                       norm=PowerNorm(gamma=0.45, vmin=0, vmax=max(1.0, np.nanmax(matriz.to_numpy(dtype=float)))))
    fechas = list(matriz.columns)
    inicios_mes = [i for i, f in enumerate(fechas) if f.day == 1]
    ax.set_xticks(inicios_mes, [NOMBRES_MESES[fechas[i].month][:3] for i in inicios_mes])
    ax.set_yticks(range(len(orden)), [n[:32] for n in orden], fontsize=7.5)
    for spine in ax.spines.values():
        spine.set_visible(False)
    barra = fig.colorbar(imagen, ax=ax, pad=0.01, fraction=0.03)
    barra.set_label("mm/día", color=COLOR_TEXTO_SEC)
    ax.set_title("Calendario de lluvias: cada fila es una estación (norte arriba, sur abajo)")
    fig.tight_layout()
    return fig


def grafico_calidad(tabla: pd.DataFrame) -> plt.Figure:
    """Barras: % de días sin dato por estación (solo estaciones con faltantes)."""
    datos = tabla[tabla["pct_faltantes"] > 0].sort_values("pct_faltantes")
    fig, ax = plt.subplots(figsize=(7.2, 0.45 * max(len(datos), 1) + 1.4))
    if datos.empty:
        ax.text(0.5, 0.5, "Sin datos faltantes en la selección", ha="center", va="center",
                transform=ax.transAxes, color=COLOR_TEXTO_SEC)
        ax.set_axis_off()
    else:
        barras = ax.barh(datos["estacion"], datos["pct_faltantes"], color="#8c8c8c", height=0.6)
        for barra, (pct, n) in zip(barras, zip(datos["pct_faltantes"], datos["dias_faltantes"])):
            ax.text(barra.get_width() + 0.3, barra.get_y() + barra.get_height() / 2,
                    f"{pct:.1f}% ({n} días)", va="center", fontsize=8.5, color=COLOR_TEXTO)
        ax.set_xlabel("% de días sin registro")
        ax.set_xlim(0, datos["pct_faltantes"].max() * 1.35)
        _grilla(ax, "x")
    ax.set_title("Completitud: estaciones con días sin registro")
    fig.tight_layout()
    return fig
