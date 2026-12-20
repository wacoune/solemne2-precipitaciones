"""
analysis.py
===========
Cálculos de análisis sobre el DataFrame limpio. Todas las funciones son puras:
reciben un DataFrame y devuelven un resultado, sin efectos secundarios, lo que
permite probarlas por separado y reutilizarlas en la aplicación y en el informe.

Definición clave:
    "Día con lluvia" = día con precipitación >= umbral (por defecto 1,0 mm,
    criterio habitual en climatología para descartar lloviznas y rocío).
"""

from __future__ import annotations

import pandas as pd

UMBRAL_DIA_LLUVIA_MM = 1.0


def resumen_general(df: pd.DataFrame, umbral: float = UMBRAL_DIA_LLUVIA_MM) -> dict:
    """Indicadores principales (KPI) para el encabezado del tablero."""
    por_estacion = totales_por_estacion(df, umbral)
    evento = df.loc[df["precipitacion_mm"].idxmax()] if df["precipitacion_mm"].notna().any() else None
    return {
        "n_estaciones": int(df["codigo"].nunique()),
        "n_registros": int(len(df)),
        "fecha_inicio": df["fecha"].min(),
        "fecha_fin": df["fecha"].max(),
        "pct_faltantes": float(df["precipitacion_mm"].isna().mean() * 100),
        "promedio_acumulado_mm": float(por_estacion["total_mm"].mean()),
        "estacion_mas_lluviosa": por_estacion.iloc[0]["estacion"] if len(por_estacion) else "-",
        "total_mas_lluviosa_mm": float(por_estacion.iloc[0]["total_mm"]) if len(por_estacion) else 0.0,
        "max_diario_mm": float(evento["precipitacion_mm"]) if evento is not None else 0.0,
        "max_diario_estacion": evento["estacion"] if evento is not None else "-",
        "max_diario_fecha": evento["fecha"] if evento is not None else None,
        "estaciones_secas": int((por_estacion["total_mm"] < 1).sum()),
    }


def totales_por_estacion(df: pd.DataFrame, umbral: float = UMBRAL_DIA_LLUVIA_MM) -> pd.DataFrame:
    """
    Una fila por estación con: acumulado, días con lluvia, intensidad,
    máximo diario, concentración y completitud de datos.
    """
    grupos = df.groupby(["codigo", "estacion", "zona", "latitud", "altitud_m"], dropna=False)
    tabla = grupos["precipitacion_mm"].agg(
        total_mm="sum",
        max_diario_mm="max",
        dias_validos="count",
        dias_totales="size",
        dias_lluvia=lambda s: int((s >= umbral).sum()),
    ).reset_index()

    tabla["dias_faltantes"] = tabla["dias_totales"] - tabla["dias_validos"]
    tabla["pct_faltantes"] = tabla["dias_faltantes"] / tabla["dias_totales"] * 100
    # Intensidad: cuánto llueve, en promedio, cuando llueve.
    tabla["intensidad_mm_dia"] = (tabla["total_mm"] / tabla["dias_lluvia"]).where(tabla["dias_lluvia"] > 0)
    # Concentración: % del acumulado que cayó en los 3 días más lluviosos.
    top3 = df.groupby("codigo")["precipitacion_mm"].apply(lambda s: s.nlargest(3).sum())
    tabla["pct_en_top3_dias"] = (
        tabla["codigo"].map(top3) / tabla["total_mm"] * 100
    ).where(tabla["total_mm"] > 0)
    return tabla.sort_values("total_mm", ascending=False).reset_index(drop=True)


def totales_mensuales(df: pd.DataFrame) -> pd.DataFrame:
    """Acumulado mensual por estación (filas = estación, columnas = mes)."""
    return (
        df.groupby(["codigo", "estacion", "zona", "latitud", "mes"])["precipitacion_mm"]
        .sum(min_count=1)
        .reset_index()
    )


def promedio_mensual_por_zona(df: pd.DataFrame) -> pd.DataFrame:
    """
    Promedio, entre estaciones de cada zona, del acumulado mensual.
    Se promedia (no se suma) para que las zonas con más estaciones no parezcan más lluviosas.
    """
    mensual = totales_mensuales(df)
    return mensual.pivot_table(index="mes", columns="zona", values="precipitacion_mm", aggfunc="mean")


def eventos_extremos(df: pd.DataFrame, minimo_mm: float = 30.0, n: int = 15) -> pd.DataFrame:
    """Días con precipitación igual o superior a 'minimo_mm', ordenados de mayor a menor."""
    eventos = df[df["precipitacion_mm"] >= minimo_mm]
    return (
        eventos.sort_values("precipitacion_mm", ascending=False)
        .head(n)[["fecha", "estacion", "zona", "precipitacion_mm"]]
        .reset_index(drop=True)
    )


def correlacion_latitud(tabla_estaciones: pd.DataFrame) -> float:
    """
    Correlación de Spearman entre latitud absoluta y acumulado, solo estaciones
    continentales. Spearman (por rangos) es adecuada porque la relación no es lineal.
    """
    continental = tabla_estaciones[~tabla_estaciones["zona"].isin(["Insular", "Antártica"])]
    if len(continental) < 3:
        return float("nan")
    rangos_lat = continental["latitud"].abs().rank()
    rangos_total = continental["total_mm"].rank()
    return float(rangos_lat.corr(rangos_total))


def serie_diaria(df: pd.DataFrame, codigos: list[int], acumulada: bool = False) -> pd.DataFrame:
    """Serie diaria (filas = fecha, columnas = estación). Opcionalmente acumulada."""
    subset = df[df["codigo"].isin(codigos)]
    tabla = subset.pivot_table(index="fecha", columns="estacion", values="precipitacion_mm", aggfunc="sum")
    return tabla.fillna(0).cumsum() if acumulada else tabla
