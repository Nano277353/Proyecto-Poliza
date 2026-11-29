"""Servicios que unen el SQL con las transformaciones funcionales. Datos ficticios."""
from datetime import timedelta

from tests.test_persistencia import HOY, BaseServicios
from urdiales_polizas.aplicacion import servicios


class CarteraTests(BaseServicios):
    def setUp(self):
        super().setUp()
        self.renovar = self.poliza('S-REN', dias_fin=10)
        self.atrasada = self.poliza('S-ATR', dias_fin=200, cobros=[(-40, 'pendiente')])
        self.tranquila = self.poliza('S-OK', dias_fin=200)

    def ids(self, filas):
        return [fila['poliza_id'] for fila in filas]

    def test_cartera_marca_motivos(self):
        cartera = {f['poliza_id']: f for f in servicios.consultar_cartera()}
        self.assertEqual(cartera[self.renovar]['motivos'], ('Atención por renovación',))
        self.assertEqual(cartera[self.atrasada]['motivos'], ('Atención por cobranza · manual: llamar',))
        self.assertEqual(cartera[self.tranquila]['motivos'], ())

    def test_filtros(self):
        self.assertEqual(self.ids(servicios.consultar_cartera({'tipo': 'cobranza'})), [self.atrasada])
        self.assertEqual(set(self.ids(servicios.consultar_cartera({'atencion': 'requiere'}))),
                         {self.renovar, self.atrasada})
        self.assertEqual(self.ids(servicios.consultar_cartera({'hasta': HOY + timedelta(days=15)})),
                         [self.atrasada, self.renovar])

    def test_filtros_invalidos(self):
        for filtros in ({'tipo': 'otro'}, {'atencion': 'otra'},
                        {'desde': HOY + timedelta(days=5), 'hasta': HOY}):
            with self.assertRaises(ValueError, msg=filtros):
                servicios.consultar_cartera(filtros)

    def test_cobranza_domiciliada(self):
        domiciliada = self.poliza('S-DOM', dias_fin=200, tipo_cobro='domiciliado', cobros=[(5, 'pendiente')])
        cartera = {f['poliza_id']: f for f in servicios.consultar_cartera()}
        self.assertEqual(cartera[domiciliada]['motivos'], ('Atención por cobranza · domiciliado: verificar cargo',))

    def test_filtro_por_tipo_de_cobro(self):
        domiciliada = self.poliza('S-DOM2', dias_fin=200, tipo_cobro='domiciliado', cobros=[(5, 'pendiente')])
        llamadas = self.ids(servicios.consultar_cartera({'atencion': 'requiere', 'tipo_cobro': 'manual'}))
        self.assertEqual(set(llamadas), {self.renovar, self.atrasada})
        self.assertEqual(self.ids(servicios.consultar_cartera({'tipo_cobro': 'domiciliado'})), [domiciliada])

    def test_aplica_anticipacion_desactivada(self):
        sin_aviso = self.poliza('S-NOAV', dias_fin=10, aplica_anticipacion=False)
        cartera = {f['poliza_id']: f for f in servicios.consultar_cartera()}
        self.assertEqual(cartera[sin_aviso]['motivos'], ())
