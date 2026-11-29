"""A7: completar la misma agregación en ambos motores. Leer docs/EXPERIMENTOS.md."""
import pandas as pd


def pandas_agregar(df):
    """Solo power; agrupar por machine_id y hora UTC.
    Devolver DataFrame: machine_id, hour (YYYY-MM-DD HH:00:00), mean_power, n.
    n cuenta observaciones. Ordenar machine_id/hour y reiniciar índice.
    """
    # 1. Nos quedamos solo con las observaciones de potencia.
    potencia = df[df['variable'] == 'power'].copy()

    # 2. Pasamos la fecha a datetime UTC y la truncamos a la hora.
    instante = pd.to_datetime(potencia['timestamp_utc'], utc=True)
    potencia['hour'] = instante.dt.floor('h').dt.strftime('%Y-%m-%d %H:00:00')

    # 3. Agrupamos por máquina y hora: media de las muestras y número de muestras.
    #    Ojo: es la media de las muestras, no una energía.
    resultado = (potencia.groupby(['machine_id', 'hour'])['value']
                 .agg(mean_power='mean', n='count')
                 .reset_index())

    # 4. Orden estable y sin el índice antiguo.
    return resultado.sort_values(['machine_id', 'hour']).reset_index(drop=True)


def spark_agregar(df):
    """Mismo contrato que pandas_agregar. Recibe Spark DataFrame, devuelve pandas.
    Usar operaciones Spark antes de recoger la agregación con toPandas().
    """
    from pyspark.sql import functions as F

    # 1. Filtrar potencia.
    potencia = df.filter(F.col('variable') == 'power')

    # 2. Truncar a la hora en UTC (la sesión Spark está configurada en UTC).
    hora = F.date_format(F.date_trunc('hour', F.to_timestamp('timestamp_utc')),
                         'yyyy-MM-dd HH:00:00')
    potencia = potencia.withColumn('hour', hora)

    # 3. Misma agregación que en pandas, ejecutada por Spark.
    resultado = (potencia.groupBy('machine_id', 'hour')
                 .agg(F.avg('value').alias('mean_power'),
                      F.count('value').alias('n'))
                 .orderBy('machine_id', 'hour'))

    # 4. Solo ahora traemos el resultado (pequeño) a pandas.
    return resultado.toPandas().reset_index(drop=True)
