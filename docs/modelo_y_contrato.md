# Modelo y contrato de datos · H1–H2

Autor: Guillermo Cruz Garay (gcruzg2601edu). Escenario de referencia: semilla 42, 6 máquinas, 1440 minutos (2026-01-12T00:00Z – 2026-01-13T00:00Z), esquema 1.0.
Evidencia ejecutable: `scripts/b1_conjuntos.py` (conjuntos, huérfanos, relación máquina–sensor y claves).

## Preguntas del responsable de planta

| Pregunta | Utilidad | Datos necesarios |
|---|---|---|
| ¿Qué máquinas presentan anomalías y cuándo? | Priorizar revisiones | Telemetría (temperatura, vibración) + límites operativos del catálogo |
| ¿Cuándo hay paradas y de qué tipo? | Separar mantenimiento planificado de imprevistos | Potencia + producción + mantenimiento |
| ¿Qué equipos consumen más energía por pieza correcta? | Eficiencia energética | Potencia integrada (kWh) + unidades correctas + cobertura |
| ¿Qué conclusiones están limitadas por datos incompletos? | No decidir sobre datos malos | Cobertura, rechazos, duplicados y conflictos |

## Modelo

```mermaid
erDiagram
  MACHINES ||--|{ SENSORS : "tiene 3 o 4"
  SENSORS ||--o{ TELEMETRY : "emite (1/min)"
  MACHINES ||--o{ PRODUCTION : "registra (1/min)"
  MACHINES ||--o{ MAINTENANCE : "recibe"
  MACHINES {
    text machine_id PK
    text machine_type
    text location
  }
  SENSORS {
    text sensor_id PK
    text machine_id FK
    text variable
    text unit
    int expected_period_s
    float operational_min_max
    float physical_min_max
  }
  TELEMETRY {
    text event_id
    text sensor_id FK
    text machine_id
    timestamptz timestamp_utc
    float value
    timestamptz ingested_at_utc
  }
  PRODUCTION {
    text production_id PK
    text machine_id FK
    timestamptz start_utc
    timestamptz end_utc
    int units_ok
    int units_rejected
  }
  MAINTENANCE {
    text maintenance_id PK
    text machine_id FK
    timestamptz start_utc
    timestamptz end_utc
    bool planned
    text intervention_type
  }
```

### Claves y cardinalidades

| Relación | Cardinalidad | Comprobación |
|---|---|---|
| Máquina → sensor | 1:N (3 sensores en motores, 4 en bombas y compresores) | `Sensores por máquina` en b1_conjuntos.py |
| Sensor → máquina | N:1. **Es función**: cada sensor pertenece a una sola máquina | `sensor → máquina es función: True` |
| Máquina → sensor como función | **No es función**: una máquina tiene varios sensores | `máquina → sensor es función: False` |
| Sensor → observaciones | 1:N, una por minuto | `expected_period_s = 60` |
| Máquina → producción | 1:N, intervalos de 1 minuto sin solape | 6 × 1440 = 8640 filas |
| Máquina → mantenimiento | 0:N | Solo M05 (planificada) y M06 (imprevista) |

- **Identidad de evento**: `event_id` (identifica el mensaje; se repite si el mismo mensaje se recibe dos veces).
- **Clave semántica de la observación**: `sensor_id + timestamp_utc`. Nunca se deduplica solo por `machine_id`.
- Los motores no tienen presión: el catálogo es quien decide qué variables tiene cada equipo.

### Catálogo en PostgreSQL

Tablas `machines`, `sensors` (con `UNIQUE(machine_id, variable)`), `catalog_settings` (versión 1.0, periodo, ventanas de operación planificada, `idle_kw = 0.1`) y `runs` (registro de cargas con `run_id`, estado y error). El esquema se crea con `sql/001_schema.sql` al inicializar un volumen vacío; el simulador inserta el catálogo con `ON CONFLICT DO UPDATE` (idempotente).

### Conjuntos de máquinas por fuente (semilla 42)

| Conjunto | Resultado | Interpretación |
|---|---|---|
| C (catálogo) | M01–M06 | Referencia |
| T (telemetría) | M01–M06, **M999** | Incluye una máquina inexistente |
| P (producción) | M01–M06 | Completa |
| M (mantenimiento) | M05, M06 | Normal: no todas las máquinas tienen intervenciones |
| C ∩ T ∩ P | M01–M06 | Las 6 máquinas tienen telemetría y producción |
| **T − C (huérfanas)** | **M999** | Se rechaza en A1 (`invalid_machine_id`) y va a cuarentena con motivo; no desaparece en silencio en un join |
| P − C, M − C | ∅ | Sin huérfanas |
| C − T | ∅ | Ninguna máquina sin telemetría |

## Diccionario

