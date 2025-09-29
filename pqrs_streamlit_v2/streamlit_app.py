# streamlit_app.py
import os
import unicodedata
import numpy as np
import pandas as pd
import streamlit as st
from datetime import date, timedelta

# Visualización
import plotly.express as px
import plotly.graph_objects as go

# Google Sheets (opcional)
try:
    import gspread
    from google.oauth2.service_account import Credentials
    HAS_GSHEETS = True
except Exception:
    HAS_GSHEETS = False

st.set_page_config(page_title="Dashboard PQR(S) - Experiencia del Cliente",
                   layout="wide", page_icon="📊")

# ==============================
# Sidebar: Fuente de datos
# ==============================
st.sidebar.title("⚙️ Configuración de datos")

@st.cache_data(show_spinner=False, ttl=300)
def load_from_csv_url(url: str) -> pd.DataFrame:
    """Lector robusto para CSV de Google Sheets."""
    try:
        df = pd.read_csv(url, engine="python", sep=",", quotechar='"',
                         encoding="utf-8", on_bad_lines="warn")
    except Exception:
        df = pd.DataFrame()
    if df.empty or df.shape[1] < 2:
        try:
            df = pd.read_csv(url, engine="python", sep=";", quotechar='"',
                             encoding="utf-8", on_bad_lines="warn")
        except Exception:
            pass
    # limpiar textos
    if not df.empty:
        df.columns = df.columns.map(lambda x: str(x).strip())
        obj_cols = df.select_dtypes(include="object").columns
        if len(obj_cols):
            df[obj_cols] = df[obj_cols].apply(
                lambda s: s.astype(str).str.replace(r"[\r\n]+", " ", regex=True).str.strip()
            )
    return df

@st.cache_data(show_spinner=False, ttl=300)
def load_from_gsheets(sa_json: dict, sheet_id: str, worksheet: str | None = None) -> pd.DataFrame:
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets.readonly",
        "https://www.googleapis.com/auth/drive.readonly",
    ]
    creds = Credentials.from_service_account_info(sa_json, scopes=scopes)
    gc = gspread.authorize(creds)
    sh = gc.open_by_key(sheet_id)
    ws = sh.worksheet(worksheet) if worksheet else sh.sheet1
    rows = ws.get_all_records()
    return pd.DataFrame(rows)

@st.cache_data(show_spinner=False, ttl=300)
def load_from_local(path: str) -> pd.DataFrame:
    if path.lower().endswith((".xlsx", ".xls")):
        return pd.read_excel(path)
    return pd.read_csv(path)

def read_data() -> pd.DataFrame:
    csv_url = st.secrets.get("GSHEETS_CSV_URL", None)
    if csv_url:
        st.sidebar.success("Fuente: Google Sheets (CSV publicado)")
        return load_from_csv_url(csv_url)

    if HAS_GSHEETS and "gcp_service_account" in st.secrets and "GSHEETS_SHEET_ID" in st.secrets:
        try:
            sa_json = dict(st.secrets["gcp_service_account"])
            sheet_id = st.secrets["GSHEETS_SHEET_ID"]
            worksheet = st.secrets.get("GSHEETS_WORKSHEET", None)
            st.sidebar.success("Fuente: Google Sheets API (Service Account)")
            return load_from_gsheets(sa_json, sheet_id, worksheet)
        except Exception as e:
            st.sidebar.error(f"Error con Google Sheets API: {e}")

    for candidate in ["PQRS.xlsx", "PQRS.csv", "data.xlsx", "data.csv"]:
        if os.path.exists(candidate):
            st.sidebar.warning(f"Fuente: archivo local {candidate}")
            return load_from_local(candidate)

    st.sidebar.error("No se encontró fuente de datos. Configura secrets o coloca un archivo local.")
    st.stop()

df_raw = read_data()

