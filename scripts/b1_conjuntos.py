"""B1 · Conjuntos de máquinas por fuente (criterios a y d).
Ejecutar: docker compose run --rm pipeline python scripts/b1_conjuntos.py
"""
import json
from pathlib import Path
import pandas as pd

DATA = Path("/data")

# --- 1. Leer las fuentes ---------------------------------------------
# Telemetría: JSON Lines. Leemos línea a línea para no perder las rotas.
filas = []
rotas = 0
with open(DATA / "raw/telemetry_001.jsonl", encoding="utf-8") as f:
    for linea in f:
        try:
            filas.append(json.loads(linea))
        except json.JSONDecodeError:
            rotas += 1
tele = pd.DataFrame(filas)

prod = pd.read_csv(DATA / "raw/production.csv")
mant = pd.read_csv(DATA / "raw/maintenance.csv")
catalogo = json.loads((DATA / "catalog.json").read_text(encoding="utf-8"))
sensores = pd.DataFrame(catalogo["sensors"])

print(f"Telemetría: {len(tele)} filas leídas + {rotas} línea(s) JSON rota(s)")
print(f"Producción: {len(prod)} filas · Mantenimiento: {len(mant)} filas")
print(f"Catálogo: {len(catalogo['machines'])} máquinas · {len(sensores)} sensores\n")

# --- 2. Conjuntos de máquinas por fuente --------------------------------
C = {m["machine_id"] for m in catalogo["machines"]}   # catálogo
T = set(tele["machine_id"])                            # telemetría
P = set(prod["machine_id"])                            # producción
M = set(mant["machine_id"])                            # mantenimiento

for nombre, s in [("Catálogo C", C), ("Telemetría T", T),
                  ("Producción P", P), ("Mantenimiento M", M)]:
    print(f"{nombre:16} = {sorted(s)}")

# --- 3. Intersecciones y diferencias ---------------------------------
print("\nC ∩ T ∩ P        =", sorted(C & T & P))
print("T − C (huérfanas) =", sorted(T - C), "← máquinas en telemetría que no existen en el catálogo")
print("P − C             =", sorted(P - C))
print("M − C             =", sorted(M - C))
print("C − T             =", sorted(C - T), "← máquinas sin telemetría")
print("C − M             =", sorted(C - M), "← máquinas sin mantenimiento (normal)")

# --- 4. Relación máquina–sensor -------------------------------------
# sensor -> máquina: ¿cada sensor tiene una sola máquina? (función)
por_sensor = sensores.groupby("sensor_id")["machine_id"].nunique()
# máquina -> sensor: ¿cada máquina tiene un solo sensor?
por_maquina = sensores.groupby("machine_id")["sensor_id"].nunique()

print("\nSensores por máquina:", por_maquina.to_dict())
print("sensor → máquina es función:", bool((por_sensor == 1).all()))
print("máquina → sensor es función:", bool((por_maquina == 1).all()),
      "(no: una máquina tiene varios sensores, relación 1:N)")

# --- 5. Clave semántica de la telemetría -----------------------------
clave = ["sensor_id", "timestamp_utc"]
repetidas = tele[tele.duplicated(clave, keep=False)]
print(f"\nFilas que comparten (sensor_id, timestamp_utc): {len(repetidas)}")
print(repetidas[["event_id", "sensor_id", "machine_id", "timestamp_utc", "value", "unit"]].to_string(index=False))
