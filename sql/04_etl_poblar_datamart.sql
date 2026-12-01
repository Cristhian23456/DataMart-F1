-- =====================================================================
-- 04_etl_poblar_datamart.sql
-- Transformación STAGING -> DATAMART (Esquema Estrella) + validaciones.
--
-- Requisitos: haber ejecutado 01, 02 y 03.
-- Re-ejecutable: vacía el datamart y lo vuelve a poblar en una sola
-- transacción (si algo falla, no queda nada a medias).
--
-- Todos los valores de staging pasan por staging.limpio(), que convierte
-- '' y '\N' en NULL antes de cambiar el tipo de dato.
-- =====================================================================

-- Los scripts están en UTF-8: se fija la codificación para que los
-- acentos (Mecánico, Colisión, Sábado...) no dependan de la consola.
SET client_encoding = 'UTF8';

BEGIN;

TRUNCATE datamart.fact_resultados_carrera,
         datamart.dim_tiempo,
         datamart.dim_carrera,
         datamart.dim_piloto,
         datamart.dim_escuderia,
         datamart.dim_estado_carrera
RESTART IDENTITY;

-- ---------------------------------------------------------------------
-- 1. dim_tiempo  (fechas únicas de carrera)
-- ---------------------------------------------------------------------
INSERT INTO datamart.dim_tiempo (
    tiempo_key, fecha, anio, decada, trimestre, mes, nombre_mes,
    dia, dia_semana, nombre_dia
)
SELECT
    TO_CHAR(f.fecha, 'YYYYMMDD')::INTEGER,
    f.fecha,
    EXTRACT(YEAR    FROM f.fecha)::SMALLINT,
    (EXTRACT(YEAR   FROM f.fecha)::INTEGER / 10 * 10)::SMALLINT,
    EXTRACT(QUARTER FROM f.fecha)::SMALLINT,
    EXTRACT(MONTH   FROM f.fecha)::SMALLINT,
    (ARRAY['Enero','Febrero','Marzo','Abril','Mayo','Junio','Julio',
           'Agosto','Septiembre','Octubre','Noviembre','Diciembre'])
        [EXTRACT(MONTH FROM f.fecha)::INTEGER],
    EXTRACT(DAY     FROM f.fecha)::SMALLINT,
    EXTRACT(ISODOW  FROM f.fecha)::SMALLINT,
    (ARRAY['Lunes','Martes','Miércoles','Jueves','Viernes','Sábado','Domingo'])
        [EXTRACT(ISODOW FROM f.fecha)::INTEGER]
FROM (
    SELECT DISTINCT staging.limpio(date)::DATE AS fecha
    FROM staging.races
    WHERE staging.limpio(date) IS NOT NULL
) AS f;

-- ---------------------------------------------------------------------
-- 2. dim_carrera  (races + circuits desnormalizado)
-- ---------------------------------------------------------------------
INSERT INTO datamart.dim_carrera (
    race_id, temporada, ronda, nombre_gp, fecha_carrera,
    circuit_id, circuito_ref, nombre_circuito, ciudad, pais,
    latitud, longitud, altitud_m
)
SELECT
    staging.limpio(r."raceId")::INTEGER,
    staging.limpio(r.year)::SMALLINT,
    staging.limpio(r.round)::SMALLINT,
    staging.limpio(r.name),
    staging.limpio(r.date)::DATE,
    staging.limpio(c."circuitId")::INTEGER,
    staging.limpio(c."circuitRef"),
    staging.limpio(c.name),
    staging.limpio(c.location),
    staging.limpio(c.country),
    staging.limpio(c.lat)::NUMERIC(9,6),
    staging.limpio(c.lng)::NUMERIC(9,6),
    ROUND(staging.limpio(c.alt)::NUMERIC)::INTEGER
FROM staging.races r
JOIN staging.circuits c
  ON staging.limpio(c."circuitId") = staging.limpio(r."circuitId");

-- ---------------------------------------------------------------------
-- 3. dim_piloto
-- ---------------------------------------------------------------------
INSERT INTO datamart.dim_piloto (
    driver_id, piloto_ref, codigo, numero_permanente, nombre, apellido,
    nombre_completo, fecha_nacimiento, nacionalidad
)
SELECT
    staging.limpio("driverId")::INTEGER,
    staging.limpio("driverRef"),
    staging.limpio(code),
    staging.limpio(number)::SMALLINT,
    staging.limpio(forename),
    staging.limpio(surname),
    staging.limpio(forename) || ' ' || staging.limpio(surname),
    staging.limpio(dob)::DATE,
    staging.limpio(nationality)
FROM staging.drivers;

-- ---------------------------------------------------------------------
-- 4. dim_escuderia
-- ---------------------------------------------------------------------
INSERT INTO datamart.dim_escuderia (
    constructor_id, escuderia_ref, nombre_escuderia, nacionalidad
)
SELECT
    staging.limpio("constructorId")::INTEGER,
    staging.limpio("constructorRef"),
    -- El CSV trae una entidad HTML ('Lotus-Pratt &amp; Whitney')
    REPLACE(staging.limpio(name), '&amp;', '&'),
    staging.limpio(nationality)
