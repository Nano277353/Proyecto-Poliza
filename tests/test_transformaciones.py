"""Paradigma funcional: transformaciones puras de la cartera. Sin base de datos."""
from copy import deepcopy
from datetime import date, timedelta
from unittest import TestCase

from urdiales_polizas.consultas import transformaciones as t

FILAS = (
    {'vigencia_id': 1, 'numero_poliza': 'B', 'fecha_fin': date(2027, 3, 1), 'proximo_cobro': date(2026, 12, 1),
     'archivada': 0, 'estado': 'en_vigor', 'aseguradora': 'GNP', 'tipo': 'autos', 'asegurado_id': 1,
     'tipo_cobro': 'manual'},
    {'vigencia_id': 2, 'numero_poliza': 'A', 'fecha_fin': date(2027, 1, 10), 'proximo_cobro': None,
     'archivada': 0, 'estado': 'en_vigor', 'aseguradora': 'GNP', 'tipo': 'danios', 'asegurado_id': 2,
     'tipo_cobro': 'domiciliado'},
    {'vigencia_id': 3, 'numero_poliza': 'C', 'fecha_fin': date(2026, 6, 1), 'proximo_cobro': None,
     'archivada': 1, 'estado': 'en_vigor', 'aseguradora': 'Banorte', 'tipo': 'autos', 'asegurado_id': 1,
     'tipo_cobro': 'manual'},
    {'vigencia_id': 4, 'numero_poliza': 'D', 'fecha_fin': date(2027, 2, 1), 'proximo_cobro': None,
     'archivada': 0, 'estado': 'cancelada', 'aseguradora': 'Afirme', 'tipo': 'autos', 'asegurado_id': 3,
     'tipo_cobro': 'manual'},
)
MOTIVOS = {1: ('Atención por cobranza',), 3: ('No debe aparecer',)}


def ids(filas):
    return [fila['vigencia_id'] for fila in filas]


class UtilidadesTests(TestCase):
    def test_componer_de_izquierda_a_derecha(self):
        self.assertEqual(t.componer(lambda x: x + 1, lambda x: x * 10)(2), 30)
        self.assertEqual(t.componer()(5), 5)

    def test_todos(self):
        positivo_y_par = t.todos(lambda x: x > 0, lambda x: x % 2 == 0)
        self.assertEqual(list(filter(positivo_y_par, (-2, 1, 4))), [4])


class CarteraTests(TestCase):
    def test_no_modifica_las_filas_recibidas(self):
        copia = deepcopy(FILAS)
        t.preparar_cartera(FILAS, MOTIVOS)
        t.preparar_cartera(FILAS, MOTIVOS, historico=True)
        self.assertEqual(FILAS, copia)

    def test_actuales_ordenadas_por_fecha_proxima(self):
        cartera = t.preparar_cartera(FILAS, MOTIVOS)
        self.assertEqual(ids(cartera), [1, 2])  # 1/dic (cobro) antes que 10/ene
        self.assertEqual(cartera[0]['fecha_proxima'], date(2026, 12, 1))
        self.assertEqual(cartera[0]['motivos'], ('Atención por cobranza',))
        self.assertEqual(cartera[0]['id'], 1)

    def test_historico_sin_motivos(self):
        historico = t.preparar_cartera(FILAS, MOTIVOS, historico=True)
        self.assertEqual(ids(historico), [3, 4])
        self.assertEqual(historico[0]['motivos'], ())

    def test_tipo_de_fecha(self):
        self.assertEqual(ids(t.preparar_cartera(FILAS, MOTIVOS, tipo='cobranza')), [1])
        renovacion = t.preparar_cartera(FILAS, MOTIVOS, tipo='renovacion')
        self.assertEqual([f['fecha_proxima'] for f in renovacion], [date(2027, 1, 10), date(2027, 3, 1)])

    def test_rango_y_atencion(self):
        self.assertEqual(ids(t.preparar_cartera(FILAS, MOTIVOS, desde=date(2027, 1, 1))), [2])
        self.assertEqual(ids(t.preparar_cartera(FILAS, MOTIVOS, atencion='requiere')), [1])
        self.assertEqual(ids(t.preparar_cartera(FILAS, MOTIVOS, atencion='sin_atencion')), [2])

    def test_tipo_de_cobro(self):
        self.assertEqual(ids(t.preparar_cartera(FILAS, MOTIVOS, tipo_cobro='manual')), [1])
        self.assertEqual(ids(t.preparar_cartera(FILAS, MOTIVOS, tipo_cobro='domiciliado')), [2])
        self.assertEqual(ids(t.preparar_cartera(FILAS, MOTIVOS, atencion='requiere', tipo_cobro='manual')), [1])

    def test_filtros_invalidos(self):
        for argumentos in ({'tipo': 'x'}, {'atencion': 'x'}, {'tipo_cobro': 'efectivo'}, {'desde': date(2027, 2, 1), 'hasta': date(2027, 1, 1)}):
            with self.assertRaises(ValueError):
                t.preparar_cartera(FILAS, MOTIVOS, **argumentos)



