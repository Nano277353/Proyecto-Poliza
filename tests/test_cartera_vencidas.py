"""Cartera: una póliza en vigor que venció sin renovarse requiere atención. Datos ficticios."""
from tests.test_persistencia import BaseSQL
from urdiales_polizas.aplicacion import servicios
from urdiales_polizas.persistencia import repositorios as repo


class VencidasSinRenovarTests(BaseSQL):
    def ids(self, filtros=None, historico=False):
        return {f['poliza_id']: f for f in servicios.consultar_cartera(filtros, historico=historico)}

    def test_vencida_sigue_en_cartera_y_requiere_atencion(self):
        vencida = self.poliza('VEN-1', dias_fin=-3)
        filas = self.ids({'atencion': 'requiere'})
        self.assertIn(vencida, filas)
        self.assertEqual(filas[vencida]['motivos'], ('Vencida sin renovar',))
        self.assertNotIn(vencida, self.ids(historico=True))

    def test_aunque_no_aplique_anticipacion(self):
        vencida = self.poliza('VEN-2', dias_fin=-3, aplica_anticipacion=False)
        self.assertIn(vencida, self.ids({'atencion': 'requiere'}))

    def test_cancelada_va_al_historico(self):
        poliza = self.poliza('VEN-3', dias_fin=-3)
        repo.cancelar_poliza(poliza)
        self.assertNotIn(poliza, self.ids())
        self.assertIn(poliza, self.ids(historico=True))

    def test_poliza_lejana_no_requiere_atencion(self):
        lejana = self.poliza('VEN-4', dias_fin=200)
        self.assertNotIn(lejana, self.ids({'atencion': 'requiere'}))
        self.assertIn(lejana, self.ids({'atencion': 'sin_atencion'}))
