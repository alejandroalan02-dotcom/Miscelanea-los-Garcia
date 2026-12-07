import streamlit as st
import pandas as pd
from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo
import hashlib
import html
import re
import time
import traceback
import bcrypt
from supabase import create_client, Client

# ================================================================
# CONFIGURACIÓN DE LA PÁGINA
# ================================================================
st.set_page_config(
    page_title="Miscelánea Los García",
    page_icon="🏪",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ================================================================
# AJUSTES DE LA TIENDA (aquí se cambian las reglas del negocio)
# ================================================================
VERSION = "v4.0"
EMPLEADO_PUEDE_MODIFICAR = False   # True = los empleados también pueden cambiar nombres y precios
MINUTOS_INACTIVIDAD = 240          # la sesión se cierra sola tras 4 horas sin tocar nada
MAX_INTENTOS = 5                   # contraseñas incorrectas antes de bloquear
SEGUNDOS_BLOQUEO = 120             # cuánto dura el bloqueo
MOTIVOS_MERMA = ["Caducado", "Dañado / roto", "Faltante (no se sabe)", "Robo", "Consumo propio", "Otro"]

# Tipos de movimiento que se guardan en el historial
T_VENTA, T_ENTRADA, T_MERMA = "Salida (Venta)", "Entrada", "Merma"
T_CANCEL, T_AJUSTE = "Cancelación Venta", "Ajuste (Conteo)"
TIPOS_QUE_SUMAN = {T_ENTRADA, T_CANCEL, T_AJUSTE}   # el ajuste lleva su propio signo

# Hora de la tienda (el servidor de Streamlit vive en UTC, 6 horas adelante)
ZONA_MX = ZoneInfo("America/Mexico_City")
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def ahora():
    return datetime.now(ZONA_MX)


def fecha_larga(dt):
    return f"{DIAS[dt.weekday()]} {dt.day} de {MESES[dt.month - 1]} de {dt.year} · {dt:%H:%M}"


def esc(texto):
    """Limpia textos de la base de datos antes de meterlos en HTML."""
    return html.escape(str(texto if texto is not None else ""))


def dinero(x):
    try:
        return f"${float(x):,.2f}"
    except (TypeError, ValueError):
        return "—"


def sufijo_de(unidad):
    return "kg" if unidad == "Kilo" else "pz"


def num_o_none(x):
    """Convierte a número o devuelve None si está vacío / es NaN."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if v != v else v


# ================================================================
# CREDENCIALES SEGURAS
# ================================================================
try:
    SUPABASE_URL = st.secrets["SUPABASE_URL"]
    SUPABASE_KEY = st.secrets["SUPABASE_KEY"]
except (FileNotFoundError, KeyError) as e:
    st.error(f"⚠️ Credencial faltante en st.secrets: {e}")
    st.stop()


# La conexión se guarda por URL y llave: si cambias la llave en Secrets,
# se crea una conexión nueva en lugar de seguir usando la vieja.
@st.cache_resource
def conectar_supabase(url, key):
    return create_client(url, key)


supabase: Client = conectar_supabase(SUPABASE_URL, SUPABASE_KEY)


# ================================================================
# ESTILOS — TEMA OSCURO "COMMAND CENTER"
# ================================================================
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Sora:wght@300;400;500;600;700;800&display=swap');

/* ── GLOBAL ── */
/* Fondo general de la app */
.stApp {
    background-color: #0b0f19 !important;
}

/* Aplicar la fuente SOLO a textos reales y controles. 
   ¡NO PONER 'span' ni 'div' aquí para evitar romper los íconos de Streamlit! */
p, h1, h2, h3, h4, h5, h6, label, input, select, button, textarea {
    font-family: 'Sora', sans-serif !important;
}

.main .block-container {
    padding-top: 1.8rem !important;
    padding-bottom: 3rem !important;
    max-width: 1300px !important;
}

/* ── SIDEBAR ── */
section[data-testid="stSidebar"] {
    background: linear-gradient(175deg, #111827 0%, #0b0f19 100%) !important;
    border-right: 1px solid rgba(0, 210, 211, 0.12) !important;
}

section[data-testid="stSidebar"] > div {
    padding-top: 1.5rem !important;
}

section[data-testid="stSidebar"] div[role="radiogroup"] {
    gap: 2px !important;
}

section[data-testid="stSidebar"] div[role="radiogroup"] label {
    background: transparent !important;
    border-radius: 10px !important;
    padding: 10px 14px !important;
    margin: 1px 0 !important;
    font-size: 0.82rem !important;
    font-weight: 600 !important;
    color: #8892a4 !important;
    transition: all 0.18s ease !important;
    border: 1px solid transparent !important;
    cursor: pointer !important;
}

section[data-testid="stSidebar"] div[role="radiogroup"] label:hover {
    background: rgba(0, 210, 211, 0.08) !important;
    color: #00d2d3 !important;
    border-color: rgba(0, 210, 211, 0.15) !important;
    padding-left: 18px !important;
}

section[data-testid="stSidebar"] div[role="radiogroup"] label[data-checked="true"],
section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) {
    background: rgba(0, 210, 211, 0.1) !important;
    color: #00d2d3 !important;
    border-color: rgba(0, 210, 211, 0.25) !important;
}

section[data-testid="stSidebar"] div[role="radiogroup"] label span:first-child {
    display: none !important;
}

/* ── METRIC CARDS ── */
div[data-testid="stMetric"] {
    background: linear-gradient(135deg, #161b27 0%, #1a2035 100%) !important;
    border-radius: 16px !important;
    border: 1px solid rgba(0, 210, 211, 0.1) !important;
    border-left: 4px solid #00d2d3 !important;
    padding: 20px 22px !important;
    box-shadow: 0 4px 24px rgba(0, 0, 0, 0.4), 0 0 0 0 rgba(0, 210, 211, 0) !important;
    transition: transform 0.22s ease, box-shadow 0.22s ease !important;
}

div[data-testid="stMetric"]:hover {
    transform: translateY(-4px) !important;
    box-shadow: 0 12px 32px rgba(0, 0, 0, 0.5), 0 0 20px rgba(0, 210, 211, 0.1) !important;
}

div[data-testid="stMetricValue"] > div {
    color: #00d2d3 !important;
    font-size: 1.9rem !important;
    font-weight: 800 !important;
    letter-spacing: -0.02em !important;
}

div[data-testid="stMetricLabel"] > div {
    color: #8b98ab !important;
    font-size: 0.7rem !important;
    font-weight: 700 !important;
    text-transform: uppercase !important;
    letter-spacing: 0.1em !important;
}

div[data-testid="stMetricDelta"] > div {
    font-size: 0.78rem !important;
    font-weight: 600 !important;
}

/* ── TÍTULOS Y TEXTOS EXTRA ── */
h1 { color: #e6edf3 !important; font-size: 1.7rem !important; font-weight: 800 !important; letter-spacing: -0.02em !important; }
h2 { color: #e6edf3 !important; font-size: 1.35rem !important; font-weight: 700 !important; }
h3 { color: #00d2d3 !important; font-size: 1.05rem !important; font-weight: 600 !important; }
p, span, div { color: #c9d1d9; }

hr {
    border: none !important;
    border-top: 1px solid rgba(0, 210, 211, 0.08) !important;
    margin: 0.8rem 0 1.4rem 0 !important;
}

/* ── FORMS Y CONTENEDORES ── */
div[data-testid="stForm"] {
    background: #111827 !important;
    border: 1px solid rgba(0, 210, 211, 0.08) !important;
    border-radius: 18px !important;
    padding: 26px 28px !important;
    box-shadow: 0 4px 30px rgba(0, 0, 0, 0.3) !important;
}

/* ── INPUTS ── */
div[data-testid="stTextInput"] input,
div[data-testid="stNumberInput"] input {
    background: #0b0f19 !important;
    border: 1px solid rgba(0, 210, 211, 0.15) !important;
    border-radius: 9px !important;
    color: #e6edf3 !important;
    font-size: 0.88rem !important;
    font-weight: 500 !important;
    transition: border-color 0.18s !important;
}

div[data-testid="stTextInput"] input:focus,
div[data-testid="stNumberInput"] input:focus {
    border-color: #00d2d3 !important;
    box-shadow: 0 0 0 3px rgba(0, 210, 211, 0.1) !important;
}

div[data-baseweb="select"] > div {
    background: #0b0f19 !important;
    border-color: rgba(0, 210, 211, 0.15) !important;
    border-radius: 9px !important;
    color: #e6edf3 !important;
}

/* Labels de inputs */
div[data-testid="stTextInput"] label,
div[data-testid="stNumberInput"] label,
div[data-testid="stSelectbox"] label,
div[data-testid="stDateInput"] label,
div[data-testid="stRadio"] > label {
    color: #7d8fa9 !important;
    font-size: 0.78rem !important;
    font-weight: 700 !important;
    text-transform: uppercase !important;
    letter-spacing: 0.07em !important;
}

/* ── BOTONES PRINCIPALES (VERDES) ── */
button[kind="primary"] {
    background-color: #05c46b !important; /* Verde principal */
    color: white !important;
    border-radius: 8px !important;
    border: none !important;
    font-weight: 600 !important;
    font-size: 0.85rem !important;
    letter-spacing: 0.03em !important;
    padding: 0.55rem 1.6rem !important;
    transition: all 0.3s ease !important;
    box-shadow: 0 2px 12px rgba(5, 196, 107, 0.2) !important; /* Sombra verde sutil */
}

button[kind="primary"]:hover {
    background-color: #04aa5d !important; /* Verde un poco más oscuro al pasar el ratón */
    color: white !important;
    box-shadow: 0 4px 22px rgba(5, 196, 107, 0.38) !important; /* Sombra más pronunciada */
    transform: translateY(-2px) !important;
}

button[kind="primary"]:active {
    transform: translateY(0) !important;
}

/* ── BOTONES SECUNDARIOS ── */
button[kind="secondary"] {
    background: transparent !important;
    border: 1px solid rgba(0, 210, 211, 0.25) !important;
    color: #00d2d3 !important;
    font-weight: 600 !important;
    font-size: 0.85rem !important;
    border-radius: 10px !important;
    transition: all 0.18s ease !important;
}

button[kind="secondary"]:hover {
    background: rgba(0, 210, 211, 0.07) !important;
    border-color: rgba(0, 210, 211, 0.45) !important;
}

button:disabled {
    opacity: 0.3 !important;
    cursor: not-allowed !important;
}

/* ── COMPONENTES EXTRA ── */
div[data-testid="stAlert"] {
    border-radius: 10px !important;
    font-size: 0.87rem !important;
    font-weight: 500 !important;
}

div[data-testid="stDataFrame"] {
    border-radius: 14px !important;
    overflow: hidden !important;
    border: 1px solid rgba(0, 210, 211, 0.08) !important;
}

div[data-testid="stTabs"] button[role="tab"] {
    font-weight: 600 !important;
    font-size: 0.82rem !important;
    color: #8b98ab !important;
    border-radius: 8px 8px 0 0 !important;
    padding: 0.5rem 1rem !important;
    transition: color 0.18s !important;
}

div[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {
    color: #00d2d3 !important;
    border-bottom: 2px solid #00d2d3 !important;
}

label[data-testid="stCheckbox"] {
    font-size: 0.87rem !important;
    font-weight: 500 !important;
    color: #c9d1d9 !important;
    text-transform: none !important;
    letter-spacing: 0 !important;
}

div[data-testid="stSubheader"] {
    color: #e6edf3 !important;
    font-size: 1rem !important;
    font-weight: 700 !important;
}

div[data-testid="stCaptionContainer"] p {
    color: #8b98ab !important;
    font-size: 0.78rem !important;
}

::-webkit-scrollbar { width: 5px; height: 5px; }
::-webkit-scrollbar-track { background: #0b0f19; }
::-webkit-scrollbar-thumb { background: rgba(0, 210, 211, 0.2); border-radius: 10px; }
::-webkit-scrollbar-thumb:hover { background: rgba(0, 210, 211, 0.4); }

/* ── CLASES PERSONALIZADAS ── */
.login-card {
    background: linear-gradient(145deg, #111827, #161f30);
    border: 1px solid rgba(0, 210, 211, 0.12);
    border-radius: 22px;
    padding: 44px 40px 36px 40px;
    box-shadow: 0 24px 80px rgba(0, 0, 0, 0.6), 0 0 60px rgba(0, 210, 211, 0.04);
    margin-bottom: -12px;
}

.login-logo {
    text-align: center;
    font-size: 3rem;
    margin-bottom: 0.4rem;
}

.login-title {
    text-align: center;
    font-size: 1.55rem;
    font-weight: 800;
    color: #e6edf3;
    letter-spacing: -0.02em;
    margin-bottom: 0.1rem;
}

.login-sub {
    text-align: center;
    font-size: 0.75rem;
    font-weight: 600;
    color: #7c8aa0;
    text-transform: uppercase;
    letter-spacing: 0.12em;
    margin-bottom: 2rem;
}

.user-card {
    background: linear-gradient(135deg, rgba(0,210,211,0.07), rgba(0,210,211,0.03));
    border: 1px solid rgba(0, 210, 211, 0.14);
    border-radius: 13px;
    padding: 14px 16px;
    margin-bottom: 1.2rem;
}

.user-card .name {
    font-size: 0.95rem;
    font-weight: 700;
    color: #e6edf3;
    display: block;
}

.user-card .role {
    font-size: 0.68rem;
    font-weight: 700;
    color: #00d2d3;
    text-transform: uppercase;
    letter-spacing: 0.1em;
    display: block;
    margin-top: 2px;
}

.page-header {
    display: flex;
    align-items: center;
    gap: 10px;
    margin-bottom: 0.4rem;
}

.page-badge {
    background: rgba(0, 210, 211, 0.08);
    border: 1px solid rgba(0, 210, 211, 0.18);
    color: #00d2d3;
    font-size: 0.65rem;
    font-weight: 700;
    padding: 3px 10px;
    border-radius: 20px;
    text-transform: uppercase;
    letter-spacing: 0.1em;
}

.danger-card {
    background: rgba(239, 68, 68, 0.06);
    border: 1px solid rgba(239, 68, 68, 0.2);
    border-left: 4px solid #ef4444;
    border-radius: 12px;
    padding: 16px 20px;
    margin: 1rem 0;
}

.danger-card .title {
    color: #fca5a5;
    font-size: 0.82rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    margin-bottom: 6px;
}

.danger-card .producto {
    color: #e6edf3;
    font-size: 1.05rem;
    font-weight: 700;
}

.danger-card .meta {
    color: #8b98ab;
    font-size: 0.8rem;
    margin-top: 4px;
}

.nav-label {
    font-size: 0.65rem;
    font-weight: 700;
    color: #6b7a90;
    text-transform: uppercase;
    letter-spacing: 0.12em;
    padding: 0 4px;
    margin-bottom: 4px;
    display: block;
}

.version-footer {
    font-size: 0.68rem;
    color: #6b7a90;
    text-align: center;
    padding-top: 0.5rem;
}

/* ================= v4: AJUSTES NUEVOS ================= */
footer { visibility: hidden; }

.page-sub {
    color: #8b98ab;
    font-size: 0.78rem;
    font-weight: 500;
    margin: 0 0 0.2rem 2px;
    letter-spacing: 0.02em;
}

/* Botones de peligro (eliminar / cancelar) en rojo, no en verde */
.st-key-btn_eliminar button,
.st-key-btn_eliminar_usr button,
.st-key-btn_cancelar_venta button {
    background-color: #ef4444 !important;
    box-shadow: 0 2px 12px rgba(239, 68, 68, 0.25) !important;
}
.st-key-btn_eliminar button:hover,
.st-key-btn_eliminar_usr button:hover,
.st-key-btn_cancelar_venta button:hover {
    background-color: #dc2626 !important;
    box-shadow: 0 4px 22px rgba(239, 68, 68, 0.4) !important;
}

/* Ticket del punto de venta */
.ticket {
    background: linear-gradient(160deg, #111827, #141c2e);
    border: 1px dashed rgba(0, 210, 211, 0.35);
    border-radius: 16px;
    padding: 18px 20px 14px 20px;
    margin-bottom: 0.9rem;
}
.ticket .t-head {
    font-size: 0.68rem;
    font-weight: 700;
    color: #8b98ab;
    text-transform: uppercase;
    letter-spacing: 0.12em;
    margin-bottom: 8px;
}
.ticket .line {
    display: flex;
    justify-content: space-between;
    gap: 12px;
    padding: 7px 0;
    border-bottom: 1px dashed rgba(255, 255, 255, 0.07);
    font-size: 0.88rem;
    color: #e6edf3;
}
.ticket .line small { color: #8b98ab; font-size: 0.75rem; }
.ticket .total {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    padding-top: 12px;
    font-size: 1.7rem;
    font-weight: 800;
    color: #05c46b;
    letter-spacing: -0.02em;
}
.ticket .total span:first-child {
    font-size: 0.75rem;
    font-weight: 700;
    color: #8b98ab;
    text-transform: uppercase;
    letter-spacing: 0.12em;
}
.ticket-vacio {
    background: rgba(0, 210, 211, 0.04);
    border: 1px dashed rgba(0, 210, 211, 0.22);
    border-radius: 16px;
    padding: 34px 20px;
    text-align: center;
    color: #8b98ab;
    font-size: 0.9rem;
    margin-bottom: 0.9rem;
}
.cambio-ok {
    background: rgba(5, 196, 107, 0.1);
    border: 1px solid rgba(5, 196, 107, 0.3);
    border-radius: 12px;
    padding: 12px 16px;
    color: #6ee7a8;
    font-weight: 700;
    margin-bottom: 0.8rem;
}

/* Avisos en la barra lateral */
.alert-chip {
    background: rgba(245, 158, 11, 0.09);
    border: 1px solid rgba(245, 158, 11, 0.28);
    border-radius: 11px;
    padding: 9px 13px;
    font-size: 0.78rem;
    font-weight: 600;
    color: #fcd34d;
    margin-bottom: 1rem;
    line-height: 1.45;
}
.alert-chip.rojo {
    background: rgba(239, 68, 68, 0.09);
    border-color: rgba(239, 68, 68, 0.3);
    color: #fca5a5;
}

/* Tarjeta de producto elegido */
.prod-card {
    background: #111827;
    border: 1px solid rgba(0, 210, 211, 0.12);
    border-radius: 14px;
    padding: 12px 16px;
    margin: 0.2rem 0 0.9rem 0;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 10px;
    flex-wrap: wrap;
}
.prod-card .p-precio { font-size: 1.25rem; font-weight: 800; color: #05c46b; }
.prod-card .p-meta { font-size: 0.8rem; color: #8b98ab; }
.prod-card .p-meta b { color: #e6edf3; }
.prod-card.bajo { border-color: rgba(245, 158, 11, 0.4); }
.prod-card.agotado { border-color: rgba(239, 68, 68, 0.45); }

/* Botones más grandes para el dedo en celular */
button { min-height: 2.6rem; }

@media (max-width: 640px) {
    .main .block-container { padding-left: 0.8rem !important; padding-right: 0.8rem !important; padding-top: 1.2rem !important; }
    div[data-testid="stMetric"] { padding: 14px 14px !important; }
    div[data-testid="stMetricValue"] > div { font-size: 1.35rem !important; }
    div[data-testid="stForm"] { padding: 18px 16px !important; }
    .login-card { padding: 32px 22px 26px 22px; }
    h2 { font-size: 1.15rem !important; }
    .ticket .total { font-size: 1.45rem; }
}

/* Opciones de los radios (Periodo, Tipo de movimiento...) legibles, no en mayúsculas diminutas */
div[data-testid="stRadio"] div[role="radiogroup"] label {
    color: #c9d1d9;
    font-size: 0.88rem;
    font-weight: 600;
    text-transform: none;
    letter-spacing: 0;
}
section[data-testid="stSidebar"] div[role="radiogroup"] label { font-size: 0.82rem !important; }
</style>
""", unsafe_allow_html=True)