class ResumenTests(TestCase):
    def test_contar_por(self):
        self.assertEqual(t.contar_por('aseguradora', FILAS), {'GNP': 2, 'Banorte': 1, 'Afirme': 1})
        self.assertEqual(t.contar_por('tipo', ()), {})

    def test_resumen_cartera(self):
        resumen = t.resumen_cartera(t.preparar_cartera(FILAS, MOTIVOS))
        self.assertEqual(resumen, {'total': 2, 'requieren_atencion': 1,
                                   'por_aseguradora': {'GNP': 2}, 'por_tipo': {'autos': 1, 'danios': 1}})


HOY = date(2026, 11, 18)  # miércoles
INHABILES = (date(2026, 12, 25),)


def vigencia(vigencia_id, dias_fin=200, cobro=None, **extra):
    """Fila como las de filas_cartera, con fechas relativas a HOY."""
    return {'vigencia_id': vigencia_id, 'fecha_fin': HOY + timedelta(days=dias_fin),
            'proximo_cobro': None if cobro is None else HOY + timedelta(days=cobro),
            'archivada': 0, 'estado': 'en_vigor', 'aplica_anticipacion': 1, **extra}


def motivos(fila):
    return t.motivos_de_atencion(fila, HOY, 30, INHABILES)


class FechaDeAtencionTests(TestCase):
    def test_treinta_dias_antes(self):
        self.assertEqual(t.fecha_atencion(date(2026, 12, 18), 30, ()), date(2026, 11, 18))

    def test_fin_de_semana_se_adelanta_al_viernes(self):
        self.assertEqual(t.fecha_atencion(date(2026, 12, 20), 30, ()), date(2026, 11, 20))  # sábado → viernes

    def test_dia_inhabil_se_adelanta(self):
        self.assertEqual(t.fecha_atencion(date(2026, 12, 28), 3, INHABILES), date(2026, 12, 24))


class MotivosDeAtencionTests(TestCase):
    def test_renovacion_dentro_de_la_anticipacion(self):
        self.assertEqual(motivos(vigencia(1, dias_fin=20)), (t.RENOVACION,))

    def test_renovacion_lejana(self):
        self.assertEqual(motivos(vigencia(1, dias_fin=60)), ())

    def test_renovacion_y_cobranza_en_orden(self):
        self.assertEqual(motivos(vigencia(1, dias_fin=10, cobro=5)), (t.RENOVACION, t.COBRANZA_MANUAL))

    def test_cobranza_dice_que_hacer_segun_el_tipo_de_cobro(self):
        self.assertEqual(motivos(vigencia(1, cobro=5, tipo_cobro='manual')),
                         ('Atención por cobranza · manual: llamar',))
        self.assertEqual(motivos(vigencia(1, cobro=5, tipo_cobro='domiciliado')),
                         ('Atención por cobranza · domiciliado: verificar cargo',))

    def test_vencida_aunque_no_aplique_anticipacion(self):
        self.assertEqual(motivos(vigencia(1, dias_fin=-2, cobro=-5, aplica_anticipacion=0)), (t.VENCIDA,))

    def test_sin_anticipacion_no_avisa(self):
        self.assertEqual(motivos(vigencia(1, dias_fin=10, cobro=3, aplica_anticipacion=0)), ())

    def test_historico_y_canceladas(self):
        self.assertEqual(motivos(vigencia(1, dias_fin=-2, archivada=1)), ())
        self.assertEqual(motivos(vigencia(1, dias_fin=5, estado='cancelada')), ())

    def test_vencida_pasada_la_gracia_ya_no_avisa(self):
        self.assertEqual(motivos(vigencia(1, dias_fin=-30)), (t.VENCIDA,))
        self.assertEqual(motivos(vigencia(1, dias_fin=-31)), ())
        self.assertTrue(t.es_historica(vigencia(1, dias_fin=-31), HOY))
        self.assertFalse(t.es_historica(vigencia(1, dias_fin=-31)))  # sin fecha de hoy no se juzga el vencimiento

    def test_motivos_por_vigencia_solo_las_que_requieren(self):
        filas = (vigencia(1, dias_fin=20), vigencia(2), vigencia(3, dias_fin=-1))
        self.assertEqual(t.motivos_por_vigencia(filas, HOY, 30, INHABILES),
                         {1: (t.RENOVACION,), 3: (t.VENCIDA,)})