# Diagnóstico rápido
with st.sidebar.expander("🧪 Diagnóstico rápido", expanded=False):
    st.write("shape:", df_raw.shape)
    st.write("primeras columnas:", list(df_raw.columns)[:10])

# ==============================
# Normalización de columnas
# ==============================
def normalize_name(name: str) -> str:
    if not isinstance(name, str):
        name = str(name)
    s = name.strip().lower()
    rep = {"á":"a","é":"e","í":"i","ó":"o","ú":"u","ñ":"n","’":"","'":"","“":"","”":"","«":"","»":""}
    for k,v in rep.items():
        s = s.replace(k, v)
    s = s.replace("/", " ").replace("\\", " ").replace("-", " ")
    return " ".join(s.split()).replace(" ", "_")

df = df_raw.copy()
df.columns = [normalize_name(c) for c in df.columns]

ALIASES = {
    "radicado": ["radicado", "#", "numero", "num", "id", "numero_id"],
    "eps": ["eps"],
    "tipo": ["tipo_de_pqr", "tipo_de_solicitud", "tipo", "tipo_pqr"],
    "canal": ["canal", "canal_de_entrada"],
    "estado": ["estado", "estado_"],
    "area": ["area_asignada", "area", "area__asignada"],
    "servicio": ["servicio"],
    "clase_servicio": ["clase_de_servicio_solicitado", "clase_servicio_solicitado", "clase_de_servicio", "clase_servicio"],
    "derecho_vulnerado": ["derecho_vulnerado"],
    "motivo_queja": ["motivo_de_queja", "motivo_queja", "motivo"],
    "reincidencia": ["reincidencia"],
    "fecha_queja": ["fecha_de_queja", "fecha_recepcion_apertura", "fecha_apertura", "fecha_radicado"],
    "fecha_respuesta": ["fecha_de_respuesta", "fecha_cierre"],
    "fecha_vencimiento": ["fecha_de_vencimiento", "vencimiento"],
    "dias_demora": ["dias_de_demora", "tiempo_respuesta_dias", "dias_respuesta"],
    "mes_queja": ["mes_de_queja", "mes"],
    "mes_respuesta": ["mes_de_res", "mes_de_respuesta"],
    "satisfaccion": ["satisfaccion_con_respuesta", "csat", "nps"],
    "colaborador": ["colaborador_implicado", "colaborador"],
}
def map_columns(df_: pd.DataFrame) -> dict:
    mapping = {}
    cols = list(df_.columns)
    for target, aliases in ALIASES.items():
        for a in aliases:
            if a in cols:
                mapping[target] = a
                break
    return mapping

colmap = map_columns(df)
with st.sidebar.expander("🔗 Mapeo de columnas", expanded=False):
    st.json(colmap)

def col(tgt, default=None): 
    return colmap.get(tgt, default)

# ==============================
# Helpers de normalización de valores
# ==============================
def strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")

def clean_value(x) -> str | float:
    if pd.isna(x):
        return np.nan
    s = str(x).strip().upper()
    s = strip_accents(s)
    # normalización de plurales/sinonimos
    synonyms = {
        "FELICITACIONES": "FELICITACION",
        "FELICITACION": "FELICITACION",
        "QUEJAS": "QUEJA",
        "SOLICITUDES": "SOLICITUD",
        "SUGERENCIAS": "SUGERENCIA",
        "EN PROCESO": "EN PROCESO",
        "ACTIVA": "EN PROCESO",
        "ABIERTA": "EN PROCESO",
        "ABIERTO": "EN PROCESO",
        "FINALIZADA": "CERRADA",
        "RESPONDIDA": "CERRADA",
        "CERRADO": "CERRADA",
        "VENCIDO": "VENCIDA",
    }
    return synonyms.get(s, s)

# ==============================
# Fechas y campos derivados
# ==============================
def to_dt(s):
    if s is None: 
        return None
    return pd.to_datetime(s, errors="coerce", dayfirst=True, infer_datetime_format=True)

