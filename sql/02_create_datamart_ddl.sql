-- =====================================================================
-- 02_create_datamart_ddl.sql
-- Capa DATAMART: Esquema Estrella.
--
--   Grano de la tabla de hechos: 1 fila = 1 piloto en 1 carrera
--   (una fila de results.csv).
--
--   Dimensiones: dim_tiempo, dim_carrera (carrera + circuito
--   desnormalizado), dim_piloto, dim_escuderia, dim_estado_carrera.
--
-- Script re-ejecutable: borra y vuelve a crear las tablas.
-- =====================================================================

-- Los scripts están en UTF-8: se fija la codificación para que los
-- acentos (Mecánico, Colisión, Sábado...) no dependan de la consola.
SET client_encoding = 'UTF8';

CREATE SCHEMA IF NOT EXISTS datamart;

DROP TABLE IF EXISTS datamart.fact_resultados_carrera;
DROP TABLE IF EXISTS datamart.dim_tiempo;
DROP TABLE IF EXISTS datamart.dim_carrera;
DROP TABLE IF EXISTS datamart.dim_piloto;
DROP TABLE IF EXISTS datamart.dim_escuderia;
DROP TABLE IF EXISTS datamart.dim_estado_carrera;

-- ---------------------------------------------------------------------
-- DIMENSIÓN TIEMPO (una fila por fecha de carrera)
-- Clave inteligente AAAAMMDD, p. ej. 20240302.
-- ---------------------------------------------------------------------
CREATE TABLE datamart.dim_tiempo (
    tiempo_key      INTEGER      PRIMARY KEY,
    fecha           DATE         NOT NULL UNIQUE,
    anio            SMALLINT     NOT NULL,
    decada          SMALLINT     NOT NULL,   -- 1950, 1960, ...
    trimestre       SMALLINT     NOT NULL,
    mes             SMALLINT     NOT NULL,
    nombre_mes      VARCHAR(12)  NOT NULL,
    dia             SMALLINT     NOT NULL,
    dia_semana      SMALLINT     NOT NULL,   -- 1 = lunes ... 7 = domingo
    nombre_dia      VARCHAR(10)  NOT NULL
);

-- ---------------------------------------------------------------------
-- DIMENSIÓN CARRERA (races + circuits desnormalizados)
-- ---------------------------------------------------------------------
CREATE TABLE datamart.dim_carrera (
    carrera_key       SERIAL        PRIMARY KEY,
    race_id           INTEGER       NOT NULL UNIQUE,  -- clave natural
    temporada         SMALLINT      NOT NULL,
    ronda             SMALLINT      NOT NULL,
    nombre_gp         VARCHAR(100)  NOT NULL,
    fecha_carrera     DATE          NOT NULL,
    circuit_id        INTEGER       NOT NULL,
    circuito_ref      VARCHAR(50),
    nombre_circuito   VARCHAR(100)  NOT NULL,
    ciudad            VARCHAR(100),
    pais              VARCHAR(100),
    latitud           NUMERIC(9,6),
    longitud          NUMERIC(9,6),
    altitud_m         INTEGER
);

-- ---------------------------------------------------------------------
-- DIMENSIÓN PILOTO
-- ---------------------------------------------------------------------
CREATE TABLE datamart.dim_piloto (
    piloto_key        SERIAL        PRIMARY KEY,
    driver_id         INTEGER       NOT NULL UNIQUE,  -- clave natural
    piloto_ref        VARCHAR(50),
    codigo            VARCHAR(3),                    -- HAM, VER, ...
    numero_permanente SMALLINT,
    nombre            VARCHAR(60)   NOT NULL,
    apellido          VARCHAR(60)   NOT NULL,
    nombre_completo   VARCHAR(125)  NOT NULL,
    fecha_nacimiento  DATE,
    nacionalidad      VARCHAR(50)
);

-- ---------------------------------------------------------------------
-- DIMENSIÓN ESCUDERÍA
-- ---------------------------------------------------------------------
CREATE TABLE datamart.dim_escuderia (
    escuderia_key     SERIAL        PRIMARY KEY,
    constructor_id    INTEGER       NOT NULL UNIQUE,  -- clave natural
    escuderia_ref     VARCHAR(50),
    nombre_escuderia  VARCHAR(100)  NOT NULL,
    nacionalidad      VARCHAR(50)
);

-- ---------------------------------------------------------------------
-- DIMENSIÓN ESTADO DE CARRERA
-- categoria: 'Terminado' | 'Fallo Mecánico' | 'Accidente / Colisión'
--            | 'Descalificado / Otro'
-- ---------------------------------------------------------------------
CREATE TABLE datamart.dim_estado_carrera (
    estado_key        SERIAL        PRIMARY KEY,
    status_id         INTEGER       NOT NULL UNIQUE,  -- clave natural
    estado            VARCHAR(60)   NOT NULL,         -- texto original
    categoria         VARCHAR(30)   NOT NULL
        CHECK (categoria IN ('Terminado', 'Fallo Mecánico',
                             'Accidente / Colisión', 'Descalificado / Otro'))
);

-- ---------------------------------------------------------------------
-- TABLA DE HECHOS
-- ---------------------------------------------------------------------
CREATE TABLE datamart.fact_resultados_carrera (
    result_id                  INTEGER      PRIMARY KEY,  -- dimensión degenerada

    -- Claves foráneas
    tiempo_key                 INTEGER      NOT NULL REFERENCES datamart.dim_tiempo (tiempo_key),
    carrera_key                INTEGER      NOT NULL REFERENCES datamart.dim_carrera (carrera_key),
    piloto_key                 INTEGER      NOT NULL REFERENCES datamart.dim_piloto (piloto_key),
    escuderia_key              INTEGER      NOT NULL REFERENCES datamart.dim_escuderia (escuderia_key),
    estado_key                 INTEGER      NOT NULL REFERENCES datamart.dim_estado_carrera (estado_key),

    -- Medidas
    puntos                     NUMERIC(5,2) NOT NULL DEFAULT 0,
    vueltas_completadas        SMALLINT     NOT NULL DEFAULT 0,
    posicion_parrilla          SMALLINT,               -- 0 = salió desde pit lane
    posicion_final             SMALLINT,               -- NULL si no fue clasificado
    posicion_orden             SMALLINT     NOT NULL,  -- orden oficial (siempre tiene valor)
    tiempo_carrera_ms          BIGINT,
    vuelta_rapida_numero       SMALLINT,
    ranking_vuelta_rapida      SMALLINT,
    tiempo_vuelta_rapida_seg   NUMERIC(8,3),
    velocidad_vuelta_rapida_kmh NUMERIC(7,3),

    -- Indicadores (0/1) para sumar fácil en BI
    es_victoria                SMALLINT     NOT NULL DEFAULT 0,
    es_podio                   SMALLINT     NOT NULL DEFAULT 0,
    es_pole                    SMALLINT     NOT NULL DEFAULT 0,  -- salió 1º en parrilla
    termino_carrera            SMALLINT     NOT NULL DEFAULT 0   -- categoría 'Terminado'
);

CREATE INDEX idx_fact_tiempo     ON datamart.fact_resultados_carrera (tiempo_key);
CREATE INDEX idx_fact_carrera    ON datamart.fact_resultados_carrera (carrera_key);
CREATE INDEX idx_fact_piloto     ON datamart.fact_resultados_carrera (piloto_key);
CREATE INDEX idx_fact_escuderia  ON datamart.fact_resultados_carrera (escuderia_key);
CREATE INDEX idx_fact_estado     ON datamart.fact_resultados_carrera (estado_key);
