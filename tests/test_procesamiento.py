"""
Pruebas unitarias de limpieza y análisis.
Ejecutar desde la carpeta del proyecto:  python -m unittest discover tests -v

Usan una respuesta de la API reducida y construida a mano con la MISMA estructura
real de datos.gob.cl (incluida la fila de datos usada como encabezado), por lo que
no requieren conexión a internet.
"""

import json
import unittest
from unittest.mock import MagicMock, patch

import pandas as pd

from src import analysis, api_client
from src.data_processing import asignar_zona, construir_dataset, latitud_a_decimal

# Respuesta mínima con la estructura real: los "nombres" de columna son el primer dato.
CAMPOS = [{"id": "_id"}, {"id": "180005"}, {"id": "Chacalluta, Arica Ap."},
          {"id": "18&deg 21' 20'' S"}, {"id": "50"}, {"id": "2024"}, {"id": "6"},
          {"id": "1"}, {"id": "0.0"}]
CLAVES = [c["id"] for c in CAMPOS]


def _registro(i, codigo, nombre, lat, alt, dia, mm):
    return dict(zip(CLAVES, [i, codigo, nombre, lat, alt, 2024, 6, dia, mm]))


REGISTROS = [
    _registro(1, 180005, "Chacalluta, Arica Ap.", "18&deg 21' 20'' S", 50, 2, "0.0"),
    _registro(2, 410005, "El Tepual  Puerto Montt Ap.", "41&deg 26' 51'' S", 87, 1, "7.4"),
    _registro(3, 410005, "El Tepual  Puerto Montt Ap.", "41&deg 26' 51'' S", 87, 2, ""),
    _registro(4, 410005, "El Tepual  Puerto Montt Ap.", "41&deg 26' 51'' S", 87, 3, "6.6"),
    _registro(5, 410005, "El Tepual  Puerto Montt Ap.", "41&deg 26' 51'' S", 87, 3, "6.6"),  # duplicado
]


class TestLimpieza(unittest.TestCase):
    def setUp(self):
        self.df = construir_dataset([(CAMPOS, REGISTROS)])

    def test_recupera_fila_usada_como_encabezado(self):
        arica = self.df[self.df["codigo"] == 180005]
        self.assertEqual(sorted(arica["dia"].tolist()), [1, 2])

    def test_vacios_son_faltantes_no_ceros(self):
        self.assertEqual(int(self.df["precipitacion_mm"].isna().sum()), 1)

    def test_elimina_duplicados(self):
        self.assertEqual(len(self.df), 5)  # 2 Arica + 3 Puerto Montt

    def test_normaliza_nombres(self):
        self.assertIn("El Tepual Puerto Montt Ap.", self.df["estacion"].tolist())

    def test_latitud_decimal(self):
        self.assertAlmostEqual(latitud_a_decimal("18&deg 21' 20'' S"), -18.3556, places=4)
        self.assertIsNone(latitud_a_decimal("sin dato"))

    def test_zonas(self):
        self.assertEqual(asignar_zona(180005, -18.4), "Norte Grande")
        self.assertEqual(asignar_zona(330020, -33.4), "Centro")
        self.assertEqual(asignar_zona(270001, -27.2), "Insular")
        self.assertEqual(asignar_zona(520006, -53.0), "Austral")


class TestAnalisis(unittest.TestCase):
    def setUp(self):
        self.df = construir_dataset([(CAMPOS, REGISTROS)])

    def test_totales_y_dias_lluvia(self):
        tabla = analysis.totales_por_estacion(self.df, umbral=1.0).set_index("codigo")
        self.assertAlmostEqual(tabla.loc[410005, "total_mm"], 14.0)
        self.assertEqual(tabla.loc[410005, "dias_lluvia"], 2)
        self.assertEqual(tabla.loc[410005, "dias_faltantes"], 1)
        self.assertEqual(tabla.loc[180005, "dias_lluvia"], 0)

    def test_umbral_cambia_resultado(self):
        tabla = analysis.totales_por_estacion(self.df, umbral=7.0).set_index("codigo")
        self.assertEqual(tabla.loc[410005, "dias_lluvia"], 1)

    def test_eventos_extremos(self):
        self.assertEqual(len(analysis.eventos_extremos(self.df, minimo_mm=7)), 1)


class TestClienteAPI(unittest.TestCase):
    @patch("src.api_client.requests.get")
    def test_paginacion(self, mock_get):
        paginas = [
            {"success": True, "result": {"fields": CAMPOS, "records": REGISTROS[:3], "total": 5}},
            {"success": True, "result": {"fields": CAMPOS, "records": REGISTROS[3:], "total": 5}},
        ]
        respuestas = []
        for p in paginas:
            r = MagicMock()
            r.text = json.dumps(p)
            respuestas.append(r)
        mock_get.side_effect = respuestas
        _, registros = api_client.descargar_registros("x", tamano_pagina=3)
        self.assertEqual(len(registros), 5)
        self.assertEqual(mock_get.call_count, 2)

    @patch("src.api_client.requests.get")
    def test_error_controlado(self, mock_get):
        r = MagicMock()
        r.text = '{"success": false, "error": {"message": "Not found"}}'
        mock_get.return_value = r
        with self.assertRaises(api_client.ErrorAPI):
            api_client.obtener_metadatos("no-existe")


if __name__ == "__main__":
    unittest.main()