for k in ["fecha_queja", "fecha_respuesta", "fecha_vencimiento"]:
    c = col(k)
    if c and c in df.columns:
        df[c] = to_dt(df[c])

st.sidebar.markdown("---")
st.sidebar.subheader("📅 Parámetros de SLA")
sla_days = st.sidebar.number_input("SLA en días **(calendario)**", 1, 60, 15, 1)
use_business_days = st.sidebar.checkbox("Usar días hábiles (no calendario)", value=False)
holidays_text = st.sidebar.text_area("Festivos (YYYY-MM-DD, uno por línea)", value="")

HOLIDAYS = []
for line in holidays_text.splitlines():
    line = line.strip()
    if line:
        try:
            HOLIDAYS.append(np.datetime64(pd.to_datetime(line).date()))
        except Exception:
            pass
HOLIDAYS = np.array(HOLIDAYS) if len(HOLIDAYS) > 0 else None

TODAY = pd.to_datetime(date.today())

def business_days_diff(start, end, holidays=None):
    if pd.isna(start) or pd.isna(end): 
        return np.nan
    sd = np.datetime64(pd.to_datetime(start).date())
    ed = np.datetime64(pd.to_datetime(end).date())
    try: 
        return int(np.busday_count(sd, ed, holidays=holidays))
    except Exception: 
        return np.nan

def add_business_days(start, n, holidays=None):
    if pd.isna(start) or n is None: 
        return pd.NaT
    d = np.datetime64(pd.to_datetime(start).date())
    try:
        res = np.busday_offset(d, n, roll='forward', holidays=holidays)
        return pd.to_datetime(str(res))
    except Exception:
        return pd.NaT

def calendar_days_diff(start, end):
    if pd.isna(start) or pd.isna(end): 
        return np.nan
    return int((pd.to_datetime(end).normalize() - pd.to_datetime(start).normalize()).days)

def derive_fields(df_: pd.DataFrame) -> pd.DataFrame:
    df_ = df_.copy()
    fq, fr, fv, dd = col("fecha_queja"), col("fecha_respuesta"), col("fecha_vencimiento"), col("dias_demora")

    # --------- TIPO normalizado (robusto para acentos/plurales)
    tipo_c = col("tipo")
    if tipo_c and tipo_c in df_.columns:
        df_["tipo_norm"] = df_[tipo_c].apply(clean_value)
    else:
        df_["tipo_norm"] = np.nan

    # --------- DÍAS DE DEMORA
    if not dd or dd not in df_.columns:
        if use_business_days:
            df_["dias_demora_final"] = df_.apply(
                lambda r: business_days_diff(r.get(fq), r.get(fr) if not pd.isna(r.get(fr)) else TODAY, HOLIDAYS),
                axis=1
            )
        else:
            df_["dias_demora_final"] = df_.apply(
                lambda r: calendar_days_diff(r.get(fq), r.get(fr) if not pd.isna(r.get(fr)) else TODAY),
                axis=1
            )
    else:
        base = pd.to_numeric(df_[dd], errors="coerce")
        calc = df_.apply(
            lambda r: (business_days_diff if use_business_days else calendar_days_diff)(
                r.get(fq), r.get(fr) if not pd.isna(r.get(fr)) else TODAY,
                HOLIDAYS if use_business_days else None
            ),
            axis=1
        )
        df_["dias_demora_final"] = base.fillna(calc)

    # --------- FECHA DE VENCIMIENTO
    if not fv or fv not in df_.columns:
        if use_business_days:
            df_["fecha_venc_final"] = df_[fq].apply(lambda x: add_business_days(x, sla_days, HOLIDAYS))
        else:
            df_["fecha_venc_final"] = df_[fq].apply(lambda x: (x + pd.Timedelta(days=sla_days)) if not pd.isna(x) else pd.NaT)
    else:
        df_["fecha_venc_final"] = df_[fv]

    # --------- ESTADO UNIFICADO (Cerrada / En proceso / Vencida)
    est = col("estado")
    if est and est in df_.columns:
        est_tmp = df_[est].apply(clean_value)
    else:
        est_tmp = pd.Series([""] * len(df_))

    df_["estado_texto"] = est_tmp

    def unify_state(row):
        e = row.get("estado_texto", "")
        fv_ = row.get("fecha_venc_final")
        fr_ = row.get(fr) if fr and fr in df_.columns else pd.NaT
        if isinstance(e, str) and "VENCID" in e:
            return "Vencida"
        if not pd.isna(fr_):
            return "Cerrada"
        if not pd.isna(fv_) and TODAY > fv_:
            return "Vencida"
        # lo que no está cerrado ni vencido, está en proceso
        return "En proceso"

    df_["estado_unificado"] = df_.apply(unify_state, axis=1)

    # --------- Serie temporal
    if fq and fq in df_.columns:
        df_["fecha_queja_mes"] = pd.to_datetime(df_[fq], errors="coerce").dt.to_period("M").dt.to_timestamp()

    # --------- SLA breach (solo cerradas)
    df_["sla_breach"] = False
    mask_cerradas = df_["estado_unificado"].eq("Cerrada")
    df_.loc[mask_cerradas, "sla_breach"] = df_.loc[mask_cerradas, "dias_demora_final"] > sla_days

    # --------- Reincidencia normalizada
    rein = col("reincidencia")
    if rein and rein in df_.columns:
        df_["reincidencia_norm"] = df_[rein].apply(clean_value)
    else:
        df_["reincidencia_norm"] = np.nan

    return df_

