"""Pruebas propias de Guillermo Cruz Garay (A1, A2 y A5).
Cada prueba indica qué error detectaría si la función estuviera mal.
"""
import pytest
from industrialdata import alumno as a

pytestmark = pytest.mark.alumno


def muestra():
    sensor = dict(machine_id='M01', variable='temperature', unit='°C',
                  expected_period_s=60, physical_min=-40, physical_max=200)
    catalogo = dict(start='2026-01-12T00:00:00Z', end='2026-01-13T00:00:00Z')
    fila = dict(event_id='e1', sensor_id='M01_temperature', machine_id='M01',
                variable='temperature', unit='°C', value=50.0,
                timestamp_utc='2026-01-12T00:05:00Z',
                ingested_at_utc='2026-01-12T00:06:00Z')
    return fila, sensor, catalogo


# ---------- A1 ----------

@pytest.mark.parametrize('valor', [-40, 200])
def test_A1_propia_limites_fisicos_inclusivos(valor):
    """Los extremos físicos son válidos. Detecta usar < en vez de <=."""
    fila, s, c = muestra()
    assert a.normalizar(fila | {'value': valor}, s, c)['value'] == valor


@pytest.mark.parametrize('valor', [-40.1, 200.1, float('inf')])
def test_A1_propia_fuera_de_rango_fisico(valor):
    """Un valor imposible se rechaza con physical_range."""
    fila, s, c = muestra()
    with pytest.raises(ValueError, match='physical_range'):
        a.normalizar(fila | {'value': valor}, s, c)


def test_A1_propia_fecha_sin_zona():
    """Una fecha sin zona horaria es ambigua y se rechaza."""
    fila, s, c = muestra()
    with pytest.raises(ValueError):
        a.normalizar(fila | {'timestamp_utc': '2026-01-12T00:05:00'}, s, c)


def test_A1_propia_fecha_ilegible():
    """Caso real del simulador (bad_date): texto en lugar de fecha."""
    fila, s, c = muestra()
    with pytest.raises(ValueError):
        a.normalizar(fila | {'timestamp_utc': 'fecha inválida'}, s, c)


def test_A1_propia_recepcion_tardia_se_acepta():
    """Llegar un día después no invalida la observación (S08).
    Detecta limitar ingested_at_utc a la ventana del catálogo."""
    fila, s, c = muestra()
    out = a.normalizar(fila | {'ingested_at_utc': '2026-01-14T10:00:00Z'}, s, c)
    assert out['ingested_at_utc'] == '2026-01-14T10:00:00Z'


def test_A1_propia_anomalia_operativa_se_conserva():
    """90 °C supera el máximo operativo (80) pero es físicamente posible:
    se acepta para que A3 la detecte. Detecta confundir los dos límites."""
    fila, s, c = muestra()
    assert a.normalizar(fila | {'value': 90}, s, c)['value'] == 90


def test_A1_propia_maquina_inexistente():
    """Caso real del simulador (bad_machine, M999)."""
    fila, s, c = muestra()
    with pytest.raises(ValueError, match='invalid_machine_id'):
        a.normalizar(fila | {'machine_id': 'M999'}, s, c)


# ---------- A2 ----------

def test_A2_propia_duplicado_con_otro_event_id_y_recepcion():
    """Mismo contenido de negocio con distinto event_id y hora de llegada
    es duplicado. Detecta deduplicar por event_id en vez de por contenido."""
    fila, _, _ = muestra()
    otra = fila | {'event_id': 'e2', 'ingested_at_utc': '2026-01-12T09:00:00Z'}
    assert a.clasificar(otra, fila) == 'duplicate'


def test_A2_propia_conflicto_por_unidad():
    """Misma clave con otra unidad es conflicto, no duplicado."""
    fila, _, _ = muestra()
    with pytest.raises(ValueError, match='conflicting_value'):
        a.clasificar(fila | {'unit': 'K'}, fila)


def test_A2_propia_conflicto_real_del_simulador():
    """conflict_001: misma clave, 70 frente a 50,0139 (S08)."""
    fila, _, _ = muestra()
    with pytest.raises(ValueError, match='conflicting_value'):
        a.clasificar(fila | {'event_id': 'conflict_001', 'value': 70}, fila)


# ---------- A5 ----------

from datetime import timedelta
from industrialdata.common import timestamp


def test_A5_propia_tramo_que_cruza_la_hora():
    """Muestras a las 00:59 y 01:00 con 6 kW. Analizando solo [00:00, 01:00)
    entra el tramo 00:59-01:00 (60 s, 0,1 kWh). Analizando [01:00, 02:00)
    ese tramo no cuenta. Detecta no recortar al periodo (contar dos veces)."""
    t0 = timestamp('2026-01-12T00:59:00Z')
    t1 = timestamp('2026-01-12T01:00:00Z')
    h0 = timestamp('2026-01-12T00:00:00Z')
    h1 = t1
    h2 = timestamp('2026-01-12T02:00:00Z')
    assert a.energia([t0, t1], [6, 6], h0, h1) == pytest.approx((0.1, 60))
    assert a.energia([t0, t1], [6, 6], h1, h2) == (0, 0)


def test_A5_propia_hueco_no_se_rellena():
    """Un hueco de 10 minutos (> 1,5 cadencias) no se estima como observado.
    Detecta rellenar huecos largos con el último valor."""
    a0 = timestamp('2026-01-12T00:00:00Z')
    tiempos = [a0, a0 + timedelta(minutes=1), a0 + timedelta(minutes=11)]
    kwh, seg = a.energia(tiempos, [6, 6, 6], a0, a0 + timedelta(minutes=11))
    assert seg == 60 and kwh == pytest.approx(0.1)


def test_A5_propia_kw_no_es_kwh():
    """2 kW durante 30 minutos = 1 kWh (caso P07). Detecta sumar potencias."""
    a0 = timestamp('2026-01-12T00:00:00Z')
    tiempos = [a0 + timedelta(minutes=i) for i in range(31)]
    assert a.energia(tiempos, [2] * 31, a0, tiempos[-1]) == pytest.approx((1, 1800))
