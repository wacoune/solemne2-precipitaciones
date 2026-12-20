"""
app.py — Aplicación web (Streamlit)
===================================
"¿Dónde llueve en Chile?" Tablero interactivo de precipitaciones diarias medidas
por la Dirección General de Aeronáutica Civil (DGAC) en 33 aeródromos y estaciones
de Chile, primer semestre 2024. Datos obtenidos en vivo desde la API REST de
datos.gob.cl.

Ejecutar localmente:
    pip install -r requirements.txt
    streamlit run app.py

Arquitectura (cada capa en su propio módulo):
    src/api_client.py       -> solicitudes GET a la API (requests + json)
    src/data_processing.py  -> limpieza y transformación (pandas)
    src/analysis.py         -> indicadores y agregaciones (pandas)
    src/charts.py           -> gráficos (matplotlib)
    app.py                  -> interfaz y flujo de interacción (streamlit)
"""

from __future__ import annotations

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

from src import analysis, charts
from src.api_client import (
    ID_CONJUNTO,
    URL_CONJUNTO,
    ErrorAPI,
    descargar_registros,
    listar_recursos_consultables,
    obtener_metadatos,
)
from src.data_processing import NOMBRES_MESES, ORDEN_ZONAS, construir_dataset

st.set_page_config(
    page_title="¿Dónde llueve en Chile? | Precipitaciones DGAC 2024",
    page_icon="🌧️",
    layout="wide",
    initial_sidebar_state="expanded",
)


# --------------------------------------------------------------------------------------
# 1. Carga de datos (con caché: la API se consulta como máximo una vez por hora)
# --------------------------------------------------------------------------------------
@st.cache_data(ttl=3600, show_spinner=False)
def cargar_datos() -> tuple[pd.DataFrame, dict]:
    """Descarga todos los meses disponibles por API y devuelve (datos limpios, info de la fuente)."""
    metadatos = obtener_metadatos(ID_CONJUNTO)
    consultables, no_disponibles = listar_recursos_consultables(metadatos)

    respuestas, vacios = [], []
    for recurso in consultables:
        campos, registros = descargar_registros(recurso["id"])
        if registros:
            respuestas.append((campos, registros))
        else:
            vacios.append(recurso["name"])

    info = {
        "titulo": " ".join(metadatos.get("title", "").split()),
        "institucion": metadatos.get("organization", {}).get("title", ""),
        "licencia": metadatos.get("license_title", ""),
        "recursos_usados": [r["name"] for r in consultables if r["name"] not in vacios],
        "recursos_sin_api": [r["name"] for r in no_disponibles] + vacios,
        "registros_api": sum(len(r) for _, r in respuestas),
        "descargado": pd.Timestamp.now(tz="America/Santiago").strftime("%d-%m-%Y %H:%M"),
    }
    return construir_dataset(respuestas), info


def mostrar(fig: plt.Figure) -> None:
    """Muestra una figura de matplotlib y libera memoria."""
    st.pyplot(fig)
    plt.close(fig)


def decimal(valor: float, decimales: int = 1) -> str:
    """Número con coma decimal (formato chileno): 1.6 -> '1,6'."""
    return f"{valor:.{decimales}f}".replace(".", ",")


def formato_mm(valor: float) -> str:
    """Número con separador de miles chileno: 1234.5 -> '1.234,5 mm'."""
    return f"{valor:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".") + " mm"


# --------------------------------------------------------------------------------------
# 2. Encabezado y carga
# --------------------------------------------------------------------------------------
st.title("🌧️ ¿Dónde llueve en Chile?")
st.markdown(
    "Precipitación diaria registrada por la **DGAC** en aeródromos y estaciones de Arica a la "
    "Antártica · **febrero–junio 2024** · datos en vivo desde la API de "
    f"[datos.gob.cl]({URL_CONJUNTO})."
)

with st.spinner("Consultando la API de datos.gob.cl…"):
    try:
        datos, info = cargar_datos()
    except ErrorAPI as error:
        st.error(f"**No se pudieron obtener los datos.** {error}")
        st.caption("Revisa tu conexión a internet e inténtalo de nuevo. Si el problema persiste, "
                   "el portal datos.gob.cl podría estar en mantención.")
        if st.button("🔄 Reintentar"):
            st.cache_data.clear()
            st.rerun()
        st.stop()