df = derive_fields(df)

# ==============================
# Filtros globales
# ==============================
st.sidebar.markdown("---")
st.sidebar.subheader("🔎 Filtros")

fq, fr = col("fecha_queja"), col("fecha_respuesta")

def safe_minmax_date(df_, colname, fallback_days=180):
    if colname and colname in df_.columns:
        s = pd.to_datetime(df_[colname], errors="coerce")
        dmin, dmax = s.min(), s.max()
        if pd.isna(dmin) or pd.isna(dmax):
            return (date.today() - timedelta(days=fallback_days), date.today())
        return (dmin.date(), dmax.date())
    return (date.today() - timedelta(days=fallback_days), date.today())

min_d, max_d = safe_minmax_date(df, fq, 365)
start_end = st.sidebar.date_input("Rango de fechas (por fecha de queja)", value=(min_d, max_d))
if isinstance(start_end, tuple) and len(start_end) == 2:
    start, end = start_end
else:
    start, end = min_d, max_d
start = pd.to_datetime(start)
end = pd.to_datetime(end) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)

def multiselect_with_all(label, options):
    base = sorted([o for o in pd.Series(options).dropna().unique().tolist()])
    opts = ["(Todos)"] + base
    sel = st.sidebar.multiselect(label, opts, default=["(Todos)"])
    if "(Todos)" in sel or len(sel) == 0:
        return base
    return sel

eps_col   = col("eps")
tipo_col  = col("tipo")  # original, pero usaremos tipo_norm
canal_col = col("canal")
area_col  = col("area")
serv_col  = col("servicio")
clase_col = col("clase_servicio")

mask = pd.Series(True, index=df.index)
if fq and fq in df.columns:
    mask &= (df[fq] >= start) & (df[fq] <= end)

if eps_col and eps_col in df.columns:
    sel_eps = multiselect_with_all("EPS", df[eps_col])
    mask &= df[eps_col].isin(sel_eps)

if "tipo_norm" in df.columns:
    sel_tipo = multiselect_with_all("Tipo de PQR(S)", df["tipo_norm"])
    mask &= df["tipo_norm"].isin(sel_tipo)

