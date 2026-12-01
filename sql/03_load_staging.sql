-- =====================================================================
-- 03_load_staging.sql
-- Carga masiva de los 6 CSV de data/raw/ hacia el esquema staging.
--
-- IMPORTANTE (Supabase / Neon):
--   En una base en la nube NO sirve "COPY ... FROM 'archivo'" porque el
--   servidor no ve los archivos de tu PC. Se usa \copy de psql, que lee
--   el archivo localmente y lo envía por la conexión.
--
-- CÓMO EJECUTARLO (desde la carpeta raíz del repo, en PowerShell):
--   psql "postgresql://USUARIO:CLAVE@HOST:5432/postgres?sslmode=require" -f sql/03_load_staging.sql
--
--   Las rutas data/raw/*.csv son relativas a la carpeta desde donde
--   ejecutas psql, por eso hay que estar en la raíz del repo.
--
-- ALTERNATIVA SIN psql (DBeaver):
--   Clic derecho en cada tabla staging.* -> Import Data -> CSV.
--   Encabezado: sí. Delimitador: coma. Valor NULL: \N
--   (Si el importador no reconoce \N no pasa nada: el paso 04 lo limpia
--   con staging.limpio()).
--
-- Cada \copy debe ir en UNA sola línea (regla de psql).
-- =====================================================================

-- Los scripts están en UTF-8: se fija la codificación para que los
-- acentos (Mecánico, Colisión, Sábado...) no dependan de la consola.
SET client_encoding = 'UTF8';

\set ON_ERROR_STOP on

TRUNCATE staging.circuits, staging.races, staging.drivers,
         staging.constructors, staging.status, staging.results;

\copy staging.circuits     FROM 'data/raw/circuits.csv'     WITH (FORMAT csv, HEADER true, NULL '\N', ENCODING 'UTF8')
\copy staging.races        FROM 'data/raw/races.csv'        WITH (FORMAT csv, HEADER true, NULL '\N', ENCODING 'UTF8')
\copy staging.drivers      FROM 'data/raw/drivers.csv'      WITH (FORMAT csv, HEADER true, NULL '\N', ENCODING 'UTF8')
\copy staging.constructors FROM 'data/raw/constructors.csv' WITH (FORMAT csv, HEADER true, NULL '\N', ENCODING 'UTF8')
\copy staging.status       FROM 'data/raw/status.csv'       WITH (FORMAT csv, HEADER true, NULL '\N', ENCODING 'UTF8')
\copy staging.results      FROM 'data/raw/results.csv'      WITH (FORMAT csv, HEADER true, NULL '\N', ENCODING 'UTF8')

-- Verificación rápida de filas cargadas
SELECT 'circuits'     AS tabla, COUNT(*) AS filas FROM staging.circuits
UNION ALL SELECT 'races',        COUNT(*) FROM staging.races
UNION ALL SELECT 'drivers',      COUNT(*) FROM staging.drivers
UNION ALL SELECT 'constructors', COUNT(*) FROM staging.constructors
UNION ALL SELECT 'status',       COUNT(*) FROM staging.status
UNION ALL SELECT 'results',      COUNT(*) FROM staging.results;