if datos.empty:
    st.warning("La API respondió, pero sin registros. Intenta más tarde.")
    st.stop()


# --------------------------------------------------------------------------------------
# 3. Barra lateral: filtros (todo el tablero responde a ellos)
# --------------------------------------------------------------------------------------
VALORES_INICIALES = {
    "f_meses": sorted(datos["mes"].unique().tolist()),
    "f_zonas": [z for z in ORDEN_ZONAS if z in set(datos["zona"])],
    "f_estaciones": [],
    "f_umbral": analysis.UMBRAL_DIA_LLUVIA_MM,
}
for clave, valor in VALORES_INICIALES.items():
    st.session_state.setdefault(clave, valor)


def restablecer_filtros() -> None:
    for clave, valor in VALORES_INICIALES.items():
        st.session_state[clave] = valor


with st.sidebar:
    st.header("🔎 Filtros")
    meses = st.multiselect(
        "Meses", options=VALORES_INICIALES["f_meses"], key="f_meses",
        format_func=lambda m: NOMBRES_MESES[m],
        help="Enero 2024 no está disponible por API (ver pestaña Calidad de datos).",
    )
    zonas = st.multiselect(
        "Zonas geográficas", options=VALORES_INICIALES["f_zonas"], key="f_zonas",
        help="Norte Grande < 26°S · Norte Chico 26–32°S · Centro 32–37°S · Sur 37–43°S · "
             "Austral > 43°S. Isla de Pascua y Juan Fernández = Insular.",
    )
    estaciones_zona = (
        datos[datos["zona"].isin(zonas)].drop_duplicates("codigo")
        .sort_values("latitud", ascending=False)["estacion"].tolist()
    )
    st.session_state["f_estaciones"] = [e for e in st.session_state["f_estaciones"] if e in estaciones_zona]
    estaciones = st.multiselect(
        "Estaciones (opcional)", options=estaciones_zona, key="f_estaciones",
        placeholder="Todas las de las zonas elegidas",
        help="Ordenadas de norte a sur. Déjalo vacío para incluir todas.",
    )
    umbral = st.slider(
        "Umbral de 'día con lluvia' (mm)", min_value=0.1, max_value=10.0, step=0.1, key="f_umbral",
        help="Un día cuenta como lluvioso si la precipitación es mayor o igual a este valor. "
             "1,0 mm es el criterio climatológico habitual.",
    )
    st.button("↺ Restablecer filtros", on_click=restablecer_filtros, use_container_width=True)
    st.divider()
    st.caption(f"**Fuente:** {info['institucion']} — {info['titulo']}  \n"
               f"Licencia: {info['licencia']}  \nConsulta a la API: {info['descargado']}")

filtro = datos["mes"].isin(meses) & datos["zona"].isin(zonas)
if estaciones:
    filtro &= datos["estacion"].isin(estaciones)
df = datos[filtro]

if df.empty:
    st.warning("No hay datos para la combinación de filtros elegida. Agrega al menos un mes y una zona, "
               "o pulsa **Restablecer filtros** en la barra lateral.")
    st.stop()

tabla_est = analysis.totales_por_estacion(df, umbral)
resumen = analysis.resumen_general(df, umbral)


# --------------------------------------------------------------------------------------
# 4. Indicadores principales
# --------------------------------------------------------------------------------------
c1, c2, c3, c4 = st.columns(4)
c1.metric("Estaciones analizadas", resumen["n_estaciones"],
          help=f"{resumen['n_registros']:,} registros diarios".replace(",", "."))
c2.metric("Acumulado promedio", formato_mm(resumen["promedio_acumulado_mm"]),
          help="Promedio, entre las estaciones filtradas, de la precipitación total del período.")
c3.metric(f"Más lluviosa: {resumen['estacion_mas_lluviosa'].split(',')[0]}",
          formato_mm(resumen["total_mas_lluviosa_mm"]),
          help=f"Estación con mayor acumulado: {resumen['estacion_mas_lluviosa']}.")
