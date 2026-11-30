# Informe técnico de IndustrialData

**Alumno:** Guillermo Cruz Garay · **Módulo:** Sistemas de Big Data (UT1 · RA1) · **Fecha:** 30/11/2026
**Repositorio:** https://github.com/gcruzg2601edu/industrialdata-guiado · **Etiqueta:** `v1.0` · **Vídeo:** [OneDrive](https://educantabria-my.sharepoint.com/:v:/r/personal/gcruzg2601_educantabria_es/Documents/Grabaciones/Grabacio%CC%81n%20de%20pantalla%202026-11-30%20a%20las%2020.35.39.mov?d=w540cbfa7bc67435da5209d84a730b49e&csf=1&web=1&nav=eyJyZWZlcnJhbEluZm8iOnsicmVmZXJyYWxBcHAiOiJPbmVEcml2ZUZvckJ1c2luZXNzIiwicmVmZXJyYWxBcHBQbGF0Zm9ybSI6IldlYiIsInJlZmVycmFsTW9kZSI6InZpZXciLCJyZWZlcnJhbFZpZXciOiJNeUZpbGVzTGlua0NvcHkifX0&e=rgxNDX)
**Escenario de referencia:** semilla 42, 6 máquinas, 24 h (2026-01-12T00:00Z – 2026-01-13T00:00Z), esquema 1.0.

> Planta, máquinas y datos son **ficticios y sintéticos**. Los umbrales son parámetros didácticos del simulador, no límites de seguridad de equipos reales. Una alerta por umbral no es un fallo mecánico confirmado.

---

## 1. Problema y alcance

Una empresa ficticia de componentes industriales del entorno de Castro Urdiales y Bizkaia tiene seis máquinas (dos motores, dos bombas y dos compresores). Sus mediciones de sensores, sus partes de producción y sus registros de mantenimiento están en fuentes separadas y con problemas de calidad: mensajes repetidos, fechas ilegibles, unidades o máquinas erróneas, sensores que dejan de informar y datos que llegan tarde.

El responsable de planta quiere responder a cuatro preguntas:

| Pregunta | Datos necesarios |
|---|---|
| ¿Qué máquinas presentan anomalías y cuándo? | Telemetría (temperatura, vibración) y límites del catálogo |
| ¿Cuándo hay paradas y de qué tipo? | Potencia, producción y mantenimiento |
| ¿Qué equipos consumen más energía por pieza correcta? | Energía integrada, unidades correctas y cobertura |
| ¿Qué conclusiones están limitadas por datos incompletos? | Cobertura, rechazos, duplicados y conflictos |

**Objetivo:** una plataforma reproducible con Docker que integre las cuatro fuentes, detecte incidencias con reglas explicables, separe errores de datos de anomalías del proceso y publique indicadores verificables en un panel.

**Fuera de alcance:** modelos predictivos, conexión a maquinaria real, MQTT/Kafka/nube.

**Reparto entre código proporcionado y propio.** El profesor proporcionó la infraestructura Docker, el simulador, el catálogo SQL, la lectura y trazabilidad, la integración temporal, el agrupador de episodios, la publicación y el panel. Mi aportación es: las funciones A1–A6 (`src/industrialdata/alumno.py`), A7 (`src/industrialdata/experimentos.py`), las pruebas propias (`tests/test_propias.py`), el análisis de conjuntos (`scripts/b1_conjuntos.py`), el modelo de datos (`docs/modelo_y_contrato.md`), la ejecución de experimentos y su interpretación.

## 2. Arquitectura y modelo

### 2.1 Arquitectura

```
Simulador ──► Raw (JSONL + CSV + manifiesto SHA256)
                 │
   PostgreSQL ───┤  catálogo: machines, sensors, catalog_settings, runs
                 ▼
         Ingesta y trazabilidad ──► A1 normalizar ──► A2 clasificar ──► Quarantine (rechazos con motivo)
                 │                                         │
                 ▼                                         ▼
               Silver (Parquet: telemetría, producción y mantenimiento normalizados)
                 │
                 ▼
         Integración temporal ──► A3 superaciones · A4 estados · A5 energía · A6 intensidad
                 │
                 ▼
               Gold (episodios, métricas por hora, calidad) + Avro de episodios
                 │  publicación atómica (current.json → snapshots/<run_id>/)
                 ▼
               Panel Streamlit (3 vistas)
```