# ================================================================
# SEGURIDAD — BCRYPT + MIGRACIÓN EN CALIENTE + BLOQUEO POR INTENTOS
# ================================================================
def _hash_sha256_legacy(password):
    return hashlib.sha256(password.encode()).hexdigest()


def encriptar_bcrypt(password):
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


@st.cache_resource
def _intentos_fallidos():
    """Memoria compartida del servidor: cuenta los fallos por usuario.
    Así recargar la página ya no reinicia el bloqueo."""
    return {}


def bloqueo_restante(usuario):
    d = _intentos_fallidos().get(usuario)
    return max(0.0, d["hasta"] - time.time()) if d else 0.0


def registrar_fallo(usuario):
    registro = _intentos_fallidos()
    if len(registro) > 500:
        registro.clear()
    d = registro.setdefault(usuario, {"n": 0, "hasta": 0.0})
    d["n"] += 1
    if d["n"] >= MAX_INTENTOS:
        d["n"] = 0
        d["hasta"] = time.time() + SEGUNDOS_BLOQUEO


def limpiar_fallos(usuario):
    _intentos_fallidos().pop(usuario, None)


def verificar_login(username, password):
    res = supabase.table("usuarios").select("*").eq("username", username).execute()

    if not res.data:
        # Gasta el mismo tiempo que un usuario real para no delatar cuáles existen.
        _dummy_hash = encriptar_bcrypt("timing_guard_dummy_xyz")
        bcrypt.checkpw(b"timing_guard_dummy_xyz", _dummy_hash.encode())
        return None

    user = res.data[0]
    db_hash = user["password"]

    if len(db_hash) == 64:
        if db_hash == _hash_sha256_legacy(password):
            supabase.table("usuarios").update(
                {"password": encriptar_bcrypt(password)}
            ).eq("username", username).execute()
            return user
        return None

    try:
        if bcrypt.checkpw(password.encode(), db_hash.encode()):
            return user
    except ValueError:
        pass
    return None


def crear_usuario(username, password, rol):
    try:
        supabase.table("usuarios").insert({
            "username": username,
            "password": encriptar_bcrypt(password),
            "rol": rol
        }).execute()
        return True
    except Exception:
        return False


def cambiar_password(username, nueva_password):
    supabase.table("usuarios").update({
        "password": encriptar_bcrypt(nueva_password)
    }).eq("username", username).execute()


def eliminar_usuario(user_id):
    supabase.table("usuarios").delete().eq("id", user_id).execute()


# ================================================================
# BASE DE DATOS — LECTURA
# ================================================================
def _leer_todo(construir, tamano=1000, maximo=50000):
    """Supabase entrega máximo 1000 filas por petición; esto va pidiendo
    de mil en mil hasta traer todo. `construir` debe armar la consulta desde cero."""
    filas, ini = [], 0
    while ini < maximo:
        res = construir().range(ini, ini + tamano - 1).execute()
        lote = res.data or []
        filas.extend(lote)
        if len(lote) < tamano:
            break
        ini += tamano
    return filas


