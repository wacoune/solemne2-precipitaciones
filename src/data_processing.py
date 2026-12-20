"""
data_processing.py
==================
Transforma la respuesta cruda de la API en un DataFrame limpio y tipado.

Problemas reales detectados en los datos de la DGAC y cómo se resuelven:

1. Encabezado perdido: los CSV se publicaron SIN fila de encabezado, por lo que
   el DataStore tomó la primera fila de datos como nombres de columna
   (por ejemplo, la columna de precipitación se llama "0.0"). Esa fila
   (día 1 de la primera estación) se recupera y se agrega como dato.
2. Columnas con nombres sin sentido: se renombran por POSICIÓN a nombres
   descriptivos, así el código no depende de los valores de cada mes.
3. Tipos inconsistentes: según el mes, la precipitación llega como número
   o como texto. Se convierte a número; los vacíos pasan a NaN (dato faltante).
4. Latitud como texto ("18&deg 21' 20'' S"): se convierte a grados decimales.
5. Nombres con espacios dobles: se normalizan.
"""

from __future__ import annotations

import re

import pandas as pd

# Orden de las columnas tal como vienen en el CSV de la DGAC.
COLUMNAS = [
    "codigo",
    "estacion",
    "latitud_txt",
    "altitud_m",
    "anio",
    "mes",
    "dia",
    "precipitacion_mm",
]

NOMBRES_MESES = {
    1: "Enero", 2: "Febrero", 3: "Marzo", 4: "Abril", 5: "Mayo", 6: "Junio",
    7: "Julio", 8: "Agosto", 9: "Septiembre", 10: "Octubre", 11: "Noviembre", 12: "Diciembre",
}

# Estaciones insulares y antárticas: su latitud no representa la zona continental.
ESTACIONES_INSULARES = {270001: "Insular", 330031: "Insular"}  # Isla de Pascua, Juan Fernández
ESTACIONES_ANTARTICAS = {950001: "Antártica"}

# Orden geográfico de norte a sur (se usa en filtros y gráficos).
ORDEN_ZONAS = ["Norte Grande", "Norte Chico", "Centro", "Sur", "Austral", "Insular", "Antártica"]

_PATRON_LATITUD = re.compile(r"(\d+)\D+(\d+)'\s*(\d+)''\s*([NS])")


def latitud_a_decimal(texto: str) -> float | None:
    """
    Convierte una latitud en grados-minutos-segundos a grados decimales.

    >>> round(latitud_a_decimal("18&deg 21' 20'' S"), 4)
    -18.3556
    """
    if not isinstance(texto, str):
        return None
    coincidencia = _PATRON_LATITUD.search(texto)
    if not coincidencia:
        return None
    grados, minutos, segundos, hemisferio = coincidencia.groups()
    valor = int(grados) + int(minutos) / 60 + int(segundos) / 3600
    return -valor if hemisferio == "S" else valor


def asignar_zona(codigo: int, latitud: float | None) -> str:
    """Clasifica una estación en una macrozona geográfica de Chile."""
    if codigo in ESTACIONES_INSULARES:
        return ESTACIONES_INSULARES[codigo]
    if codigo in ESTACIONES_ANTARTICAS:
        return ESTACIONES_ANTARTICAS[codigo]
    if latitud is None:
        return "Sin zona"
    lat = abs(latitud)
    if lat < 26:
        return "Norte Grande"
    if lat < 32:
        return "Norte Chico"
    if lat < 37:
        return "Centro"
    if lat < 43:
        return "Sur"
    return "Austral"


def _encabezado_es_dato(nombres_campos: list[str]) -> bool:
    """True si los 'nombres' de columna son en realidad valores (ej.: '180005')."""
    return bool(nombres_campos) and str(nombres_campos[0]).strip().isdigit()


def registros_a_dataframe(campos: list[dict], registros: list[dict]) -> pd.DataFrame:
    """
    Convierte la respuesta de datastore_search (un recurso = un mes) en un DataFrame
    con columnas descriptivas, recuperando la fila usada como encabezado si corresponde.
    """
    nombres = [c["id"] for c in campos if c["id"] != "_id"]
    if len(nombres) != len(COLUMNAS):
        raise ValueError(
            f"Estructura inesperada: {len(nombres)} columnas (se esperaban {len(COLUMNAS)})."
        )

    df = pd.DataFrame(registros, columns=["_id"] + nombres).drop(columns="_id")
    df.columns = COLUMNAS

    if _encabezado_es_dato(nombres):
        fila_recuperada = pd.DataFrame([nombres], columns=COLUMNAS)
        df = pd.concat([fila_recuperada, df], ignore_index=True)
    return df


def limpiar(df: pd.DataFrame) -> pd.DataFrame:
    """Aplica tipos, normaliza textos y crea columnas derivadas (fecha, latitud, zona)."""
    df = df.copy()

    # Tipos numéricos. errors="coerce" convierte vacíos o textos inválidos en NaN.
    for col in ["codigo", "altitud_m", "anio", "mes", "dia"]:
        df[col] = pd.to_numeric(df[col], errors="coerce").astype("Int64")
    df["precipitacion_mm"] = pd.to_numeric(
        df["precipitacion_mm"].replace("", None), errors="coerce"
    )

    # Valores negativos no tienen sentido físico: se tratan como faltantes.
    df.loc[df["precipitacion_mm"] < 0, "precipitacion_mm"] = float("nan")

    # Textos: espacios dobles, espacios al inicio/final.
    df["estacion"] = df["estacion"].astype(str).str.replace(r"\s+", " ", regex=True).str.strip()

    # Columnas derivadas.
    df["fecha"] = pd.to_datetime(
        dict(year=df["anio"], month=df["mes"], day=df["dia"]), errors="coerce"
    )
    df["latitud"] = df["latitud_txt"].apply(latitud_a_decimal)
    df["zona"] = [asignar_zona(int(c), lat) for c, lat in zip(df["codigo"], df["latitud"])]
    df["nombre_mes"] = df["mes"].map(NOMBRES_MESES)

    df = (
        df.dropna(subset=["codigo", "fecha"])
        .drop_duplicates(subset=["codigo", "fecha"])
        .drop(columns=["latitud_txt"])
        .sort_values(["latitud", "fecha"], ascending=[False, True])
        .reset_index(drop=True)
    )
    return df


def construir_dataset(respuestas: list[tuple[list[dict], list[dict]]]) -> pd.DataFrame:
    """Une varios meses (una tupla campos/registros por mes) en un solo DataFrame limpio."""
    partes = [registros_a_dataframe(c, r) for c, r in respuestas if r]
    if not partes:
        return pd.DataFrame(columns=COLUMNAS)
    return limpiar(pd.concat(partes, ignore_index=True))
