# Diseño del Datamart — Fórmula 1 (1950-2024)

> Responsable: **Marcelo** (Arquitecto de Datos & Documentación) · Rama: `feat/modelos-docs`
> Este documento está alineado con `sql/02_create_datamart_ddl.sql` y `sql/04_etl_poblar_datamart.sql`.

---

## 1. Contexto del problema

La Fórmula 1 registra desde 1950 el resultado de cada piloto en cada Gran Premio: posición de salida, posición final, puntos, vueltas completadas, vuelta rápida y motivo de abandono. El dataset **Formula 1 World Championship (1950-2024)** de Kaggle publica esta información en archivos CSV **normalizados** (modelo transaccional en 3FN): para saber, por ejemplo, *"qué escudería británica ganó más carreras en la década de 2010"* hay que cruzar `results`, `races`, `constructors` y `status`, y convertir tipos de datos en cada consulta.

**Problema:** con los datos en ese formato, el análisis histórico es lento, propenso a errores y difícil de repetir. Las preguntas típicas de un analista deportivo, un medio de comunicación o el área de estrategia de un equipo (rendimiento por piloto, dominio de escuderías por época, fiabilidad mecánica, ventaja de salir en *pole*, comportamiento por circuito o país) requieren agrupar por **tiempo**, **carrera/circuito**, **piloto**, **escudería** y **motivo de finalización**.

**Solución propuesta:** un **datamart bajo esquema estrella** cuya tabla de hechos guarda una fila por piloto y carrera, con medidas numéricas listas para agregar e indicadores 0/1 (victoria, podio, pole, terminó), rodeada de cinco dimensiones desnormalizadas.

**Objetivos del datamart**
1. Analizar el rendimiento de pilotos y escuderías a lo largo de 75 temporadas.
2. Medir la fiabilidad: proporción de carreras terminadas vs. abandonos (fallo mecánico, accidente, otros).
3. Comparar circuitos y países (resultados, velocidades de vuelta rápida).
4. Evaluar relaciones entre posición de salida y resultado final.

---

## 2. Fuentes de datos

Se usan 6 de los CSV del dataset de Kaggle (los nulos vienen codificados como `\N`):

| Archivo | Contenido | Rol en el modelo |
| :--- | :--- | :--- |
| `results.csv` | Resultado de cada piloto en cada carrera | Origen de la **tabla de hechos** |
| `races.csv` | Grandes Premios (temporada, ronda, fecha, circuito) | `dim_carrera` y `dim_tiempo` |
| `circuits.csv` | Circuitos (ciudad, país, coordenadas, altitud) | Se desnormaliza dentro de `dim_carrera` |
| `drivers.csv` | Pilotos | `dim_piloto` |
| `constructors.csv` | Escuderías | `dim_escuderia` |
| `status.csv` | Motivos de finalización (Finished, Engine, Accident...) | `dim_estado_carrera` |

---

## 3. Arquitectura (ELT)

```text
6 CSV (Kaggle) ──► schema staging (todo TEXT) ──► schema datamart (esquema estrella) ──► consultas BI
                    01_create_staging.sql          02_create_datamart_ddl.sql            05_consultas_bi.sql
                    03_load_staging.sql            04_etl_poblar_datamart.sql
```

- **Staging:** copia 1 a 1 de los CSV con todas las columnas como `TEXT`, para que la carga nunca falle por formatos. La función `staging.limpio()` convierte `''` y `'\N'` en `NULL`.
- **Datamart:** se convierten los tipos, se desnormaliza y se generan claves subrogadas. Todo el ETL corre en una sola transacción (si algo falla, no queda nada a medias) y termina con validaciones de conteo, integridad referencial y suma de puntos.

---

## 4. Diagrama relacional de referencia (3FN)

![Diagrama relacional](../assets/diagramas/diagrama_relacional.png)

Representa el modelo **origen** tal como lo publica Kaggle, con los tipos de dato que tendría en una base normalizada:

| Relación | Cardinalidad | Clave |
| :--- | :---: | :--- |
| `circuits` → `races` | 1 : N | `races.circuitId` → `circuits.circuitId` |
| `races` → `results` | 1 : N | `results.raceId` → `races.raceId` |
| `drivers` → `results` | 1 : N | `results.driverId` → `drivers.driverId` |
| `constructors` → `results` | 1 : N | `results.constructorId` → `constructors.constructorId` |
| `status` → `results` | 1 : N | `results.statusId` → `status.statusId` |

`results` es la tabla central: cada fila depende de una carrera, un piloto, una escudería y un estado.

---

## 5. Diseño multidimensional (esquema estrella)

