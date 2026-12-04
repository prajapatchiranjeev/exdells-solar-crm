import streamlit as st

GOLD = "#C9A44C"
GOLD_HIGHLIGHT = "#E2C477"


def _sync_theme():
    st.session_state["exdells_theme"] = st.session_state["_exdells_theme"]


def apply_branding():
    if "exdells_theme" not in st.session_state:
        st.session_state["exdells_theme"] = "Light"

    if "_exdells_theme" not in st.session_state:
        st.session_state["_exdells_theme"] = st.session_state["exdells_theme"]

    theme = st.session_state["exdells_theme"]
    dark = theme == "Dark"

    if dark:
        p = {
            "bg": "#090B10",
            "sidebar": "#090B10",
            "panel": "#11141B",
            "card": "#181B22",
            "input": "#11141B",
            "text": "#FFFFFF",
            "muted": "#A6A6A6",
            "border": "#30343D",
            "hover": "#222630",
            "active": "#242016",
            "gold": "#C9A44C",
            "gold_hi": "#E2C477",
            "shadow": "0 8px 24px rgba(0,0,0,.18)",
            "header": "rgba(9,11,16,.96)",
        }
    else:
        p = {
            "bg": "#F5F3ED",
            "sidebar": "#F5F3ED",
            "panel": "#EEECE5",
            "card": "#FFFFFF",
            "input": "#FFFFFF",
            "text": "#17191D",
            "muted": "#77756F",
            "border": "#DEDAD0",
            "hover": "#EAE6DC",
            "active": "#F0E8D4",
            "gold": "#A88332",
            "gold_hi": "#C9A44C",
            "shadow": "0 8px 24px rgba(25,23,18,.045)",
            "header": "rgba(245,243,237,.96)",
        }

    st.sidebar.markdown("""
    <div class="ex-brand">
        <div class="ex-brand-mark">EXDELLS</div>
        <div class="ex-brand-sub">INDIA PRIVATE LIMITED</div>
        <div class="ex-brand-divider"></div>
    </div>
    """, unsafe_allow_html=True)

    st.sidebar.radio(
        "THEME APPEARANCE",
        ["Light", "Dark"],
        horizontal=True,
        key="_exdells_theme",
        on_change=_sync_theme,
        label_visibility="visible"
    )

    st.markdown(f"""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&family=Playfair+Display:wght@400;500;600&display=swap');

    :root {{
        --ex-bg: {p["bg"]};
        --ex-sidebar: {p["sidebar"]};
        --ex-panel: {p["panel"]};
        --ex-card: {p["card"]};
        --ex-input: {p["input"]};
        --ex-text: {p["text"]};
        --ex-muted: {p["muted"]};
        --ex-border: {p["border"]};
        --ex-hover: {p["hover"]};
        --ex-active: {p["active"]};
        --ex-gold: {p["gold"]};
        --ex-gold-highlight: {p["gold_hi"]};
        --ex-shadow: {p["shadow"]};
    }}

    html, body, [class*="css"] {{
        font-family: 'DM Sans', Arial, sans-serif !important;
    }}

    .stApp,
    [data-testid="stAppViewContainer"],
    [data-testid="stMain"] {{
        background: var(--ex-bg) !important;
        color: var(--ex-text) !important;
    }}

    [data-testid="stHeader"] {{
        background: {p["header"]} !important;
    }}

    [data-testid="stMainBlockContainer"] {{
        max-width: 1480px;
        padding: 3.4rem 2.4rem 3.5rem;
    }}

    /* Brand typography */
    [data-testid="stMain"] h1,
    [data-testid="stMain"] h2 {{
        font-family: 'Playfair Display', Georgia, serif !important;
        color: var(--ex-text) !important;
        font-weight: 500 !important;
        letter-spacing: -.45px;
    }}

    [data-testid="stMain"] h3,
    [data-testid="stMain"] h4 {{
        font-family: 'DM Sans', sans-serif !important;
        color: var(--ex-text) !important;
        font-weight: 700 !important;
    }}

    [data-testid="stMain"] p,
    [data-testid="stMain"] label,
    [data-testid="stMain"] [data-testid="stMarkdownContainer"] {{
        color: var(--ex-text);
    }}

    [data-testid="stCaptionContainer"] p {{
        color: var(--ex-muted) !important;
    }}

    /* Sidebar */
    [data-testid="stSidebar"],
    [data-testid="stSidebar"] > div:first-child {{
        background: var(--ex-sidebar) !important;
        border-right: 1px solid var(--ex-border) !important;
    }}

    [data-testid="stSidebar"] {{
        min-width: 320px !important;
        width: 320px !important;
    }}

    [data-testid="stSidebar"] [data-testid="stSidebarContent"] {{
        padding: 18px 17px !important;
    }}

    [data-testid="stSidebar"] * {{
        color: var(--ex-text);
    }}

    .ex-brand {{
        padding: 5px 0 15px;
    }}

    .ex-brand-mark {{
        color: var(--ex-text);
        font-family: 'Playfair Display', Georgia, serif;
        font-size: 23px;
        letter-spacing: 5px;
        font-weight: 500;
    }}

    .ex-brand-sub {{
        color: var(--ex-gold) !important;
        font-size: 9px;
        letter-spacing: 2.3px;
        margin-top: 4px;
        font-weight: 700;
    }}

    .ex-brand-divider {{
        height: 1px;
        background: var(--ex-border);
        margin-top: 17px;
    }}

    [data-testid="stSidebar"] h1,
    [data-testid="stSidebar"] h2,
    [data-testid="stSidebar"] h3 {{
        color: var(--ex-gold) !important;
    }}

    [data-testid="stSidebarNav"] {{
        border-bottom: 1px solid var(--ex-border);
        padding: 8px 0 17px;
        margin-bottom: 18px;
    }}

    [data-testid="stSidebarNav"] a {{
        border-radius: 7px !important;
        margin: 3px 0;
        transition: .2s;
    }}

    [data-testid="stSidebarNav"] a:hover {{
        background: var(--ex-hover) !important;
    }}

    [data-testid="stSidebarNav"] a[aria-current="page"] {{
        background: var(--ex-active) !important;
        border-left: 3px solid var(--ex-gold) !important;
    }}

    [data-testid="stSidebar"] [data-testid="stWidgetLabel"] p {{
        color: var(--ex-muted) !important;
        font-size: 11px !important;
        font-weight: 700 !important;
        letter-spacing: .35px;
    }}

    /* Cards */
    [data-testid="stMetric"],
    [data-testid="stForm"],
    [data-testid="stVerticalBlockBorderWrapper"],
    [data-testid="stExpander"] {{
        background: var(--ex-card) !important;
        border: 1px solid var(--ex-border) !important;
        border-radius: 3px !important;
        box-shadow: var(--ex-shadow) !important;
    }}

    [data-testid="stMetric"] {{
        padding: 20px 21px;
    }}

    [data-testid="stMetricLabel"] {{
        color: var(--ex-muted) !important;
        font-size: 12px !important;
        font-weight: 600 !important;
    }}

    [data-testid="stMetricValue"] {{
        color: var(--ex-text) !important;
        font-weight: 800 !important;
    }}

    /* Inputs */
    [data-testid="stMain"] input,
    [data-testid="stMain"] textarea,
    [data-testid="stSidebar"] input,
    [data-testid="stSidebar"] textarea {{
        background: var(--ex-input) !important;
        color: var(--ex-text) !important;
        border: 1px solid var(--ex-border) !important;
        border-radius: 3px !important;
        min-height: 40px;
    }}

    [data-baseweb="select"] > div {{
        background: var(--ex-input) !important;
        border-color: var(--ex-border) !important;
        border-radius: 3px !important;
    }}

    [data-baseweb="select"] * {{
        color: var(--ex-text) !important;
    }}

    [data-baseweb="tag"] {{
        background: var(--ex-gold) !important;
        border-radius: 2px !important;
    }}

    [data-baseweb="tag"] * {{
        color: #090B10 !important;
        font-weight: 700 !important;
    }}

    [data-baseweb="popover"],
    [data-baseweb="menu"] {{
        background: var(--ex-card) !important;
        border: 1px solid var(--ex-border) !important;
    }}

    [role="option"] {{
        color: var(--ex-text) !important;
    }}

    [role="option"]:hover {{
        background: var(--ex-hover) !important;
    }}

    /* Buttons */
    div.stButton > button,
    div.stDownloadButton > button {{
        border: 1px solid var(--ex-gold) !important;
        border-radius: 2px !important;
        background: transparent !important;
        color: var(--ex-text) !important;
        min-height: 40px;
        font-size: 12px !important;
        font-weight: 700 !important;
        letter-spacing: .045em;
        transition: .2s;
    }}

    div.stButton > button[kind="primary"] {{
        background: var(--ex-gold) !important;
        color: #090B10 !important;
        border-color: var(--ex-gold) !important;
    }}

    div.stButton > button:hover,
    div.stDownloadButton > button:hover {{
        border-color: var(--ex-gold-highlight) !important;
        color: var(--ex-gold-highlight) !important;
        transform: translateY(-1px);
    }}

    div.stButton > button[kind="primary"]:hover {{
        color: #090B10 !important;
        background: var(--ex-gold-highlight) !important;
    }}

    /* Tables */
    [data-testid="stDataFrame"],
    [data-testid="stTable"] {{
        background: var(--ex-card) !important;
        border: 1px solid var(--ex-border) !important;
        border-radius: 3px !important;
        overflow: hidden;
    }}

    /* Tabs */
    [data-testid="stTabs"] button {{
        color: var(--ex-muted) !important;
    }}

    [data-testid="stTabs"] button[aria-selected="true"] {{
        color: var(--ex-gold) !important;
        border-bottom-color: var(--ex-gold) !important;
    }}

    hr {{
        border-color: var(--ex-border) !important;
    }}

    [data-testid="stProgressBar"] > div > div {{
        background: var(--ex-gold) !important;
    }}

    /* Shared Exdells dashboard classes */
    .exdells-eyebrow,
    .exdells-section-label {{
        color: var(--ex-gold) !important;
        font-size: 10px;
        font-weight: 800;
        letter-spacing: 2px;
        text-transform: uppercase;
    }}

    .exdells-subtitle,
    .exdells-kpi-note,
    .exdells-kpi-label,
    .exdells-nav-desc {{
        color: var(--ex-muted) !important;
    }}

    .exdells-panel,
    .exdells-kpi,
    .exdells-nav-card {{
        background: var(--ex-card) !important;
        color: var(--ex-text) !important;
        border: 1px solid var(--ex-border) !important;
        border-radius: 3px !important;
        box-shadow: var(--ex-shadow);
    }}

    .exdells-kpi-value,
    .exdells-nav-title {{
        color: var(--ex-text) !important;
    }}

    .exdells-hero {{
        background: linear-gradient(110deg,#090B10,#181B22) !important;
        border: 1px solid #C9A44C55;
        padding: 28px;
        color: #FFFFFF !important;
    }}

    .exdells-hero h2,
    .exdells-hero p {{
        color: #FFFFFF !important;
    }}

    .exdells-hero-label {{
        color: #E2C477 !important;
    }}

    @media(max-width: 768px) {{
        [data-testid="stSidebar"] {{
            min-width: 290px !important;
            width: 290px !important;
        }}

        [data-testid="stMainBlockContainer"] {{
            padding: 1.2rem 1rem 2rem;
        }}
    }}
    
    /* Accessible alerts in both themes */
    [data-testid="stAlert"] {{
        background: var(--ex-card) !important;
        color: var(--ex-text) !important;
        border: 1px solid var(--ex-border) !important;
        border-left: 3px solid var(--ex-gold) !important;
        border-radius: 4px !important;
    }}

    [data-testid="stAlert"] p,
    [data-testid="stAlert"] span {{
        color: var(--ex-text) !important;
    }}

    /* Dashboard top breathing room */
    [data-testid="stMainBlockContainer"] {{
        padding-top: 3.4rem !important;
    }}

</style>
    """, unsafe_allow_html=True)