COLUMNAS_PRODUCTO = ["id", "nombre", "precio_venta", "stock", "unidad_medida", "alerta_stock"]


@st.cache_data(ttl=30)
def obtener_productos():
    filas = _leer_todo(lambda: supabase.table("productos").select("*").order("nombre").order("id"))
    df = pd.DataFrame(filas) if filas else pd.DataFrame(columns=COLUMNAS_PRODUCTO)
    if df.empty:
        return df
    df["stock"] = pd.to_numeric(df["stock"], errors="coerce").fillna(0.0)
    df["precio_venta"] = pd.to_numeric(df["precio_venta"], errors="coerce").fillna(0.0)
    df["alerta_stock"] = pd.to_numeric(df["alerta_stock"], errors="coerce").fillna(5.0)
    df["unidad_medida"] = df["unidad_medida"].fillna("Pieza")
    if "precio_costo" in df.columns:
        df["precio_costo"] = pd.to_numeric(df["precio_costo"], errors="coerce")
    if "categoria" in df.columns:
        df["categoria"] = df["categoria"].fillna("").astype(str)
    return df


def invalidar_cache():
    obtener_productos.clear()
    leer_movimientos.clear()


@st.cache_data(ttl=60)
def leer_movimientos(desde, hasta, tipos=None):
    """Movimientos entre dos fechas (incluyéndolas). Siempre regresa las columnas
    de precio y costo, aunque la base todavía no las tenga."""
    ini = f"{desde:%Y-%m-%d} 00:00:00"
    fin = f"{hasta:%Y-%m-%d} 23:59:59"

    def consulta():
        c = supabase.table("movimientos").select("*").gte("fecha", ini).lte("fecha", fin)
        if tipos:
            c = c.in_("tipo", list(tipos))
        return c.order("id", desc=True)

    filas = _leer_todo(consulta)
    df = pd.DataFrame(filas)
    if df.empty:
        return df
    for col in ("precio_unitario", "costo_unitario"):
        if col not in df.columns:
            df[col] = None
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["cantidad"] = pd.to_numeric(df["cantidad"], errors="coerce").fillna(0.0)
    df["detalle"] = df["detalle"].fillna("") if "detalle" in df.columns else ""
    f = pd.to_datetime(df["fecha"], errors="coerce")
    if getattr(f.dt, "tz", None) is not None:
        f = f.dt.tz_convert(ZONA_MX).dt.tz_localize(None)
    df["fecha_dt"] = f
    return df


# ================================================================
# BASE DE DATOS — ESCRITURA (tolera columnas que aún no existen)
# ================================================================
COLUMNAS_OPCIONALES = ("precio_unitario", "costo_unitario", "precio_costo", "categoria")


def _ejecutar(construir, payload):
    """Ejecuta una escritura. Si la base todavía no tiene alguna columna nueva
    (porque falta correr el SQL), la quita y guarda lo demás sin romper la app."""
    p = dict(payload)
    for _ in range(len(COLUMNAS_OPCIONALES) + 1):
        try:
            return construir(p).execute()
        except Exception as e:
            texto = str(e)
            faltan = [c for c in COLUMNAS_OPCIONALES if c in p and c in texto]
            if not faltan:
                raise
            for c in faltan:
                p.pop(c)
    raise RuntimeError("No se pudo guardar: columnas inconsistentes.")


def registrar_auditoria(producto_id, producto_nombre, tipo, cantidad, usuario,
                        detalle="", precio=None, costo=None):
    fila = {
        "producto_id": producto_id,
        "producto_nombre": producto_nombre,
        "tipo": tipo,
        "cantidad": float(cantidad),
        "usuario": usuario,
        "detalle": detalle,
        "fecha": ahora().strftime("%Y-%m-%d %H:%M:%S")
    }
    if precio is not None:
        fila["precio_unitario"] = float(precio)
    if costo is not None:
        fila["costo_unitario"] = float(costo)
    _ejecutar(lambda p: supabase.table("movimientos").insert(p), fila)
    leer_movimientos.clear()


def nombre_ocupado(nombre, excluir_id=None):
    res = supabase.table("productos").select("id").eq("nombre", nombre).execute()
    return any(int(r["id"]) != excluir_id for r in (res.data or []))


def agregar_producto(nombre, precio, costo, categoria, unidad, alerta, existencia, usuario):
    datos = {
        "nombre": nombre,
        "precio_venta": float(precio),
        "stock": 0.0,
        "unidad_medida": unidad,
        "alerta_stock": float(alerta),
    }
    if costo:
        datos["precio_costo"] = float(costo)
    if categoria:
        datos["categoria"] = categoria
    res = _ejecutar(lambda p: supabase.table("productos").insert(p), datos)
    prod_id = res.data[0]["id"]
    extra = f" | Costo: ${costo:.2f}" if costo else ""
    extra += f" | Categoría: {categoria}" if categoria else ""
    registrar_auditoria(prod_id, nombre, "Alta Producto", 0, usuario,
                        f"Precio: ${precio:.2f} | Unidad: {unidad} | Alerta: {alerta:g}{extra}")
    if existencia and existencia > 0:
        registrar_movimiento(prod_id, nombre, T_ENTRADA, existencia, usuario,
                             costo=costo or None, detalle="Existencia inicial")
    invalidar_cache()


def modificar_producto(producto_id, viejo, nuevo, usuario):
    """`viejo` y `nuevo` son diccionarios con: nombre, precio_venta, precio_costo,
    categoria, unidad_medida, alerta_stock."""
    cambios = {
        "nombre": nuevo["nombre"],
        "precio_venta": float(nuevo["precio_venta"]),
        "unidad_medida": nuevo["unidad_medida"],
        "alerta_stock": float(nuevo["alerta_stock"]),
    }
    if "precio_costo" in nuevo:
        cambios["precio_costo"] = nuevo["precio_costo"]
    if "categoria" in nuevo:
        cambios["categoria"] = nuevo["categoria"]
    _ejecutar(lambda p: supabase.table("productos").update(p).eq("id", producto_id), cambios)

    detalles = []
    if viejo["nombre"] != nuevo["nombre"]:
        detalles.append(f"Nombre: {viejo['nombre']} → {nuevo['nombre']}")
    if round(float(viejo["precio_venta"]), 4) != round(float(nuevo["precio_venta"]), 4):
        detalles.append(f"Precio: ${float(viejo['precio_venta']):.2f} → ${float(nuevo['precio_venta']):.2f}")
    if "precio_costo" in nuevo and (num_o_none(viejo.get("precio_costo")) or 0) != (nuevo["precio_costo"] or 0):
        detalles.append(f"Costo: {dinero(viejo.get('precio_costo'))} → {dinero(nuevo['precio_costo'])}")
    if "categoria" in nuevo and (viejo.get("categoria") or "") != (nuevo["categoria"] or ""):
        detalles.append(f"Categoría: {viejo.get('categoria') or '—'} → {nuevo['categoria'] or '—'}")
    if viejo["unidad_medida"] != nuevo["unidad_medida"]:
        detalles.append(f"Unidad: {viejo['unidad_medida']} → {nuevo['unidad_medida']}")
    if round(float(viejo["alerta_stock"]), 4) != round(float(nuevo["alerta_stock"]), 4):
        detalles.append(f"Alerta: {float(viejo['alerta_stock']):g} → {float(nuevo['alerta_stock']):g}")

    if detalles:
        registrar_auditoria(producto_id, nuevo["nombre"], "Modificación", 0, usuario, " | ".join(detalles))
    invalidar_cache()
    return bool(detalles)


def actualizar_costo(producto_id, costo):
    _ejecutar(lambda p: supabase.table("productos").update(p).eq("id", producto_id),
              {"precio_costo": float(costo)})
    invalidar_cache()


_SIN_FUNCION = object()


def _ajustar_stock_atomico(producto_id, delta):
    """Suma o resta existencias en un solo paso dentro de la base de datos.
    Devuelve el stock nuevo, None si no alcanzó, o _SIN_FUNCION si falta la función SQL."""
    try:
        res = supabase.rpc("ajustar_stock", {"p_id": int(producto_id), "p_delta": float(delta)}).execute()
    except Exception as e:
        texto = str(e)
        if "ajustar_stock" in texto or "PGRST202" in texto or "Could not find the function" in texto:
            return _SIN_FUNCION
        raise
    dato = res.data
    if isinstance(dato, list):
        dato = dato[0] if dato else None
    if isinstance(dato, dict):
        dato = next(iter(dato.values()), None)
    return None if dato is None else float(dato)


def _stock_actual(producto_id):
    res = supabase.table("productos").select("stock").eq("id", producto_id).execute()
    return float(res.data[0]["stock"] or 0) if res.data else 0.0


def registrar_movimiento(producto_id, nombre, tipo, cantidad, usuario,
                         precio=None, costo=None, detalle=""):
    """Cambia la existencia y deja la huella en el historial.
    Devuelve (True, stock_nuevo) o (False, stock_actual) si no alcanzó.
    En T_AJUSTE la cantidad lleva signo (+ sube, − baja)."""
    delta = cantidad if tipo in TIPOS_QUE_SUMAN else -cantidad
    nuevo_stock = _ajustar_stock_atomico(producto_id, delta)

    if nuevo_stock is _SIN_FUNCION:
        # Respaldo por si aún no se crea la función en Supabase (método anterior).
        stock_real = _stock_actual(producto_id)
        if stock_real + delta < -1e-9:
            return False, stock_real
        nuevo_stock = stock_real + delta
        supabase.table("productos").update({"stock": float(nuevo_stock)}).eq("id", producto_id).execute()
    elif nuevo_stock is None:
        return False, _stock_actual(producto_id)

    registrar_auditoria(producto_id, nombre, tipo, cantidad, usuario,
                        detalle=detalle, precio=precio, costo=costo)
    invalidar_cache()
    return True, nuevo_stock


def cobrar_carrito(carrito, usuario):
    """Cobra todos los renglones del ticket. Regresa (folio, cobrados, fallidos);
    cada fallido lleva el motivo para mostrárselo a quien vende."""
    folio = ahora().strftime("%y%m%d-%H%M%S")
    cobrados, fallidos = [], []
    for it in carrito:
        try:
            ok, stock_nuevo = registrar_movimiento(
                it["id"], it["nombre"], T_VENTA, it["cant"], usuario,
                precio=it["precio"], costo=it.get("costo"), detalle=f"Ticket {folio}")
        except Exception as e:
            fallidos.append((it, f"error de conexión ({type(e).__name__})"))
            continue
        if ok:
            cobrados.append(it)
        else:
            fallidos.append((it, f"solo hay {stock_nuevo:g} {it['suf']}"))
    return folio, cobrados, fallidos


def cancelar_venta(mov, usuario, motivo=""):
    """Anula una venta: regresa la mercancía al inventario y deja una
    'Cancelación' que resta el importe en los reportes. Nunca borra nada."""
    mid = int(mov["id"])
    previa = supabase.table("movimientos").select("id").eq("tipo", T_CANCEL) \
        .ilike("detalle", f"%mov #{mid} %").execute()
    if previa.data:
        return False, "Esa venta ya estaba cancelada."
    ok, _ = registrar_movimiento(
        int(mov["producto_id"]), mov["producto_nombre"], T_CANCEL, float(mov["cantidad"]), usuario,
        precio=num_o_none(mov.get("precio_unitario")), costo=num_o_none(mov.get("costo_unitario")),
        detalle=f"Cancela venta mov #{mid} · {mov['fecha']}" + (f" · {motivo}" if motivo else ""))
    if not ok:
        return False, "No se pudo regresar al inventario (¿el producto ya fue eliminado?)."
    return True, ""


