# IndustrialData · Trabajo integrador individual (SBD · UT1 · RA1)

**Alumno:** Guillermo Cruz Garay ([@gcruzg2601edu](https://github.com/gcruzg2601edu)) · **Entrega:** etiqueta `v1.0` · **Informe:** [`reports/informe.md`](reports/informe.md) · **Notebook:** [`notebooks/01_evidencias_guiadas.ipynb`](notebooks/01_evidencias_guiadas.ipynb) · **Vídeo:** [OneDrive](https://educantabria-my.sharepoint.com/:v:/r/personal/gcruzg2601_educantabria_es/Documents/Grabaciones/Grabacio%CC%81n%20de%20pantalla%202026-11-30%20a%20las%2020.35.39.mov?d=w540cbfa7bc67435da5209d84a730b49e&csf=1&web=1&nav=eyJyZWZlcnJhbEluZm8iOnsicmVmZXJyYWxBcHAiOiJPbmVEcml2ZUZvckJ1c2luZXNzIiwicmVmZXJyYWxBcHBQbGF0Zm9ybSI6IldlYiIsInJlZmVycmFsTW9kZSI6InZpZXciLCJyZWZlcnJhbFZpZXciOiJNeUZpbGVzTGlua0NvcHkifX0&e=rgxNDX)

En este proyecto he montado con Docker una plataforma de datos para una fábrica inventada con 6 máquinas. Los datos llegan de 4 sitios distintos (sensores en JSON, producción y mantenimiento en CSV y el catálogo de máquinas en PostgreSQL) y vienen sucios a propósito: líneas repetidas, fechas rotas, una máquina que no existe, valores que se contradicen y un sensor que deja de mandar datos. Mi trabajo ha sido limpiar esos datos, detectar las incidencias de las máquinas, calcular la energía que gasta cada una por pieza y comprobar que todo cuadra. Los datos son sintéticos y los límites son de práctica, no de máquinas reales.

## Qué he hecho yo

El profesor nos dio casi todo montado (Docker, el simulador, la base de datos, la lectura de ficheros, el panel…) con 7 funciones vacías. Esas funciones y lo que hay alrededor es mi parte:

| Qué | Dónde | Para qué sirve |
|---|---|---|
| A1 `normalizar` | `src/industrialdata/alumno.py` | Mira si cada fila es válida (máquina, unidad, fecha, rango físico…) y si no, la rechaza con el motivo |
| A2 `clasificar` | `src/industrialdata/alumno.py` | Decide si una fila es nueva, repetida o si contradice a otra; me quedo siempre con la primera |
| A3 `superaciones` | `src/industrialdata/alumno.py` | Marca cuándo un valor pasa del límite (más de 80 °C, más de 5 mm/s) |
| A4 `estados` | `src/industrialdata/alumno.py` | Si la máquina no fabrica: ¿gasta energía, está en parada planificada o imprevista? Si no sé la producción, no afirmo nada |
| A5 `energia` | `src/industrialdata/alumno.py` | Pasa de kW a kWh sin inventarme los huecos |
| A6 `intensidad` | `src/industrialdata/alumno.py` | kWh por pieza buena, o "no evaluable" si faltan datos (nunca un 0 inventado) |
| A7 | `src/industrialdata/experimentos.py` | La misma cuenta en pandas y en Spark para compararlos |
| Mis pruebas | `tests/test_propias.py` | 16 casos extra de A1, A2 y A5; cada uno dice qué fallo pillaría |
| Modelo de datos | `docs/modelo_y_contrato.md`, `scripts/b1_conjuntos.py` | Claves, relaciones entre tablas y la máquina "huérfana" M999 |
| Evidencias | `reports/evidencias/`, `notebooks/`, `reports/informe.md` | Las salidas reales de las pruebas y experimentos y lo que significan |

## Qué ha salido

- **Todo cuadra:** de 31 697 líneas, 31 691 son buenas, 1 está repetida y 5 se rechazan, cada una con su motivo y su línea del fichero.
- **6 incidencias**, una por cada problema que metió el simulador, y coinciden con las esperadas sin que mi código mire las soluciones.
- **Cargar dos veces lo mismo no duplica nada**, el lote que llega tarde entra sin duplicar, y si apago y enciendo Docker los datos siguen ahí.
- **52 pruebas automáticas en verde** (4 de infraestructura, 32 de funciones y 16 del recorrido completo).
- **Experimentos:** buscar duplicados con una lista es 757 veces más lento que con un conjunto (con 11 000 elementos); Parquet ocupa 6 veces menos que CSV; con 1 millón de filas mi Mac aguanta (112 s y 2,28 GB de RAM); Spark da lo mismo que pandas pero con estos datos es más lento.

| Incidencias | Energía por hora | Rechazos con su línea |
|---|---|---|
| ![Incidencias](docs/capturas/01_incidencias.png) | ![Energía](docs/capturas/03_energia.png) | ![Rechazos](docs/capturas/06_rechazos_trazables.png) |

Más capturas en [`docs/capturas/`](docs/capturas/).

## Cómo ponerlo en marcha

```bash
git clone https://github.com/gcruzg2601edu/industrialdata-guiado.git
cd industrialdata-guiado
cp .env.example .env
docker compose build pipeline
docker compose up -d --wait db dashboard
docker compose run --rm pipeline python -m pytest -q -m infra       # 4 passed
docker compose run --rm simulator                                     # genera los datos (semilla 42)
docker compose run --rm pipeline                                      # status success
docker compose run --rm pipeline python -m pytest -q -m "alumno or integracion"
# Panel: http://localhost:8503
```

Los experimentos están en [`docs/EXPERIMENTOS.md`](docs/EXPERIMENTOS.md) y sus resultados en `reports/evidencias/`.

## Lo que he aprendido

- Al principio no tenía claro dónde se guardaba cada cosa. Ahora sé que los ficheros están en la carpeta `data/` de mi Mac, el catálogo en un volumen de Docker (por eso no se pierde al apagar) y que los 2 GB del millón de filas eran RAM, no disco.
- Entendí para qué sirven los tests: no es solo que "funcione", es poder demostrarlo cada vez que cambio algo.
- Me sorprendió el caso de M03: si solo miras cuántos datos llegan, parece que la máquina se paró, pero la potencia y las piezas eran normales. Era un sensor que no mandaba datos. Un dato que falta no es un cero.
- También que Spark no siempre es más rápido: con pocos datos pierde contra pandas porque tarda en arrancar.
- Organizar el trabajo con issues y un tablero me ayudó a no perderme, aunque me retrasé respecto al plan y tuve que apretar al final.

## Limitaciones

Solo hay un día simulado y sin turnos; los límites no los ha validado nadie de mantenimiento; todo se procesa en memoria (con 1 millón de filas ya uso 2,28 GB de los 3,73 GB de Docker); y los tiempos los he medido en mi ordenador sin vaciar la caché. Más detalle en el informe.

## Ayudas

He utilizado **Claude (Anthropic)** para ayudar con los errores encontrados.

# Guía original de la plantilla

## 1. Qué recibes y qué completas

![Arquitectura guiada: azul proporcionado, naranja trabajo del alumno](docs/diagramas/arquitectura.svg)

| Proporcionado y utilizable | Tu aportación individual |
|---|---|
| Docker, PostgreSQL y persistencia | Explicar servicios y justificar decisiones |
| Simulador reproducible y catálogo SQL | Explorar fuentes y parámetros; verificar los casos |
| Lectura JSON/CSV/SQL, trazabilidad y publicación atómica | A1 validación y normalización; A2 duplicados y conflictos |
| Integración temporal de producción/mantenimiento y agrupador de episodios | A3 umbrales; A4 reglas de consumo y paradas; explicar relaciones |
| Estructura de indicadores y panel completo | A5 integración de energía; A6 intensidad evaluable |
| Infraestructura de experimentos y pruebas | A7 agregación equivalente pandas/Spark; añadir pruebas y analizar mediciones |

El código proporcionado NO acredita que lo hayas escrito. Identifica tu contribución en el informe. El generador incluye los escenarios conocidos para probar: el detector no debe leer `escenarios_esperados.json`.

```mermaid
flowchart LR
  G["PROPORCIONADO: simulador"] --> R["Raw: originales"]
  R --> IO["PROPORCIONADO: lectura y trazabilidad"]
  DB[("PROPORCIONADO: catálogo SQL")] --> IO
  IO --> A["ALUMNO: A1 validar + A2 duplicados"]
  A --> Q["Rechazos con motivo"]
  A --> S["Silver: datos preparados"]
  S --> B["ALUMNO: A3-A6 reglas y energía"]
  B --> P["PROPORCIONADO: publicar Gold y conservar último resultado válido"]
  P --> UI["PROPORCIONADO: panel de tres vistas"]
  S --> E["ALUMNO: A7 pandas/Spark e interpretación"]
  classDef dado fill:#e8f2ff,stroke:#175b87,color:#17354d;
  classDef alumno fill:#fff0d4,stroke:#a4650b,color:#49310c;
  class G,IO,DB,P,UI dado;
  class A,B,E alumno;
```

## 2. Crear TU repositorio

1. Inicia sesión en GitHub y abre [Use this template → Create a new repository](https://github.com/iesataulfoargentasor/industrialdata-ut1-guiado/generate).
2. En **Owner**, selecciona **TU usuario**, no `iesataulfoargentasor`. Nombre sugerido: `industrialdata-guiado`.
3. El resultado será `github.com/TU_USUARIO/industrialdata-guiado`. El profesor proporciona la plantilla; tu copia pertenece a tu cuenta.
4. Puedes hacerlo privado invitando al profesor, o público para tu portfolio. Es individual.
5. Copia la URL de **Code → HTTPS** de TU repositorio y clónala:

```console
git clone https://github.com/TU_USUARIO/industrialdata-guiado.git
cd industrialdata-guiado
```

Sustituye `TU_USUARIO` por tu usuario real. No necesitas `git init` ni cambiar `origin`. La copia no recibe automáticamente futuras actualizaciones de la plantilla. Pages lo publica el profesor; no necesitas activarlo en tu repositorio.

## 3. Arrancar y generar los datos

Necesitas Git, Docker Desktop con motor Linux y conexión para la primera construcción. No necesitas instalar Python o PostgreSQL en Windows. Ejecuta todo desde la carpeta de este README.

En PowerShell, una vez por clon nuevo:

```powershell
Copy-Item .env.example .env
```

En Linux/macOS usa `cp .env.example .env`. Si `.env` ya existe, revísalo sin sobrescribirlo. El puerto por defecto es **8503**, separado de las otras versiones. Cambia `DASHBOARD_PORT` si está ocupado. La contraseña de ejemplo es solo para el entorno local.

```console
docker compose config --quiet
docker compose build pipeline
docker compose up -d --wait db dashboard
docker compose run --rm pipeline python scripts/check_infra.py
docker compose run --rm pipeline python -m pytest -q -m infra
docker compose run --rm simulator
```

Ahora hay seis máquinas, catálogo PostgreSQL y archivos reales en `data/raw/`, generados de forma sintética. El generador predeterminado cubre 24 horas; la llegada tardía está en `data/late/`. Abre [el panel local](http://localhost:8503): todavía no hay resultados publicados. Esto es correcto.

**Resultado inicial esperado:** 4 pruebas de infraestructura pasan. Las pruebas del alumno y del recorrido completo **fallan con `NotImplementedError`** hasta completar las actividades; no son una solución validada ni debes convertirlas en `skip`.

## 4. Completar el procesamiento

Edita `src/industrialdata/alumno.py` siguiendo [A1–A6](docs/GUIA.md). Los archivos están montados dentro de Docker: una ejecución nueva utiliza tus cambios sin reconstruir la imagen. Empieza por los casos pequeños:

```console
docker compose run --rm pipeline python -m pytest tests/test_alumno.py -q -k A1
docker compose run --rm pipeline python -m pytest tests/test_alumno.py -q -k A2
```

Continúa con A3–A6. Para A7 editarás `src/industrialdata/experimentos.py`. Cuando A1–A6 estén listas:

```console
docker compose run --rm pipeline
docker compose run --rm pipeline python -m pytest -q -m integracion
```

Al principio el pipeline termina con código 2 y explica la primera actividad pendiente. No publica resultados ficticios. Cuando lo completes, el panel mostrará tus incidencias, producción, energía y calidad. Recarga la página para leer la última publicación.

El panel recibe un contrato fijo: `current.json` apunta a `snapshots/<run_id>/`, con `silver/telemetry.parquet`, `gold/episodes.parquet`, `gold/metrics.parquet`, `gold/quality.parquet` e informes. La escritura, Avro y el cambio atómico del puntero están proporcionados en `run.py`; evita romper ese contrato.

## 5. Repetición, llegada tardía y persistencia

Repite `docker compose run --rm pipeline`: no debe añadir observaciones ya aceptadas. Después incorpora el lote tardío y vuelve a ejecutar:

```console
docker compose run --rm pipeline python -c "import shutil; shutil.copyfile('/data/late/telemetry_002.jsonl','/data/raw/telemetry_002.jsonl')"
docker compose run --rm pipeline
docker compose run --rm pipeline python scripts/persistence.py before
docker compose down
docker compose up -d --wait db dashboard
docker compose run --rm pipeline python scripts/persistence.py after
```

Esto prueba recreación de contenedores, **no reinicio del motor Docker**. Para comprobar el reinicio de Docker Desktop, toma una captura `before`, reinícialo y espera al motor, levanta servicios y ejecuta `after` sin regenerar datos. Documenta qué hiciste. Nunca uses `down -v` si quieres conservar PostgreSQL.

Los archivos viven en `data/` y SQL en el volumen `industrialdata-guiado_pgdata`. SQL se inicializa al crear un volumen vacío; editar el SQL no migra una base existente. Las otras versiones usan nombres de proyecto distintos. No ejecutes dos copias de esta versión a la vez en un mismo ordenador sin personalizar también proyecto, imagen y puerto.

## 6. Experimentos de UT1

Sigue [la guía de experimentos](docs/EXPERIMENTOS.md) para estudiar complejidad, formatos, 100.000 y un millón de observaciones y comparación pandas/Spark. Los scripts gestionan repetición y medición; tú completas A7, compruebas equivalencia e interpretas resultados. No hay tiempos de referencia inventados.

## 7. Entrega individual

Repositorio personal, commit/etiqueta, README adaptado, notebook ejecutado, informe y vídeo según el enunciado. Declara los módulos proporcionados y enlaza tus cambios. Usa issues, ramas y revisiones propias siguiendo [CONTRIBUTING.md](CONTRIBUTING.md). No subas `.env`, históricos ni resultados privados del profesor.

Dedicación orientativa: **12–14 horas para las actividades principales**. Los experimentos se integran en las sesiones de UT1. El profesor concretará el calendario y las fechas en Moodle.

## 8. Mapa de archivos

```text
src/industrialdata/alumno.py        A1–A6: completar
src/industrialdata/experimentos.py  A7: completar
src/industrialdata/generate.py      Simulador proporcionado
src/industrialdata/ingest.py        Lectura y llamadas a tus funciones
src/industrialdata/analyze.py       Integración temporal y llamadas a tus reglas
src/industrialdata/run.py           Orquestación y publicación proporcionadas
dashboard/app.py                    Panel proporcionado
tests/                             Casos públicos; añade tus propios casos
scripts/                           Herramientas de medición proporcionadas
notebooks/                         Cuaderno guiado de evidencias
docs/                              Enunciado, guía y evidencias
```

Si cambia una dependencia, reconstruye con `docker compose build pipeline` y recrea el panel. Si el generador avisa de datos diferentes, utiliza un nuevo `DATA_ROOT` para el experimento; no borres originales para ocultar el problema.
