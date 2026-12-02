-- =====================================================================
-- 05_consultas_bi.sql
-- Las 5 preguntas de negocio del datamart de F1 (esquema estrella).
--
-- Son las mismas consultas que usa la app (app/queries.py), con los
-- parámetros ya sustituidos para ejecutarlas a mano en DBeaver / psql:
--   :desde = 1950   :hasta = 2024   :top = 10
-- Cambia esos valores para filtrar otro periodo o tamaño de ranking.
-- Requisitos: haber ejecutado sql/01 a sql/04.
-- =====================================================================

SET client_encoding = 'UTF8';

-- ---------------------------------------------------------------------
-- 1. PILOTOS MÁS EXITOSOS
-- ¿Qué pilotos acumulan más victorias y podios en el periodo elegido?
-- Dimensiones: dim_piloto, dim_tiempo
-- Medidas: SUM(es_victoria), SUM(es_podio), SUM(es_pole), COUNT(*)
-- ---------------------------------------------------------------------
SELECT
    p.nombre_completo                                   AS piloto,
    p.nacionalidad                                      AS nacionalidad,
    COUNT(*)                                            AS carreras,
    SUM(f.es_victoria)                                  AS victorias,
    SUM(f.es_podio)                                     AS podios,
    SUM(f.es_pole)                                      AS poles,
    ROUND(CAST(AVG(f.es_victoria) * 100 AS NUMERIC), 1) AS pct_victorias
FROM datamart.fact_resultados_carrera f
JOIN datamart.dim_piloto p ON p.piloto_key = f.piloto_key
JOIN datamart.dim_tiempo t ON t.tiempo_key = f.tiempo_key
WHERE t.anio BETWEEN 1950 AND 2024
GROUP BY p.nombre_completo, p.nacionalidad
HAVING SUM(f.es_podio) > 0
ORDER BY victorias DESC, podios DESC, piloto
LIMIT 10;

-- ---------------------------------------------------------------------
-- 2. DOMINIO DE ESCUDERÍAS POR DÉCADA
-- ¿Qué escuderías ganaron más carreras en cada década?
-- Dimensiones: dim_tiempo (década), dim_escuderia
-- Medidas: SUM(es_victoria), SUM(puntos), participación % en victorias de la década
-- ---------------------------------------------------------------------
WITH por_decada AS (
    SELECT
        t.decada                    AS decada,
        e.nombre_escuderia          AS escuderia,
        SUM(f.es_victoria)          AS victorias,
        SUM(f.es_podio)             AS podios,
        SUM(f.puntos)               AS puntos
    FROM datamart.fact_resultados_carrera f
    JOIN datamart.dim_escuderia e ON e.escuderia_key = f.escuderia_key
    JOIN datamart.dim_tiempo    t ON t.tiempo_key    = f.tiempo_key
    WHERE t.anio BETWEEN 1950 AND 2024
    GROUP BY t.decada, e.nombre_escuderia
),
ranking AS (
    SELECT
        d.*,
        ROUND(CAST(100.0 * d.victorias
              / NULLIF(SUM(d.victorias) OVER (PARTITION BY d.decada), 0) AS NUMERIC), 1)
                                    AS pct_victorias_decada,
        RANK() OVER (PARTITION BY d.decada ORDER BY d.victorias DESC, d.puntos DESC)
                                    AS puesto
    FROM por_decada d
    WHERE d.victorias > 0
)
SELECT decada, puesto, escuderia, victorias, podios, puntos, pct_victorias_decada
FROM ranking
WHERE puesto <= 5
ORDER BY decada, puesto, escuderia;

-- ---------------------------------------------------------------------
-- 3. EVOLUCIÓN DE LA FIABILIDAD
-- ¿Cómo ha cambiado el porcentaje de participaciones que terminan, abandonan por fallo mecánico o por accidente a lo largo de las décadas?
-- Dimensiones: dim_tiempo (década), dim_estado_carrera (categoría)
-- Medidas: COUNT(*), % sobre el total de la década
-- ---------------------------------------------------------------------
SELECT
    t.decada                                    AS decada,
    s.categoria                                 AS categoria,
    COUNT(*)                                    AS participaciones,
    ROUND(CAST(100.0 * COUNT(*)
          / SUM(COUNT(*)) OVER (PARTITION BY t.decada) AS NUMERIC), 1)
                                                AS porcentaje