def eliminar_producto(producto_id, nombre, usuario):
    supabase.table("productos").delete().eq("id", producto_id).execute()
    registrar_auditoria(producto_id, nombre, "Eliminación", 0, usuario, "Producto borrado del sistema")
    invalidar_cache()


# ================================================================
# AYUDAS DE PANTALLA
# ================================================================
def avisar(tipo, texto):
    """Deja un mensaje para mostrarlo después del siguiente refresco de pantalla
    (así no se pierde cuando la página se recarga tras guardar)."""
    st.session_state["_aviso"] = (tipo, texto)


def mostrar_aviso():
    a = st.session_state.pop("_aviso", None)
    if a:
        {"success": st.success, "error": st.error,
         "warning": st.warning, "info": st.info}.get(a[0], st.info)(a[1])


def selector_producto(df, etiqueta, key):
    """Lista de productos que elige por ID (así dos nombres iguales no se confunden)."""
    ids = df["id"].astype(int).tolist()
    nombres = dict(zip(ids, df["nombre"]))
    repetidos = df["nombre"].value_counts()

    def mostrar(pid):
        n = nombres[pid]
        return f"{n}  ·  #{pid}" if repetidos.get(n, 0) > 1 else n

    pid = st.selectbox(etiqueta, ids, format_func=mostrar, key=key)
    return pid, df.loc[df["id"].astype(int) == pid].iloc[0]


def tarjeta_producto(d):
    """Resumen visual del producto elegido: precio, existencia y estado."""
    stock, alerta = float(d["stock"]), float(d["alerta_stock"])
    suf = sufijo_de(d.get("unidad_medida"))
    clase = "agotado" if stock <= 0 else ("bajo" if stock <= alerta else "")
    estado = "🔴 Agotado" if stock <= 0 else ("🟠 Por surtir" if stock <= alerta else "🟢 Disponible")
    st.markdown(f"""
        <div class="prod-card {clase}">
            <div><div class="p-precio">{dinero(d['precio_venta'])}</div>
                 <div class="p-meta">por {'kilo' if suf == 'kg' else 'pieza'}</div></div>
            <div class="p-meta">Existencia: <b>{stock:g} {suf}</b> · Mínimo: {alerta:g}<br>{estado}</div>
        </div>
    """, unsafe_allow_html=True)


def selector_rango(key, defecto=0):
    """Periodo rápido (Hoy, Ayer, 7 días, Mes) o fechas a elegir. Regresa (desde, hasta)."""
    hoy = ahora().date()
    opcion = st.radio("Periodo", ["Hoy", "Ayer", "Últimos 7 días", "Este mes", "Elegir fechas"],
                      horizontal=True, index=defecto, key=f"rango_{key}")
    if opcion == "Hoy":
        return hoy, hoy
    if opcion == "Ayer":
        ayer = hoy - timedelta(days=1)
        return ayer, ayer
    if opcion == "Últimos 7 días":
        return hoy - timedelta(days=6), hoy
    if opcion == "Este mes":
        return hoy.replace(day=1), hoy
    r = st.date_input("Del … al …", value=(hoy - timedelta(days=6), hoy),
                      key=f"fechas_{key}", format="DD/MM/YYYY")
    if isinstance(r, (tuple, list)):
        if len(r) == 2:
            return r[0], r[1]
        if len(r) == 1:
            return r[0], r[0]
        return hoy, hoy
    return r, r


def csv_bytes(df):
    """CSV que Excel abre bien (con acentos)."""
    return df.to_csv(index=False).encode("utf-8-sig")


def estado_stock(stock, alerta):
    if stock <= 0:
        return "🔴 AGOTADO"
    if stock <= alerta:
        return "🟠 POR SURTIR"
    return "🟢 OK"


# ================================================================
# PÁGINAS DE LA APLICACIÓN
# (usan: usuario_sesion, es_admin, df_productos, tiene_costo, tiene_cat)
# ================================================================
def _categorias():
    if not tiene_cat or df_productos.empty:
        return []
    return sorted(c for c in df_productos["categoria"].dropna().unique().tolist() if str(c).strip())


def _cantidad_input(etiqueta, unidad, key):
    es_kilo = unidad == "Kilo"
    return st.number_input(
        f"{etiqueta} ({sufijo_de(unidad)})",
        min_value=0.01 if es_kilo else 1.0,
        step=0.25 if es_kilo else 1.0,
        value=0.25 if es_kilo else 1.0,
        key=key
    )


# ────────────────────────────────────────────────────────────────
# 🛒 PUNTO DE VENTA
# ────────────────────────────────────────────────────────────────
def pag_punto_venta():
    df = df_productos
    if df.empty:
        st.warning("Primero agrega productos al inventario.")
        return

    carrito = st.session_state.setdefault("carrito", [])
    n = st.session_state.setdefault("pv_n", 0)
    izq, der = st.columns([1.1, 1])

    with izq:
        st.markdown("### Agregar al ticket")
        pid, d = selector_producto(df, "Producto", "pv_producto")
        unidad = d["unidad_medida"]
        suf = sufijo_de(unidad)
        tarjeta_producto(d)

        ya_en_ticket = sum(i["cant"] for i in carrito if i["id"] == pid)
        disponible = float(d["stock"]) - ya_en_ticket
        cant = _cantidad_input("Cantidad", unidad, f"pv_cant_{unidad}")

        if st.button("➕ Agregar al ticket", type="primary", width="stretch", key="pv_agregar"):
            if float(d["precio_venta"]) <= 0:
                st.error("Este producto no tiene precio. Ponle precio en **Modificar Producto**.")
            elif cant > disponible + 1e-9:
                st.error(f"❌ Solo quedan **{max(disponible, 0):g} {suf}** disponibles de {d['nombre']}.")
            else:
                existente = next((i for i in carrito if i["id"] == pid), None)
                if existente:
                    existente["cant"] = round(existente["cant"] + cant, 3)
                else:
                    carrito.append({
                        "id": int(pid), "nombre": d["nombre"], "cant": float(cant),
                        "precio": float(d["precio_venta"]), "suf": suf,
                        "costo": num_o_none(d.get("precio_costo")),
                    })
                st.rerun()

    with der:
        st.markdown("### Ticket")
        if not carrito:
            st.markdown('<div class="ticket-vacio">🧾 El ticket está vacío.<br>'
                        'Elige un producto y presiona <b>Agregar</b>.</div>', unsafe_allow_html=True)
            return

        total = sum(i["cant"] * i["precio"] for i in carrito)
        lineas = "".join(
            f'<div class="line"><span>{esc(i["nombre"])} <small>· {i["cant"]:g} {i["suf"]} × {dinero(i["precio"])}</small></span>'
            f'<span>{dinero(i["cant"] * i["precio"])}</span></div>'
            for i in carrito
        )
        st.markdown(
            f'<div class="ticket"><div class="t-head">Ticket en curso · {len(carrito)} renglón(es)</div>'
            f'{lineas}<div class="total"><span>Total</span><span>{dinero(total)}</span></div></div>',
            unsafe_allow_html=True
        )

        q1, q2 = st.columns([3, 1])
        with q1:
            idx = st.selectbox(
                "Quitar un renglón", list(range(len(carrito))),
                format_func=lambda k: f"{carrito[k]['nombre']} × {carrito[k]['cant']:g}",
                key=f"pv_quitar_{len(carrito)}", label_visibility="collapsed"
            )
        with q2:
            if st.button("Quitar", width="stretch", key="pv_quitar_btn"):
                carrito.pop(idx)
                st.rerun()

        recibido = st.number_input("Efectivo recibido ($) — opcional, para calcular el cambio",
                                   min_value=0.0, step=10.0, value=0.0, key=f"pv_recibido_{n}")
        if recibido > 0:
            if recibido >= total - 0.005:
                st.markdown(f'<div class="cambio-ok">💵 Cambio: {dinero(recibido - total)}</div>',
                            unsafe_allow_html=True)
            else:
                st.warning(f"Faltan {dinero(total - recibido)} para completar el pago.")

        b1, b2 = st.columns([2, 1])
        with b1:
            cobrar = st.button(f"✅ Cobrar {dinero(total)}", type="primary", width="stretch", key="pv_cobrar")
        with b2:
            vaciar = st.button("🧹 Vaciar", width="stretch", key="pv_vaciar")

        if vaciar:
            st.session_state["carrito"] = []
            st.rerun()

        if cobrar:
            if 0 < recibido < total - 0.005:
                st.error("El efectivo recibido no alcanza para el total.")
            else:
                with st.spinner("Cobrando..."):
                    folio, cobrados, fallidos = cobrar_carrito(carrito, usuario_sesion)
                cobrado = sum(i["cant"] * i["precio"] for i in cobrados)
                st.session_state["carrito"] = [it for it, _ in fallidos]
                st.session_state["pv_n"] = n + 1
                if cobrados and not fallidos:
                    msg = f"✅ Venta cobrada · Ticket {folio} · Total {dinero(cobrado)}"
                    if recibido > 0 and recibido >= cobrado:
                        msg += f" · Cambio {dinero(recibido - cobrado)}"
                    avisar("success", msg)
                elif cobrados:
                    fallas = "; ".join(f"{it['nombre']} ({motivo})" for it, motivo in fallidos)
                    avisar("warning", f"Se cobraron {len(cobrados)} renglón(es) por {dinero(cobrado)}, "
                                      f"pero NO se pudo: {fallas}. Siguen en el ticket.")
                else:
                    fallas = "; ".join(f"{it['nombre']} ({motivo})" for it, motivo in fallidos)
                    avisar("error", f"No se pudo cobrar: {fallas}.")
                st.rerun()