| Fuente / tabla | Campo | Tipo | Unidad / zona | Obligatorio | Restricciones | Procedencia |
|---|---|---|---|---|---|---|
| Telemetría (JSONL) | event_id | texto | — | Sí | Estable si se reenvía | Simulador |
| | sensor_id | texto | — | Sí | Debe existir en `sensors` | Simulador |
| | machine_id | texto | — | Sí | Igual al del sensor en catálogo | Simulador |
| | timestamp_utc | fecha | UTC (Z) | Sí | Legible, con zona, en la ventana del catálogo, múltiplo de 60 s desde el inicio | Simulador |
| | variable | texto | — | Sí | Igual a la del sensor | Simulador |
| | value | número | según unidad | Sí | Numérico, finito, dentro de límites físicos | Simulador |
| | unit | texto | °C, mm/s, kW, bar | Sí | Igual a la del sensor | Simulador |
| | ingested_at_utc | fecha | UTC (Z) | Sí | Puede ser posterior a la observación | Simulador |
| Producción (CSV) | production_id | texto | — | Sí | Único | Simulador |
| | machine_id | texto | — | Sí | Existe en catálogo | Simulador |
| | start_utc / end_utc | fecha | UTC | Sí | Intervalo [inicio, fin), sin solapes por máquina | Simulador |
| | product_id | texto | — | Sí | | Simulador |
| | units_ok / units_rejected | entero | piezas | Sí | ≥ 0 | Simulador |
| Mantenimiento (CSV) | maintenance_id | texto | — | Sí | Único | Simulador |
| | machine_id | texto | — | Sí | Existe en catálogo | Simulador |
| | start_utc / end_utc | fecha | UTC | start sí; end opcional | Intervención abierta si no hay fin | Simulador |
| | planned | booleano | — | Sí | true/false | Simulador |
| | intervention_type | texto | — | Sí | Sin datos personales | Simulador |
| sensors (SQL) | operational_min / max | número | según unidad | Sí | Superarlo = anomalía válida (A3) | Catálogo |
| | physical_min / max | número | según unidad | Sí | Superarlo = dato imposible, rechazo (A1) | Catálogo |

### Límites del catálogo

| Variable | Unidad | Cadencia | Máx. operativo | Máx. físico |
|---|---|---|---|---|
| temperature | °C | 60 s | 80 | 200 |
| vibration | mm/s | 60 s | 5 | 100 |
| power | kW | 60 s | 10 | 100 |
| pressure | bar | 60 s | 9 | 50 |

## Contratos por resolver

- **Formatos y versión**: telemetría en JSON Lines, producción y mantenimiento en CSV, catálogo en PostgreSQL. Esquema 1.0; parámetros del generador en `manifest.json` con SHA256 por fichero (comprobado: misma semilla 42 → mismos hashes el 17/11 y el 26/11).
- **Duplicados y conflictos**: mismo `(sensor_id, timestamp_utc)` y mismos máquina, variable, unidad y valor → duplicado (no se cuenta dos veces). Mismo `(sensor_id, timestamp_utc)` con valor distinto → conflicto registrado; se conserva la primera observación aceptada.
- **Intervalos**: semiabiertos [inicio, fin); un mantenimiento sin fin está abierto. Cadencia esperada 60 s; tiempos en UTC.
- **Huérfanos**: M999 en telemetría se rechaza con motivo. Se controlan totales antes y después de cada join.
- **Inválidos frente a anomalías**: un valor fuera de límites físicos o con fecha/unidad/máquina incorrecta se rechaza; un valor fuera de límites operativos es una anomalía válida y se conserva.
- **Desconocido ≠ cero**: la ausencia de datos o de producción no se rellena con cero.
- **Publicación**: el panel solo lee ejecuciones completas (`current.json`); un fallo deja el último resultado válido.
- **Lotes tardíos**: `data/late/telemetry_002.jsonl` actualiza el periodo afectado sin duplicar.

### Registros problemáticos detectados en la telemetría

| Registro | Problema | Tratamiento | Escenario |
|---|---|---|---|
| f5d7… repetido | Copia exacta | Duplicado (A2) | S01 |
| conflict_001 | Mismo sensor e instante, valor 70 frente a 50,01 | Conflicto registrado (A2) | S08 |
| bad_date | Fecha ilegible | Rechazo (A1) | S07 |
| bad_unit | Unidad `unknown` | `invalid_unit` (A1) | S07 |
| bad_machine | `machine_id` M999 con sensor de M01 | `invalid_machine_id` (A1) | S07 |
| {broken json | JSON inválido | Rechazo del lector proporcionado | S07 |

## Indicadores

| Indicador | Unidad | Granularidad | Fórmula razonada | Datos necesarios | Cuándo no es evaluable | Prueba asociada |
|---|---|---|---|---|---|---|
| Cobertura por sensor | % | sensor × periodo | marcas temporales válidas distintas / marcas esperadas | Telemetría validada, cadencia | Sin ventana de monitorización | P05 |
| Duplicados, rechazos, conflictos | n y % | lote | categoría / recepciones del lote | Clasificación A1–A2 | — | P03 |
| Energía | kWh | máquina × hora | Σ potencia × Δt (h), Δt ≤ 1,5 cadencias | Potencia | Huecos > 1,5 cadencias quedan sin estimar | P07 |
| Intensidad energética | kWh/pieza | máquina × intervalo | kWh / units_ok | Energía + producción | 0 piezas o cobertura < 95 % | P08 |
| Paradas | min | máquina | unión de intervalos (planificadas / imprevistas / desconocidas) | Potencia, producción, mantenimiento | Sin datos → desconocida | P05 |
| Incidencias | n, min | máquina × regla | episodios de superación consecutiva | Telemetría + límites | — | P05 |
| Calidad de producción | % | máquina | rechazadas / (correctas + rechazadas) | Producción | Denominador 0 | P08 |
