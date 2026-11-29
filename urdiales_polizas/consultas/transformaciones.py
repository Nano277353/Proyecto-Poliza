"""Paradigma funcional: atención, filtros, orden y resúmenes de la cartera (RF-06, RF-07, RF-10, RF-15).

Reglas de estilo de este módulo:

* Funciones puras: el resultado depende solo de los argumentos; no consultan la
  base, no leen la fecha del sistema y no modifican lo que reciben (cada fila
  anotada es un diccionario nuevo).
* Funciones de orden superior: los filtros se construyen como predicados
  (funciones que devuelven funciones) y se combinan con ``todos``.
* Composición: ``preparar_cartera`` encadena anotar → filtrar → ordenar con
  ``componer``, sin variables intermedias ni ciclos con efectos.
* ``map``, ``filter``, ``sorted`` y ``functools.reduce`` en lugar de acumular a mano.

La fecha de hoy y la configuración (config.toml) llegan como argumentos; quien
las lee es servicios.py. Así, con los mismos datos, el resultado es siempre el mismo.
"""
from datetime import timedelta
from functools import reduce
from itertools import count, dropwhile
from operator import itemgetter

TIPOS_FECHA = ('todos', 'renovacion', 'cobranza')
FILTROS_ATENCION = ('todos', 'requiere', 'sin_atencion')
TIPOS_COBRO = ('todos', 'manual', 'domiciliado')


# ------------------------------------------------------------------ utilidades

def componer(*funciones):
    """componer(f, g, h)(x) == h(g(f(x))): aplica las funciones de izquierda a derecha."""
    return lambda valor: reduce(lambda acumulado, funcion: funcion(acumulado), funciones, valor)


def todos(*predicados):
    """Predicado que es verdadero solo si todos los predicados lo son."""
    return lambda fila: all(predicado(fila) for predicado in predicados)


def filtrar_con(predicado):
    return lambda filas: tuple(filter(predicado, filas))


def transformar_con(funcion):
    return lambda filas: tuple(map(funcion, filas))


# --------------------------------------------------------------- atención (RF-10)

VENCIDA = 'Vencida sin renovar'
RENOVACION = 'Atención por renovación'
COBRANZA = 'Atención por cobranza'
# El aviso de cobranza dice qué hacer según el tipo de cobro (la marca C del Excel).
COBRANZA_MANUAL = f'{COBRANZA} · manual: llamar'
COBRANZA_DOMICILIADA = f'{COBRANZA} · domiciliado: verificar cargo'


def motivo_cobranza(tipo_cobro):
    """Manual = hay que avisar o llamar al cliente; domiciliado = solo verificar el cargo automático."""
    return COBRANZA_DOMICILIADA if tipo_cobro == 'domiciliado' else COBRANZA_MANUAL


def es_dia_habil(inhabiles):
    return lambda dia: dia.weekday() < 5 and dia not in inhabiles


def fecha_atencion(fecha, dias, inhabiles):
    """Fecha de aviso: ``dias`` naturales antes; si cae en fin de semana o día
    inhábil de config.toml, se adelanta al día hábil anterior."""
    hacia_atras = (fecha - timedelta(days=dias + atras) for atras in count())
    return next(dropwhile(lambda dia: not es_dia_habil(inhabiles)(dia), hacia_atras))


def motivos_de_atencion(fila, hoy, anticipacion_dias, inhabiles):
    """Motivos por los que una vigencia requiere atención, como tupla (puede ser vacía).

    * Vencida sin renovar: en vigor, su fecha de fin ya pasó y sigue dentro de los
      DIAS_GRACIA días (siempre se avisa; después pasa al histórico).
    * Por renovación / por cobranza: si aplica anticipación y ya llegó la fecha de aviso.
      El de cobranza indica si es manual (llamar) o domiciliado (verificar el cargo).
    """
    if es_historica(fila, hoy):
        return ()
    if fila['fecha_fin'] < hoy:
        return (VENCIDA,)
    if not fila['aplica_anticipacion']:
        return ()
    llego_aviso = lambda fecha: fecha is not None and hoy >= fecha_atencion(fecha, anticipacion_dias, inhabiles)
    candidatos = ((fila['fecha_fin'], RENOVACION),
                  (fila['proximo_cobro'], motivo_cobranza(fila.get('tipo_cobro', 'manual'))))
    return tuple(motivo for fecha, motivo in candidatos if llego_aviso(fecha))


def motivos_por_vigencia(filas, hoy, anticipacion_dias, inhabiles):
    """{vigencia_id: motivos} solo de las vigencias que requieren atención."""
    pares = ((fila['vigencia_id'], motivos_de_atencion(fila, hoy, anticipacion_dias, inhabiles)) for fila in filas)
    return dict(filter(itemgetter(1), pares))


# --------------------------------------------------------------- clasificación

