"""Aplicación web BI del Datamart de Fórmula 1 (Streamlit + Plotly).

Ejecutar desde la raíz del repositorio:
    streamlit run app/main.py
"""

import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))

import db  # noqa: E402
import queries as q  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
DIAGRAMAS = RAIZ / "assets" / "diagramas"
DOC_DISENO = RAIZ / "docs" / "diseno_datamart.md"

st.set_page_config(page_title="Datamart F1 · BI", page_icon="🏎️", layout="wide")


# ---------------------------------------------------------------------------
# Conexión y caché
# ---------------------------------------------------------------------------
@st.cache_resource(show_spinner="Conectando con el datamart...")
def obtener_datamart() -> db.Datamart:
    return db.Datamart()


@st.cache_data(ttl=3600, show_spinner=False)
def consultar(sql: str, params: tuple) -> pd.DataFrame:
    df = obtener_datamart().consultar(sql, dict(params))
    # Los SUM llegan como float/Decimal según el motor: se normalizan
    for col in df.columns:
        if df[col].dtype == object:
            try:
                df[col] = pd.to_numeric(df[col])
            except (ValueError, TypeError):
                pass
        if pd.api.types.is_float_dtype(df[col]) and df[col].notna().all() \
                and (df[col] % 1 == 0).all() and not col.startswith(("pct", "porcentaje")):
            df[col] = df[col].astype("int64")
    return df


def _params(p: q.Pregunta, desde: int, hasta: int, top: int) -> tuple:
    todos = {"desde": desde, "hasta": hasta, "top": top}
    return tuple(sorted((k, todos[k]) for k in p.parametros))


try:
    dm = obtener_datamart()
    resumen = consultar(q.SQL_RESUMEN, ())
except db.CSVNoEncontrados as e:
    st.title("🏎️ Datamart Histórico de Fórmula 1")
    st.error(str(e))
    st.markdown(
        """
**Cómo resolverlo (elige una opción):**

1. **Modo local CSV:** descarga el dataset *Formula 1 World Championship (1950 - 2024)*
   de Kaggle y copia `circuits.csv`, `races.csv`, `drivers.csv`, `constructors.csv`,
   `status.csv` y `results.csv` en `data/raw/`.
2. **Modo PostgreSQL:** copia `.env.example` como `.env` y completa `DATABASE_URL`
   (o, en Streamlit Cloud, agrega los *secrets*).
"""
    )
    st.stop()
except Exception as e:  # error de red, credenciales, tablas inexistentes...
    st.title("🏎️ Datamart Histórico de Fórmula 1")
    st.error(f"No se pudo consultar el datamart: {e}")
    st.info("Revisa las credenciales y que se hayan ejecutado sql/01 a sql/04 en la base.")
    st.stop()

ANIO_MIN = int(resumen.at[0, "anio_min"])
ANIO_MAX = int(resumen.at[0, "anio_max"])

# ---------------------------------------------------------------------------
# Barra lateral
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("⚙️ Filtros")
    desde, hasta = st.slider("Temporadas", ANIO_MIN, ANIO_MAX, (ANIO_MIN, ANIO_MAX))
    top = st.slider("Filas en los rankings", 5, 30, 10)
    st.divider()
    st.subheader("🔌 Fuente de datos")
    if dm.modo == "postgres":
        st.success(f"**PostgreSQL**\n\n{dm.descripcion}")
    else:
        st.info(f"**Modo local**\n\n{dm.descripcion}")
    st.caption("Si existe `.env` (o secrets) con credenciales se usa PostgreSQL; si no, los CSV de `data/raw/`.")
    if st.button("🔄 Recargar datos"):
        st.cache_data.clear()
        st.cache_resource.clear()
        st.rerun()


def bloque_pregunta(p: q.Pregunta, df: pd.DataFrame) -> None:
    st.markdown(f"### {p.pregunta}")
    st.caption(p.por_que)
    c1, c2 = st.columns(2)
    c1.markdown("**Dimensiones:** " + ", ".join(f"`{d}`" for d in p.dimensiones))
    c2.markdown("**Medidas:** " + ", ".join(f"`{m}`" for m in p.medidas))


def pie_pregunta(p: q.Pregunta, df: pd.DataFrame, params: tuple) -> None:
    with st.expander("📋 Ver tabla de resultados"):
        st.dataframe(df, use_container_width=True, hide_index=True)
        st.download_button("Descargar CSV", df.to_csv(index=False).encode("utf-8"),
                           file_name=f"{p.clave}.csv", mime="text/csv", key=f"dl_{p.clave}")
    with st.expander("🧾 Ver consulta SQL"):
        st.code(p.sql.strip(), language="sql")
        st.caption("Parámetros: " + ", ".join(f"{k} = {v}" for k, v in params))