FROM staging.constructors;

-- ---------------------------------------------------------------------
-- 5. dim_estado_carrera  (con agrupación en 4 categorías)
-- ---------------------------------------------------------------------
INSERT INTO datamart.dim_estado_carrera (status_id, estado, categoria)
SELECT
    s.status_id,
    s.estado,
    CASE
        -- Terminó: 'Finished' o con vueltas de retraso ('+1 Lap', '+3 Laps')
        WHEN s.estado = 'Finished'
          OR s.estado ~ '^\+[0-9]+ Laps?$'
            THEN 'Terminado'

        WHEN s.estado ILIKE ANY (ARRAY['%accident%', '%collision%',
                                       '%spun off%', '%crash%'])
          OR s.estado IN ('Damage', 'Debris')
            THEN 'Accidente / Colisión'

        WHEN s.estado IN ('Disqualified', 'Excluded', 'Did not qualify',
                          'Did not prequalify', 'Not classified', 'Withdrew',
                          'Did not start', '107% Rule', 'Retired', 'Illness',
                          'Injured', 'Injury', 'Eye injury', 'Driver unwell',
                          'Physical', 'Safety', 'Safety concerns', 'Underweight',
                          'Not restarted')
            THEN 'Descalificado / Otro'

        -- Todo lo demás son fallas técnicas (Engine, Gearbox, Brakes, ...)
        ELSE 'Fallo Mecánico'
    END
FROM (
    SELECT staging.limpio("statusId")::INTEGER AS status_id,
           staging.limpio(status)              AS estado
    FROM staging.status
) AS s;

-- ---------------------------------------------------------------------
-- 6. fact_resultados_carrera
-- ---------------------------------------------------------------------
INSERT INTO datamart.fact_resultados_carrera (
    result_id, tiempo_key, carrera_key, piloto_key, escuderia_key, estado_key,
    puntos, vueltas_completadas, posicion_parrilla, posicion_final,
    posicion_orden, tiempo_carrera_ms, vuelta_rapida_numero,
    ranking_vuelta_rapida, tiempo_vuelta_rapida_seg,
    velocidad_vuelta_rapida_kmh,
    es_victoria, es_podio, es_pole, termino_carrera
)
SELECT
    r.result_id,
    t.tiempo_key,
    dc.carrera_key,
    dp.piloto_key,
    de.escuderia_key,
    ds.estado_key,
    COALESCE(r.puntos, 0),
    COALESCE(r.vueltas, 0),
    r.parrilla,
    r.posicion,
    r.posicion_orden,
    r.tiempo_ms,
    r.vuelta_rapida,
    r.ranking_vr,
    -- '1:27.452' -> 87.452 segundos
    CASE
        WHEN r.tiempo_vr_txt ~ '^[0-9]+:[0-9]+(\.[0-9]+)?$'
            THEN split_part(r.tiempo_vr_txt, ':', 1)::NUMERIC * 60
               + split_part(r.tiempo_vr_txt, ':', 2)::NUMERIC
        WHEN r.tiempo_vr_txt ~ '^[0-9]+(\.[0-9]+)?$'
            THEN r.tiempo_vr_txt::NUMERIC
    END,
    r.velocidad_vr,
    CASE WHEN r.posicion = 1             THEN 1 ELSE 0 END,
    CASE WHEN r.posicion BETWEEN 1 AND 3 THEN 1 ELSE 0 END,
    CASE WHEN r.parrilla = 1             THEN 1 ELSE 0 END,
    CASE WHEN ds.categoria = 'Terminado' THEN 1 ELSE 0 END
FROM (
    SELECT
        staging.limpio("resultId")::INTEGER          AS result_id,
        staging.limpio("raceId")::INTEGER            AS race_id,
        staging.limpio("driverId")::INTEGER          AS driver_id,
        staging.limpio("constructorId")::INTEGER     AS constructor_id,
        staging.limpio("statusId")::INTEGER          AS status_id,
        staging.limpio(points)::NUMERIC(5,2)         AS puntos,
        staging.limpio(laps)::SMALLINT               AS vueltas,
        staging.limpio(grid)::SMALLINT               AS parrilla,
        staging.limpio(position)::SMALLINT           AS posicion,
        staging.limpio("positionOrder")::SMALLINT    AS posicion_orden,
        staging.limpio(milliseconds)::BIGINT         AS tiempo_ms,
        staging.limpio("fastestLap")::SMALLINT       AS vuelta_rapida,
        staging.limpio(rank)::SMALLINT               AS ranking_vr,
        staging.limpio("fastestLapTime")             AS tiempo_vr_txt,
        staging.limpio("fastestLapSpeed")::NUMERIC(7,3) AS velocidad_vr
    FROM staging.results
) AS r
JOIN datamart.dim_carrera        dc ON dc.race_id        = r.race_id
JOIN datamart.dim_tiempo         t  ON t.fecha           = dc.fecha_carrera
JOIN datamart.dim_piloto         dp ON dp.driver_id      = r.driver_id
JOIN datamart.dim_escuderia      de ON de.constructor_id = r.constructor_id
JOIN datamart.dim_estado_carrera ds ON ds.status_id      = r.status_id;

