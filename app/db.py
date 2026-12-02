"""Gestor de conexión del datamart con modo dual.

1. **Modo PostgreSQL**: si hay credenciales (en ``.env``, en variables de
   entorno o en ``st.secrets`` de Streamlit Cloud) se conecta a la base
   donde Stalinn ejecutó los scripts ``sql/01`` a ``sql/04``.
2. **Modo local CSV**: si no hay credenciales, lee los 6 CSV de Kaggle de
   ``data/raw/`` y reconstruye el mismo esquema estrella en memoria con
   DuckDB, replicando las reglas de ``sql/04_etl_poblar_datamart.sql``.

En ambos modos las consultas de ``queries.py`` se ejecutan sin cambios
sobre ``datamart.*``.

Variables reconocidas (cualquiera de las dos formas):
    DATABASE_URL=postgresql://usuario:clave@host:5432/postgres
o bien
    PGHOST, PGPORT, PGDATABASE, PGUSER, PGPASSWORD (y opcional PGSSLMODE)
"""

import os
import re
from pathlib import Path
from typing import Dict, Optional

import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
CARPETA_CSV = Path(os.getenv("F1_CSV_DIR", RAIZ / "data" / "raw"))
CSV_REQUERIDOS = ["circuits", "races", "drivers", "constructors", "status", "results"]

try:  # python-dotenv es opcional: si no está, se usan las variables del sistema
    from dotenv import load_dotenv

    load_dotenv(RAIZ / ".env")
except ImportError:  # pragma: no cover
    pass


# ---------------------------------------------------------------------------
# Detección de credenciales
# ---------------------------------------------------------------------------
def _leer_secrets() -> Dict[str, str]:
    """Lee st.secrets (Streamlit Cloud) sin fallar si no existe el archivo."""
    try:
        import streamlit as st

        datos = {}
        for clave, valor in st.secrets.items():
            if isinstance(valor, (str, int)):
                datos[clave.upper()] = str(valor)
            elif hasattr(valor, "items"):  # sección [postgres]: host, port, user...
                for sub, v in valor.items():
                    sub = sub.upper()
                    datos[sub if sub.startswith(("PG", "DATABASE_URL")) else "PG" + sub] = str(v)
        return datos
    except Exception:
        return {}


_CLAVES = ("DATABASE_URL", "PGHOST", "PGPORT", "PGDATABASE", "PGUSER", "PGPASSWORD", "PGSSLMODE")


def url_postgres() -> Optional[str]:
    """Devuelve la URL SQLAlchemy de PostgreSQL, o None si no hay credenciales."""
    fuente = _leer_secrets()
    fuente.update({k: os.environ[k] for k in _CLAVES if os.environ.get(k)})
    # En una sección [postgres] de secrets.toml se aceptan nombres cortos
    for corto, largo in (("PGPASS", "PGPASSWORD"), ("PGUSERNAME", "PGUSER"),
                         ("PGDBNAME", "PGDATABASE"), ("PGURL", "DATABASE_URL")):
        if corto in fuente and largo not in fuente:
            fuente[largo] = fuente[corto]

    url = fuente.get("DATABASE_URL")
    if not url and fuente.get("PGHOST"):
        host = fuente["PGHOST"]
        usuario = fuente.get("PGUSER") or "postgres"
        clave = fuente.get("PGPASSWORD") or ""
        puerto = fuente.get("PGPORT") or "5432"
        base = fuente.get("PGDATABASE") or "postgres"
        ssl = fuente.get("PGSSLMODE") or "require"
        from urllib.parse import quote_plus

        url = (
            f"postgresql://{quote_plus(usuario)}:{quote_plus(clave)}@{host}:{puerto}/{base}"
            f"?sslmode={ssl}"
        )
    if not url:
        return None

    # Normaliza el prefijo para SQLAlchemy + psycopg2
    url = re.sub(r"^postgres(ql)?(\+\w+)?://", "postgresql+psycopg2://", url)
    return url


