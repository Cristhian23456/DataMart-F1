"""Las 5 preguntas de negocio del datamart de F1 y sus consultas SQL.

Cada consulta usa solo el esquema estrella (``datamart.*``) y SQL estándar
que funciona igual en PostgreSQL y en DuckDB (el motor del modo local CSV).

Parámetros comunes (se pasan con la sintaxis ``:nombre``):
    :desde  primer año incluido
    :hasta  último año incluido
    :top    número de filas del ranking (solo donde aplica)

La versión para ejecutar a mano en DBeaver / psql está en
``sql/05_consultas_bi.sql``.
"""

from dataclasses import dataclass, field
from typing import List


@dataclass
class Pregunta:
    clave: str
    titulo: str
    pregunta: str
    por_que: str
    dimensiones: List[str]
    medidas: List[str]
    sql: str
    parametros: List[str] = field(default_factory=lambda: ["desde", "hasta"])


# ---------------------------------------------------------------------------
# P1. Pilotos con más victorias y podios
# ---------------------------------------------------------------------------
P1_PILOTOS = Pregunta(
    clave="p1",
    titulo="1. Pilotos más exitosos",
    pregunta="¿Qué pilotos acumulan más victorias y podios en el periodo elegido?",
    por_que=(
        "Identifica a los pilotos de referencia de cada época. Victorias y "
        "podios son comparables entre épocas; los puntos no, porque el "
        "sistema de puntuación cambió varias veces."
    ),
    dimensiones=["dim_piloto", "dim_tiempo"],
    medidas=["SUM(es_victoria)", "SUM(es_podio)", "SUM(es_pole)", "COUNT(*)"],
    parametros=["desde", "hasta", "top"],
    sql="""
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
WHERE t.anio BETWEEN :desde AND :hasta
GROUP BY p.nombre_completo, p.nacionalidad
HAVING SUM(f.es_podio) > 0
ORDER BY victorias DESC, podios DESC, piloto
LIMIT :top
""",
)

# ---------------------------------------------------------------------------
# P2. Escudería dominante por década
# ---------------------------------------------------------------------------
P2_ESCUDERIAS = Pregunta(
    clave="p2",
    titulo="2. Dominio de escuderías por década",
    pregunta="¿Qué escuderías ganaron más carreras en cada década?",
    por_que=(
        "Muestra los ciclos de dominio (Ferrari, McLaren, Williams, Red Bull, "
        "Mercedes...) y sirve para contextualizar cualquier comparación "
        "histórica entre equipos."
    ),
    dimensiones=["dim_tiempo (década)", "dim_escuderia"],
    medidas=["SUM(es_victoria)", "SUM(puntos)", "participación % en victorias de la década"],
    sql="""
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
    WHERE t.anio BETWEEN :desde AND :hasta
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
ORDER BY decada, puesto, escuderia
""",
)

# ---------------------------------------------------------------------------
# P3. Fiabilidad: cómo terminan las carreras por década
# ---------------------------------------------------------------------------
P3_FIABILIDAD = Pregunta(
    clave="p3",
    titulo="3. Evolución de la fiabilidad",
    pregunta=(
        "¿Cómo ha cambiado el porcentaje de participaciones que terminan, "
        "abandonan por fallo mecánico o por accidente a lo largo de las décadas?"
    ),
    por_que=(
        "Mide el avance tecnológico y de seguridad del deporte: menos fallos "
        "mecánicos significan coches más fiables; menos accidentes, circuitos "
        "y coches más seguros."
    ),
    dimensiones=["dim_tiempo (década)", "dim_estado_carrera (categoría)"],
    medidas=["COUNT(*)", "% sobre el total de la década"],
    sql="""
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
WHERE t.anio BETWEEN :desde AND :hasta
GROUP BY t.decada, s.categoria
ORDER BY t.decada, s.categoria
""",
)

# ---------------------------------------------------------------------------
# P4. Ventaja de la posición de salida
# ---------------------------------------------------------------------------
P4_PARRILLA = Pregunta(
    clave="p4",
    titulo="4. Ventaja de salir adelante",
    pregunta="¿Qué probabilidad de ganar y de subir al podio tiene cada posición de salida?",
    por_que=(
        "Cuantifica el valor de la clasificación del sábado: si salir en pole "
        "convierte la mitad de las veces en victoria, la estrategia de "
        "clasificación es tan importante como la de carrera."
    ),
    dimensiones=["posición de parrilla (medida usada como eje)", "dim_tiempo"],
    medidas=["AVG(es_victoria)", "AVG(es_podio)", "AVG(termino_carrera)",
             "AVG(posicion_parrilla - posicion_final)"],
    sql="""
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
WHERE t.anio BETWEEN :desde AND :hasta
  AND f.posicion_parrilla BETWEEN 1 AND 20
GROUP BY f.posicion_parrilla
ORDER BY f.posicion_parrilla
""",
)

# ---------------------------------------------------------------------------
# P5. Circuitos más rápidos
# ---------------------------------------------------------------------------
P5_CIRCUITOS = Pregunta(
    clave="p5",
    titulo="5. Circuitos más rápidos",
    pregunta="¿En qué circuitos y países se registran las vueltas rápidas de mayor velocidad?",
    por_que=(
        "Clasifica los circuitos por exigencia de velocidad (útil para la "
        "configuración aerodinámica y de motor) y los ubica en el mapa. "
        "El dataset solo registra velocidad de vuelta rápida desde 2004."
    ),
    dimensiones=["dim_carrera (circuito, ciudad, país, coordenadas)", "dim_tiempo"],
    medidas=["MAX(velocidad_vuelta_rapida_kmh)", "AVG(velocidad_vuelta_rapida_kmh)",
             "MIN(tiempo_vuelta_rapida_seg)"],
    parametros=["desde", "hasta", "top"],
    sql="""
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
WHERE t.anio BETWEEN :desde AND :hasta
  AND f.velocidad_vuelta_rapida_kmh IS NOT NULL
GROUP BY c.nombre_circuito, c.ciudad, c.pais, c.latitud, c.longitud
ORDER BY velocidad_max_kmh DESC
LIMIT :top
""",
)

PREGUNTAS = [P1_PILOTOS, P2_ESCUDERIAS, P3_FIABILIDAD, P4_PARRILLA, P5_CIRCUITOS]

# Consulta auxiliar: años disponibles y conteo de la tabla de hechos.
SQL_RESUMEN = """
SELECT
    MIN(t.anio)                     AS anio_min,
    MAX(t.anio)                     AS anio_max,
    COUNT(*)                        AS resultados,
    COUNT(DISTINCT f.carrera_key)   AS carreras,
    COUNT(DISTINCT f.piloto_key)    AS pilotos,
    COUNT(DISTINCT f.escuderia_key) AS escuderias
FROM datamart.fact_resultados_carrera f
JOIN datamart.dim_tiempo t ON t.tiempo_key = f.tiempo_key
"""