Diagrama completo con colores proporcionado/alumno: `docs/diagramas/arquitectura.svg`.

**Servicios Docker** (`compose.yaml`):

| Servicio | Función | Persistencia y comunicación |
|---|---|---|
| `db` | PostgreSQL 16.8 con el catálogo y el registro de cargas | Volumen `pgdata`; healthcheck `pg_isready`; red interna `backend`, sin puerto público |
| `simulator` | Genera fuentes y escenarios con semilla 42 | Escribe en `data/raw` y deja `manifest.json` |
| `pipeline` | Ingesta, validación, reglas, agregados y publicación | Lee `raw`, consulta `db`, escribe silver/gold/quarantine |
| `dashboard` | Panel Streamlit | Solo lectura; `127.0.0.1:8503` |
| `spark` | Comparación pandas/Spark (perfil opcional) | `local[2]`, 3 GB y 2 CPU |

Configuración externa en `.env` (excluido de Git). El esquema SQL (`sql/001_schema.sql`) se ejecuta solo al crear un volumen vacío; el simulador inserta el catálogo con `INSERT … ON CONFLICT DO UPDATE`, que es idempotente.

### 2.2 Modelo, claves y cardinalidades

| Relación | Cardinalidad | Comprobación |
|---|---|---|
| Máquina → sensor | 1:N (3 sensores en motores, 4 en bombas y compresores; 22 en total) | `b1_conjuntos.py` |
| Sensor → máquina | N:1. **Es una función**: cada sensor pertenece a una sola máquina | `True` |
| Máquina → sensor como función | **No es función** | `False` |
| Sensor → observaciones | 1:N, una por minuto (`expected_period_s = 60`) | catálogo |
| Máquina → producción | 1:N, intervalos de 1 minuto sin solape | 6 × 1440 = 8640 filas |
| Máquina → mantenimiento | 0:N | Solo M05 (planificada) y M06 (imprevista) |

- **Identidad de evento:** `event_id`.
- **Clave semántica de la observación:** `sensor_id + timestamp_utc`. Nunca se deduplica por `machine_id`.
- **Contrato temporal:** tiempos en UTC con zona explícita; intervalos semiabiertos `[inicio, fin)`; cadencia de 60 s; `ingested_at_utc` puede ser posterior a la observación.

**Conjuntos de máquinas por fuente** (criterio a):

| Conjunto | Resultado | Tratamiento |
|---|---|---|
| C (catálogo) | M01–M06 | Referencia |
| T (telemetría) | M01–M06 y **M999** | |
| P (producción) | M01–M06 | |
| M (mantenimiento) | M05, M06 | Normal: no todas tienen intervenciones |
| C ∩ T ∩ P | M01–M06 | |
| **T − C (huérfana)** | **M999** | Rechazada en A1 con `invalid_machine_id`; no desaparece en silencio en un join |
| P − C, M − C, C − T | ∅ | |

Detalle completo, diccionario de datos y límites: `docs/modelo_y_contrato.md`.

## 3. Proceso y decisiones de calidad

### 3.1 Validación (A1) y clasificación (A2)

Cada línea de telemetría pasa por `normalizar` (A1) y después por `clasificar` (A2). Si alguna lanza `ValueError`, el soporte proporcionado guarda la línea en cuarentena con **motivo, fichero, número de línea y SHA256**.

| Comprobación (A1) | Motivo de rechazo | Decisión |
|---|---|---|
| Máquina, variable y unidad iguales a las del sensor | `invalid_machine_id` / `invalid_variable` / `invalid_unit` | El catálogo manda |
| Fecha legible y con zona → UTC | error de fecha | Una fecha sin zona es ambigua |
| Observación dentro del periodo del catálogo (límites inclusivos) | `outside_window` | `ingested_at_utc` **no** se limita: un dato puede llegar tarde |
| Valor numérico y no booleano | `numeric_value_required` | En Python `True` es un `int`; se comprueba primero |
| Finito y dentro del rango **físico** | `physical_range` | El rango **operativo** no se mira aquí: 90 °C es una anomalía válida que A3 debe ver |
| En la rejilla de 60 s | `off_grid` | |

**Política de duplicados y conflictos (A2).** Mismo `(sensor_id, timestamp_utc)` con idéntica máquina, variable, unidad y valor → **duplicado** (no se cuenta dos veces, aunque cambie `event_id` o la hora de recepción). Misma clave con contenido distinto → **conflicto registrado**; se **conserva la primera observación aceptada** y nunca se sustituye un valor en silencio. Mismo `event_id` con otra clave → `event_id_collision`.