# ---------------------------------------------------------------------------
# Motor de consultas
# ---------------------------------------------------------------------------
class Datamart:
    """Envuelve la conexión (PostgreSQL o DuckDB) con una API única."""

    def __init__(self) -> None:
        self.url = url_postgres()
        if self.url:
            from sqlalchemy import create_engine

            self.modo = "postgres"
            self.engine = create_engine(self.url, pool_pre_ping=True)
            self.descripcion = "PostgreSQL (" + _host_de(self.url) + ")"
        else:
            self.modo = "csv"
            self.con = _construir_duckdb(CARPETA_CSV)
            self.descripcion = f"CSV locales ({CARPETA_CSV.relative_to(RAIZ) if CARPETA_CSV.is_relative_to(RAIZ) else CARPETA_CSV}) + DuckDB en memoria"

    def consultar(self, sql: str, params: Optional[dict] = None) -> pd.DataFrame:
        params = params or {}
        if self.modo == "postgres":
            from sqlalchemy import text

            with self.engine.connect() as conn:
                return pd.read_sql_query(text(sql), conn, params=params)
        # DuckDB usa $nombre en lugar de :nombre
        sql_duck = re.sub(r"(?<!:):(\w+)", r"$\1", sql)
        usados = {k: v for k, v in params.items() if f"${k}" in sql_duck}
        return self.con.execute(sql_duck, usados).df()


def _host_de(url: str) -> str:
    m = re.search(r"@([^:/?]+)", url)
    return m.group(1) if m else "servidor"


class CSVNoEncontrados(FileNotFoundError):
    """Faltan CSV en data/raw y no hay credenciales de PostgreSQL."""


def csv_faltantes(carpeta: Path = CARPETA_CSV):
    return [n for n in CSV_REQUERIDOS if not (carpeta / f"{n}.csv").exists()]