# ────────────────────────────────────────────────────────────────
# 📊 INVENTARIO
# ────────────────────────────────────────────────────────────────
def pag_inventario():
    df = df_productos
    if df.empty:
        st.info("💡 El inventario está vacío. Ve a **Nuevo Producto** para empezar.")
        return

    stock = df["stock"].astype(float)
    alerta = df["alerta_stock"].astype(float)
    precio = df["precio_venta"].astype(float)
    agotados = int((stock <= 0).sum())
    por_surtir = int(((stock > 0) & (stock <= alerta)).sum())

    c1, c2, c3, c4 = st.columns(4)
    with c1: st.metric("Productos registrados", len(df))
    with c2: st.metric("🔴 Agotados", agotados)
    with c3: st.metric("🟠 Por surtir", por_surtir)
    with c4: st.metric("Valor a precio de venta", dinero((precio * stock).sum()))

    if es_admin and tiene_costo:
        con_costo = df[df["precio_costo"].notna()]
        valor_costo = float((con_costo["precio_costo"] * con_costo["stock"]).sum())
        valor_venta = float((con_costo["precio_venta"] * con_costo["stock"]).sum())
        m1, m2, m3 = st.columns(3)
        with m1: st.metric("Valor a costo (lo que invertiste)", dinero(valor_costo))
        with m2: st.metric("Ganancia potencial", dinero(valor_venta - valor_costo))
        with m3: st.metric("Productos con costo capturado", f"{len(con_costo)} de {len(df)}")
    elif es_admin and not tiene_costo:
        st.info("💡 Para ver costos y ganancias, corre el archivo **actualizar_base_de_datos_v4.sql** en Supabase.")

    st.markdown("<br>", unsafe_allow_html=True)

    cats = _categorias()
    f1, f2, f3, f4 = st.columns([2, 1.2, 1.2, 1.2])
    with f1:
        busqueda = st.text_input("🔍 Buscar producto", placeholder="Escribe parte del nombre", key="inv_busq")
    with f2:
        cat_sel = st.selectbox("Categoría", ["Todas"] + cats, key="inv_cat") if cats else "Todas"
    with f3:
        mostrar = st.selectbox("Mostrar", ["Todos", "Por surtir y agotados", "Solo agotados", "Solo con existencia"],
                               key="inv_mostrar")
    with f4:
        orden = st.selectbox("Ordenar por", ["Nombre", "Más urgentes primero", "Mayor valor en estante"],
                             key="inv_orden")

    v = df.copy()
    if busqueda.strip():
        v = v[v["nombre"].str.contains(busqueda.strip().upper(), na=False, regex=False)]
    if cat_sel != "Todas":
        v = v[v["categoria"] == cat_sel]
    if mostrar == "Por surtir y agotados":
        v = v[v["stock"] <= v["alerta_stock"]]
    elif mostrar == "Solo agotados":
        v = v[v["stock"] <= 0]
    elif mostrar == "Solo con existencia":
        v = v[v["stock"] > 0]

    if v.empty:
        st.info("No hay productos con ese filtro.")
        return

    v = v.copy()
    v["Estado"] = [estado_stock(s, a) for s, a in zip(v["stock"], v["alerta_stock"])]
    v["Existencia"] = [f"{s:g} {sufijo_de(u)}" for s, u in zip(v["stock"], v["unidad_medida"])]
    v["_valor"] = v["stock"] * v["precio_venta"]
    v["_urg"] = (v["stock"] - v["alerta_stock"])
    if orden == "Más urgentes primero":
        v = v.sort_values(["_urg", "nombre"])
    elif orden == "Mayor valor en estante":
        v = v.sort_values("_valor", ascending=False)

    tabla = pd.DataFrame({"Producto": v["nombre"].values})
    if cats:
        tabla["Categoría"] = v["categoria"].replace("", "—").values
    tabla["Precio"] = v["precio_venta"].astype(float).values
    if es_admin and tiene_costo:
        tabla["Costo"] = v["precio_costo"].values
        tabla["Margen %"] = ((v["precio_venta"] - v["precio_costo"]) / v["precio_venta"] * 100).values
    tabla["Existencia"] = v["Existencia"].values
    tabla["Estado"] = v["Estado"].values
    tabla["Se vende por"] = v["unidad_medida"].values

    def resaltar(row):
        if row["Estado"].startswith("🔴"):
            return ["background-color:rgba(239,68,68,0.12);color:#fca5a5;font-weight:700"] * len(row)
        if row["Estado"].startswith("🟠"):
            return ["background-color:rgba(245,158,11,0.10);color:#fcd34d;font-weight:600"] * len(row)
        return [""] * len(row)

    config = {"Precio": st.column_config.NumberColumn(format="$%.2f")}
    if "Costo" in tabla.columns:
        config["Costo"] = st.column_config.NumberColumn(format="$%.2f")
        config["Margen %"] = st.column_config.NumberColumn(format="%.0f%%")

    st.dataframe(tabla.style.apply(resaltar, axis=1), width="stretch", hide_index=True, column_config=config)
    st.caption(f"Mostrando **{len(v)}** de {len(df)} productos.")

    pendientes = df[df["stock"] <= df["alerta_stock"]].copy()
    if not pendientes.empty:
        st.warning(f"⚠️ **{len(pendientes)} producto(s)** están en su mínimo o por debajo "
                   f"({agotados} agotados).")
        lista = pd.DataFrame({
            "Producto": pendientes["nombre"].values,
            "Existencia": pendientes["stock"].values,
            "Mínimo": pendientes["alerta_stock"].values,
            "Unidad": pendientes["unidad_medida"].values,
            "Sugerido a comprar (para llegar al doble del mínimo)":
                (pendientes["alerta_stock"] * 2 - pendientes["stock"]).clip(lower=0).values,
        })
        st.download_button("⬇️ Descargar lista para surtir (Excel/CSV)", csv_bytes(lista),
                           file_name=f"lista_para_surtir_{ahora():%Y-%m-%d}.csv", mime="text/csv",
                           key="dl_surtir")


# ────────────────────────────────────────────────────────────────
# 📦 RESURTIR Y MERMAS
# ────────────────────────────────────────────────────────────────
def pag_resurtir():
    df = df_productos
    if df.empty:
        st.warning("Primero agrega productos al inventario.")
        return

    pid, d = selector_producto(df, "Producto", "mov_producto")
    unidad = d["unidad_medida"]
    suf = sufijo_de(unidad)
    precio_v = float(d["precio_venta"])
    costo_actual = num_o_none(d.get("precio_costo"))
    tarjeta_producto(d)

    tipo_ui = st.radio("¿Qué pasó?", ["📥 Entrada (llegó mercancía)", "🗑️ Merma (se perdió o se dañó)"],
                       horizontal=True, key="mov_tipo")
    es_entrada = tipo_ui.startswith("📥")
    st.caption("Las ventas se registran en **🛒 Punto de Venta**. Si te equivocaste en una venta, "
               "pídele a un administrador que la cancele en Historial."
               if not es_admin else
               "Las ventas se registran en **🛒 Punto de Venta**. Para deshacer una venta usa Historial → Cancelar una venta.")

    with st.form("form_movimiento"):
        cantidad = _cantidad_input("Cantidad", unidad, f"mov_cant_{unidad}")

        costo_compra = 0.0
        motivo = None
        if es_entrada and es_admin and tiene_costo:
            costo_compra = st.number_input(
                "Costo de compra por unidad ($) — opcional", min_value=0.0, step=0.5,
                value=float(costo_actual or 0.0), key=f"mov_costo_{pid}")
        if not es_entrada:
            motivo = st.selectbox("Motivo", MOTIVOS_MERMA, key="mov_motivo")
        nota = st.text_input("Nota (opcional)", placeholder="Ej: proveedor, lote, quién se lo llevó...",
                             key="mov_nota")

        if st.form_submit_button("✅ Confirmar", type="primary", width="stretch"):
            nota_l = nota.strip()
            with st.spinner("Procesando..."):
                if es_entrada:
                    costo_reg = costo_compra if costo_compra > 0 else None
                    ok, stock_nuevo = registrar_movimiento(
                        pid, d["nombre"], T_ENTRADA, cantidad, usuario_sesion,
                        costo=costo_reg, detalle=nota_l)
                    if ok and costo_reg and tiene_costo and abs(costo_reg - (costo_actual or 0)) > 1e-9:
                        actualizar_costo(pid, costo_reg)
                else:
                    detalle = f"Motivo: {motivo}" + (f" · {nota_l}" if nota_l else "")
                    ok, stock_nuevo = registrar_movimiento(
                        pid, d["nombre"], T_MERMA, cantidad, usuario_sesion,
                        precio=precio_v, costo=costo_actual, detalle=detalle)
            if ok:
                if es_entrada:
                    aviso = f"✅ **Entrada** de {cantidad:g} {suf} de {d['nombre']}. Existencia ahora: **{stock_nuevo:g} {suf}**"
                    if costo_compra > 0 and costo_compra >= precio_v:
                        aviso += f" · ⚠️ OJO: el costo ({dinero(costo_compra)}) es igual o mayor al precio de venta."
                    avisar("success", aviso)
                else:
                    avisar("success", f"✅ **Merma** registrada: {cantidad:g} {suf} de {d['nombre']} ({motivo}). "
                                      f"Existencia ahora: **{stock_nuevo:g} {suf}**")
                st.rerun()
            else:
                st.error(f"❌ No hay tanta existencia. Disponible: **{stock_nuevo:g} {suf}**.")


# ────────────────────────────────────────────────────────────────
# 📋 CONTEO DE INVENTARIO
# ────────────────────────────────────────────────────────────────
def pag_conteo():
    df = df_productos
    if df.empty:
        st.warning("No hay productos para contar.")
        return

    st.markdown("Cuenta lo que realmente hay en el estante y escríbelo en **Conteo físico**. "
                "Lo que dejes vacío **no se modifica**. Al guardar, el sistema ajusta la existencia "
                "y deja constancia en el historial.")

    cats = _categorias()
    f1, f2 = st.columns([2, 1])
    with f1:
        busq = st.text_input("🔍 Filtrar producto", placeholder="Escribe parte del nombre", key="cnt_busq")
    with f2:
        cat = st.selectbox("Categoría", ["Todas"] + cats, key="cnt_cat") if cats else "Todas"

    v = df
    if busq.strip():
        v = v[v["nombre"].str.contains(busq.strip().upper(), na=False, regex=False)]
    if cat != "Todas":
        v = v[v["categoria"] == cat]
    if v.empty:
        st.info("No hay productos con ese filtro.")
        return

    base = pd.DataFrame({
        "ID": v["id"].astype(int).values,
        "Producto": v["nombre"].values,
        "Unidad": [sufijo_de(u) for u in v["unidad_medida"]],
        "Sistema": v["stock"].astype(float).values,
        "Conteo físico": pd.Series([float("nan")] * len(v), dtype="float64").values,
    })
    version = st.session_state.setdefault("cnt_v", 0)
    firma = hashlib.md5(f"{busq}|{cat}|{len(v)}|{version}".encode()).hexdigest()[:8]
    st.caption(f"{len(v)} producto(s) en la lista. Guarda antes de cambiar el filtro, "
               "porque al cambiarlo se limpia lo capturado.")

    with st.form("form_conteo"):
        editado = st.data_editor(
            base, key=f"cnt_{firma}", hide_index=True, width="stretch",
            disabled=["ID", "Producto", "Unidad", "Sistema"],
            column_config={
                "ID": None,
                "Sistema": st.column_config.NumberColumn("Sistema", format="%g"),
                "Conteo físico": st.column_config.NumberColumn(
                    "Conteo físico", min_value=0.0, step=0.25, format="%g",
                    help="Lo que cuentas con tus manos. Vacío = no tocar."),
            }
        )
        guardar = st.form_submit_button("💾 Guardar conteo", type="primary", width="stretch")

    if guardar:
        ajustes = iguales = 0
        errores = []
        with st.spinner("Guardando conteo..."):
            for _, r in editado.iterrows():
                c = num_o_none(r["Conteo físico"])
                if c is None or c < 0:
                    continue
                c = round(c, 3)
                pid = int(r["ID"])
                actual = _stock_actual(pid)          # lectura fresca: nadie vendió mientras contabas
                delta = round(c - actual, 3)
                if abs(delta) < 1e-9:
                    iguales += 1
                    continue
                ok, _ = registrar_movimiento(pid, r["Producto"], T_AJUSTE, delta, usuario_sesion,
                                             detalle=f"Sistema {actual:g} → Conteo {c:g}")
                if ok:
                    ajustes += 1
                else:
                    errores.append(r["Producto"])
        st.session_state["cnt_v"] = version + 1
        if errores:
            avisar("warning", f"Conteo guardado con problemas. Ajustados: {ajustes}. "
                              f"No se pudo: {', '.join(errores)}.")
        elif ajustes == 0 and iguales == 0:
            avisar("info", "No capturaste ningún conteo.")
        else:
            avisar("success", f"✅ Conteo guardado: {ajustes} ajuste(s) hechos y {iguales} producto(s) que ya coincidían.")
        st.rerun()


