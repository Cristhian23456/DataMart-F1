-- =====================================================================
-- 01_create_staging.sql
-- Capa STAGING: copia 1 a 1 de los 6 CSV de Kaggle (F1 1950-2024).
--
-- Todas las columnas son TEXT a propósito (patrón ELT): la carga nunca
-- falla por formatos raros y los tipos se convierten en el paso 04.
-- Script re-ejecutable: borra y vuelve a crear las tablas.
-- =====================================================================

-- Los scripts están en UTF-8: se fija la codificación para que los
-- acentos (Mecánico, Colisión, Sábado...) no dependan de la consola.
SET client_encoding = 'UTF8';

CREATE SCHEMA IF NOT EXISTS staging;

DROP TABLE IF EXISTS staging.circuits;
DROP TABLE IF EXISTS staging.races;
DROP TABLE IF EXISTS staging.drivers;
DROP TABLE IF EXISTS staging.constructors;
DROP TABLE IF EXISTS staging.status;
DROP TABLE IF EXISTS staging.results;

-- circuits.csv
CREATE TABLE staging.circuits (
    "circuitId"   TEXT,
    "circuitRef"  TEXT,
    name          TEXT,
    location      TEXT,
    country       TEXT,
    lat           TEXT,
    lng           TEXT,
    alt           TEXT,
    url           TEXT
);

-- races.csv
CREATE TABLE staging.races (
    "raceId"      TEXT,
    year          TEXT,
    round         TEXT,
    "circuitId"   TEXT,
    name          TEXT,
    date          TEXT,
    time          TEXT,
    url           TEXT,
    fp1_date      TEXT,
    fp1_time      TEXT,
    fp2_date      TEXT,
    fp2_time      TEXT,
    fp3_date      TEXT,
    fp3_time      TEXT,
    quali_date    TEXT,
    quali_time    TEXT,
    sprint_date   TEXT,
    sprint_time   TEXT
);

-- drivers.csv
CREATE TABLE staging.drivers (
    "driverId"    TEXT,
    "driverRef"   TEXT,
    number        TEXT,
    code          TEXT,
    forename      TEXT,
    surname       TEXT,
    dob           TEXT,
    nationality   TEXT,
    url           TEXT
);

-- constructors.csv
CREATE TABLE staging.constructors (
    "constructorId"  TEXT,
    "constructorRef" TEXT,
    name             TEXT,
    nationality      TEXT,
    url              TEXT
);

-- status.csv
CREATE TABLE staging.status (
    "statusId"    TEXT,
    status        TEXT
);

-- results.csv
CREATE TABLE staging.results (
    "resultId"        TEXT,
    "raceId"          TEXT,
    "driverId"        TEXT,
    "constructorId"   TEXT,
    number            TEXT,
    grid              TEXT,
    position          TEXT,
    "positionText"    TEXT,
    "positionOrder"   TEXT,
    points            TEXT,
    laps              TEXT,
    time              TEXT,
    milliseconds      TEXT,
    "fastestLap"      TEXT,
    rank              TEXT,
    "fastestLapTime"  TEXT,
    "fastestLapSpeed" TEXT,
    "statusId"        TEXT
);

-- Función auxiliar: limpia un valor de staging.
-- Convierte '' y '\N' (nulo de Kaggle) en NULL. Así el ETL funciona
-- igual aunque la carga se haya hecho con un importador que no
-- reconozca '\N' como nulo (DBeaver, editor de Supabase, etc.).
CREATE OR REPLACE FUNCTION staging.limpio(valor TEXT)
RETURNS TEXT
LANGUAGE sql
IMMUTABLE
AS $$
    SELECT NULLIF(NULLIF(btrim(valor), ''), '\N');
$$;