![Esquema estrella](../assets/diagramas/esquema_estrella.png)

### 5.1 Grano
**1 fila de la tabla de hechos = 1 piloto en 1 carrera** (equivale a una fila de `results.csv`).

### 5.2 Decisiones de diseño
- **Estrella pura, no copo de nieve:** `circuits` se integra dentro de `dim_carrera` para evitar un JOIN extra.
- **Claves subrogadas** (`SERIAL`) en las dimensiones, y se conserva la **clave natural** (`race_id`, `driver_id`, etc., marcada como `UNIQUE`) para la trazabilidad con el origen.
- `dim_tiempo` usa una **clave inteligente** `AAAAMMDD` (p. ej. `20240302`).
- `result_id` se queda en la tabla de hechos como **dimensión degenerada** (identificador sin tabla de dimensión propia).

### 5.3 Dimensiones

| Dimensión | Describe | Jerarquías |
| :--- | :--- | :--- |
| `dim_tiempo` | Cuándo se corrió la carrera | Década → Año → Trimestre → Mes → Día |
| `dim_carrera` | Qué Gran Premio y en qué circuito | País → Ciudad → Circuito → Gran Premio · Temporada → Ronda |
| `dim_piloto` | Quién corrió | Nacionalidad → Piloto |
| `dim_escuderia` | Con qué equipo | Nacionalidad → Escudería |
| `dim_estado_carrera` | Cómo terminó | Categoría → Estado |

### 5.4 Tabla de hechos: `fact_resultados_carrera`
Contiene 5 claves foráneas (una por dimensión), la dimensión degenerada `result_id`, 10 medidas y 4 indicadores.

### 5.5 Medidas

| Medida | Tipo | Agregación correcta | Uso |
| :--- | :--- | :--- | :--- |
| `puntos` | Aditiva | `SUM` | Puntos por piloto, escudería o temporada |
| `vueltas_completadas` | Aditiva | `SUM`, `AVG` | Vueltas recorridas |
| `posicion_parrilla` | No aditiva | `AVG`, `MIN` | Posición media de salida |
| `posicion_final` | No aditiva | `AVG`, `MIN` | Posición media de llegada |
| `posicion_orden` | No aditiva | `AVG` | Orden oficial (incluye no clasificados) |
| `tiempo_carrera_ms` | No aditiva | `MIN`, `AVG` (dentro de una carrera) | Duración de la carrera |
| `vuelta_rapida_numero` | No aditiva | — (descriptiva) | En qué vuelta se marcó la más rápida |
| `ranking_vuelta_rapida` | No aditiva | `MIN`, `AVG` | Puesto de la vuelta rápida |
| `tiempo_vuelta_rapida_seg` | No aditiva | `MIN`, `AVG` | Mejor tiempo de vuelta |
| `velocidad_vuelta_rapida_kmh` | No aditiva | `MAX`, `AVG` | Velocidad máxima de vuelta |
| `es_victoria` | Aditiva (0/1) | `SUM` = conteo, `AVG` = tasa | Victorias |
| `es_podio` | Aditiva (0/1) | `SUM`, `AVG` | Podios |
| `es_pole` | Aditiva (0/1) | `SUM`, `AVG` | Salidas desde la posición 1 |
| `termino_carrera` | Aditiva (0/1) | `SUM`, `AVG` | Carreras terminadas / fiabilidad |

**Medidas derivadas** (se calculan en las consultas): % de victorias = `AVG(es_victoria)*100`, % de abandonos = `100 - AVG(termino_carrera)*100`, posiciones ganadas = `posicion_parrilla - posicion_final`.

---

## 6. Diccionario de datos

### 6.1 `dim_tiempo`
| Columna | Tipo | Descripción | Origen / regla |
| :--- | :--- | :--- | :--- |
| `tiempo_key` | INTEGER, PK | Clave inteligente AAAAMMDD | `TO_CHAR(fecha,'YYYYMMDD')` |
| `fecha` | DATE, UNIQUE | Fecha de la carrera | `races.date` (valores distintos) |
| `anio` | SMALLINT | Año | `EXTRACT(YEAR)` |
| `decada` | SMALLINT | Década (1950, 1960...) | `año / 10 * 10` |
| `trimestre` | SMALLINT | Trimestre 1-4 | `EXTRACT(QUARTER)` |
| `mes` | SMALLINT | Mes 1-12 | `EXTRACT(MONTH)` |
| `nombre_mes` | VARCHAR(12) | Mes en español | Arreglo Enero…Diciembre |
| `dia` | SMALLINT | Día del mes | `EXTRACT(DAY)` |
| `dia_semana` | SMALLINT | 1 = lunes … 7 = domingo | `EXTRACT(ISODOW)` |
| `nombre_dia` | VARCHAR(10) | Día en español | Arreglo Lunes…Domingo |

