# 🌧️ ¿Dónde llueve en Chile? — Precipitaciones DGAC 2024

Proyecto Solemne II · *Análisis y presentación de datos utilizando APIs en Python*

Aplicación web en **Streamlit** que consulta en vivo la **API REST de datos.gob.cl**, descarga la
precipitación diaria medida por la **Dirección General de Aeronáutica Civil (DGAC)** en 33
aeródromos y estaciones (Arica → Antártica, febrero–junio 2024), limpia los datos con **pandas**
y los presenta en un tablero interactivo con gráficos de **matplotlib**.

- Conjunto de datos: <https://datos.gob.cl/dataset/precipitaciones-2024>
- Licencia de los datos: Creative Commons Attribution (CC BY)

## Ejecutar localmente

Requisitos: Python 3.10 o superior y conexión a internet.

```bash
# 1. (Opcional) crear un entorno virtual
python -m venv .venv
# Windows:  .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate

# 2. Instalar dependencias
pip install -r requirements.txt

# 3. Ejecutar la aplicación (se abre en http://localhost:8501)
streamlit run app.py
```

## Ejecutar las pruebas

```bash
python -m unittest discover tests -v
```

Las pruebas no necesitan internet: simulan la respuesta de la API con su estructura real.

## Publicar en Streamlit Community Cloud (enlace público gratuito)

1. Subir esta carpeta a un repositorio público de GitHub.
2. Entrar a <https://share.streamlit.io> con la cuenta de GitHub → **Create app**.
3. Elegir el repositorio, rama `main` y archivo principal `app.py` → **Deploy**.
4. Copiar el enlace generado (`https://<nombre>.streamlit.app`) en el informe.

## Estructura

```
app.py                  Interfaz Streamlit: filtros, indicadores, pestañas
src/api_client.py       Solicitudes GET a la API (requests + json), paginación y errores
src/data_processing.py  Limpieza: encabezado perdido, tipos, latitud, zonas (pandas)
src/analysis.py         Indicadores: acumulados, días con lluvia, intensidad, extremos
src/charts.py           Gráficos matplotlib con paleta accesible
tests/                  Pruebas unitarias (unittest)
.streamlit/config.toml  Tema visual
requirements.txt        Dependencias
```

## Funcionalidades

| Pestaña | Qué permite |
|---|---|
| 📊 Panorama | Ranking ajustable de estaciones, hallazgos automáticos, evolución mensual por zona |
| 🧭 Norte vs. Sur | Perfil latitudinal, correlación de Spearman, tabla resumen por zona |
| 📈 Por estación | Comparar hasta 6 estaciones (vista diaria o acumulada) y calendario de lluvias |
| ⛈️ Eventos extremos | Días sobre un umbral elegido por el usuario |
| 🧹 Calidad de datos | Días faltantes por estación y problemas de la fuente corregidos |
| 📄 Datos y método | Tabla filtrada, descarga CSV y explicación del proceso |

Filtros globales (barra lateral): meses, zonas, estaciones y umbral de "día con lluvia".
