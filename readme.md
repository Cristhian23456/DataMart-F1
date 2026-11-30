# 🏎️ Datamart Histórico de Fórmula 1 (1950 - 2024)

Implementación de un **Datamart analítico bajo Esquema Estrella** utilizando **PostgreSQL** (arquitectura ELT) y una **aplicación web interactiva en Python (Streamlit + Plotly)** para visualizar el modelado multidimensional, el diccionario de datos y las respuestas SQL a preguntas estratégicas del Campeonato Mundial de Fórmula 1.

---

## 👥 Equipo y División de Responsabilidades (Trabajo en Paralelo)

La asignación de roles se realizó de manera aleatoria y **100% independiente**, de modo que ningún integrante depende del avance de otro para iniciar, probar y completar sus entregables:

| Integrante | Rol Asignado | Rama Git | Responsabilidades Independientes | Archivos / Carpetas a Cargo |
| :--- | :--- | :--- | :--- | :--- |
| **Stalinn** | **Ingeniero de Datos & Base de Datos (ELT)** | `feat/db-etl` | • Crear la instancia PostgreSQL en la nube (**Supabase** o **Neon**).<br>• Escribir los scripts DDL (`staging` y `datamart`).<br>• Implementar la carga masiva de los 6 CSV (`\N` como nulos) y la transformación hacia el esquema estrella.<br>• Validar conteos e integridad referencial. | • `sql/01_create_staging.sql`<br>• `sql/02_create_datamart_ddl.sql`<br>• `sql/03_load_staging.sql`<br>• `sql/04_etl_poblar_datamart.sql` |
| **Marcelo** | **Arquitecto de Datos & Documentación** | `feat/modelos-docs` | • Redactar el contexto del problema de negocio.<br>• Diseñar el **Diagrama Relacional (3FN)** de referencia.<br>• Diseñar el **Diagrama Multidimensional (Esquema Estrella)** identificando dimensiones, tabla de hechos y medidas.<br>• Documentar el diccionario de datos. | • `assets/diagramas/diagrama_relacional.png`<br>• `assets/diagramas/esquema_estrella.png`<br>• `docs/diseno_datamart.md` |
| **Cristhian** | **Desarrollador Web BI & Analista SQL** | `feat/web-bi` | • Formular las **5 preguntas de negocio** y sus consultas SQL.<br>• Desarrollar la **aplicación web en Streamlit + Plotly**.<br>• Configurar el modo dual de conexión (lee los CSV localmente en Windows si aún no existe `.env`, o se conecta a PostgreSQL cuando esté disponible).<br>• Desplegar la web en Streamlit Cloud. | • `app/main.py`<br>• `app/db.py`<br>• `app/queries.py`<br>• `sql/05_consultas_bi.sql`<br>• `requirements.txt` |

---

## 🛠️ Requisitos y Herramientas Necesarias (Entorno Windows)

Para trabajar en el repositorio desde Windows **no es obligatorio instalar PostgreSQL localmente** si se utiliza una base gratuita en la nube (Supabase/Neon), pero sí se requiere:

1. **Git y GitHub Desktop** (o terminal Git Bash / PowerShell) para clonar y gestionar ramas.
2. **Python 3.10 o superior** (marcar la opción *"Add Python to PATH"* durante la instalación en Windows).
3. **Editor de código:** Visual Studio Code (con extensiones de Python y SQL).
4. **Cliente SQL gráfico (opcional, recomendado para Stalinn):** [DBeaver Community](https://dbeaver.io/) o pgAdmin 4 para ejecutar los scripts contra Supabase/Neon sin usar consola.
5. **Herramienta de diagramación (para Marcelo):** [draw.io (diagrams.net)](https://app.diagrams.net/) o Lucidchart para exportar los diagramas en formato `.png`.

---

## 📊 Uso de los Archivos CSV (Dataset de Kaggle)

El proyecto utiliza el dataset **Formula 1 World Championship (1950 - 2024)** disponible en Kaggle.

### 1. Archivos requeridos
Descargar el dataset desde Kaggle y extraer **únicamente estos 6 archivos CSV** dentro de la carpeta local `data/raw/`:

| Archivo CSV | Rol en el Modelo | Uso en el Proceso ELT |
| :--- | :--- | :--- |
| `results.csv` | **Tabla de Hechos origen** | Alimenta `fact_resultados_carrera` (puntos, vueltas, tiempos, parrilla, posición final y velocidad de vuelta rápida). |
| `races.csv` | **Dimensión Carrera y Tiempo** | Se fusiona con `circuits.csv` para crear `dim_carrera` y extrae fechas hacia `dim_tiempo`. |
| `circuits.csv` | **Dimensión Carrera** | Se desnormaliza dentro de `dim_carrera` (nombre, ciudad, país, latitud, longitud, altitud) para mantener un **Esquema Estrella puro**. |
| `drivers.csv` | **Dimensión Piloto** | Alimenta `dim_piloto` concatenando nombre y apellido (`nombre_completo`). |
| `constructors.csv` | **Dimensión Escudería** | Alimenta `dim_escuderia` con el nombre y nacionalidad del equipo. |
| `status.csv` | **Dimensión Estado** | Alimenta `dim_estado_carrera`, agrupando los estados en categorías (`Terminado`, `Fallo Mecánico`, `Accidente / Colisión`, `Descalificado / Otro`). |

> **⚠️ Regla importante sobre los CSV:**
> * **No subir los archivos `.csv` a GitHub:** La carpeta `data/raw/*.csv` está excluida en `.gitignore` para mantener el repositorio ligero. Cada integrante debe colocarlos manualmente en su carpeta local `data/raw/`.
> * **Manejo de valores nulos (`\N`):** Kaggle codifica los campos vacíos como `\N`. Tanto los scripts SQL (`NULL '\N'`) como la carga en Python (`na_values=['\\N']`) deben contemplar este carácter.

---

## 📁 Estructura del Repositorio

```text
f1-datamart-bi/
├── .gitignore                  # Ignora .env, entornos virtuales y archivos CSV pesados
├── .env.example                # Plantilla de conexión a PostgreSQL
├── README.md                   # Documentación general del proyecto
├── requirements.txt            # Librerías Python para la aplicación web
├── data/
│   └── raw/                    # Colocar aquí los 6 CSV de Kaggle (ignorado por Git)
│       └── .gitkeep
├── assets/
│   └── diagramas/              # Diagramas exportados en PNG (subidos por Marcelo)
│       ├── diagrama_relacional.png
│       └── esquema_estrella.png
├── docs/
│   └── diseno_datamart.md      # Contexto, arquitectura y diccionario de datos
├── sql/                        # Scripts ordenados de BD y ELT (creados por Stalinn y Cristhian)
│   ├── 01_create_staging.sql
│   ├── 02_create_datamart_ddl.sql
│   ├── 03_load_staging.sql
│   ├── 04_etl_poblar_datamart.sql
│   └── 05_consultas_bi.sql
└── app/                        # Aplicación Web Analítica (creada por Cristhian)
    ├── db.py                   # Gestor de conexión PostgreSQL + respaldo local CSV
    ├── queries.py              # Las 5 preguntas de negocio y sus sentencias SQL
    └── main.py                 # Interfaz web interactiva con Streamlit y Plotly