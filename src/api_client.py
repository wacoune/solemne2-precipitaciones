"""
api_client.py
=============
Capa de acceso a datos. Se comunica con la API REST pública de datos.gob.cl
(plataforma CKAN) usando solicitudes HTTP GET.

Endpoints utilizados:
    - package_show      -> metadatos de un conjunto de datos y su lista de recursos.
    - datastore_search  -> registros de un recurso tabular, con paginación.

Ninguna otra parte del proyecto hace solicitudes HTTP: si la API cambia,
solo se modifica este archivo.
"""

from __future__ import annotations

import json

import requests

BASE_URL = "https://datos.gob.cl/api/3/action"
TIMEOUT_SEGUNDOS = 30
TAMANO_PAGINA = 1000  # registros por solicitud (la API permite hasta 32 000)

# Conjunto de datos elegido: precipitaciones diarias de la DGAC, 1er semestre 2024.
# Se verificó que sus recursos de feb. a jun. tienen el DataStore activo y con
# registros (otros semestres aparecen "activos" pero devuelven 0 registros).
ID_CONJUNTO = "precipitaciones-2024"
URL_CONJUNTO = f"https://datos.gob.cl/dataset/{ID_CONJUNTO}"


class ErrorAPI(Exception):
    """Error controlado al consultar la API (red, HTTP o respuesta inválida)."""


def _consultar(accion: str, parametros: dict) -> dict:
    """
    Ejecuta un GET contra la API de CKAN y devuelve el contenido de 'result'.

    Args:
        accion: nombre de la acción CKAN (por ejemplo, 'package_show').
        parametros: parámetros de la consulta (query string).

    Raises:
        ErrorAPI: si hay un problema de red, un código HTTP de error,
                  una respuesta que no es JSON o 'success' = false.
    """
    url = f"{BASE_URL}/{accion}"
    try:
        respuesta = requests.get(url, params=parametros, timeout=TIMEOUT_SEGUNDOS)
        respuesta.raise_for_status()
    except requests.exceptions.Timeout as exc:
        raise ErrorAPI("La API de datos.gob.cl no respondió a tiempo.") from exc
    except requests.exceptions.RequestException as exc:
        raise ErrorAPI(f"No fue posible conectar con datos.gob.cl: {exc}") from exc

    try:
        contenido = json.loads(respuesta.text)
    except json.JSONDecodeError as exc:
        raise ErrorAPI("La API devolvió una respuesta que no es JSON válido.") from exc

    if not contenido.get("success", False):
        detalle = contenido.get("error", {})
        raise ErrorAPI(f"La API informó un error en '{accion}': {detalle}")
    return contenido["result"]


def obtener_metadatos(id_conjunto: str) -> dict:
    """Devuelve los metadatos de un conjunto de datos (título, institución, recursos...)."""
    return _consultar("package_show", {"id": id_conjunto})


def listar_recursos_consultables(metadatos: dict) -> tuple[list[dict], list[dict]]:
    """
    Separa los recursos del conjunto en dos listas:
        - consultables: tienen el DataStore activo (se pueden leer por API).
        - no_disponibles: solo se pueden descargar como archivo (no por API).
    """
    consultables, no_disponibles = [], []
    for recurso in metadatos.get("resources", []):
        if recurso.get("datastore_active"):
            consultables.append(recurso)
        else:
            no_disponibles.append(recurso)
    consultables.sort(key=lambda r: r.get("position", 0))
    return consultables, no_disponibles


def descargar_registros(id_recurso: str, tamano_pagina: int = TAMANO_PAGINA) -> tuple[list[dict], list[dict]]:
    """
    Descarga TODOS los registros de un recurso usando paginación (limit/offset).

    Returns:
        (campos, registros): la lista de campos (columnas) y la lista de filas.
    """
    registros: list[dict] = []
    campos: list[dict] = []
    desplazamiento = 0
    while True:
        resultado = _consultar(
            "datastore_search",
            {"resource_id": id_recurso, "limit": tamano_pagina, "offset": desplazamiento},
        )
        campos = resultado.get("fields", campos)
        pagina = resultado.get("records", [])
        registros.extend(pagina)
        total = resultado.get("total", len(registros))
        desplazamiento += tamano_pagina
        if not pagina or len(registros) >= total:
            break
    return campos, registros