### 6.2 `dim_carrera`
| Columna | Tipo | Descripción | Origen / regla |
| :--- | :--- | :--- | :--- |
| `carrera_key` | SERIAL, PK | Clave subrogada | Generada |
| `race_id` | INTEGER, UNIQUE | Clave natural de la carrera | `races.raceId` |
| `temporada` | SMALLINT | Año del campeonato | `races.year` |
| `ronda` | SMALLINT | Número de carrera dentro de la temporada | `races.round` |
| `nombre_gp` | VARCHAR(100) | Nombre del Gran Premio | `races.name` |
| `fecha_carrera` | DATE | Fecha de la carrera | `races.date` |
| `circuit_id` | INTEGER | Clave natural del circuito | `circuits.circuitId` |
| `circuito_ref` | VARCHAR(50) | Código corto del circuito | `circuits.circuitRef` |
| `nombre_circuito` | VARCHAR(100) | Nombre del circuito | `circuits.name` |
| `ciudad` | VARCHAR(100) | Ciudad / localidad | `circuits.location` |
| `pais` | VARCHAR(100) | País | `circuits.country` |
| `latitud` | NUMERIC(9,6) | Latitud | `circuits.lat` |
| `longitud` | NUMERIC(9,6) | Longitud | `circuits.lng` |
| `altitud_m` | INTEGER | Altitud en metros | `ROUND(circuits.alt)` |

### 6.3 `dim_piloto`
| Columna | Tipo | Descripción | Origen / regla |
| :--- | :--- | :--- | :--- |
| `piloto_key` | SERIAL, PK | Clave subrogada | Generada |
| `driver_id` | INTEGER, UNIQUE | Clave natural | `drivers.driverId` |
| `piloto_ref` | VARCHAR(50) | Identificador textual | `drivers.driverRef` |
| `codigo` | VARCHAR(3) | Código de 3 letras (HAM, VER) | `drivers.code` (nulo en pilotos antiguos) |
| `numero_permanente` | SMALLINT | Número fijo del piloto | `drivers.number` (nulo en pilotos antiguos) |
| `nombre` | VARCHAR(60) | Nombre | `drivers.forename` |
| `apellido` | VARCHAR(60) | Apellido | `drivers.surname` |
| `nombre_completo` | VARCHAR(125) | Nombre + apellido | `forename || ' ' || surname` |
| `fecha_nacimiento` | DATE | Fecha de nacimiento | `drivers.dob` |
| `nacionalidad` | VARCHAR(50) | Nacionalidad | `drivers.nationality` |

### 6.4 `dim_escuderia`
| Columna | Tipo | Descripción | Origen / regla |
| :--- | :--- | :--- | :--- |
| `escuderia_key` | SERIAL, PK | Clave subrogada | Generada |
| `constructor_id` | INTEGER, UNIQUE | Clave natural | `constructors.constructorId` |
| `escuderia_ref` | VARCHAR(50) | Identificador textual | `constructors.constructorRef` |
| `nombre_escuderia` | VARCHAR(100) | Nombre del equipo | `constructors.name` (se corrige `&amp;` → `&`) |
| `nacionalidad` | VARCHAR(50) | Nacionalidad del equipo | `constructors.nationality` |

### 6.5 `dim_estado_carrera`
| Columna | Tipo | Descripción | Origen / regla |
| :--- | :--- | :--- | :--- |
| `estado_key` | SERIAL, PK | Clave subrogada | Generada |
| `status_id` | INTEGER, UNIQUE | Clave natural | `status.statusId` |
| `estado` | VARCHAR(60) | Texto original (Finished, Engine, +1 Lap...) | `status.status` |
| `categoria` | VARCHAR(30) | Agrupación en 4 categorías | `CASE` (ver 7) |

