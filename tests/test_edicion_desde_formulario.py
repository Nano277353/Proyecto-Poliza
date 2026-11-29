"""Paradigma declarativo: funciones de repositorios.py que usa el formulario de
póliza (editar datos, vehículos y cobros) y el reporte del comando de carga.

Datos 100 % ficticios. Se ejecutan con: python manage.py test
"""
from datetime import date, timedelta
import io
from pathlib import Path
import tempfile

from django.core.management import call_command

from tests.test_persistencia import HOY, BaseSQL
from urdiales_polizas.datos.carga_demo import generar_csv
from urdiales_polizas.persistencia import repositorios as repo


class DatosPolizaTests(BaseSQL):
    def test_cambia_aseguradora_y_responsable(self):
        poliza_id = self.poliza('E-1')
        otra = repo.crear_aseguradora('Compañía Ficticia Sur')
        repo.actualizar_datos_poliza(poliza_id, responsable=' Natalia ', aseguradora_id=otra)
        datos = repo.datos_poliza(poliza_id)
        self.assertEqual((datos['aseguradora_id'], datos['responsable']), (otra, 'Natalia'))
        self.assertTrue(datos['aplica_anticipacion'])  # lo que no se manda no cambia

    def test_danios_exige_descripcion_del_riesgo(self):
        poliza_id = self.poliza('D-1', tipo='danios')
        repo.actualizar_datos_poliza(poliza_id, descripcion_riesgo='Bodega ficticia')
        self.assertEqual(repo.datos_poliza(poliza_id)['descripcion_riesgo'], 'Bodega ficticia')
        with self.assertRaisesMessage(ValueError, 'La descripción del riesgo es obligatoria.'):
            repo.actualizar_datos_poliza(poliza_id, descripcion_riesgo='   ')
        self.assertEqual(repo.datos_poliza(poliza_id)['descripcion_riesgo'], 'Bodega ficticia')

    def test_autos_no_guarda_descripcion_del_riesgo(self):
        poliza_id = self.poliza('E-2')
        repo.actualizar_datos_poliza(poliza_id, descripcion_riesgo='No aplica')
        self.assertIsNone(repo.datos_poliza(poliza_id)['descripcion_riesgo'])

    def test_aseguradora_inexistente_y_poliza_cancelada(self):
        poliza_id = self.poliza('E-3')
        with self.assertRaises(ValueError):
            repo.actualizar_datos_poliza(poliza_id, aseguradora_id=99999)
        repo.cancelar_poliza(poliza_id)
        with self.assertRaisesMessage(ValueError, 'Una póliza cancelada no se edita.'):
            repo.actualizar_datos_poliza(poliza_id, responsable='Aurora')


class ReemplazarVehiculosTests(BaseSQL):
    def setUp(self):
        super().setUp()
        self.poliza_id = self.poliza('FL-1', modalidad='flotilla', vehiculos=[
            {'descripcion': 'Camión ficticio', 'modelo': 2020, 'serie': 'FLOTA001', 'inciso': '1'},
            {'descripcion': 'Camión ficticio', 'modelo': 2020, 'serie': 'FLOTA002', 'inciso': '2'}])
        self.vigencia = repo.obtener_poliza(self.poliza_id).vigencias[-1]

    def series(self):
        return [v['serie'] for v in repo.listar_vehiculos(self.vigencia.id)]

    def test_reemplaza_las_unidades(self):
        repo.reemplazar_vehiculos(self.vigencia.id, [
            {'descripcion': 'Camión ficticio', 'modelo': 2021, 'serie': 'flota 003', 'inciso': '1'}])
        self.assertEqual(self.series(), ['FLOTA003'])
        self.assertEqual(repo.buscar_por_serie('003')[0]['poliza_id'], self.poliza_id)

    def test_un_error_no_borra_las_unidades_anteriores(self):
        for vehiculos, mensaje in (
            ([{'descripcion': 'Camión', 'modelo': 'dos mil', 'serie': 'X1', 'inciso': '1'}], 'modelo'),
            ([{'descripcion': 'Camión', 'modelo': 2020, 'serie': 'X1', 'inciso': '1'},
              {'descripcion': 'Camión', 'modelo': 2020, 'serie': 'X2', 'inciso': '1'}], 'reglas de autos'),
        ):
            with self.assertRaisesMessage(ValueError, mensaje):
                repo.reemplazar_vehiculos(self.vigencia.id, vehiculos)
            self.assertEqual(self.series(), ['FLOTA001', 'FLOTA002'])

    def test_serie_de_otra_poliza_en_vigor(self):
        self.poliza('IND-1')  # su serie es SERIEIND-1
        with self.assertRaisesMessage(ValueError, 'La serie ya pertenece a otra póliza en vigor.'):
            repo.reemplazar_vehiculos(self.vigencia.id, [
                {'descripcion': 'Camión', 'modelo': 2020, 'serie': 'SERIEIND-1', 'inciso': '1'}])
        self.assertEqual(self.series(), ['FLOTA001', 'FLOTA002'])

    def test_danios_no_tiene_vehiculos(self):
        danios = self.poliza('D-2', tipo='danios')
        vigencia = repo.obtener_poliza(danios).vigencias[-1]
        with self.assertRaisesMessage(ValueError, 'Una póliza de daños no tiene vehículos.'):
            repo.reemplazar_vehiculos(vigencia.id, [])


