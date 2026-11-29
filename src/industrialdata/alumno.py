"""TU TRABAJO. Los contratos completos y ejemplos están en docs/GUIA.md.
No importes soluciones externas ni leas escenarios_esperados.json desde el detector.
Las funciones deben trabajar con los argumentos recibidos, sin valores fijos de la demo.
"""
import math
from .common import timestamp, iso

def normalizar(row, sensor, catalog):
    """A1. Devuelve una COPIA validada y con fechas UTC, o lanza ValueError.
    Comprueba máquina/variable/unidad contra sensor; fechas con zona; ventana
    inclusiva del catálogo; valor numérico finito (no bool), rango FÍSICO y rejilla.
    Una superación del rango operativo se conserva. No modifiques row.
    """
    # 0. Trabajamos sobre una copia: el original no se toca.
    out = dict(row)

    # 1. La fila debe coincidir con lo que dice el catálogo para ese sensor.
    if out.get('machine_id') != sensor['machine_id']:
        raise ValueError('invalid_machine_id')
    if out.get('variable') != sensor['variable']:
        raise ValueError('invalid_variable')
    if out.get('unit') != sensor['unit']:
        raise ValueError('invalid_unit')

    # 2. Fechas: timestamp() lanza ValueError si es ilegible o no tiene zona.
    #    Las convertimos a UTC y las guardamos en formato ISO con 'Z'.
    medido = timestamp(out['timestamp_utc'])
    recibido = timestamp(out['ingested_at_utc'])
    out['timestamp_utc'] = iso(medido)
    out['ingested_at_utc'] = iso(recibido)

    # 3. La medición debe caer dentro del periodo del catálogo (límites incluidos).
    #    No se limita ingested_at_utc: un dato puede llegar tarde.
    inicio = timestamp(catalog['start'])
    fin = timestamp(catalog['end'])
    if medido < inicio or medido > fin:
        raise ValueError('outside_window')

    # 4. El valor debe ser un número de verdad (True/False no cuentan como número).
    valor = out.get('value')
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ValueError('numeric_value_required')

    # 5. Debe ser finito y estar dentro del rango FÍSICO (límites incluidos).
    #    Ojo: el rango OPERATIVO no se mira aquí; 90 °C es una anomalía válida.
    if not math.isfinite(valor):
        raise ValueError('physical_range')
    if valor < sensor['physical_min'] or valor > sensor['physical_max']:
        raise ValueError('physical_range')

    # 6. Rejilla: los segundos desde el inicio deben ser múltiplo de la cadencia.
    segundos = (medido - inicio).total_seconds()
    if segundos % sensor['expected_period_s'] != 0:
        raise ValueError('off_grid')

    return out

def clasificar(row, previous, event_collision=False):
    """A2. Devuelve 'new' o 'duplicate'; conflicto -> ValueError.
    event_collision -> event_id_collision. Si previous existe, comparar
    machine_id, variable, unit y value; diferencia -> conflicting_value.
    Mismo contenido de negocio = duplicado aunque cambien event_id o recepción.
    """
    # 1. Mismo event_id pero con otra clave (sensor, instante): identidad rota.
    if event_collision:
        raise ValueError('event_id_collision')

    # 2. No había ninguna fila aceptada con esta clave: es nueva.
    if previous is None:
        return 'new'

    # 3. Ya había una con la misma clave (sensor_id + timestamp_utc).
    #    Comparamos el contenido de negocio campo a campo.
    for campo in ('machine_id', 'variable', 'unit', 'value'):
        if row.get(campo) != previous.get(campo):
            # Misma clave, distinto contenido: conflicto. Se conserva la primera.
            raise ValueError('conflicting_value')

    # 4. Todo igual: duplicado, aunque cambien event_id o la hora de recepción.
    return 'duplicate'

def superaciones(values, limit):
    """A3. Lista de bool: valor estrictamente mayor que limit.
    La agrupación temporal, 5/3 muestras y corte de huecos ya están proporcionados.
    """
    # Para cada valor: True si supera el límite. Igual al límite NO lo supera.
    resultado = []
    for valor in values:
        resultado.append(valor > limit)
    return resultado

def estados(known_zero, values, planned, idle_kw):
    """A4. Dict con listas bool: idle_consumption, planned_stop, unplanned_stop.
    known_zero implica producción conocida y cero unidades (correctas+rechazadas).
    Consumo improductivo: cero producción y potencia > umbral.
    Parada: cero producción y potencia <= umbral; dividir según planned.
    No afirmar parada/consumo improductivo cuando producción es desconocida.
    """
    consumo_improductivo = []
    parada_planificada = []
    parada_imprevista = []

    for cero, potencia, plan in zip(known_zero, values, planned):
        if not cero:
            # Producción desconocida o con piezas: no afirmamos nada.
            # Desconocido NO equivale a cero.
            consumo_improductivo.append(False)
            parada_planificada.append(False)
            parada_imprevista.append(False)
        elif potencia > idle_kw:
            # Cero piezas pero la máquina consume por encima del reposo.
            consumo_improductivo.append(True)
            parada_planificada.append(False)
            parada_imprevista.append(False)
        else:
            # Cero piezas y potencia de reposo: parada. ¿Estaba planificada?
            consumo_improductivo.append(False)
            parada_planificada.append(plan)
            parada_imprevista.append(not plan)

    return {
        'idle_consumption': consumo_improductivo,
        'planned_stop': parada_planificada,
        'unplanned_stop': parada_imprevista,
    }

def energia(times, values, start, end, cadence=60):
    """A5. Devuelve (kWh, segundos cubiertos) para [start,end).
    Fechas ordenadas con zona. Retención del valor izquierdo entre muestras.
    Solo huecos positivos <= 1.5*cadence; recortar al periodo; no extrapolar.
    """
    kwh = 0.0
    segundos_cubiertos = 0.0
    hueco_maximo = 1.5 * cadence

    # Recorremos pares de muestras consecutivas: (t0, v0) -> (t1, v1).
    for i in range(len(times) - 1):
        t0 = times[i]
        t1 = times[i + 1]
        potencia = values[i]   # la potencia de la IZQUIERDA representa el tramo

        hueco = (t1 - t0).total_seconds()
        if hueco <= 0 or hueco > hueco_maximo:
            continue           # hueco demasiado largo: no se estima, no se rellena

        # Recortamos el tramo al periodo analizado [start, end).
        desde = max(t0, start)
        hasta = min(t1, end)
        duracion = (hasta - desde).total_seconds()
        if duracion <= 0:
            continue           # el tramo cae fuera del periodo

        kwh += potencia * duracion / 3600   # kW x horas = kWh
        segundos_cubiertos += duracion

    # La última muestra no se extiende hacia el futuro (no extrapolamos).
    return kwh, segundos_cubiertos

def intensidad(kwh, units_ok, energy_coverage, production_coverage, crossing):
    """A6. kWh/pieza correcta o None si no es evaluable.
    Requiere cobertura energética >= .95, producción >= .999999,
    ausencia de intervalos cruzados y units_ok > 0. No inventar ceros.
    """
    # Si falta información, el indicador NO es evaluable: devolvemos None,
    # nunca 0 ni un valor inventado.
    if energy_coverage < 0.95:
        return None          # menos del 95 % de la energía observada
    if production_coverage < 0.999999:
        return None          # la producción no cubre todo el intervalo
    if crossing:
        return None          # hay un intervalo de producción que cruza el límite
    if units_ok <= 0:
        return None          # sin piezas buenas: evitamos dividir por cero
    return kwh / units_ok