if canal_col and canal_col in df.columns:
    sel_canal = multiselect_with_all("Canal", df[canal_col])
    mask &= df[canal_col].isin(sel_canal)

if area_col and area_col in df.columns:
    sel_area = multiselect_with_all("Área", df[area_col])
    mask &= df[area_col].isin(sel_area)

if serv_col and serv_col in df.columns:
    sel_serv = multiselect_with_all("Servicio", df[serv_col])
    mask &= df[serv_col].isin(sel_serv)

if clase_col and clase_col in df.columns:
    sel_clase = multiselect_with_all("Clase de servicio", df[clase_col])
    mask &= df[clase_col].isin(sel_clase)

df_f = df[mask].copy()

if st.sidebar.button("🔄 Actualizar ahora", type="primary"):
    st.cache_data.clear()
    st.rerun()

# ==============================
# Cabecera + KPIs
# ==============================
st.title("📊 Dashboard de PQR(S)")
st.caption("Gestión de experiencia del cliente · SLA configurable · Datos en vivo desde Google Sheets o archivo")

# Vista previa (útil para validar que todo entró bien)
with st.expander("🔍 Vista previa (primeras filas)"):
    st.dataframe(df_f.head(20), use_container_width=True)

k1, k2, k3, k4, k5 = st.columns(5)
total = len(df_f)

# Conteos robustos usando tipo_norm
def count_tipo(df_, etiqueta):
    if "tipo_norm" not in df_:
        return np.nan
    return int((df_["tipo_norm"] == etiqueta).sum())

n_quejas = count_tipo(df_f, "QUEJA")
n_fel    = count_tipo(df_f, "FELICITACION")
n_sol    = count_tipo(df_f, "SOLICITUD")
n_sug    = count_tipo(df_f, "SUGERENCIA")

with k1: st.metric("Total PQR(S)", f"{total:,}")
with k2: st.metric("Quejas", f"{0 if pd.isna(n_quejas) else n_quejas:,}")
with k3: st.metric("Felicitaciones", f"{0 if pd.isna(n_fel) else n_fel:,}")
with k4: st.metric("Solicitudes", f"{0 if pd.isna(n_sol) else n_sol:,}")
with k5: st.metric("Sugerencias", f"{0 if pd.isna(n_sug) else n_sug:,}")

c1, c2, c3, c4 = st.columns(4)
cerradas   = df_f[df_f["estado_unificado"].eq("Cerrada")]
en_proceso = df_f[df_f["estado_unificado"].eq("En proceso")]
vencidas   = df_f[df_f["estado_unificado"].eq("Vencida")]
sla_rate   = ((cerradas["sla_breach"] == False).mean()*100) if len(cerradas)>0 else np.nan
avg_days   = df_f["dias_demora_final"].mean()

with c1: st.metric("Cumplimiento SLA (cerradas)", f"{0 if pd.isna(sla_rate) else sla_rate:.1f}%"
                   , help=f"SLA: {sla_days} días {'hábiles' if use_business_days else 'calendario'}")
with c2: st.metric("En proceso", f"{len(en_proceso):,}")
with c3: st.metric("Vencidas", f"{len(vencidas):,}")
with c4: st.metric("Tiempo promedio de respuesta (días)", f"{0 if pd.isna(avg_days) else avg_days:.1f}")

# ==============================
# Tabs
# ==============================
tab_overview, tab_ops, tab_quality, tab_root, tab_eps, tab_alerts, tab_help = st.tabs([
    "Visión general", "Operación", "Calidad", "Causas (Pareto)", "EPS/Servicio", "Alertas & Data Quality", "Ayuda"
])