### 3.2 Reconciliación de la carga de referencia (P03)

| Entradas | Nuevas aceptadas | Duplicadas | Rechazadas/conflictivas |
|---:|---:|---:|---:|
| 31 697 | 31 691 | 1 | 5 |

31 697 = 31 691 + 1 + 5. Las categorías son excluyentes y cada rechazo conserva su motivo:

| Registro | Motivo | Escenario |
|---|---|---|
| `f5d7…` repetido | duplicado | S01 |
| `conflict_001` (70 frente a 50,01 °C) | `conflicting_value` | S08 |
| `bad_date` | fecha ilegible | S07 |
| `bad_unit` | `invalid_unit` | S07 |
| `bad_machine` (M999) | `invalid_machine_id` | S07 |
| `{broken json` | JSON inválido (lector proporcionado) | S07 |

### 3.3 Estados desconocidos, energía y denominadores

- **A3** marca como superación un valor **estrictamente mayor** que el máximo operativo; el agrupador proporcionado exige 5 muestras consecutivas (temperatura) o 3 (vibración) y corta la secuencia si hay un hueco mayor de 1,5 cadencias.
- **A4** solo afirma consumo improductivo o parada cuando la producción es **conocida y cero**. Con producción desconocida devuelve `False` en las tres reglas: **desconocido no equivale a cero**. Potencia > 0,1 kW → consumo improductivo; ≤ 0,1 kW → parada, planificada o imprevista según el mantenimiento.
- **A5** integra la potencia: la muestra de la izquierda representa cada tramo, solo se usan huecos de hasta 1,5 cadencias, se recorta al periodo y no se extrapola la última muestra. Devuelve kWh y segundos cubiertos.
- **A6** devuelve kWh por pieza correcta o `None` (no evaluable) si la cobertura energética es < 95 %, la de producción < 99,9999 %, hay un intervalo que cruza el límite o no hay piezas. Nunca se inventa un cero.

### 3.4 Datos tardíos, repetición y publicación

- **Carga repetida (P02):** segunda ejecución con los mismos ficheros: `input` 31 697 = 0 nuevas + 31 692 duplicadas + 5 rechazadas; `canonical_rows` sigue en 31 691 y los episodios en 6. La carga es idempotente (`reports/evidencias/P02_repeticion.txt`).
- **Lote tardío (P06):** `data/late/telemetry_002.jsonl` contiene la temperatura de M01 a las 00:30. Al incorporarlo: `input` 31 698 = 1 nueva + 31 692 duplicadas + 5 rechazadas; `canonical_rows` 31 692; episodios 6 (`reports/evidencias/P06_tardio.txt`). La cobertura de `M01_temperature` pasa de 99,93 % a 100 %.
- **Publicación:** el panel lee `current.json`, que solo cambia al final de una ejecución correcta. Ante un fallo se registra `status: failed` con su `run_id` y se conserva la última publicación válida (P11).

## 4. Hallazgos

### Hallazgo 1 · Seis incidencias detectadas, una por escenario

**Pregunta:** ¿qué máquinas presentan anomalías y cuándo?

| Máquina | Regla | Inicio (UTC) | Fin (UTC) | Muestras | Origen |
|---|---|---|---|---:|---|
| M01 | `temperature_high` (> 80 °C) | 01:00 | 01:05 | 5 | A3 |
| M02 | `vibration_high` (> 5 mm/s) | 02:00 | 02:03 | 3 | A3 |
| M03 | `missing_temperature` | 03:00 | 03:10 | 10 | Huecos (proporcionado) |
| M04 | `idle_consumption` | 04:00 | 04:10 | 10 | A4 |
| M05 | `planned_stop` | 05:00 | 05:10 | 10 | A4 |
| M06 | `unplanned_stop` | 06:00 | 06:10 | 10 | A4 |

**Evidencia:** vista *Estado e incidencias* del panel.

![Estado e incidencias](../docs/capturas/01_incidencias.png)

![Evidencia del episodio de M01](../docs/capturas/02_evidencia_episodio.png)

 Cada episodio enlaza con sus filas originales: por ejemplo, el de M01 muestra 90 °C entre 01:00 y 01:04 en las líneas 1320, 1342, 1364, 1386 y 1408 de `telemetry_001.jsonl`; a las 01:05 el valor vuelve a 50,03 °C.