FROM datamart.fact_resultados_carrera f
JOIN datamart.dim_estado_carrera s ON s.estado_key = f.estado_key
JOIN datamart.dim_tiempo         t ON t.tiempo_key = f.tiempo_key
WHERE t.anio BETWEEN 1950 AND 2024
GROUP BY t.decada, s.categoria
ORDER BY t.decada, s.categoria;

-- ---------------------------------------------------------------------
-- 4. VENTAJA DE SALIR ADELANTE
-- ¿Qué probabilidad de ganar y de subir al podio tiene cada posición de salida?
-- Dimensiones: posición de parrilla (medida usada como eje), dim_tiempo
-- Medidas: AVG(es_victoria), AVG(es_podio), AVG(termino_carrera), AVG(posicion_parrilla - posicion_final)
-- ---------------------------------------------------------------------
SELECT
    f.posicion_parrilla                                          AS posicion_salida,
    COUNT(*)                                                     AS participaciones,
    SUM(f.es_victoria)                                           AS victorias,
    ROUND(CAST(AVG(f.es_victoria)     * 100 AS NUMERIC), 1)      AS pct_victoria,
    ROUND(CAST(AVG(f.es_podio)        * 100 AS NUMERIC), 1)      AS pct_podio,
    ROUND(CAST(AVG(f.termino_carrera) * 100 AS NUMERIC), 1)      AS pct_termina,
    ROUND(CAST(AVG(f.posicion_parrilla - f.posicion_final) AS NUMERIC), 2)
                                                                 AS posiciones_ganadas_prom
FROM datamart.fact_resultados_carrera f
JOIN datamart.dim_tiempo t ON t.tiempo_key = f.tiempo_key
WHERE t.anio BETWEEN 1950 AND 2024
  AND f.posicion_parrilla BETWEEN 1 AND 20
GROUP BY f.posicion_parrilla
ORDER BY f.posicion_parrilla;

-- ---------------------------------------------------------------------
-- 5. CIRCUITOS MÁS RÁPIDOS
-- ¿En qué circuitos y países se registran las vueltas rápidas de mayor velocidad?
-- Dimensiones: dim_carrera (circuito, ciudad, país, coordenadas), dim_tiempo
-- Medidas: MAX(velocidad_vuelta_rapida_kmh), AVG(velocidad_vuelta_rapida_kmh), MIN(tiempo_vuelta_rapida_seg)
-- ---------------------------------------------------------------------
SELECT
    c.nombre_circuito                                               AS circuito,
    c.ciudad                                                        AS ciudad,
    c.pais                                                          AS pais,
    c.latitud                                                       AS latitud,
    c.longitud                                                      AS longitud,
    COUNT(DISTINCT c.carrera_key)                                   AS carreras,
    ROUND(CAST(MAX(f.velocidad_vuelta_rapida_kmh) AS NUMERIC), 1)   AS velocidad_max_kmh,
    ROUND(CAST(AVG(f.velocidad_vuelta_rapida_kmh) AS NUMERIC), 1)   AS velocidad_prom_kmh,
    ROUND(CAST(MIN(f.tiempo_vuelta_rapida_seg)    AS NUMERIC), 3)   AS mejor_vuelta_seg
FROM datamart.fact_resultados_carrera f
JOIN datamart.dim_carrera c ON c.carrera_key = f.carrera_key
JOIN datamart.dim_tiempo  t ON t.tiempo_key  = f.tiempo_key
WHERE t.anio BETWEEN 1950 AND 2024
  AND f.velocidad_vuelta_rapida_kmh IS NOT NULL
GROUP BY c.nombre_circuito, c.ciudad, c.pais, c.latitud, c.longitud
ORDER BY velocidad_max_kmh DESC
LIMIT 10;