with tab_overview:
    colA, colB = st.columns((1,1))

    if "tipo_norm" in df_f.columns:
        tipo_cnt = df_f["tipo_norm"].fillna("N/A").value_counts().reset_index()
        tipo_cnt.columns = ["Tipo", "Cantidad"]
        colA.plotly_chart(
            px.pie(tipo_cnt, names="Tipo", values="Cantidad", hole=0.45, title="Distribución por Tipo"),
            use_container_width=True
        )

    if canal_col and canal_col in df_f.columns:
        canal_cnt = df_f[canal_col].fillna("N/A").value_counts().reset_index()
        canal_cnt.columns = ["Canal", "Cantidad"]
        colB.plotly_chart(px.bar(canal_cnt, x="Canal", y="Cantidad", title="Canal más utilizado"),
                          use_container_width=True)

    est_cnt = df_f["estado_unificado"].value_counts().reindex(["En proceso","Cerrada","Vencida"]).fillna(0).reset_index()
    est_cnt.columns = ["Estado", "Cantidad"]
    color_map = {"En proceso": "#3B82F6", "Cerrada": "#10B981", "Vencida": "#EF4444"}
    fig_est = px.bar(est_cnt, x="Estado", y="Cantidad", title="Estado actual",
                     color="Estado", category_orders={"Estado": ["En proceso","Cerrada","Vencida"]},
                     color_discrete_map=color_map)
    st.plotly_chart(fig_est, use_container_width=True)

    if "fecha_queja_mes" in df_f.columns:
        ts = df_f.groupby("fecha_queja_mes").size().reset_index(name="PQR(S)")
        st.plotly_chart(px.line(ts, x="fecha_queja_mes", y="PQR(S)", markers=True,
                                title="Tendencia mensual (por fecha de queja)"), use_container_width=True)

with tab_ops:
    if eps_col and eps_col in df_f.columns:
        eps_quejas = df_f[df_f.get("tipo_norm", "").eq("QUEJA")] if "tipo_norm" in df_f.columns else df_f.copy()
        eps_cnt = eps_quejas[eps_col].fillna("N/A").value_counts().head(20).reset_index()
        eps_cnt.columns = ["EPS", "Quejas"]
        st.plotly_chart(px.bar(eps_cnt, x="EPS", y="Quejas", title="Quejas por EPS (Top 20)"),
                        use_container_width=True)

    base_clase = df_f[clase_col] if (clase_col and clase_col in df_f.columns) else (
                 df_f[serv_col]  if (serv_col and  serv_col in df_f.columns) else None)
    if base_clase is not None:
        cls_norm = base_clase.astype(str).str.upper().str.extract(r'(AMBULATORIO|HOSPITALARIO)', expand=False).fillna("OTROS")
        cls_cnt = cls_norm.value_counts().reset_index()
        cls_cnt.columns = ["Clase", "Cantidad"]
        st.plotly_chart(px.bar(cls_cnt, x="Clase", y="Cantidad", title="Ambulatorio vs Hospitalario"),
                        use_container_width=True)

    if area_col and area_col in df_f.columns:
        ef = df_f.groupby(area_col)["dias_demora_final"].mean().sort_values(ascending=True).reset_index()
        ef.columns = ["Área", "Días promedio respuesta"]
        st.plotly_chart(px.bar(ef, x="Días promedio respuesta", y="Área", orientation="h",
                               title="Tiempo promedio por Área"), use_container_width=True)