COMMIT;

-- =====================================================================
-- VALIDACIONES
-- =====================================================================

-- V1. Conteos: staging vs datamart (las columnas deben coincidir)
SELECT 'circuitos -> (dentro de dim_carrera)' AS entidad,
       (SELECT COUNT(*) FROM staging.circuits) AS staging,
       (SELECT COUNT(DISTINCT circuit_id) FROM datamart.dim_carrera) AS datamart
UNION ALL
SELECT 'carreras',
       (SELECT COUNT(*) FROM staging.races),
       (SELECT COUNT(*) FROM datamart.dim_carrera)
UNION ALL
SELECT 'pilotos',
       (SELECT COUNT(*) FROM staging.drivers),
       (SELECT COUNT(*) FROM datamart.dim_piloto)
UNION ALL
SELECT 'escuderias',
       (SELECT COUNT(*) FROM staging.constructors),
       (SELECT COUNT(*) FROM datamart.dim_escuderia)
UNION ALL
SELECT 'estados',
       (SELECT COUNT(*) FROM staging.status),
       (SELECT COUNT(*) FROM datamart.dim_estado_carrera)
UNION ALL
SELECT 'resultados (hechos)',
       (SELECT COUNT(*) FROM staging.results),
       (SELECT COUNT(*) FROM datamart.fact_resultados_carrera);
-- Nota: "circuitos" puede salir menor en datamart si hay circuitos sin
-- ninguna carrera; eso es normal.

-- V2. Resultados de staging que NO llegaron a la tabla de hechos
--     (esperado: 0 filas)
SELECT s."resultId", s."raceId", s."driverId", s."constructorId", s."statusId"
FROM staging.results s
LEFT JOIN datamart.fact_resultados_carrera f
       ON f.result_id = staging.limpio(s."resultId")::INTEGER
WHERE f.result_id IS NULL;

-- V3. Integridad referencial: hechos huérfanos por dimensión
--     (esperado: 0 en todas; las FK ya lo garantizan, esto lo demuestra)
SELECT
    SUM(CASE WHEN t.tiempo_key     IS NULL THEN 1 ELSE 0 END) AS sin_tiempo,
    SUM(CASE WHEN c.carrera_key    IS NULL THEN 1 ELSE 0 END) AS sin_carrera,
    SUM(CASE WHEN p.piloto_key     IS NULL THEN 1 ELSE 0 END) AS sin_piloto,
    SUM(CASE WHEN e.escuderia_key  IS NULL THEN 1 ELSE 0 END) AS sin_escuderia,
    SUM(CASE WHEN s.estado_key     IS NULL THEN 1 ELSE 0 END) AS sin_estado
FROM datamart.fact_resultados_carrera f
LEFT JOIN datamart.dim_tiempo         t ON t.tiempo_key    = f.tiempo_key
LEFT JOIN datamart.dim_carrera        c ON c.carrera_key   = f.carrera_key
LEFT JOIN datamart.dim_piloto         p ON p.piloto_key    = f.piloto_key
LEFT JOIN datamart.dim_escuderia      e ON e.escuderia_key = f.escuderia_key
LEFT JOIN datamart.dim_estado_carrera s ON s.estado_key    = f.estado_key;

-- V4. Total de puntos: staging vs datamart (deben ser iguales)
SELECT
    (SELECT SUM(staging.limpio(points)::NUMERIC) FROM staging.results) AS puntos_staging,
    (SELECT SUM(puntos) FROM datamart.fact_resultados_carrera)         AS puntos_datamart;

-- V5. Revisión de la agrupación de estados (para ajustar el CASE si hace falta)
SELECT categoria, COUNT(*) AS estados, STRING_AGG(estado, ', ' ORDER BY estado) AS ejemplos
FROM datamart.dim_estado_carrera
GROUP BY categoria
ORDER BY categoria;

-- V6. Prueba de humo: piloto con más puntos en cada una de las últimas 5
--     temporadas. Ojo: results.csv no incluye los puntos de las carreras
--     sprint (están en sprint_results.csv), así que desde 2021 el total
--     puede ser algo menor que el oficial.
SELECT DISTINCT ON (x.temporada) x.temporada, x.nombre_completo, x.puntos
FROM (
    SELECT c.temporada, p.nombre_completo, SUM(f.puntos) AS puntos
    FROM datamart.fact_resultados_carrera f
    JOIN datamart.dim_carrera c ON c.carrera_key = f.carrera_key
    JOIN datamart.dim_piloto  p ON p.piloto_key  = f.piloto_key
    WHERE c.temporada >= (SELECT MAX(temporada) - 4 FROM datamart.dim_carrera)
    GROUP BY c.temporada, p.nombre_completo
) AS x
ORDER BY x.temporada DESC, x.puntos DESC;