# ---------------------------------------------------------------------------
# Modo local: reconstruye el esquema estrella con DuckDB
# (mismas reglas que sql/04_etl_poblar_datamart.sql)
# ---------------------------------------------------------------------------
_ETL_DUCKDB = r"""
CREATE SCHEMA datamart;

-- dim_tiempo -----------------------------------------------------------------
CREATE TABLE datamart.dim_tiempo AS
SELECT
    CAST(strftime(fecha, '%Y%m%d') AS INTEGER)              AS tiempo_key,
    fecha,
    CAST(year(fecha) AS SMALLINT)                           AS anio,
    CAST(year(fecha) // 10 * 10 AS SMALLINT)                AS decada,
    CAST(quarter(fecha) AS SMALLINT)                        AS trimestre,
    CAST(month(fecha) AS SMALLINT)                          AS mes,
    (['Enero','Febrero','Marzo','Abril','Mayo','Junio','Julio','Agosto',
      'Septiembre','Octubre','Noviembre','Diciembre'])[month(fecha)] AS nombre_mes,
    CAST(day(fecha) AS SMALLINT)                            AS dia,
    CAST(isodow(fecha) AS SMALLINT)                         AS dia_semana,
    (['Lunes','Martes','Miércoles','Jueves','Viernes','Sábado','Domingo'])[isodow(fecha)] AS nombre_dia
FROM (SELECT DISTINCT CAST(limpio(date) AS DATE) AS fecha
      FROM st_races WHERE limpio(date) IS NOT NULL);

-- dim_carrera ----------------------------------------------------------------
CREATE TABLE datamart.dim_carrera AS
SELECT
    CAST(row_number() OVER (ORDER BY CAST(limpio(r.raceId) AS INTEGER)) AS INTEGER) AS carrera_key,
    CAST(limpio(r.raceId) AS INTEGER)       AS race_id,
    CAST(limpio(r.year) AS SMALLINT)        AS temporada,
    CAST(limpio(r.round) AS SMALLINT)       AS ronda,
    limpio(r.name)                          AS nombre_gp,
    CAST(limpio(r.date) AS DATE)            AS fecha_carrera,
    CAST(limpio(c.circuitId) AS INTEGER)    AS circuit_id,
    limpio(c.circuitRef)                    AS circuito_ref,
    limpio(c.name)                          AS nombre_circuito,
    limpio(c.location)                      AS ciudad,
    limpio(c.country)                       AS pais,
    CAST(limpio(c.lat) AS DECIMAL(9,6))     AS latitud,
    CAST(limpio(c.lng) AS DECIMAL(9,6))     AS longitud,
    CAST(ROUND(CAST(limpio(c.alt) AS DOUBLE)) AS INTEGER) AS altitud_m
FROM st_races r
JOIN st_circuits c ON limpio(c.circuitId) = limpio(r.circuitId);

-- dim_piloto -----------------------------------------------------------------
CREATE TABLE datamart.dim_piloto AS
SELECT
    CAST(row_number() OVER (ORDER BY CAST(limpio(driverId) AS INTEGER)) AS INTEGER) AS piloto_key,
    CAST(limpio(driverId) AS INTEGER)       AS driver_id,
    limpio(driverRef)                       AS piloto_ref,
    limpio(code)                            AS codigo,
    CAST(limpio(number) AS SMALLINT)        AS numero_permanente,
    limpio(forename)                        AS nombre,
    limpio(surname)                         AS apellido,
    limpio(forename) || ' ' || limpio(surname) AS nombre_completo,
    CAST(limpio(dob) AS DATE)               AS fecha_nacimiento,
    limpio(nationality)                     AS nacionalidad
FROM st_drivers;

-- dim_escuderia --------------------------------------------------------------
CREATE TABLE datamart.dim_escuderia AS
SELECT
    CAST(row_number() OVER (ORDER BY CAST(limpio(constructorId) AS INTEGER)) AS INTEGER) AS escuderia_key,
    CAST(limpio(constructorId) AS INTEGER)  AS constructor_id,
    limpio(constructorRef)                  AS escuderia_ref,
    replace(limpio(name), '&amp;', '&')     AS nombre_escuderia,
    limpio(nationality)                     AS nacionalidad
FROM st_constructors;

-- dim_estado_carrera ---------------------------------------------------------
CREATE TABLE datamart.dim_estado_carrera AS
SELECT
    CAST(row_number() OVER (ORDER BY status_id) AS INTEGER) AS estado_key,
    status_id,
    estado,
    CASE
        WHEN estado = 'Finished' OR regexp_full_match(estado, '\+[0-9]+ Laps?')
            THEN 'Terminado'
        WHEN regexp_matches(lower(estado), 'accident|collision|spun off|crash')
          OR estado IN ('Damage', 'Debris')
            THEN 'Accidente / Colisión'
        WHEN estado IN ('Disqualified', 'Excluded', 'Did not qualify',
                        'Did not prequalify', 'Not classified', 'Withdrew',
                        'Did not start', '107% Rule', 'Retired', 'Illness',
                        'Injured', 'Injury', 'Eye injury', 'Driver unwell',
                        'Physical', 'Safety', 'Safety concerns', 'Underweight',
                        'Not restarted')
            THEN 'Descalificado / Otro'
        ELSE 'Fallo Mecánico'
    END AS categoria
FROM (SELECT CAST(limpio(statusId) AS INTEGER) AS status_id, limpio(status) AS estado
      FROM st_status);

-- fact_resultados_carrera ----------------------------------------------------
CREATE TABLE datamart.fact_resultados_carrera AS
WITH r AS (
    SELECT
        CAST(limpio(resultId) AS INTEGER)        AS result_id,
        CAST(limpio(raceId) AS INTEGER)          AS race_id,
        CAST(limpio(driverId) AS INTEGER)        AS driver_id,
        CAST(limpio(constructorId) AS INTEGER)   AS constructor_id,
        CAST(limpio(statusId) AS INTEGER)        AS status_id,
        CAST(limpio(points) AS DECIMAL(5,2))     AS puntos,
        CAST(limpio(laps) AS SMALLINT)           AS vueltas,
        CAST(limpio(grid) AS SMALLINT)           AS parrilla,
        CAST(limpio(position) AS SMALLINT)       AS posicion,
        CAST(limpio(positionOrder) AS SMALLINT)  AS posicion_orden,
        CAST(limpio(milliseconds) AS BIGINT)     AS tiempo_ms,
        CAST(limpio(fastestLap) AS SMALLINT)     AS vuelta_rapida,
        CAST(limpio(rank) AS SMALLINT)           AS ranking_vr,
        limpio(fastestLapTime)                   AS tiempo_vr_txt,
        CAST(limpio(fastestLapSpeed) AS DECIMAL(7,3)) AS velocidad_vr
    FROM st_results
)
SELECT
    r.result_id,
    t.tiempo_key,
    dc.carrera_key,
    dp.piloto_key,
    de.escuderia_key,
    ds.estado_key,
    COALESCE(r.puntos, 0)                       AS puntos,
    COALESCE(r.vueltas, 0)                      AS vueltas_completadas,
    r.parrilla                                  AS posicion_parrilla,
    r.posicion                                  AS posicion_final,
    r.posicion_orden,
    r.tiempo_ms                                 AS tiempo_carrera_ms,
    r.vuelta_rapida                             AS vuelta_rapida_numero,
    r.ranking_vr                                AS ranking_vuelta_rapida,
    CAST(CASE
        WHEN regexp_full_match(r.tiempo_vr_txt, '[0-9]+:[0-9]+(\.[0-9]+)?')
            THEN CAST(split_part(r.tiempo_vr_txt, ':', 1) AS DECIMAL(8,3)) * 60
               + CAST(split_part(r.tiempo_vr_txt, ':', 2) AS DECIMAL(8,3))
        WHEN regexp_full_match(r.tiempo_vr_txt, '[0-9]+(\.[0-9]+)?')
            THEN CAST(r.tiempo_vr_txt AS DECIMAL(8,3))
    END AS DECIMAL(8,3))                        AS tiempo_vuelta_rapida_seg,
    r.velocidad_vr                              AS velocidad_vuelta_rapida_kmh,
    CAST(CASE WHEN r.posicion = 1             THEN 1 ELSE 0 END AS SMALLINT) AS es_victoria,
    CAST(CASE WHEN r.posicion BETWEEN 1 AND 3 THEN 1 ELSE 0 END AS SMALLINT) AS es_podio,
    CAST(CASE WHEN r.parrilla = 1             THEN 1 ELSE 0 END AS SMALLINT) AS es_pole,
    CAST(CASE WHEN ds.categoria = 'Terminado' THEN 1 ELSE 0 END AS SMALLINT) AS termino_carrera
FROM r
JOIN datamart.dim_carrera        dc ON dc.race_id        = r.race_id
JOIN datamart.dim_tiempo         t  ON t.fecha           = dc.fecha_carrera
JOIN datamart.dim_piloto         dp ON dp.driver_id      = r.driver_id
JOIN datamart.dim_escuderia      de ON de.constructor_id = r.constructor_id
JOIN datamart.dim_estado_carrera ds ON ds.status_id      = r.status_id;
"""


def _construir_duckdb(carpeta: Path):
    import duckdb

    faltan = csv_faltantes(carpeta)
    if faltan:
        raise CSVNoEncontrados(
            "No hay credenciales de PostgreSQL y faltan estos CSV en "
            f"{carpeta}: " + ", ".join(f"{n}.csv" for n in faltan)
        )

    con = duckdb.connect(database=":memory:")
    # Equivalente a staging.limpio(): '' y '\N' -> NULL
    con.execute(
        r"CREATE MACRO limpio(v) AS NULLIF(NULLIF(trim(v), ''), '\N')"
    )
    for nombre in CSV_REQUERIDOS:
        ruta = str(carpeta / f"{nombre}.csv").replace("'", "''")
        # Capa staging: todo como texto, igual que sql/01 + sql/03
        con.execute(
            f"CREATE TABLE st_{nombre} AS SELECT * FROM read_csv('{ruta}', "
            "header = true, all_varchar = true, quote = '\"', escape = '\"', "
            "nullstr = '\\N', encoding = 'utf-8')"
        )
    con.execute(_ETL_DUCKDB)
    for nombre in CSV_REQUERIDOS:
        con.execute(f"DROP TABLE st_{nombre}")
    return con