with tab_quality:
    cols = st.columns(2)
    if eps_col and eps_col in df_f.columns:
        aux = df_f[df_f["estado_unificado"].eq("Cerrada")].copy()
        if len(aux)>0:
            grp = aux.groupby(eps_col).apply(lambda g: (g["sla_breach"]==False).mean()*100)\
                     .reset_index(name="Cumplimiento SLA %").sort_values("Cumplimiento SLA %", ascending=False)
            cols[0].plotly_chart(px.bar(grp.head(20), x=eps_col, y="Cumplimiento SLA %",
                                        title="Cumplimiento SLA por EPS (cerradas)"), use_container_width=True)
    if area_col and area_col in df_f.columns:
        aux = df_f[df_f["estado_unificado"].eq("Cerrada")].copy()
        if len(aux)>0:
            grp = aux.groupby(area_col).apply(lambda g: (g["sla_breach"]==False).mean()*100)\
                     .reset_index(name="Cumplimiento SLA %").sort_values("Cumplimiento SLA %", ascending=False)
            cols[1].plotly_chart(px.bar(grp, x="Cumplimiento SLA %", y=area_col, orientation="h",
                                        title="Cumplimiento SLA por Área (cerradas)"), use_container_width=True)

    st.markdown("### Derechos vulnerados por clase de servicio")
    for cls in ["AMBULATORIO", "HOSPITALARIO"]:
        if clase_col and clase_col in df_f.columns and col("derecho_vulnerado") and col("derecho_vulnerado") in df_f.columns:
            df_cls = df_f[df_f[clase_col].astype(str).str.upper().str.contains(cls, na=False)]
            if len(df_cls)>0:
                dv = df_cls[col("derecho_vulnerado")].dropna().astype(str).str.upper().value_counts().head(15).reset_index()
                dv.columns = ["Derecho vulnerado", "Quejas"]
                st.plotly_chart(px.bar(dv, x="Derecho vulnerado", y="Quejas",
                                       title=f"{cls}: Top derechos vulnerados"), use_container_width=True)

with tab_root:
    if "tipo_norm" in df_f.columns and col("motivo_queja") and col("motivo_queja") in df_f.columns:
        q = df_f[df_f["tipo_norm"].eq("QUEJA")]
        pareto = q[col("motivo_queja")].dropna().astype(str).str.upper().value_counts().reset_index()
        pareto.columns = ["Motivo de queja", "Quejas"]
        pareto["%"] = pareto["Quejas"]/pareto["Quejas"].sum()
        pareto["% Acum"] = pareto["%"].cumsum()
        st.plotly_chart(px.bar(pareto.head(25), x="Motivo de queja", y="Quejas",
                               title="Pareto de motivos (Top 25)"), use_container_width=True)
        fig2 = px.line(pareto.head(25), x="Motivo de queja", y="% Acum", markers=True)
        fig2.update_yaxes(tickformat=".0%")
        st.plotly_chart(fig2, use_container_width=True)

with tab_eps:
    if eps_col and eps_col in df_f.columns:
        aux = df_f.copy()
        aux["cerrada"] = aux["estado_unificado"].eq("Cerrada").astype(int)
        aux["sla_ok"] = (~aux["sla_breach"]) & aux["estado_unificado"].eq("Cerrada")
        grp = aux.groupby(eps_col).agg(
            PQRs = (eps_col, "size"),
            Quejas = ("tipo_norm", lambda s: (s=="QUEJA").sum() if "tipo_norm" in aux.columns else np.nan),
            Cerradas = ("cerrada","sum"),
            SLA_OK = ("sla_ok","sum"),
            Prom_Dias = ("dias_demora_final","mean")
        ).reset_index()
        grp["Cumpl_SLA_%"] = np.where(grp["Cerradas"]>0, grp["SLA_OK"]/grp["Cerradas"]*100, np.nan)
        st.plotly_chart(px.scatter(grp, x="Prom_Dias", y="Cumpl_SLA_%", size="PQRs", color=eps_col,
                                   title="EPS: Volumen vs Cumplimiento SLA vs Tiempo Promedio",
                                   hover_data=[eps_col, "PQRs", "Quejas", "Cerradas"]), use_container_width=True)

    if serv_col and serv_col in df_f.columns:
        sgrp = df_f.groupby(serv_col).agg(
            Quejas=("tipo_norm", lambda s: (s=="QUEJA").sum() if "tipo_norm" in df_f.columns else np.nan),
            PQRs=(serv_col,"size")
        ).reset_index().sort_values("Quejas", ascending=False).head(25)
        st.plotly_chart(px.bar(sgrp, x=serv_col, y="Quejas", title="Quejas por Servicio (Top 25)"),
                        use_container_width=True)