**Interpretación:** los seis episodios coinciden en máquina, regla, inicio y fin con `escenarios_esperados.json`, que el detector **no lee** (P05, `test_detector_independent_of_expected`).

**Limitación:** son superaciones de umbrales didácticos, no averías confirmadas. La coincidencia temporal con un mantenimiento no demuestra causalidad.

### Hallazgo 2 · M04 gasta un 20 % más de energía por pieza en la hora del consumo improductivo

**Pregunta:** ¿qué equipos consumen más energía por unidad correcta?

| Máquina · hora (UTC) | kWh | Cobertura energía | Piezas OK | kWh/pieza |
|---|---:|---:|---:|---:|
| M04 · 03:00 (normal) | 2,00 | 100 % | 120 | 0,0166 |
| **M04 · 04:00 (consumo improductivo)** | **2,00** | 100 % | **100** | **0,0200** |
| M05 · 05:00 (parada planificada) | 1,67 | 100 % | 100 | 0,0167 |
| M06 · 06:00 (parada imprevista) | 1,66 | 100 % | 100 | 0,0166 |

**Evidencia:** vista *Producción y energía* y `gold/metrics.parquet`. En la gráfica de kWh por hora se ven las caídas de M05 (05:00) y M06 (06:00) por sus paradas; M04 no cae a las 04:00 porque sigue consumiendo sin producir.

![Producción y energía](../docs/capturas/03_energia.png)

**Interpretación:** entre las 04:00 y las 04:10 M04 sigue consumiendo unos 2 kW pero no fabrica (0 piezas). En esa hora gasta lo mismo que en una hora normal con 20 piezas menos: la intensidad sube de 0,0166 a 0,0200 kWh/pieza (+20 %). En M05 y M06, en cambio, la parada baja la potencia a 0 kW, así que consumen menos y la intensidad se mantiene. **El consumo improductivo es la única situación que empeora la eficiencia.** En el día completo, todas las máquinas están entre 47,6 y 48,0 kWh y en torno a 0,0167 kWh/pieza.

**Limitación:** media de una hora sobre datos sintéticos; con un solo día no se puede hablar de tendencia.

### Hallazgo 3 · La calidad de los datos cambia la conclusión: el hueco de M03 no es una parada

**Pregunta:** ¿M03 estuvo parada entre las 03:00 y las 03:10?

**Lectura ingenua:** contando filas recibidas, M03 tiene 10 observaciones de temperatura menos que el resto. Si se tratara la ausencia como cero, o se dedujera que "sin datos = parada", se concluiría que M03 se paró 10 minutos.

**Evidencia:**

| Hora | Temperatura | Potencia (kW) | Presión (bar) | Piezas |
|---|---|---:|---:|---:|
| 02:59 | 49,96 °C | 2,03 | 1,97 | 2 |
| 03:00 – 03:09 | **sin dato** | 1,96 – 2,04 | 1,95 – 2,02 | 2/min (20 en total) |
| 03:10 | 50,00 °C | 2,04 | 2,05 | 2 |

**Interpretación:** durante el hueco, la potencia y la producción de M03 son **normales**. Lo que falla es **un sensor**, no la máquina. El sistema lo clasifica como `missing_temperature` (falta de cobertura, cobertura del sensor 99,31 %) y **no** como parada. La conclusión correcta es "no sabemos la temperatura de M03 en esos 10 minutos", no "M03 estuvo parada".

![Cobertura por sensor](../docs/capturas/05_calidad_cobertura.png)

**Limitación:** no podemos afirmar que la temperatura fuese normal durante el hueco; solo que no hay evidencia de parada.

### Hallazgo 4 · Calidad de producción homogénea; las diferencias de piezas se explican por las incidencias

**Pregunta:** ¿hay máquinas con más rechazo o menos producción?

| Máquina | Piezas OK | Rechazadas | % rechazo | kWh día |
|---|---:|---:|---:|---:|
| M01 | 2880 | 15 | 0,52 % | 48,00 |
| M02 | 2880 | 15 | 0,52 % | 47,99 |
| M03 | 2880 | 15 | 0,52 % | 48,02 |
| M04 | 2860 | 15 | 0,52 % | 48,01 |
| M05 | 2860 | 14 | 0,49 % | 47,64 |
| M06 | 2860 | 15 | 0,52 % | 47,66 |