# ---------------------------------------------------------------------------
# Encabezado
# ---------------------------------------------------------------------------
st.title("🏎️ Datamart Histórico de Fórmula 1")
st.caption(f"Esquema estrella · temporadas {ANIO_MIN}–{ANIO_MAX} · filtro activo: {desde}–{hasta}")

k = st.columns(5)
k[0].metric("Resultados (hechos)", f"{int(resumen.at[0, 'resultados']):,}")
k[1].metric("Carreras", f"{int(resumen.at[0, 'carreras']):,}")
k[2].metric("Pilotos", f"{int(resumen.at[0, 'pilotos']):,}")
k[3].metric("Escuderías", f"{int(resumen.at[0, 'escuderias']):,}")
k[4].metric("Temporadas", ANIO_MAX - ANIO_MIN + 1)

tabs = st.tabs([p.titulo for p in q.PREGUNTAS] + ["🗂️ Modelo de datos"])

# --- P1 ---------------------------------------------------------------------
with tabs[0]:
    p = q.P1_PILOTOS
    prm = _params(p, desde, hasta, top)
    df = consultar(p.sql, prm)
    bloque_pregunta(p, df)
    if df.empty:
        st.warning("Sin datos para el filtro elegido.")
    else:
        largo = df.melt(id_vars=["piloto"], value_vars=["victorias", "podios", "poles"],
                        var_name="indicador", value_name="cantidad")
        fig = px.bar(largo, x="cantidad", y="piloto", color="indicador", barmode="group",
                     orientation="h", category_orders={"piloto": df["piloto"].tolist()},
                     labels={"cantidad": "Cantidad", "piloto": "", "indicador": ""},
                     height=max(400, 38 * len(df)))
        st.plotly_chart(fig, use_container_width=True)
        lider = df.iloc[0]
        st.success(f"**{lider['piloto']}** lidera con **{lider['victorias']} victorias** y "
                   f"{lider['podios']} podios en {lider['carreras']} carreras "
                   f"({lider['pct_victorias']}% de victorias).")
    pie_pregunta(p, df, prm)

# --- P2 ---------------------------------------------------------------------
with tabs[1]:
    p = q.P2_ESCUDERIAS
    prm = _params(p, desde, hasta, top)
    df = consultar(p.sql, prm)
    bloque_pregunta(p, df)
    if df.empty:
        st.warning("Sin datos para el filtro elegido.")
    else:
        df["decada_txt"] = df["decada"].astype(str) + "s"
        fig = px.bar(df, x="decada_txt", y="victorias", color="escuderia",
                     hover_data=["podios", "puntos", "pct_victorias_decada"],
                     labels={"decada_txt": "Década", "victorias": "Victorias", "escuderia": "Escudería"},
                     height=480)
        st.plotly_chart(fig, use_container_width=True)
        lideres = df[df["puesto"] == 1][["decada_txt", "escuderia", "victorias", "pct_victorias_decada"]]
        lideres.columns = ["Década", "Escudería dominante", "Victorias", "% de victorias de la década"]
        st.markdown("**Escudería dominante por década**")
        st.dataframe(lideres, use_container_width=True, hide_index=True)
    pie_pregunta(p, df.drop(columns=["decada_txt"], errors="ignore"), prm)

# --- P3 ---------------------------------------------------------------------
with tabs[2]:
    p = q.P3_FIABILIDAD
    prm = _params(p, desde, hasta, top)
    df = consultar(p.sql, prm)
    bloque_pregunta(p, df)
    if df.empty:
        st.warning("Sin datos para el filtro elegido.")
    else:
        df["decada_txt"] = df["decada"].astype(str) + "s"
        colores = {"Terminado": "#2E8B57", "Fallo Mecánico": "#D9822B",
                   "Accidente / Colisión": "#C0392B", "Descalificado / Otro": "#7F8C8D"}
        fig = px.bar(df, x="decada_txt", y="porcentaje", color="categoria",
                     color_discrete_map=colores, text="porcentaje",
                     labels={"decada_txt": "Década", "porcentaje": "% de participaciones",
                             "categoria": "Cómo terminó"},
                     height=480)
        fig.update_traces(texttemplate="%{text:.0f}%", textposition="inside")
        fig.update_layout(yaxis_range=[0, 100])
        st.plotly_chart(fig, use_container_width=True)
        mec = df[df["categoria"] == "Fallo Mecánico"].sort_values("decada")
        if len(mec) >= 2:
            a, b = mec.iloc[0], mec.iloc[-1]
            st.success(f"Los abandonos por fallo mecánico pasaron de **{a['porcentaje']}%** en los "
                       f"{a['decada']}s a **{b['porcentaje']}%** en los {b['decada']}s.")
    pie_pregunta(p, df.drop(columns=["decada_txt"], errors="ignore"), prm)