fecha_max = resumen["max_diario_fecha"].strftime("%d-%m-%Y") if resumen["max_diario_fecha"] is not None else "-"
c4.metric(f"Récord diario: {resumen['max_diario_estacion'].split(',')[0]}",
          formato_mm(resumen["max_diario_mm"]),
          help=f"Mayor lluvia en un solo día: {resumen['max_diario_estacion']}, el {fecha_max}.")

filtros_txt = f"{len(meses)} mes(es), {len(zonas)} zona(s)"
if estaciones:
    filtros_txt += f", {len(estaciones)} estación(es)"
st.caption(f"Período: {resumen['fecha_inicio']:%d-%m-%Y} a {resumen['fecha_fin']:%d-%m-%Y} · "
           f"Días sin dato: {decimal(resumen['pct_faltantes'])}% · Filtros activos: {filtros_txt}.")


# --------------------------------------------------------------------------------------
# 5. Pestañas de análisis
# --------------------------------------------------------------------------------------
tab_pan, tab_lat, tab_serie, tab_ext, tab_cal, tab_datos = st.tabs([
    "📊 Panorama", "🧭 Norte vs. Sur", "📈 Por estación", "⛈️ Eventos extremos",
    "🧹 Calidad de datos", "📄 Datos y método",
])

# ---- Panorama ------------------------------------------------------------------------
with tab_pan:
    izq, der = st.columns([3, 2], gap="large")
    with izq:
        if len(tabla_est) > 5:
            top_n = st.slider("¿Cuántas estaciones mostrar en el ranking?", 5, len(tabla_est),
                              min(15, len(tabla_est)), key="top_n")
        else:
            top_n = len(tabla_est)
        mostrar(charts.grafico_ranking(tabla_est, top_n))
    with der:
        st.subheader("Lo que muestran los datos")
        secas = tabla_est[tabla_est["total_mm"] < 1]["estacion"].str.split(",").str[0].tolist()
        lluviosa = tabla_est.iloc[0]
        hallazgos = [
            f"- **{lluviosa['estacion'].split(',')[0]}** acumuló **{formato_mm(lluviosa['total_mm'])}** "
            f"con **{int(lluviosa['dias_lluvia'])}** días de lluvia (≥ {decimal(umbral)} mm)."
        ]
        if secas:
            hallazgos.append(f"- **{len(secas)}** estación(es) prácticamente sin lluvia (< 1 mm): "
                             f"{', '.join(s.rstrip('.') for s in secas)}.")
        hallazgos.append(f"- El acumulado promedio por estación fue "
                         f"**{formato_mm(resumen['promedio_acumulado_mm'])}**.")
        st.markdown("\n".join(hallazgos))
        if len(meses) > 1:
            mensual_total = df.groupby("mes")["precipitacion_mm"].sum()
            mes_top = mensual_total.idxmax()
            st.markdown(f"- **{NOMBRES_MESES[mes_top]}** fue el mes más lluvioso: concentró el "
                        f"**{mensual_total.max() / mensual_total.sum() * 100:.0f}%** de toda la lluvia filtrada.")
        st.info("💡 Usa los filtros de la izquierda: todos los gráficos e indicadores se recalculan.")

    if len(meses) > 1:
        mostrar(charts.grafico_mensual_zonas(analysis.promedio_mensual_por_zona(df)))
    else:
        st.caption("Selecciona dos o más meses para ver la evolución mensual por zona.")