**Interpretación:** el porcentaje de rechazo es prácticamente igual en todas (≈ 0,5 %). M04, M05 y M06 producen 20 piezas menos porque tuvieron 10 minutos sin producción (consumo improductivo o parada). M05 y M06 consumen unos 0,35 kWh menos porque estuvieron paradas; M04 no, porque siguió consumiendo.

**Limitación:** el simulador genera rechazos de forma regular; en una planta real habría que mirar más días y por producto.

## 5. Verificación, rendimiento y coste

### 5.1 Pruebas

| Conjunto | Resultado | Qué cubre |
|---|---|---|
| `pytest -m infra` | 4 passed | Docker, PostgreSQL, generador reproducible, panel vacío (P01) |
| `test_alumno.py` + `test_propias.py` | 32 passed (16 del profesor + 16 propias) | A1–A7 con casos límite |
| `pytest -m integracion` | 16 passed | P02–P11: episodios, reconciliación, repetición, tardíos, energía, denominadores, Avro/Parquet, fallo controlado |

**Pruebas propias** (`tests/test_propias.py`), cada una con el error que detectaría:

| Prueba | Error que detecta |
|---|---|
| Límites físicos −40 y 200 aceptados | Usar `<` en vez de `<=` |
| −40,1 / 200,1 / infinito rechazados | No validar el rango físico |
| 90 °C aceptado | Confundir límite operativo y físico (ocultaría anomalías) |
| Recepción un día después aceptada | Rechazar datos tardíos |
| Fecha sin zona / ilegible rechazada | Aceptar fechas ambiguas |
| Duplicado con otro `event_id` | Deduplicar por `event_id` en vez de por contenido |
| Conflicto por unidad y por valor | Tratar un conflicto como duplicado |
| Tramo 00:59–01:00 solo cuenta en su hora | No recortar al periodo (contar dos veces) |
| Hueco de 10 min no se rellena | Rellenar huecos largos |
| 2 kW × 30 min = 1 kWh | Sumar potencias como si fueran energía |

**Persistencia (P09):** `persistence.py before` → `docker compose down` (sin `-v`) → `up` → `persistence.py after`: en ambos casos `canonical_rows` 31 692, 45 ficheros publicados y en PostgreSQL 6 máquinas, 22 sensores, 5 ajustes y 3 cargas registradas. Se comprobó recreación de contenedores, no reinicio del motor Docker. Además, tras apagar el Mac entre el 17/11 y el 26/11, el catálogo seguía en PostgreSQL y el simulador regeneró ficheros con **los mismos SHA256** (reproducibilidad).

### 5.2 Complejidad: lista frente a conjunto
Detección de identificadores duplicados en una lista con un 10 % de repetidos, recorriéndola con una **lista** auxiliar (`v in lista`, búsqueda lineal) o con un **conjunto** (`v in set`, tabla hash). Mediana de 3 repeticiones; el tiempo incluye construir la estructura (`scripts/maths.py`).

| n | Lista (s) | Conjunto (s) | Lista / conjunto |
|---:|---:|---:|---:|
| 1 100 | 0,00877 | 0,000106 | 83× |
| 5 500 | 0,2139 | 0,000650 | 329× |
| 11 000 | 0,8704 | 0,001149 | 757× |

Al multiplicar n por 5, la lista tarda ×24,4 (≈ 5², **O(n²)**: cada búsqueda recorre lo ya visto) y el conjunto ×6,1 (≈ 5, **O(n)** en caso medio: cada búsqueda es O(1) esperado). Al duplicar n: ×4,07 frente a ×1,8. **Matices:** el conjunto necesita memoria adicional para la tabla hash; el O(1) es comportamiento **medio** (con muchas colisiones empeora); las medidas son de un solo equipo y sin aislar otros procesos. Por eso A2 y la ingesta usan diccionarios/conjuntos indexados por `(sensor_id, timestamp_utc)` y por `event_id`.

### 5.3 Formatos: CSV frente a Parquet, y Avro
Lectura + misma agregación (`groupby(machine_id, variable)`: media y recuento) sobre las 31 692 observaciones de silver; 3 repeticiones, cada una en un **subproceso nuevo**, con RSS muestreada cada 20 ms (`scripts/benchmark.py`). Se comprobó que los resultados de ambos formatos son iguales.

| Formato | Tamaño | Tiempo (mediana) | RSS máxima (mediana) |
|---|---:|---:|---:|
| CSV | 7,24 MB | 0,227 s | 137 MB |
| Parquet | 1,21 MB | 0,134 s | 193 MB |