# ────────────────────────────────────────────────────────────────
# ✏️ MODIFICAR PRODUCTO
# ────────────────────────────────────────────────────────────────
def pag_modificar():
    df = df_productos
    if df.empty:
        st.warning("No hay productos para modificar.")
        return

    pid, d = selector_producto(df, "Selecciona el producto a modificar", "mod_producto")
    unidad_actual = d["unidad_medida"]
    alerta_actual = float(d["alerta_stock"])
    costo_actual = num_o_none(d.get("precio_costo"))
    cat_actual = (d.get("categoria") or "") if tiene_cat else ""
    st.caption(f"Existencia actual: {float(d['stock']):g} {sufijo_de(unidad_actual)} "
               "(la existencia se cambia con Resurtir, Mermas o Conteo, no aquí).")

    editar_costo = es_admin and tiene_costo
    with st.form(f"form_modificar_{pid}"):
        nuevo_nombre = st.text_input("Nombre del producto", value=d["nombre"])
        c1, c2, c3 = st.columns(3)
        with c1:
            nuevo_precio = st.number_input("Precio de venta ($)", min_value=0.0,
                                           value=float(d["precio_venta"]), step=0.5)
        with c2:
            nueva_unidad = st.selectbox("Se vende por:", ["Pieza", "Kilo"],
                                        index=0 if unidad_actual == "Pieza" else 1)
        with c3:
            nueva_alerta = st.number_input("Alerta stock mínimo", min_value=0.0, value=alerta_actual, step=1.0)

        nuevo_costo, nueva_cat = costo_actual, cat_actual
        if editar_costo or tiene_cat:
            c4, c5 = st.columns(2)
            with c4:
                if editar_costo:
                    nuevo_costo = st.number_input("Costo de compra ($)", min_value=0.0,
                                                  value=float(costo_actual or 0.0), step=0.5)
            with c5:
                if tiene_cat:
                    nueva_cat = st.text_input("Categoría", value=cat_actual, placeholder="Ej: ABARROTES")

        if st.form_submit_button("💾 Guardar Cambios", type="primary", width="stretch"):
            nombre_up = nuevo_nombre.strip().upper()
            cat_up = (nueva_cat or "").strip().upper()
            if not nombre_up:
                st.error("El nombre no puede estar vacío.")
            elif nuevo_precio <= 0:
                st.error("Pon el precio de venta (mayor a $0).")
            elif nombre_ocupado(nombre_up, excluir_id=pid):
                st.error(f"❌ Ya existe otro producto llamado **{nombre_up}**.")
            else:
                viejo = {"nombre": d["nombre"], "precio_venta": float(d["precio_venta"]),
                         "precio_costo": costo_actual, "categoria": cat_actual,
                         "unidad_medida": unidad_actual, "alerta_stock": alerta_actual}
                nuevo = {"nombre": nombre_up, "precio_venta": float(nuevo_precio),
                         "unidad_medida": nueva_unidad, "alerta_stock": float(nueva_alerta)}
                if editar_costo:
                    nuevo["precio_costo"] = float(nuevo_costo) if nuevo_costo and nuevo_costo > 0 else None
                if tiene_cat:
                    nuevo["categoria"] = cat_up
                with st.spinner("Guardando cambios..."):
                    hubo = modificar_producto(pid, viejo, nuevo, usuario_sesion)
                if not hubo:
                    avisar("info", "No hiciste ningún cambio.")
                else:
                    aviso = "✅ Producto actualizado correctamente."
                    if nuevo.get("precio_costo") and nuevo["precio_costo"] >= nuevo["precio_venta"]:
                        aviso += " ⚠️ OJO: el costo es igual o mayor al precio de venta."
                    avisar("success", aviso)
                st.rerun()


# ────────────────────────────────────────────────────────────────
# ➕ NUEVO PRODUCTO
# ────────────────────────────────────────────────────────────────
def pag_nuevo():
    n = st.session_state.setdefault("nuevo_n", 0)
    cats = _categorias()
    with st.form("form_nuevo_prod"):
        nombre = st.text_input("Nombre del producto", placeholder="Ej: REFRESCO COLA 600ML", key=f"np_nombre_{n}")

        c1, c2, c3 = st.columns(3)
        with c1:
            precio = st.number_input("Precio de venta ($)", min_value=0.0, step=0.5, key=f"np_precio_{n}")
        with c2:
            unidad = st.selectbox("¿Cómo se vende?", ["Pieza", "Kilo"], key=f"np_unidad_{n}")
        with c3:
            alerta = st.number_input("Avisar si stock baja de:", min_value=0.0, value=5.0, step=1.0,
                                     key=f"np_alerta_{n}")

        costo, categoria = 0.0, ""
        if (es_admin and tiene_costo) or tiene_cat:
            c4, c5 = st.columns(2)
            with c4:
                if es_admin and tiene_costo:
                    costo = st.number_input("Costo de compra ($) — opcional", min_value=0.0, step=0.5,
                                            key=f"np_costo_{n}")
            with c5:
                if tiene_cat:
                    categoria = st.text_input("Categoría — opcional", placeholder="Ej: BEBIDAS", key=f"np_cat_{n}")
                    if cats:
                        st.caption("Ya existen: " + ", ".join(cats[:12]) + ("…" if len(cats) > 12 else ""))

        existencia = st.number_input("Existencia inicial (lo que hay hoy en el estante)", min_value=0.0,
                                     value=0.0, step=1.0, key=f"np_exist_{n}")

        if st.form_submit_button("🚀 Registrar Producto", type="primary", width="stretch"):
            nombre_up = nombre.strip().upper()
            if not nombre_up:
                st.error("El nombre del producto no puede estar vacío.")
            elif precio <= 0:
                st.error("Pon el precio de venta (mayor a $0).")
            elif nombre_ocupado(nombre_up):
                st.error(f"❌ **{nombre_up}** ya está registrado. Búscalo en Modificar Producto.")
            else:
                with st.spinner("Guardando producto..."):
                    agregar_producto(nombre_up, precio, costo if costo > 0 else None,
                                     categoria.strip().upper(), unidad, alerta, existencia, usuario_sesion)
                aviso = f"✅ **'{nombre_up}'** agregado al inventario con existencia {existencia:g}."
                if costo > 0 and costo >= precio:
                    aviso += " ⚠️ OJO: el costo es igual o mayor al precio de venta."
                avisar("success", aviso)
                st.session_state["nuevo_n"] = n + 1       # limpia el formulario
                st.rerun()


# ────────────────────────────────────────────────────────────────
# 🗑️ ELIMINAR PRODUCTO
# ────────────────────────────────────────────────────────────────
def pag_eliminar():
    df = df_productos
    if df.empty:
        st.warning("No hay productos en el inventario.")
        return

    prod_id, d = selector_producto(df, "Selecciona el producto a eliminar", "del_producto")
    stock_act = float(d["stock"])
    suf = sufijo_de(d.get("unidad_medida"))

    st.markdown(f"""
        <div class="danger-card">
            <div class="title">⚠️ Acción irreversible</div>
            <div class="producto">{esc(d['nombre'])}</div>
            <div class="meta">Existencia actual: {stock_act:g} {suf} &nbsp;·&nbsp; Precio: {dinero(d['precio_venta'])}</div>
        </div>
    """, unsafe_allow_html=True)
    if stock_act > 0:
        st.warning(f"Todavía hay **{stock_act:g} {suf}** en existencia. Si lo eliminas, esa mercancía deja de contarse. "
                   "Si solo se dejó de vender, mejor déjalo en 0.")

    confirmacion = st.checkbox(f"Confirmo que deseo eliminar permanentemente '{d['nombre']}'",
                               key=f"conf_del_{prod_id}")
    if not confirmacion:
        st.info("👆 Marca la casilla para habilitar el botón.")

    if st.button("🗑️ Eliminar Definitivamente", disabled=not confirmacion, type="primary", key="btn_eliminar"):
        with st.spinner("Eliminando..."):
            eliminar_producto(prod_id, d["nombre"], usuario_sesion)
        avisar("success", f"✅ '{d['nombre']}' fue eliminado del inventario.")
        st.rerun()


# ────────────────────────────────────────────────────────────────
# 📈 REPORTES (corte de caja, más vendidos, respaldo)
# ────────────────────────────────────────────────────────────────
def _ventas_netas(df):
    """Ventas menos cancelaciones, con importe y utilidad por renglón.
    Las ventas viejas sin precio guardado no se pueden valorar y se dejan fuera."""
    v = df[df["tipo"].isin([T_VENTA, T_CANCEL]) & df["precio_unitario"].notna()].copy()
    if v.empty:
        return v
    signo = v["tipo"].map({T_VENTA: 1.0, T_CANCEL: -1.0})
    v["cant_neta"] = v["cantidad"] * signo
    v["importe"] = v["cant_neta"] * v["precio_unitario"]
    v["utilidad"] = v["cant_neta"] * (v["precio_unitario"] - v["costo_unitario"])
    return v