# ---- Norte vs. Sur -------------------------------------------------------------------
with tab_lat:
    mostrar(charts.grafico_perfil_latitudinal(tabla_est))
    rho = analysis.correlacion_latitud(tabla_est)
    k1, k2 = st.columns([1, 3])
    k1.metric("Correlación de Spearman", "–" if pd.isna(rho) else decimal(rho, 2),
              help="Latitud vs. acumulado, solo estaciones continentales. 1 = relación creciente perfecta.")
    k2.markdown(
        "La lluvia **aumenta de norte a sur** hasta la zona sur y Aysén occidental. Más al sur la "
        "relación se rompe: estaciones al **este de los Andes** (Balmaceda, Chile Chico, Lord Cochrane) "
        "y Magallanes quedan en la *sombra pluviométrica* de la cordillera y reciben mucho menos agua. "
        "Por eso la correlación es positiva, pero no perfecta."
    )
    st.subheader("Resumen por zona")
    por_zona = (
        tabla_est.groupby("zona")
        .agg(estaciones=("codigo", "count"), acumulado_promedio=("total_mm", "mean"),
             dias_lluvia_prom=("dias_lluvia", "mean"), intensidad_prom=("intensidad_mm_dia", "mean"),
             maximo_diario=("max_diario_mm", "max"))
        .reindex([z for z in ORDEN_ZONAS if z in set(tabla_est["zona"])])
        .reset_index()
    )
    st.dataframe(
        por_zona, hide_index=True,
        column_config={
            "zona": "Zona",
            "estaciones": st.column_config.NumberColumn("Estaciones"),
            "acumulado_promedio": st.column_config.ProgressColumn(
                "Acumulado promedio (mm)", format="%.0f", min_value=0,
                max_value=float(max(1, por_zona["acumulado_promedio"].max()))),
            "dias_lluvia_prom": st.column_config.NumberColumn("Días con lluvia (prom.)", format="%.0f"),
            "intensidad_prom": st.column_config.NumberColumn("Intensidad (mm/día lluvioso)", format="%.1f"),
            "maximo_diario": st.column_config.NumberColumn("Máximo en un día (mm)", format="%.1f"),
        },
    )

# ---- Por estación --------------------------------------------------------------------
with tab_serie:
    opciones = df.drop_duplicates("codigo").sort_values("latitud", ascending=False)
    nombres = opciones["estacion"].tolist()
    defecto = [n for n in ["Quinta Normal, Santiago", "El Tepual Puerto Montt Ap."] if n in nombres] or nombres[:1]
    elegidas = st.multiselect("Elige hasta 6 estaciones para comparar", nombres, default=defecto,
                              max_selections=6, key="serie_estaciones")
    modo = st.radio("Vista", ["Acumulada", "Diaria"], horizontal=True, key="serie_modo",
                    help="Acumulada: cómo crece el total día a día. Diaria: cuánto llovió cada día.")
    if not elegidas:
        st.info("Selecciona al menos una estación.")
    else:
        codigos = opciones[opciones["estacion"].isin(elegidas)]["codigo"].tolist()
        serie = analysis.serie_diaria(df, codigos, acumulada=(modo == "Acumulada"))
        mostrar(charts.grafico_serie_diaria(serie, acumulada=(modo == "Acumulada")))
        detalle = tabla_est[tabla_est["codigo"].isin(codigos)][
            ["estacion", "zona", "altitud_m", "total_mm", "dias_lluvia", "intensidad_mm_dia",
             "max_diario_mm", "pct_en_top3_dias", "pct_faltantes"]]
        st.dataframe(detalle, hide_index=True, column_config={
            "estacion": "Estación", "zona": "Zona", "altitud_m": "Altitud (m)",
            "total_mm": st.column_config.NumberColumn("Acumulado (mm)", format="%.1f"),
            "dias_lluvia": "Días con lluvia",
            "intensidad_mm_dia": st.column_config.NumberColumn("Intensidad (mm/día)", format="%.1f"),
            "max_diario_mm": st.column_config.NumberColumn("Máx. diario (mm)", format="%.1f"),
            "pct_en_top3_dias": st.column_config.NumberColumn(
                "% del total en sus 3 días más lluviosos", format="%.0f%%",
                help="Alto = la lluvia llegó en pocos temporales. Bajo = lluvia repartida."),
            "pct_faltantes": st.column_config.NumberColumn("Días sin dato", format="%.1f%%"),
        })
    with st.expander("🗓️ Calendario de lluvias de todas las estaciones filtradas", expanded=False):
        mostrar(charts.grafico_mapa_calor(df))
        st.caption("Cada celda es un día. Más oscuro = más lluvia. Gris = sin registro.")