Parquet ocupa **6× menos** (columnar y comprimido) y es **1,7× más rápido** (no convierte texto a números), pero el proceso usa **un 40 % más de memoria** porque carga `pyarrow`. La RSS incluye Python y bibliotecas, no solo los datos. **Limitaciones:** caché del sistema no vaciada; tamaño pequeño; un solo equipo.

**Avro:** los episodios se exportan a `gold/episodes.avro` con esquema explícito (`schemas/incident.avsc`) que incluye el campo opcional `note`. Se releen **6 registros**, iguales a los 6 episodios de Parquet, con `note = None` (P10).

Justificación de formatos: **JSON Lines** para intercambio (una observación por línea, legible y tolerante a líneas rotas); **Parquet** para análisis (columnar, comprimido y tipado); **Avro** para datos con esquema explícito y evolución de versiones.

### 5.4 Motores: pandas frente a Spark (A7)
Misma operación en ambos motores (A7): filtrar `power`, agrupar por máquina y hora UTC, media de muestras y número de observaciones. Spark **4.0.3 en modo local[2]** (un solo proceso, 2 hilos, límite de 3 GB y 2 CPU; **no es un clúster**).

| Repetición | pandas (s) | Spark (s) |
|---:|---:|---:|
| 1 | 0,62 | 8,71 |
| 2 | 0,34 | 1,55 |
| 3 | 0,24 | 1,45 |

Arranque de la sesión Spark medido aparte: **10,7 s**. Resultado **equivalente** (`equivalent: true`): mismas 150 claves máquina × hora, mismos conteos y medias con tolerancia `rtol = atol = 1e-9`. Con 31 692 filas **pandas es más rápido**: Spark paga la JVM, la planificación y el reparto en particiones, que solo compensan con volúmenes que no caben en un equipo. La primera repetición de Spark incluye calentamiento. No se infiere ninguna ventaja distribuida.

### 5.5 Volumen
Perfiles independientes generados ampliando la duración (`scripts/validate_volume.py`), sin duplicar filas, con catálogo JSON aislado para no tocar el PostgreSQL de la demo.

| Perfil | Observaciones | Generación | Pipeline | RSS máx. pipeline | Resultados |
|---|---:|---:|---:|---:|---:|
| Demo | 31 692 | — | ≈ 4 s | — | 4,0 MB |
| volume100k | 101 211 | 5,1 s | 12,4 s | 467 MB | 4,2 MB |
| volume1m | 1 012 011 | 49,9 s | 111,7 s | 2,28 GB | 45,5 MB |

En ambos perfiles: conteo exacto frente al esperado, unicidad sensor/instante, 6 episodios, SHA256 de las fuentes intactos y Avro legible; reconciliación 1 012 017 = 1 012 011 + 1 + 5. De 100k a 1M (×10 datos) el tiempo crece ×9 (casi lineal) y la memoria ×4,9. Equipo: MacBook Pro Intel con 8 GB; Docker Desktop con 3,73 GB. **El millón usa el 61 % de la memoria de Docker: es el límite práctico.** El procesamiento es en memoria; un millón de filas no demuestra escalabilidad distribuida.

### 5.6 Estimación de almacenamiento y coste
**Supuestos:** 6 máquinas, 22 sensores, una observación por minuto, 30 días/mes, formato y tamaño de línea como el simulador.

| Concepto | Cálculo | Resultado |
|---|---|---:|
| Bytes por observación (JSONL) | 7,5 MB / 31 698 líneas | ≈ 237 B |
| Observaciones al mes | 22 × 1440 × 30 | ≈ 950 400 |
| Telemetría cruda al mes | 950 400 × 237 B | ≈ 225 MB |
| Raw + silver + gold por mes (medido) | perfil `volume1m` ≈ 1 mes (`du -sh`) | 291 MB |
| Al año | 291 MB × 12 | ≈ 3,5 GB |

Es solo el tamaño de los datos: aparte quedan las imágenes Docker y el volumen de PostgreSQL. Conservar el histórico solo en Parquet lo reduciría ~6× (medido en 5.3). En memoria, procesar un mes completo de golpe requiere unos 2,3 GB. **Energía/coste eléctrico:** no se estima, porque no se ha medido la potencia del equipo y sería una hipótesis sin base.

## 6. Limitaciones y siguiente iteración