with tab_alerts:
    st.markdown("### ⚠️ PQR(S) vencidas")
    vencidas_cols = ["radicado", eps_col, "tipo_norm", canal_col, area_col, serv_col, col("motivo_queja")]
    vencidas_cols = [c for c in vencidas_cols if c and c in df_f.columns]
    df_alert = df_f[df_f["estado_unificado"].eq("Vencida")].copy()
    show_cols = [col("radicado", "radicado")] + vencidas_cols + ["fecha_venc_final", "dias_demora_final"]
    show_cols = list(dict.fromkeys([c for c in show_cols if c]))
    st.dataframe(df_alert[show_cols].sort_values("fecha_venc_final", ascending=True), use_container_width=True)

    st.markdown("### ⏱️ Aging del backlog (En proceso)")
    ab = df_f[df_f["estado_unificado"].eq("En proceso")].copy()
    if fq and fq in df_f.columns and len(ab)>0:
        if use_business_days:
            ab["aging"] = ab[fq].apply(lambda x: business_days_diff(x, TODAY, HOLIDAYS))
        else:
            ab["aging"] = (TODAY.normalize() - pd.to_datetime(ab[fq]).dt.normalize()).dt.days
        bins, labels = [-1, 7, 15, 30, 9999], ["0-7", "8-15", "16-30", "31+"]
        ab["bucket"] = pd.cut(ab["aging"], bins=bins, labels=labels)
        ag = ab["bucket"].value_counts().reindex(labels).fillna(0).reset_index()
        ag.columns = ["Bucket (días)", "Backlog"]
        st.plotly_chart(px.bar(ag, x="Bucket (días)", y="Backlog", title="Aging del backlog en proceso"),
                        use_container_width=True)

    st.markdown("### 🧪 Calidad de datos")
    issues = []
    if fq and fq in df.columns and fr and fr in df.columns:
        neg = df_f[(df_f[fr] < df_f[fq]) & df_f[fr].notna()]
        if len(neg)>0: issues.append(f"- {len(neg)} registros con **fecha de respuesta < fecha de queja**")
    if col("eps") and col("eps") in df_f.columns:
        miss_eps = df_f[col("eps")].isna().sum()
        if miss_eps>0: issues.append(f"- {miss_eps} registros **sin EPS**")
    if "dias_demora_final" in df_f.columns:
        neg_days = (df_f["dias_demora_final"] < 0).sum()
        if neg_days>0: issues.append(f"- {neg_days} registros con **días de demora negativos**")

    if not issues: st.success("Sin problemas críticos detectados ✅")
    else:
        for i in issues: st.warning(i)

    csv = df_f.to_csv(index=False).encode("utf-8")
    st.download_button("⬇️ Descargar CSV filtrado", data=csv, file_name="pqrs_filtrado.csv", mime="text/csv")

with tab_help:
    st.subheader("Documentación breve")
    st.markdown(f"""
**Estados**: **Cerrada**, **En proceso**, **Vencida** (se respetan o se infieren por fechas).  
**SLA**: {sla_days} días {'hábiles' if use_business_days else 'calendario'} desde la fecha de queja.  
**Fecha de vencimiento**: queja + SLA.  
**Días de demora**: queja→respuesta (cerradas) o queja→hoy (en proceso).  
**Cumplimiento de SLA**: % de cerradas dentro de SLA.  

**KPIs**: Volumen por Tipo y Canal, Estado actual y Aging, Cumplimiento SLA (global/EPS/Área), tiempos promedio, Pareto de Motivos, Derechos vulnerados por clase, Reincidencia, Calidad de datos.
""")
    st.info("Ajusta SLA, festivos y filtros en el panel lateral. Usa 'Actualizar ahora' para forzar refresco de caché.")
