"""Buscador general de la interfaz (RF-13, RF-17, HU-03). Datos 100 % ficticios."""
from django.test import Client, override_settings

from tests.test_persistencia import BaseSQL
from urdiales_polizas.persistencia import repositorios as repo


@override_settings(ALLOWED_HOSTS=['testserver'])
class BuscadorTests(BaseSQL):
    def setUp(self):
        super().setUp()
        self.poliza_id = self.poliza('AUT-77', vehiculos=[
            {'descripcion': 'Sedán ficticio', 'modelo': 2021, 'serie': '3G1TA5AF1224'}])
        self.sin_polizas = repo.crear_asegurado('José Ficticio Sin Pólizas')
        self.web = Client()

    def test_json_por_ultimos_digitos_de_la_serie(self):
        respuesta = self.web.get('/buscar/', {'q': '1224', 'formato': 'json'})
        self.assertEqual(respuesta.status_code, 200)
        [resultado] = respuesta.json()['resultados']
        self.assertEqual(resultado['titulo'], 'AUT-77 · Cliente Ficticio SQL')
        self.assertIn('Serie 3G1TA5AF1224', resultado['detalle'])
        self.assertTrue(resultado['url'].startswith(f'/polizas/{self.poliza_id}/'))

    def test_asegurado_sin_polizas_lleva_a_su_ficha(self):
        [resultado] = self.web.get('/buscar/', {'q': 'jose', 'formato': 'json'}).json()['resultados']
        self.assertEqual(resultado['url'], f'/asegurados/{self.sin_polizas}/')

    def test_pagina_sin_javascript(self):
        respuesta = self.web.get('/buscar/', {'q': 'aut-7'})
        self.assertContains(respuesta, 'AUT-77 · Cliente Ficticio SQL')
        self.assertContains(self.web.get('/buscar/', {'q': 'x'}), 'Escribe al menos 2 caracteres.')
        self.assertContains(self.web.get('/buscar/', {'q': 'zzzz'}), 'No hay coincidencias.')

    def test_texto_corto_y_buscador_en_todas_las_paginas(self):
        self.assertEqual(self.web.get('/buscar/', {'q': 'a', 'formato': 'json'}).json()['resultados'], [])
        self.assertContains(self.web.get('/'), 'data-busqueda')