- **Simulador:** un solo día, operación planificada durante todo el periodo, sin turnos ni varios productos. Los umbrales son didácticos.
- **Reglas:** detectan superaciones de umbrales, no averías. Faltaría validar con el equipo de mantenimiento qué umbrales y duraciones son relevantes.
- **Política de conflictos:** conservar la primera observación es simple y trazable, pero en una planta real habría que decidir con negocio si el valor posterior corrige al anterior.
- **Volumen:** el procesamiento es en memoria con pandas; un millón de filas no demuestra escalabilidad distribuida.
- **Antes de conectar una planta real:** acordar el contrato de datos con los fabricantes de sensores (unidades, zona horaria, identificadores), sincronización de relojes, seguridad y credenciales fuera del código, monitorización de la ingesta y retención de datos.

## 7. Fuentes, ayudas y aportaciones

**Fuentes:** enunciado, guía (`docs/GUIA.md`), evidencias (`docs/EVIDENCIAS.md`) y plantilla del profesor (IES Ataulfo Argenta); documentación de pandas, PySpark, PostgreSQL y Docker Compose.

**Ayudas de IA.** He utilizado Claude (Anthropic) para que me ayude con los errores encontrados. **Comprobación propia:** ejecuté todas las pruebas en mi equipo (32 de funciones, 16 de integración y 4 de infraestructura), ejecuté el pipeline con los datos reales, contrasté la reconciliación y los 6 episodios con los ficheros originales y `escenarios_esperados.json`, y revisé en el panel la evidencia de cada episodio hasta su línea de origen.

**Aportaciones y seguimiento** (tablero GitHub Projects *IndustrialData*):

| Issue | Hito | Estado | Commits |
|---|---|---|---|
| #1 | H1 Comprender fuentes, claves y modelo | Done | `4c6d9ec` |
| #2 | H2 Arranque y simulación | Done | — |
| #3 | H3 A1 validar y A2 duplicados | Done | `7d49d9c`, `a50db45` |
| #4 | H4 A3–A6 reglas, energía e intensidad | Done | `a50db45` |
| #5 | H5 Experimentos y A7 | Done | commit de evidencias H5 |
| #6 | H6 Verificación, informe, vídeo y defensa | Done | notebook, README, informe, `v1.0` |

**Ajustes de planificación:** H3 se planificó para el 19–21/11 y se realizó el 26/11, y H4 el 29/11, por coincidir con otras entregas del curso. Se priorizó que el núcleo (A1–A6) funcionara antes de los experimentos.

## Anexos

**A. Reproducción desde un clon limpio**

```bash
git clone https://github.com/gcruzg2601edu/industrialdata-guiado.git
cd industrialdata-guiado
cp .env.example .env
docker compose build pipeline
docker compose up -d --wait db dashboard
docker compose run --rm pipeline python -m pytest -q -m infra
docker compose run --rm simulator
docker compose run --rm pipeline
docker compose run --rm pipeline python -m pytest -q -m "alumno or integracion"
# Panel: http://localhost:8503
```

**B. Versiones:** Docker 29.8.0, Docker Compose v5.5.1, PostgreSQL 16.8, Python 3.12.9, pandas 2.2.3, pyarrow 19.0.1, fastavro 1.10.0, Streamlit 1.43.2, pytest 8.3.5, Spark 4.0.3 (OpenJDK 17).

**C. Evidencias:** `reports/evidencias/` (P02, P06, P09 antes/después, E1 lista/conjunto, E2 CSV/Parquet, E3 Avro, E4 100k, E5 1M, E6 Spark).

**D. Vídeo (≈ 4,5 min):** [ver en OneDrive (Educantabria)](https://educantabria-my.sharepoint.com/:v:/r/personal/gcruzg2601_educantabria_es/Documents/Grabaciones/Grabacio%CC%81n%20de%20pantalla%202026-11-30%20a%20las%2020.35.39.mov?d=w540cbfa7bc67435da5209d84a730b49e&csf=1&web=1&nav=eyJyZWZlcnJhbEluZm8iOnsicmVmZXJyYWxBcHAiOiJPbmVEcml2ZUZvckJ1c2luZXNzIiwicmVmZXJyYWxBcHBQbGF0Zm9ybSI6IldlYiIsInJlZmVycmFsTW9kZSI6InZpZXciLCJyZWZlcnJhbFZpZXciOiJNeUZpbGVzTGlua0NvcHkifX0&e=rgxNDX)