class ReemplazarCobrosTests(BaseSQL):
    def setUp(self):
        super().setUp()
        self.poliza_id = self.poliza('CB-1', cobros=[(5, 'pagado'), (10, 'pendiente'), (15, 'pendiente')])
        self.vigencia = repo.obtener_poliza(self.poliza_id).vigencias[-1]
        self.pagado, self.pendiente, _ = repo.listar_cobros(self.vigencia.id)

    def estados(self):
        return [(c['fecha_vencimiento'], c['estado']) for c in repo.listar_cobros(self.vigencia.id)]

    def test_cambia_pendientes_y_conserva_el_pagado(self):
        repo.reemplazar_cobros_pendientes(self.vigencia.id, [
            dict(self.pagado),
            {'id': self.pendiente['id'], 'fecha_vencimiento': HOY + timedelta(days=12)},
            {'fecha_vencimiento': HOY + timedelta(days=18)},
        ])
        self.assertEqual(self.estados(), [(HOY + timedelta(days=5), 'pagado'),
                                          (HOY + timedelta(days=12), 'pendiente'),
                                          (HOY + timedelta(days=18), 'pendiente')])

    def test_pagado_no_se_cambia_ni_se_quita(self):
        antes = self.estados()
        with self.assertRaisesMessage(ValueError, 'Un cobro pagado se conserva sin cambios.'):
            repo.reemplazar_cobros_pendientes(self.vigencia.id, [
                {**self.pagado, 'fecha_vencimiento': HOY + timedelta(days=6)}])
        with self.assertRaisesMessage(ValueError, 'Un cobro pagado no se puede eliminar.'):
            repo.reemplazar_cobros_pendientes(self.vigencia.id, [])
        self.assertEqual(self.estados(), antes)

    def test_lista_desactualizada_o_repetida(self):
        antes = self.estados()
        for cobros in ([dict(self.pagado), {'id': 99999, 'fecha_vencimiento': HOY}],
                       [dict(self.pagado), dict(self.pendiente), dict(self.pendiente)]):
            with self.assertRaisesMessage(ValueError, 'La lista de cobros cambió'):
                repo.reemplazar_cobros_pendientes(self.vigencia.id, cobros)
        self.assertEqual(self.estados(), antes)

    def test_cobro_fuera_de_la_vigencia_no_borra_nada(self):
        antes = self.estados()
        with self.assertRaisesMessage(ValueError, 'dentro de la vigencia'):
            repo.reemplazar_cobros_pendientes(self.vigencia.id, [
                dict(self.pagado), {'fecha_vencimiento': self.vigencia.fecha_fin + timedelta(days=1)}])
        self.assertEqual(self.estados(), antes)

    def test_datos_cobro(self):
        datos = repo.datos_cobro(self.pendiente['id'])
        self.assertEqual((datos['estado'], datos['archivada'], datos['poliza_id'], datos['estado_poliza']),
                         ('pendiente', 0, self.poliza_id, 'en_vigor'))
        with self.assertRaisesMessage(ValueError, 'No se encontró el cobro.'):
            repo.datos_cobro(99999)


class ComandoCargaTests(BaseSQL):
    def setUp(self):  # el comando exige una base vacía
        pass

    def test_reporte_muestra_el_motivo_de_cada_fila(self):
        entrada = io.StringIO()
        generar_csv(entrada, cantidad=2, hoy=date(2026, 11, 17))
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / 'excel.csv'
            ruta.write_text(entrada.getvalue().replace('DEMO0002A', ''), encoding='utf-8')
            salida = io.StringIO()
            call_command('cargar_demo', archivo=ruta, stdout=salida)
        texto = salida.getvalue()
        self.assertIn('Filas válidas: 1 · Filas inválidas: 1', texto)
        self.assertIn('Fila 3: El número de póliza', texto)
        self.assertNotIn('[]', texto)

    def test_csv_generado_abre_bien_en_excel(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / 'ejemplo.csv'
            call_command('cargar_demo', generar=ruta, stdout=io.StringIO())
            self.assertTrue(ruta.read_bytes().startswith('﻿'.encode('utf-8')))