### 6.6 `fact_resultados_carrera`
| Columna | Tipo | Descripción | Origen / regla |
| :--- | :--- | :--- | :--- |
| `result_id` | INTEGER, PK | Dimensión degenerada | `results.resultId` |
| `tiempo_key` | INTEGER, FK | → `dim_tiempo` | Por `fecha_carrera` |
| `carrera_key` | INTEGER, FK | → `dim_carrera` | Por `raceId` |
| `piloto_key` | INTEGER, FK | → `dim_piloto` | Por `driverId` |
| `escuderia_key` | INTEGER, FK | → `dim_escuderia` | Por `constructorId` |
| `estado_key` | INTEGER, FK | → `dim_estado_carrera` | Por `statusId` |
| `puntos` | NUMERIC(5,2) | Puntos obtenidos | `COALESCE(points,0)` |
| `vueltas_completadas` | SMALLINT | Vueltas recorridas | `COALESCE(laps,0)` |
| `posicion_parrilla` | SMALLINT | Posición de salida (0 = pit lane) | `results.grid` |
| `posicion_final` | SMALLINT | Posición de llegada (NULL = no clasificado) | `results.position` |
| `posicion_orden` | SMALLINT | Orden oficial, siempre tiene valor | `results.positionOrder` |
| `tiempo_carrera_ms` | BIGINT | Tiempo total en milisegundos | `results.milliseconds` |
| `vuelta_rapida_numero` | SMALLINT | Vuelta en la que marcó su mejor tiempo | `results.fastestLap` |
| `ranking_vuelta_rapida` | SMALLINT | Puesto de su vuelta rápida en la carrera | `results.rank` |
| `tiempo_vuelta_rapida_seg` | NUMERIC(8,3) | Mejor vuelta en segundos | `fastestLapTime` `'1:27.452'` → `87.452` |
| `velocidad_vuelta_rapida_kmh` | NUMERIC(7,3) | Velocidad de la vuelta rápida | `results.fastestLapSpeed` |
| `es_victoria` | SMALLINT | 1 si ganó | `position = 1` |
| `es_podio` | SMALLINT | 1 si quedó entre los 3 primeros | `position BETWEEN 1 AND 3` |
| `es_pole` | SMALLINT | 1 si salió primero | `grid = 1` |
| `termino_carrera` | SMALLINT | 1 si terminó la carrera | `categoria = 'Terminado'` |

---

## 7. Reglas de transformación y calidad

| Regla | Dónde | Detalle |
| :--- | :--- | :--- |
| Nulos de Kaggle | Todo el ETL | `staging.limpio()`: `''` y `'\N'` → `NULL` |
| Conversión de tipos | 04 | TEXT → INTEGER, SMALLINT, NUMERIC, DATE, BIGINT |
| Entidad HTML | `dim_escuderia` | `'Lotus-Pratt &amp; Whitney'` → `'Lotus-Pratt & Whitney'` |
| Tiempo de vuelta | Hechos | Texto `m:ss.sss` → segundos numéricos |
| Agrupación de estados | `dim_estado_carrera` | **Terminado:** `Finished` y `+N Lap(s)` · **Accidente / Colisión:** accident, collision, spun off, crash, Damage, Debris · **Descalificado / Otro:** Disqualified, Withdrew, Did not start, Retired, lesiones, etc. · **Fallo Mecánico:** todo lo demás (Engine, Gearbox, Brakes...) |
| Desnormalización | `dim_carrera` | `races` + `circuits` en una sola dimensión |
| Validaciones | Final del 04 | Conteos staging vs datamart, resultados no cargados (esperado 0), hechos huérfanos (esperado 0), suma de puntos igual en ambas capas |

---

## 8. Limitaciones conocidas

- `results.csv` **no incluye las carreras sprint** (están en `sprint_results.csv`), así que desde 2021 los puntos totales pueden ser algo menores que los oficiales.
- `es_pole` se basa en la posición de parrilla; si hubo penalización, quien salió primero puede no ser quien hizo la pole en clasificación.
- `dim_tiempo` solo contiene fechas en las que hubo carrera (no es un calendario completo).
- El sistema de puntos cambió varias veces entre 1950 y 2024, por lo que comparar puntos entre épocas distintas debe hacerse con cuidado; para comparar épocas son más justos los indicadores (victorias, podios, % de carreras terminadas).

---

## 9. Preguntas de negocio que soporta el modelo

Ejemplos de preguntas que el diseño permite responder (las consultas finales están en `sql/05_consultas_bi.sql`):

| Pregunta | Dimensiones | Medidas |
| :--- | :--- | :--- |
| ¿Qué pilotos tienen más victorias y podios en la historia? | Piloto | `SUM(es_victoria)`, `SUM(es_podio)` |
| ¿Qué escudería dominó cada década? | Tiempo (década), Escudería | `SUM(es_victoria)`, `SUM(puntos)` |
| ¿Cómo ha evolucionado el % de abandonos por fallo mecánico? | Tiempo (década), Estado (categoría) | `COUNT`, `AVG(termino_carrera)` |
| ¿Qué tanto gana quien sale desde la pole? | Tiempo | `SUM(es_victoria)` filtrando `es_pole = 1` |
| ¿En qué circuitos se registran las vueltas más rápidas? | Carrera (circuito, país) | `MAX(velocidad_vuelta_rapida_kmh)` |