def pag_reportes():
    d1, d2 = selector_rango("rep")
    with st.spinner("Calculando..."):
        df = leer_movimientos(d1, d2)

    t1, t2, t3 = st.tabs(["💵 Ventas y corte", "🏆 Más vendidos", "💾 Respaldo"])

    v = _ventas_netas(df) if not df.empty else pd.DataFrame()

    with t1:
        if v.empty:
            st.info("No hay ventas con precio guardado en este periodo.")
        else:
            vv = v[v["tipo"] == T_VENTA]
            es_ticket = vv["detalle"].str.startswith("Ticket ")
            n_tickets = int(vv.loc[es_ticket, "detalle"].nunique() + (~es_ticket).sum())
            total = float(v["importe"].sum())
            utilidad = v["utilidad"].sum(min_count=1)
            con_costo = int(v["utilidad"].notna().sum())

            m1, m2, m3, m4 = st.columns(4)
            with m1: st.metric("💰 Ventas netas", dinero(total))
            with m2: st.metric("🧾 Tickets", n_tickets)
            with m3: st.metric("Ticket promedio", dinero(total / n_tickets) if n_tickets else "—")
            with m4: st.metric("📈 Utilidad estimada", dinero(utilidad) if pd.notna(utilidad) else "—")

            if tiene_costo:
                st.caption(f"Utilidad calculada con {con_costo} de {len(v)} renglones que tienen costo capturado. "
                           "Mientras más costos captures en Modificar Producto, más exacta será.")
            else:
                st.caption("Para ver utilidad, corre el archivo actualizar_base_de_datos_v4.sql y captura los costos.")

            if d1 == d2:
                serie = v.groupby(v["fecha_dt"].dt.strftime("%H:00"))["importe"].sum().sort_index()
                st.markdown("##### Ventas por hora")
            else:
                serie = v.groupby(v["fecha_dt"].dt.strftime("%Y-%m-%d"))["importe"].sum().sort_index()
                st.markdown("##### Ventas por día")
            st.bar_chart(serie)

            st.markdown("##### Por persona que vendió")
            por_usuario = v.groupby("usuario").agg(Ventas=("importe", "sum"), Renglones=("id", "count")) \
                .sort_values("Ventas", ascending=False).reset_index().rename(columns={"usuario": "Usuario"})
            st.dataframe(por_usuario, width="stretch", hide_index=True,
                         column_config={"Ventas": st.column_config.NumberColumn(format="$%.2f")})

        sin_precio = int(((df["tipo"] == T_VENTA) & df["precio_unitario"].isna()).sum()) if not df.empty else 0
        if sin_precio:
            st.caption(f"ℹ️ {sin_precio} venta(s) de este periodo son de antes de guardar precios y no cuentan en los importes.")

        if not df.empty:
            mermas = df[df["tipo"] == T_MERMA]
            if not mermas.empty:
                valor = float((mermas["cantidad"] * mermas["costo_unitario"].fillna(mermas["precio_unitario"]).fillna(0)).sum())
                st.markdown("##### Mermas del periodo")
                st.warning(f"{len(mermas)} registro(s) de merma · valor aproximado **{dinero(valor)}** "
                           "(a costo si existe, si no a precio de venta).")
                st.dataframe(
                    mermas[["fecha", "producto_nombre", "cantidad", "usuario", "detalle"]].rename(columns={
                        "fecha": "Fecha", "producto_nombre": "Producto", "cantidad": "Cant.",
                        "usuario": "Usuario", "detalle": "Motivo"}),
                    width="stretch", hide_index=True)

    with t2:
        if v.empty:
            st.info("No hay ventas con precio guardado en este periodo.")
        else:
            top = v.groupby("producto_nombre").agg(
                Cantidad=("cant_neta", "sum"),
                Importe=("importe", "sum"),
                Utilidad=("utilidad", lambda s: s.sum(min_count=1)),
            ).sort_values("Importe", ascending=False).head(15).reset_index() \
                .rename(columns={"producto_nombre": "Producto"})
            st.markdown("##### Los 15 que más dinero dejaron")
            st.dataframe(top, width="stretch", hide_index=True, column_config={
                "Cantidad": st.column_config.NumberColumn(format="%g"),
                "Importe": st.column_config.NumberColumn(format="$%.2f"),
                "Utilidad": st.column_config.NumberColumn(format="$%.2f"),
            })
            st.bar_chart(top.set_index("Producto")["Importe"])

        vendidos = set()
        if not df.empty:
            vendidos = set(df.loc[df["tipo"] == T_VENTA, "producto_id"].dropna().astype(int))
        quietos = df_productos[(df_productos["stock"] > 0) & ~df_productos["id"].astype(int).isin(vendidos)].copy()
        st.markdown("##### Con existencia pero sin ventas en este periodo")
        if quietos.empty:
            st.success("Todo lo que tienes en estante se vendió al menos una vez en este periodo.")
        else:
            quietos["Valor en estante"] = quietos["stock"] * quietos["precio_venta"]
            quietos = quietos.sort_values("Valor en estante", ascending=False).head(25)
            st.caption("Es dinero detenido. Si el periodo es corto, es normal que haya varios.")
            st.dataframe(
                quietos[["nombre", "stock", "unidad_medida", "Valor en estante"]].rename(columns={
                    "nombre": "Producto", "stock": "Existencia", "unidad_medida": "Se vende por"}),
                width="stretch", hide_index=True,
                column_config={"Valor en estante": st.column_config.NumberColumn(format="$%.2f")})

    with t3:
        st.markdown("Descarga una copia de tus datos y guárdala en tu Google Drive. "
                    "**Recomendado: una vez por semana.** Se abren con Excel.")
        st.download_button("⬇️ Productos (inventario actual)", csv_bytes(df_productos),
                           file_name=f"respaldo_productos_{ahora():%Y-%m-%d}.csv", mime="text/csv",
                           key="dl_prod")
        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("📦 Preparar respaldo de TODOS los movimientos", key="btn_prep_resp"):
            with st.spinner("Reuniendo el historial completo..."):
                todo = leer_movimientos(date(2000, 1, 1), ahora().date())
            st.session_state["resp_mov"] = csv_bytes(todo.drop(columns=["fecha_dt"], errors="ignore")) \
                if not todo.empty else None
            st.session_state["resp_hora"] = ahora().strftime("%H:%M")
        if "resp_mov" in st.session_state:
            if st.session_state["resp_mov"]:
                st.download_button(f"⬇️ Movimientos completos (preparado a las {st.session_state['resp_hora']})",
                                   st.session_state["resp_mov"],
                                   file_name=f"respaldo_movimientos_{ahora():%Y-%m-%d}.csv", mime="text/csv",
                                   key="dl_mov")
            else:
                st.info("Todavía no hay movimientos para respaldar.")


# ────────────────────────────────────────────────────────────────
# 📜 HISTORIAL (auditoría) + CANCELAR VENTAS
# ────────────────────────────────────────────────────────────────
def pag_historial():
    tab1, tab2 = st.tabs(["📜 Movimientos", "↩️ Cancelar una venta"])

    with tab1:
        d1, d2 = selector_rango("his", defecto=2)
        df_h = leer_movimientos(d1, d2)
        if df_h.empty:
            st.info("No hay movimientos en este periodo.")
        else:
            f1, f2, f3 = st.columns([1, 1, 1.4])
            with f1:
                tipo_sel = st.selectbox("Tipo de acción", ["Todos"] + sorted(df_h["tipo"].dropna().unique()),
                                        key="his_tipo")
            with f2:
                usr_sel = st.selectbox("Usuario", ["Todos"] + sorted(df_h["usuario"].dropna().unique()),
                                       key="his_usr")
            with f3:
                texto = st.text_input("🔍 Producto o detalle", key="his_txt")

            f = df_h
            if tipo_sel != "Todos":
                f = f[f["tipo"] == tipo_sel]
            if usr_sel != "Todos":
                f = f[f["usuario"] == usr_sel]
            if texto.strip():
                t = texto.strip()
                f = f[f["producto_nombre"].astype(str).str.contains(t, case=False, regex=False, na=False)
                      | f["detalle"].astype(str).str.contains(t, case=False, regex=False, na=False)]

            v = _ventas_netas(f)
            c1, c2 = st.columns(2)
            with c1: st.metric("💵 Ventas netas en lo filtrado", dinero(v["importe"].sum()) if not v.empty else "$0.00")
            with c2: st.metric("Registros", len(f))

            f = f.copy()
            f["importe"] = [
                (c if t == T_VENTA else -c) * p if (t in (T_VENTA, T_CANCEL) and pd.notna(p)) else None
                for t, c, p in zip(f["tipo"], f["cantidad"], f["precio_unitario"])
            ]
            f["Fecha y Hora"] = f["fecha_dt"].dt.strftime("%d/%m/%Y %H:%M:%S").fillna(f["fecha"].astype(str))
            tabla = f[["Fecha y Hora", "usuario", "tipo", "producto_nombre", "cantidad",
                       "precio_unitario", "importe", "detalle"]].rename(columns={
                "usuario": "Usuario", "tipo": "Acción", "producto_nombre": "Producto", "cantidad": "Cant.",
                "precio_unitario": "Precio", "importe": "Importe", "detalle": "Detalle"})
            st.dataframe(tabla, width="stretch", hide_index=True, column_config={
                "Precio": st.column_config.NumberColumn(format="$%.2f"),
                "Importe": st.column_config.NumberColumn(format="$%.2f"),
            })
            st.caption("Las ventas anteriores a la versión 3.1 no tienen precio guardado.")
            st.download_button("⬇️ Descargar esta tabla (Excel/CSV)", csv_bytes(tabla),
                               file_name=f"historial_{ahora():%Y-%m-%d}.csv", mime="text/csv", key="dl_hist")

    with tab2:
        hoy = ahora().date()
        st.markdown("Aquí puedes **deshacer una venta equivocada** de los últimos 3 días. "
                    "La mercancía regresa al inventario y el importe se resta de los reportes. "
                    "La venta original no se borra: queda la huella de las dos cosas.")
        df_c = leer_movimientos(hoy - timedelta(days=2), hoy, [T_VENTA, T_CANCEL])
        if df_c.empty:
            st.info("No hay ventas en los últimos 3 días.")
            return
        ya = {int(m) for s in df_c.loc[df_c["tipo"] == T_CANCEL, "detalle"]
              for m in re.findall(r"mov #(\d+) ", str(s) + " ")}
        ventas = df_c[(df_c["tipo"] == T_VENTA) & ~df_c["id"].astype(int).isin(ya)].head(60)
        if ventas.empty:
            st.info("No hay ventas pendientes de cancelar.")
            return
        registros = {int(r["id"]): r for _, r in ventas.iterrows()}

        def etiqueta(i):
            r = registros[i]
            hora = r["fecha_dt"].strftime("%d/%m %H:%M") if pd.notna(r["fecha_dt"]) else str(r["fecha"])
            imp = f" · {dinero(r['cantidad'] * r['precio_unitario'])}" if pd.notna(r["precio_unitario"]) else ""
            return f"{hora} · {r['producto_nombre']} × {r['cantidad']:g}{imp} · {r['usuario']}"

        sel = st.selectbox("Venta a cancelar", list(registros.keys()), format_func=etiqueta, key="canc_sel")
        motivo = st.text_input("Motivo (opcional)", placeholder="Ej: me equivoqué de producto", key="canc_motivo")
        conf = st.checkbox("Confirmo que quiero cancelar esta venta", key=f"canc_conf_{sel}")
        if st.button("↩️ Cancelar venta", disabled=not conf, type="primary", key="btn_cancelar_venta"):
            with st.spinner("Cancelando..."):
                ok, msg = cancelar_venta(registros[sel], usuario_sesion, motivo.strip())
            if ok:
                avisar("success", "✅ Venta cancelada. La mercancía regresó al inventario.")
            else:
                avisar("error", f"❌ {msg}")
            st.rerun()