# ---- Eventos extremos ----------------------------------------------------------------
with tab_ext:
    minimo = st.slider("Mostrar días con al menos… (mm)", 10, 80, 40, step=5, key="min_evento")
    eventos = analysis.eventos_extremos(df, minimo_mm=minimo, n=50)
    st.markdown(f"**{len(eventos)}** día(s)-estación con ≥ {minimo} mm en la selección.")
    if eventos.empty:
        st.info("Ningún día supera ese umbral. Prueba con un valor menor.")
    else:
        conteo = eventos.groupby("zona").size().reindex(ORDEN_ZONAS).dropna().astype(int)
        st.caption("Eventos por zona: " + " · ".join(f"{z}: {n}" for z, n in conteo.items()))
        st.dataframe(eventos, hide_index=True, column_config={
            "fecha": st.column_config.DateColumn("Fecha", format="DD-MM-YYYY"),
            "estacion": "Estación", "zona": "Zona",
            "precipitacion_mm": st.column_config.ProgressColumn(
                "Precipitación (mm)", format="%.1f", min_value=0,
                max_value=float(eventos["precipitacion_mm"].max())),
        })
    st.caption("Referencia: en Santiago, sobre 30 mm en un día ya se considera un sistema frontal intenso.")

# ---- Calidad de datos ----------------------------------------------------------------
with tab_cal:
    col_a, col_b = st.columns([3, 2], gap="large")
    with col_a:
        mostrar(charts.grafico_calidad(tabla_est))
    with col_b:
        st.subheader("Problemas detectados y cómo se trataron")
        st.markdown(
            "1. **Encabezado perdido.** Los CSV se publicaron sin fila de títulos, así que la API usa "
            "el primer dato como nombre de columna (la precipitación aparece como `\"0.0\"`). "
            "El código detecta esto y **recupera esa fila** (día 1 de Arica).\n"
            "2. **Tipos mezclados.** La precipitación llega como número en unos meses y como texto en otros. "
            "Se convierte a número; los vacíos quedan como **dato faltante**, nunca como 0.\n"
            "3. **Latitud como texto** (`18&deg 21' 20'' S`): se convierte a grados decimales.\n"
            "4. **Recursos no disponibles por API:** "
            + (", ".join(f"`{r}`" for r in info["recursos_sin_api"]) or "ninguno") + ".\n"
            "5. **Días faltantes:** se excluyen de los promedios; los acumulados de esas estaciones "
            "pueden estar **subestimados**."
        )

# ---- Datos y método ------------------------------------------------------------------
with tab_datos:
    st.markdown(f"Registros en la selección: **{len(df):,}**".replace(",", "."))
    vista = df[["fecha", "codigo", "estacion", "zona", "latitud", "altitud_m", "precipitacion_mm"]]
    st.dataframe(vista, hide_index=True, height=360, column_config={
        "fecha": st.column_config.DateColumn("Fecha", format="DD-MM-YYYY"),
        "codigo": st.column_config.NumberColumn("Código", format="%d"),
        "estacion": "Estación", "zona": "Zona",
        "latitud": st.column_config.NumberColumn("Latitud (°)", format="%.3f"),
        "altitud_m": "Altitud (m)",
        "precipitacion_mm": st.column_config.NumberColumn("Precipitación (mm)", format="%.1f"),
    })
    st.download_button(
        "⬇️ Descargar selección (CSV)",
        data=vista.to_csv(index=False).encode("utf-8-sig"),
        file_name="precipitaciones_dgac_2024_filtrado.csv", mime="text/csv",
    )
    with st.expander("¿Cómo se obtienen y procesan los datos?"):
        st.markdown(
            f"""
**1. Consulta a la API (GET):**
`https://datos.gob.cl/api/3/action/package_show?id={ID_CONJUNTO}` entrega la lista de recursos (un CSV por mes).
Luego, por cada mes con DataStore activo:
`https://datos.gob.cl/api/3/action/datastore_search?resource_id=<id>&limit=1000&offset=<n>` (con paginación).

**2. Limpieza (pandas):** recuperación de la fila de encabezado, renombre de columnas por posición,
conversión de tipos, latitud a decimal, normalización de nombres, eliminación de duplicados.

**3. Análisis:** acumulados, días con lluvia (umbral ajustable), intensidad, concentración en los
3 días más lluviosos, promedios mensuales por zona, eventos extremos y correlación de Spearman.

**4. Visualización:** matplotlib + componentes interactivos de Streamlit. Caché de 1 hora para no
sobrecargar la API.

Meses leídos por API: {", ".join(info["recursos_usados"])} · {info["registros_api"]:,} registros.
"""
        )

st.divider()
st.caption("Proyecto Solemne II · Análisis y presentación de datos utilizando APIs en Python · "
           "Datos: DGAC vía datos.gob.cl (CC BY).")