# Días después del vencimiento en que la aseguradora todavía acepta renovar.
# Pasado ese plazo la póliza se pierde, así que deja la cartera y va al histórico.
DIAS_GRACIA = 30


def vencida_hace_mas_de_la_gracia(fila, hoy):
    return hoy is not None and (hoy - fila['fecha_fin']).days > DIAS_GRACIA


def es_historica(fila, hoy=None):
    """Histórico = periodos ya renovados, pólizas canceladas y pólizas que vencieron
    sin renovarse hace más de DIAS_GRACIA días. Una vencida dentro de la gracia sigue
    en la cartera como "Vencida sin renovar" para que alguien la renueve o la cancele."""
    return (bool(fila['archivada']) or fila['estado'] == 'cancelada'
            or vencida_hace_mas_de_la_gracia(fila, hoy))


def fechas_relevantes(fila, tipo='todos'):
    """Fechas que interesan según el tipo: fin de la vigencia, próximo cobro o ambas."""
    renovacion = (fila['fecha_fin'],) if tipo != 'cobranza' else ()
    cobro = (fila['proximo_cobro'],) if tipo != 'renovacion' and fila['proximo_cobro'] is not None else ()
    return renovacion + cobro


def anotar(motivos_por_vigencia, tipo='todos', hoy=None):
    """Devuelve una función que crea una fila NUEVA con los datos que usa la pantalla."""
    def _anotar(fila):
        fechas = fechas_relevantes(fila, tipo)
        historica = es_historica(fila, hoy)
        return {
            **fila,
            'id': fila['vigencia_id'],
            'es_historica': historica,
            'motivos': () if historica else tuple(motivos_por_vigencia.get(fila['vigencia_id'], ())),
            'fecha_proxima': min(fechas) if fechas else None,
        }
    return _anotar


# ------------------------------------------------------------------ predicados

def en_periodo(historico):
    return lambda fila: fila['es_historica'] == historico


def con_fecha_proxima(fila):
    return fila['fecha_proxima'] is not None


def en_rango(desde=None, hasta=None):
    return lambda fila: ((desde is None or fila['fecha_proxima'] >= desde)
                         and (hasta is None or fila['fecha_proxima'] <= hasta))


def segun_atencion(atencion='todos'):
    if atencion not in FILTROS_ATENCION:
        raise ValueError('El filtro solicitado no es válido.')
    return {
        'todos': lambda fila: True,
        'requiere': lambda fila: bool(fila['motivos']),
        'sin_atencion': lambda fila: not fila['motivos'],
    }[atencion]


def segun_tipo_cobro(tipo_cobro='todos'):
    """Manual = cobranza que hay que hacer con el cliente; domiciliado = cargo automático."""
    if tipo_cobro not in TIPOS_COBRO:
        raise ValueError('El filtro solicitado no es válido.')
    return (lambda fila: True) if tipo_cobro == 'todos' else (lambda fila: fila['tipo_cobro'] == tipo_cobro)


# ------------------------------------------------------------------ orden

def ordenar_por_fecha(filas):
    """Fechas más próximas primero; a igual fecha, por número de póliza."""
    return tuple(sorted(filas, key=itemgetter('fecha_proxima', 'numero_poliza')))


# ------------------------------------------------------------------ cartera

def preparar_cartera(filas, motivos_por_vigencia, tipo='todos', historico=False,
                     desde=None, hasta=None, atencion='todos', tipo_cobro='todos', hoy=None):
    """Cartera lista para mostrarse: anotar → filtrar → ordenar."""
    if tipo not in TIPOS_FECHA:
        raise ValueError('El filtro solicitado no es válido.')
    if desde and hasta and desde > hasta:
        raise ValueError('La fecha inicial debe ser anterior a la final.')
    proceso = componer(
        transformar_con(anotar(motivos_por_vigencia, tipo, hoy)),
        filtrar_con(todos(en_periodo(historico), con_fecha_proxima, en_rango(desde, hasta),
                          segun_atencion(atencion), segun_tipo_cobro(tipo_cobro))),
        ordenar_por_fecha,
    )
    return list(proceso(filas))


# ------------------------------------------------------------------ resúmenes (RF-15)

def contar_por(clave, filas):
    """{valor: cantidad} agrupando por ``clave``, con reduce y sin mutar nada."""
    return reduce(lambda conteo, fila: {**conteo, fila[clave]: conteo.get(fila[clave], 0) + 1}, filas, {})


def resumen_cartera(filas):
    """Cifras rápidas de una cartera ya preparada."""
    actuales = tuple(filter(lambda fila: not fila['es_historica'], filas))
    return {
        'total': len(actuales),
        'requieren_atencion': sum(map(lambda fila: bool(fila['motivos']), actuales)),
        'por_aseguradora': contar_por('aseguradora', actuales),
        'por_tipo': contar_por('tipo', actuales),
    }