# ────────────────────────────────────────────────────────────────
# 👥 USUARIOS
# ────────────────────────────────────────────────────────────────
def pag_usuarios():
    res_u = supabase.table("usuarios").select("id, username, rol").execute()
    df_u = pd.DataFrame(res_u.data) if res_u.data else pd.DataFrame()

    tab1, tab2, tab3 = st.tabs(["➕ Nuevo Usuario", "🔑 Cambiar Contraseña", "🗑️ Eliminar Usuario"])

    with tab1:
        if not df_u.empty:
            st.dataframe(
                df_u.rename(columns={"id": "ID", "username": "Usuario", "rol": "Nivel de Acceso"}),
                width="stretch", hide_index=True
            )
        st.markdown("---")
        st.caption("Empleado: vende, ve el inventario, resurtir y da de alta productos. "
                   "Administrador: además ve costos, reportes e historial, y puede modificar, contar y eliminar.")
        with st.form("form_nuevo_usuario"):
            nuevo_user = st.text_input("Nombre de usuario", placeholder="sin espacios, ej: maria")
            nuevo_pass = st.text_input("Contraseña", type="password")
            nuevo_rol = st.selectbox("Nivel de acceso", ["Empleado", "Administrador"])

            if st.form_submit_button("✅ Crear Cuenta", type="primary"):
                u = nuevo_user.strip().lower()
                if not u or not nuevo_pass:
                    st.error("Usuario y contraseña son obligatorios.")
                elif not re.fullmatch(r"[a-z0-9_.]{3,20}", u):
                    st.error("El usuario debe tener de 3 a 20 caracteres: letras sin acento, números, punto o guion bajo.")
                elif len(nuevo_pass) < 6:
                    st.error("La contraseña debe tener mínimo 6 caracteres.")
                elif crear_usuario(u, nuevo_pass, nuevo_rol):
                    registrar_auditoria(0, "SISTEMA", "Alta Usuario", 0, usuario_sesion,
                                        f"Nuevo usuario: {u} ({nuevo_rol})")
                    avisar("success", f"✅ Cuenta '{u}' creada.")
                    st.rerun()
                else:
                    st.error("❌ Ese nombre de usuario ya existe.")

    with tab2:
        if not df_u.empty:
            with st.form("form_cambiar_pass"):
                user_cambiar = st.selectbox("Usuario a actualizar", df_u["username"])
                nueva_pass = st.text_input("Nueva contraseña", type="password")
                confirmar_pass = st.text_input("Confirmar nueva contraseña", type="password")

                if st.form_submit_button("🔐 Actualizar Contraseña", type="primary"):
                    if not nueva_pass:
                        st.error("La contraseña no puede estar vacía.")
                    elif len(nueva_pass) < 6:
                        st.error("La contraseña debe tener mínimo 6 caracteres.")
                    elif nueva_pass != confirmar_pass:
                        st.error("Las contraseñas no coinciden.")
                    else:
                        cambiar_password(user_cambiar, nueva_pass)
                        registrar_auditoria(0, "SISTEMA", "Cambio Contraseña", 0, usuario_sesion,
                                            f"Contraseña actualizada: {user_cambiar}")
                        avisar("success", f"✅ Contraseña de '{user_cambiar}' actualizada.")
                        st.rerun()

    with tab3:
        borrables = df_u[df_u["username"] != usuario_sesion] if not df_u.empty else df_u
        if not borrables.empty:
            st.markdown("<br>", unsafe_allow_html=True)
            usr_borrar = st.selectbox("Usuario a eliminar", borrables["username"])
            conf_usr = st.checkbox(f"Confirmo que deseo eliminar la cuenta de '{usr_borrar}'",
                                   key=f"conf_usr_{usr_borrar}")
            if not conf_usr:
                st.info("👆 Marca la casilla para habilitar la eliminación.")

            if st.button("🗑️ Eliminar Usuario", disabled=not conf_usr, type="primary", key="btn_eliminar_usr"):
                with st.spinner("Eliminando..."):
                    uid_borrar = int(borrables.loc[borrables["username"] == usr_borrar, "id"].values[0])
                    eliminar_usuario(uid_borrar)
                    registrar_auditoria(0, "SISTEMA", "Baja Usuario", 0, usuario_sesion,
                                        f"Usuario eliminado: {usr_borrar}")
                avisar("success", f"✅ Usuario '{usr_borrar}' eliminado.")
                st.rerun()
        else:
            st.info("No hay otras cuentas disponibles para eliminar.")


# ────────────────────────────────────────────────────────────────
# 🔑 MI CUENTA (cualquier usuario cambia su propia contraseña)
# ────────────────────────────────────────────────────────────────
def pag_cuenta():
    st.markdown(f"Sesión iniciada como **{esc(usuario_sesion)}** · nivel **{esc(rol_sesion)}**.")
    with st.form("form_mi_cuenta"):
        actual = st.text_input("Contraseña actual", type="password")
        nueva = st.text_input("Nueva contraseña", type="password")
        repetir = st.text_input("Repite la nueva contraseña", type="password")
        if st.form_submit_button("🔐 Cambiar mi contraseña", type="primary", width="stretch"):
            if not actual or not nueva:
                st.error("Escribe tu contraseña actual y la nueva.")
            elif len(nueva) < 6:
                st.error("La nueva contraseña debe tener mínimo 6 caracteres.")
            elif nueva != repetir:
                st.error("Las contraseñas nuevas no coinciden.")
            elif not verificar_login(usuario_sesion, actual):
                st.error("❌ La contraseña actual no es correcta.")
            else:
                cambiar_password(usuario_sesion, nueva)
                registrar_auditoria(0, "SISTEMA", "Cambio Contraseña", 0, usuario_sesion,
                                    f"Cambió su propia contraseña: {usuario_sesion}")
                avisar("success", "✅ Tu contraseña fue actualizada.")
                st.rerun()


# ================================================================
# ESTADO DE SESIÓN
# ================================================================
st.session_state.setdefault("usuario_actual", None)
st.session_state.setdefault("rol_actual", None)

sesion_expirada = False
if st.session_state["usuario_actual"] is not None:
    ultima = st.session_state.get("ultima_actividad", time.time())
    if time.time() - ultima > MINUTOS_INACTIVIDAD * 60:
        st.session_state.clear()
        st.session_state["usuario_actual"] = None
        st.session_state["rol_actual"] = None
        sesion_expirada = True
    else:
        st.session_state["ultima_actividad"] = time.time()

# ================================================================
# PANTALLA DE LOGIN
# ================================================================
if st.session_state["usuario_actual"] is None:

    st.markdown("<br><br>", unsafe_allow_html=True)
    _, col_c, _ = st.columns([1, 1.05, 1])

    with col_c:
        st.markdown("""
            <div class="login-card">
                <div class="login-logo">🏪</div>
                <div class="login-title">Miscelánea Los García</div>
                <div class="login-sub">Sistema de Inventario</div>
            </div>
        """, unsafe_allow_html=True)

        if sesion_expirada:
            st.info("Tu sesión se cerró por inactividad. Vuelve a entrar.")

        with st.form("login_form"):
            user_input = st.text_input("Usuario", placeholder="tu_usuario")
            pass_input = st.text_input("Contraseña", type="password", placeholder="••••••••")
            submit_login = st.form_submit_button(
                "Ingresar al Sistema →", type="primary", width="stretch"
            )

            if submit_login:
                usuario = user_input.strip().lower()
                espera = bloqueo_restante(usuario) if usuario else 0
                if espera > 0:
                    st.error(f"Demasiados intentos. Espera {int(espera) + 1} segundos.")
                elif not usuario or not pass_input:
                    st.error("Ingresa usuario y contraseña.")
                else:
                    usuario_db, sin_conexion = None, False
                    try:
                        with st.spinner("Verificando acceso..."):
                            usuario_db = verificar_login(usuario, pass_input)
                    except Exception:
                        traceback.print_exc()
                        sin_conexion = True
                    if sin_conexion:
                        st.error("No se pudo conectar con la base de datos. Revisa el internet e intenta otra vez.")
                    elif usuario_db:
                        limpiar_fallos(usuario)
                        st.session_state["usuario_actual"] = usuario_db["username"]
                        st.session_state["rol_actual"] = usuario_db["rol"]
                        st.session_state["ultima_actividad"] = time.time()
                        st.rerun()
                    else:
                        registrar_fallo(usuario)
                        st.error("❌ Usuario o contraseña incorrectos.")

# ================================================================
# APLICACIÓN PRINCIPAL
# ================================================================
else:
    usuario_sesion = st.session_state["usuario_actual"]
    rol_sesion = st.session_state["rol_actual"]
    es_admin = rol_sesion == "Administrador"

    # Cargar productos (si no hay conexión, avisar con calma en vez de mostrar un error técnico)
    try:
        df_productos = obtener_productos()
    except Exception:
        traceback.print_exc()
        st.error("😕 No se pudo conectar con la base de datos. Revisa el internet y presiona Reintentar.")
        if st.button("🔄 Reintentar", key="reintentar"):
            invalidar_cache()
            st.rerun()
        st.stop()

    tiene_costo = "precio_costo" in df_productos.columns
    tiene_cat = "categoria" in df_productos.columns
    n_agotados = int((df_productos["stock"] <= 0).sum()) if not df_productos.empty else 0
    n_surtir = int(((df_productos["stock"] > 0) &
                    (df_productos["stock"] <= df_productos["alerta_stock"])).sum()) if not df_productos.empty else 0

    # ── SIDEBAR ──────────────────────────────────────────────────
    with st.sidebar:
        icono_rol = "👑" if es_admin else "🧑‍💼"
        st.markdown(f"""
            <div class="user-card">
                <span class="name">{icono_rol} {esc(usuario_sesion.capitalize())}</span>
                <span class="role">{esc(rol_sesion)}</span>
            </div>
        """, unsafe_allow_html=True)

        if n_agotados or n_surtir:
            partes = []
            if n_agotados:
                partes.append(f"🔴 {n_agotados} agotado(s)")
            if n_surtir:
                partes.append(f"🟠 {n_surtir} por surtir")
            clase = "alert-chip rojo" if n_agotados else "alert-chip"
            st.markdown(f'<div class="{clase}">{" · ".join(partes)}</div>', unsafe_allow_html=True)

        st.markdown('<span class="nav-label">Menú</span>', unsafe_allow_html=True)

        paginas = {
            "🛒 Punto de Venta":        ("🛒", "Punto de Venta", pag_punto_venta),
            "📊 Ver Inventario":        ("📊", "Tablero de Inventario", pag_inventario),
            "📦 Resurtir y Mermas":     ("📦", "Resurtir y Mermas", pag_resurtir),
            "➕ Nuevo Producto":        ("➕", "Nuevo Producto", pag_nuevo),
        }
        if es_admin or EMPLEADO_PUEDE_MODIFICAR:
            paginas["✏️ Modificar Producto"] = ("✏️", "Modificar Producto", pag_modificar)
        if es_admin:
            paginas["📋 Conteo de Inventario"] = ("📋", "Conteo de Inventario", pag_conteo)
            paginas["📈 Reportes"] = ("📈", "Reportes y Corte de Caja", pag_reportes)
            paginas["📜 Historial"] = ("📜", "Historial de Auditoría", pag_historial)
            paginas["🗑️ Eliminar Producto"] = ("🗑️", "Eliminar Producto", pag_eliminar)
            paginas["👥 Usuarios"] = ("👥", "Administrar Usuarios", pag_usuarios)
        paginas["🔑 Mi Cuenta"] = ("🔑", "Mi Cuenta", pag_cuenta)

        menu = st.radio("nav", list(paginas.keys()), label_visibility="collapsed", key="nav")

        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("🔄 Actualizar datos", width="stretch", key="btn_actualizar"):
            invalidar_cache()
            st.rerun()
        if st.button("🚪 Cerrar Sesión", width="stretch", key="btn_salir"):
            st.session_state.clear()
            st.rerun()

        st.markdown(
            f'<div class="version-footer">🏪 Los García · {VERSION}<br>{ahora().strftime("%d/%m/%Y")}</div>',
            unsafe_allow_html=True
        )

    # ── ENCABEZADO DE PÁGINA ─────────────────────────────────────
    emoji_p, titulo_p, funcion_pagina = paginas[menu]
    st.markdown(f"""
        <div class="page-header">
            <h2 style="margin:0; color:#e6edf3;">{emoji_p} {esc(titulo_p)}</h2>
            <span class="page-badge">{esc(rol_sesion)}</span>
        </div>
        <div class="page-sub">{esc(fecha_larga(ahora()))}</div>
        <hr>
    """, unsafe_allow_html=True)

    mostrar_aviso()

    # Si algo falla, la persona ve un mensaje claro y el detalle queda en el registro del servidor.
    try:
        funcion_pagina()
    except Exception:
        traceback.print_exc()
        st.error("😕 Algo salió mal en esta pantalla. Presiona **🔄 Actualizar datos** en el menú e inténtalo "
                 "de nuevo. Si se repite, avisa a quien administra el sistema.")