# --- P4 ---------------------------------------------------------------------
with tabs[3]:
    p = q.P4_PARRILLA
    prm = _params(p, desde, hasta, top)
    df = consultar(p.sql, prm)
    bloque_pregunta(p, df)
    if df.empty:
        st.warning("Sin datos para el filtro elegido.")
    else:
        largo = df.melt(id_vars=["posicion_salida"], value_vars=["pct_victoria", "pct_podio"],
                        var_name="indicador", value_name="porcentaje")
        largo["indicador"] = largo["indicador"].map({"pct_victoria": "% victoria", "pct_podio": "% podio"})
        fig = px.line(largo, x="posicion_salida", y="porcentaje", color="indicador", markers=True,
                      labels={"posicion_salida": "Posición de salida", "porcentaje": "%", "indicador": ""},
                      height=450)
        fig.update_xaxes(dtick=1)
        st.plotly_chart(fig, use_container_width=True)
        pole = df[df["posicion_salida"] == 1]
        if not pole.empty:
            r = pole.iloc[0]
            st.success(f"Desde la **pole** se gana el **{r['pct_victoria']}%** de las veces y se sube "
                       f"al podio el {r['pct_podio']}% ({int(r['participaciones'])} salidas).")
        fig2 = px.bar(df, x="posicion_salida", y="posiciones_ganadas_prom",
                      labels={"posicion_salida": "Posición de salida",
                              "posiciones_ganadas_prom": "Posiciones ganadas (promedio)"},
                      title="Posiciones ganadas o perdidas en carrera (solo quienes terminan clasificados)",
                      height=380)
        fig2.update_xaxes(dtick=1)
        st.plotly_chart(fig2, use_container_width=True)
    pie_pregunta(p, df, prm)

# --- P5 ---------------------------------------------------------------------
with tabs[4]:
    p = q.P5_CIRCUITOS
    prm = _params(p, desde, hasta, top)
    df = consultar(p.sql, prm)
    bloque_pregunta(p, df)
    if df.empty:
        st.warning("Sin datos de velocidad para el filtro elegido (el dataset la registra desde 2004).")
    else:
        c1, c2 = st.columns([1, 1])
        fig = px.bar(df.sort_values("velocidad_max_kmh"), x="velocidad_max_kmh", y="circuito",
                     orientation="h", color="velocidad_prom_kmh", color_continuous_scale="Reds",
                     hover_data=["pais", "carreras", "mejor_vuelta_seg"],
                     labels={"velocidad_max_kmh": "Velocidad máxima (km/h)", "circuito": "",
                             "velocidad_prom_kmh": "Prom. km/h"},
                     height=max(400, 36 * len(df)))
        c1.plotly_chart(fig, use_container_width=True)
        mapa = px.scatter_geo(df, lat="latitud", lon="longitud", size="velocidad_max_kmh",
                              color="velocidad_max_kmh", color_continuous_scale="Reds",
                              hover_name="circuito", hover_data=["ciudad", "pais", "velocidad_max_kmh"],
                              projection="natural earth", height=450,
                              labels={"velocidad_max_kmh": "km/h"})
        c2.plotly_chart(mapa, use_container_width=True)
        r = df.iloc[0]
        st.success(f"El circuito más rápido es **{r['circuito']}** ({r['pais']}) con una vuelta rápida "
                   f"de **{r['velocidad_max_kmh']} km/h**.")
    pie_pregunta(p, df, prm)

# --- Modelo -----------------------------------------------------------------
with tabs[5]:
    st.markdown("### Esquema estrella")
    c1, c2 = st.columns(2)
    if (DIAGRAMAS / "esquema_estrella.png").exists():
        c1.image(str(DIAGRAMAS / "esquema_estrella.png"), caption="Esquema estrella (datamart)")
    if (DIAGRAMAS / "diagrama_relacional.png").exists():
        c2.image(str(DIAGRAMAS / "diagrama_relacional.png"), caption="Modelo relacional origen (3FN)")
    if DOC_DISENO.exists():
        with st.expander("📖 Documento de diseño y diccionario de datos", expanded=False):
            texto = DOC_DISENO.read_text(encoding="utf-8")
            # Las imágenes del .md usan rutas relativas; ya se muestran arriba
            texto = "\n".join(l for l in texto.splitlines() if not l.startswith("!["))
            st.markdown(texto)
