"""Shared helpers for the Streamlit dashboard (design system, i18n, data loading, API shims)."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
DASH = Path(__file__).resolve().parent
if str(DASH) not in sys.path:
    sys.path.insert(0, str(DASH))

from analysis import common as C  # noqa: E402
import i18n  # noqa: E402
from i18n import t  # noqa: E402

# Design system constants
CLASS_COLORS = {
    "VoIP": "#2a9d8f",  # Teal
    "Web": "#e9a23b",   # Amber
    "Video": "#6c5ce7", # Purple
}
COLORS = CLASS_COLORS
LABELS = C.LABELS

PRIMARY_NAVY = "#1e293b"
PRIMARY_INDIGO = "#4338ca"
ACCENT_TEAL = "#0ea5e9"

def _build_css(is_rtl: bool) -> str:
    direction = "rtl" if is_rtl else "ltr"
    align = "right" if is_rtl else "left"
    font_stack = "'Cairo', 'Tajawal', sans-serif" if is_rtl else "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif"

    return f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Cairo:wght@400;600;700;800&family=Inter:wght@400;500;600;700&display=swap');

:root {{
    --bg-card: rgba(255, 255, 255, 0.78);
    --border-card: rgba(67, 56, 202, 0.12);
    --border-subtle: rgba(0, 0, 0, 0.08);
    --text-primary: #1e293b;
    --text-secondary: #64748b;
    --accent-glow: rgba(67, 56, 202, 0.05);
    --font-family: {font_stack};
}}

@media (prefers-color-scheme: dark) {{
    :root {{
        --bg-card: rgba(30, 41, 59, 0.72);
        --border-card: rgba(99, 102, 241, 0.22);
        --border-subtle: rgba(255, 255, 255, 0.1);
        --text-primary: #f8fafc;
        --text-secondary: #94a3b8;
        --accent-glow: rgba(99, 102, 241, 0.1);
    }}
}}

html, body, [data-testid="stAppViewContainer"], [data-testid="stSidebar"] {{
    font-family: var(--font-family) !important;
    direction: {direction};
    text-align: {align};
}}

.block-container {{
    padding-top: 1.8rem;
    padding-bottom: 3rem;
    max-width: 1280px;
}}

/* Typography */
h1, h2, h3, h4, h5, h6 {{
    font-family: var(--font-family) !important;
    letter-spacing: -0.015em;
}}

/* Keep technical data LTR even in Arabic mode */
pre, code, kbd, samp, .stCodeBlock, [data-testid="stCodeBlock"],
div[data-testid="stPlotlyChart"], .js-plotly-plot,
.ltr-preserve, table, [data-testid="stTable"], [data-testid="stDataFrame"],
div[data-testid="stJson"], .kpi-num, [data-testid="stMetricValue"] {{
    direction: ltr !important;
    text-align: left !important;
    unicode-bidi: isolate;
}}

/* Styled KPI Cards */
.kpi-container {{
    background: var(--bg-card);
    border: 1px solid var(--border-card);
    border-radius: 14px;
    padding: 1.1rem 1.2rem;
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.03);
    backdrop-filter: blur(8px);
    transition: transform 0.15s ease, box-shadow 0.15s ease;
    height: 100%;
}}
.kpi-container:hover {{
    transform: translateY(-2px);
    box-shadow: 0 6px 16px rgba(0, 0, 0, 0.06);
}}
.kpi-header {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 0.4rem;
}}
.kpi-title {{
    font-size: 0.84rem;
    font-weight: 600;
    color: var(--text-secondary);
    text-transform: uppercase;
    letter-spacing: 0.03em;
}}
.kpi-icon {{
    font-size: 1.25rem;
    opacity: 0.9;
}}
.kpi-value {{
    font-size: 1.85rem;
    font-weight: 700;
    color: var(--text-primary);
    line-height: 1.2;
    direction: ltr;
}}
.kpi-caption {{
    font-size: 0.8rem;
    color: var(--text-secondary);
    margin-top: 0.35rem;
    opacity: 0.85;
}}

/* Hero Section */
.hero-box {{
    background: linear-gradient(135deg, rgba(67, 56, 202, 0.09) 0%, rgba(14, 165, 233, 0.06) 100%);
    border: 1px solid var(--border-card);
    border-radius: 16px;
    padding: 1.8rem 2rem;
    margin-bottom: 1.8rem;
}}
.hero-title {{
    font-size: 2.1rem;
    font-weight: 800;
    color: var(--text-primary);
    margin-bottom: 0.6rem;
    line-height: 1.25;
}}
.hero-subtitle {{
    font-size: 1.05rem;
    color: var(--text-secondary);
    line-height: 1.55;
    margin-bottom: 1.2rem;
    max-width: 950px;
}}
.chips-container {{
    display: flex;
    gap: 0.75rem;
    flex-wrap: wrap;
}}
.chip {{
    display: inline-flex;
    align-items: center;
    padding: 0.35rem 0.9rem;
    border-radius: 999px;
    font-size: 0.85rem;
    font-weight: 600;
    color: white;
}}
.chip-voip {{ background-color: {CLASS_COLORS['VoIP']}; }}
.chip-web {{ background-color: {CLASS_COLORS['Web']}; }}
.chip-video {{ background-color: {CLASS_COLORS['Video']}; }}

/* Workflow steps */
.step-card {{
    background: var(--bg-card);
    border: 1px solid var(--border-subtle);
    border-radius: 12px;
    padding: 1rem 1.1rem;
    text-align: {align};
    height: 100%;
}}
.step-title {{
    font-weight: 700;
    font-size: 0.98rem;
    margin-bottom: 0.3rem;
    color: #4338ca;
}}
.step-desc {{
    font-size: 0.83rem;
    color: var(--text-secondary);
    line-height: 1.4;
}}

/* Explanation & Callout Boxes */
.explanation-card {{
    background: rgba(67, 56, 202, 0.05);
    border-left: {"none" if is_rtl else "4px solid #4338ca"};
    border-right: {"4px solid #4338ca" if is_rtl else "none"};
    border-radius: 10px;
    padding: 0.9rem 1.2rem;
    margin: 1rem 0;
}}
.explanation-title {{
    font-weight: 700;
    font-size: 0.95rem;
    color: #4338ca;
    margin-bottom: 0.25rem;
}}
.explanation-body {{
    font-size: 0.88rem;
    color: var(--text-primary);
    line-height: 1.5;
}}

.takeaway-box {{
    background: var(--bg-card);
    border: 1px solid var(--border-card);
    border-radius: 10px;
    padding: 0.65rem 1rem;
    margin-top: 0.6rem;
    margin-bottom: 0.8rem;
    font-size: 0.86rem;
    line-height: 1.45;
}}
.takeaway-how {{
    color: var(--text-secondary);
    margin-bottom: 0.25rem;
}}
.takeaway-key {{
    font-weight: 600;
    color: var(--text-primary);
}}

/* Streamlit Native Metric overrides */
div[data-testid="stMetric"] {{
    background: var(--bg-card);
    border: 1px solid var(--border-card);
    padding: 0.85rem 1.1rem;
    border-radius: 12px;
}}
</style>
"""


def setup_page(title_key: str, icon: str = "📡"):
    """Initialize page settings, apply theme & CSS, and render sidebar."""
    # Ensure session_state defaults
    if hasattr(st, "session_state"):
        try:
            if "lang" not in st.session_state:
                st.session_state["lang"] = "en"
            if "bilingual_mode" not in st.session_state:
                st.session_state["bilingual_mode"] = False
        except Exception:
            pass

    page_title = f"{t(title_key)} · {t('ov_hero_title')}"
    st.set_page_config(page_title=page_title, page_icon=icon, layout="wide")

    # Apply CSS
    st.markdown(_build_css(i18n.is_ar()), unsafe_allow_html=True)

    # Render sidebar controls
    backend_sidebar()


# ----------------------------------------------------------------- API-version shims
def plot(fig, key=None):
    """st.plotly_chart across Streamlit versions (use_container_width -> width='stretch')."""
    try:
        st.plotly_chart(fig, width="stretch", key=key)
    except TypeError:
        st.plotly_chart(fig, use_container_width=True, key=key)


def show_df(df, **kw):
    """st.dataframe across Streamlit versions."""
    try:
        st.dataframe(df, width="stretch", **kw)
    except TypeError:
        st.dataframe(df, use_container_width=True, **kw)


# ----------------------------------------------------------------- Plotly styling
def style_fig(fig, title: str | None = None, height: int | None = None,
              x_title: str | None = None, y_title: str | None = None):
    """Apply consistent academic theme, clean fonts, transparent bg, and clean legends to Plotly charts."""
    is_ar = i18n.is_ar()
    font_family = "Cairo, sans-serif" if is_ar else "Inter, sans-serif"

    layout_updates: dict[str, Any] = {
        "template": "plotly_white",
        "paper_bgcolor": "rgba(0,0,0,0)",
        "plot_bgcolor": "rgba(0,0,0,0)",
        "font": dict(family=font_family, size=12, color="#334155"),
        "margin": dict(l=45, r=35, t=55 if title else 35, b=45),
        "legend": dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right" if not is_ar else "left",
            x=1.0 if not is_ar else 0.0,
            bgcolor="rgba(0,0,0,0)",
            title=dict(text="")
        ),
        "hoverlabel": dict(
            font_family=font_family,
            font_size=12,
        ),
    }

    if title:
        layout_updates["title"] = dict(
            text=f"<b>{title}</b>",
            font=dict(family=font_family, size=15, color="#1e293b"),
            x=0.0 if not is_ar else 1.0,
            xanchor="left" if not is_ar else "right",
        )

    if height:
        layout_updates["height"] = height

    fig.update_layout(**layout_updates)

    # Grid line styling
    fig.update_xaxes(
        gridcolor="rgba(148, 163, 184, 0.18)",
        zerolinecolor="rgba(148, 163, 184, 0.3)",
        title_text=x_title if x_title is not None else None,
    )
    fig.update_yaxes(
        gridcolor="rgba(148, 163, 184, 0.18)",
        zerolinecolor="rgba(148, 163, 184, 0.3)",
        title_text=y_title if y_title is not None else None,
    )

    return fig


# ----------------------------------------------------------------- UI components
def render_kpi(col, title: str, value: Any, caption: str = "", icon: str = "📊",
               color: str = PRIMARY_INDIGO):
    """Render a single styled KPI card."""
    html = f"""
    <div class="kpi-container" style="border-top: 3px solid {color};">
        <div class="kpi-header">
            <span class="kpi-title">{title}</span>
            <span class="kpi-icon">{icon}</span>
        </div>
        <div class="kpi-value">{value}</div>
        {f'<div class="kpi-caption">{caption}</div>' if caption else ''}
    </div>
    """
    col.markdown(html, unsafe_allow_html=True)


def render_kpi_row(items: list[dict[str, Any]]):
    """Render a horizontal row of KPI cards from item dicts."""
    cols = st.columns(len(items))
    for col, it in zip(cols, items):
        render_kpi(
            col,
            title=it.get("title", ""),
            value=it.get("value", ""),
            caption=it.get("caption", ""),
            icon=it.get("icon", "📊"),
            color=it.get("color", PRIMARY_INDIGO),
        )


def render_hero(title: str, subtitle: str):
    """Render top hero banner with class chips."""
    voip_label = t("class_voip_desc")
    web_label = t("class_web_desc")
    video_label = t("class_video_desc")

    html = f"""
    <div class="hero-box">
        <div class="hero-title">{title}</div>
        <div class="hero-subtitle">{subtitle}</div>
        <div class="chips-container">
            <span class="chip chip-voip">● {voip_label}</span>
            <span class="chip chip-web">● {web_label}</span>
            <span class="chip chip-video">● {video_label}</span>
        </div>
    </div>
    """
    st.markdown(html, unsafe_allow_html=True)


def what_box(key: str, **kwargs):
    """Render 'What am I looking at?' box, supporting bilingual toggle."""
    title = t("what_am_i_looking_at")
    bilingual = i18n.is_bilingual()

    if bilingual:
        en_desc, ar_desc = i18n.t_both(key, **kwargs)
        html = f"""
        <div class="explanation-card">
            <div class="explanation-title">💡 {title} (Bilingual / باللغتين)</div>
            <div class="explanation-body" style="direction: ltr; text-align: left; margin-bottom: 0.5rem;">
                <strong>[EN]</strong> {en_desc}
            </div>
            <div class="explanation-body" style="direction: rtl; text-align: right;">
                <strong>[العربية]</strong> {ar_desc}
            </div>
        </div>
        """
    else:
        desc = t(key, **kwargs)
        is_ar = i18n.is_ar()
        align = "right" if is_ar else "left"
        direction = "rtl" if is_ar else "ltr"
        html = f"""
        <div class="explanation-card">
            <div class="explanation-title">💡 {title}</div>
            <div class="explanation-body" style="direction: {direction}; text-align: {align};">
                {desc}
            </div>
        </div>
        """
    st.markdown(html, unsafe_allow_html=True)


def chart_takeaway(how_key: str, takeaway_key: str, how_kw: dict | None = None,
                   takeaway_kw: dict | None = None):
    """Render chart caption with 'How to read it' and computed 'Key takeaway'."""
    how_text = t(how_key, **(how_kw or {}))
    takeaway_text = t(takeaway_key, **(takeaway_kw or {}))
    how_label = t("how_to_read")
    takeaway_label = t("key_takeaway")

    html = f"""
    <div class="takeaway-box">
        <div class="takeaway-how"><strong>{how_label}</strong> {how_text}</div>
        <div class="takeaway-key">✨ <strong>{takeaway_label}</strong> {takeaway_text}</div>
    </div>
    """
    st.markdown(html, unsafe_allow_html=True)


# ----------------------------------------------------------------- Data loading
@st.cache_data(show_spinner=False)
def _load_csv(path: str, mtime: float) -> pd.DataFrame:
    return pd.read_csv(path, low_memory=False)


def load_csv(path) -> pd.DataFrame | None:
    p = Path(path)
    return _load_csv(str(p), p.stat().st_mtime) if p.exists() else None


def load_json(path, default=None):
    return C.read_json(path, default)


def dataset_summary() -> dict | None:
    return load_json(C.REPORT_DIR / "dataset_summary.json")


def backend_label() -> str:
    s = dataset_summary()
    return ", ".join(s["backend"]) if s else "no data"


def backend_sidebar():
    """Render language selector, data source status, limitations, and glossary in sidebar."""
    s = dataset_summary()

    with st.sidebar:
        # Language Switcher
        st.markdown(f"### 🌐 {t('lang_switch_label')}")
        current_lang = i18n.get_lang()
        options = ["en", "ar"]
        format_map = {"en": "English", "ar": "العربية"}
        idx = options.index(current_lang) if current_lang in options else 0

        selected_lang = st.radio(
            "Language",
            options=options,
            index=idx,
            format_func=lambda x: format_map[x],
            horizontal=True,
            label_visibility="collapsed",
            key="_lang_radio_select"
        )
        if selected_lang != current_lang:
            i18n.set_lang(selected_lang)
            try:
                st.rerun()
            except Exception:
                pass

        # Bilingual Explanations Mode
        bilingual_val = st.checkbox(
            t("bilingual_mode_label"),
            value=i18n.is_bilingual(),
            help=t("bilingual_mode_help"),
            key="_bilingual_mode_cb"
        )
        if hasattr(st, "session_state"):
            try:
                st.session_state["bilingual_mode"] = bilingual_val
            except Exception:
                pass

        st.markdown("---")

        # Data Source Status
        st.markdown(f"### 🗄️ {t('data_source_title')}")
        if not s:
            st.info(t("data_source_no_data"))
        elif "python-surrogate" in s.get("backend", []):
            st.warning(t("data_source_surrogate"))
        else:
            st.success(t("data_source_success", backend=backend_label()))
        st.caption(t("data_source_caption"))

        st.markdown("---")

        # Technical Glossary Expander
        with st.expander(f"📖 {t('glossary_nav_title')}", expanded=False):
            terms = [
                "glossary_packet_size",
                "glossary_iat",
                "glossary_throughput",
                "glossary_packet_rate",
                "glossary_window",
                "glossary_flow",
                "glossary_direction",
                "glossary_f1",
                "glossary_confusion_matrix",
                "glossary_leakage",
            ]
            for term_k in terms:
                st.markdown(t(term_k))
                st.markdown("")

        # Limitations & Scope Expander
        with st.expander(f"⚠️ {t('limitations_nav_title')}", expanded=False):
            st.markdown(t("limitations_point1"))
            st.markdown(t("limitations_point2"))
            st.markdown(t("limitations_point3"))
            st.markdown(t("limitations_point4"))


def require_data():
    """Load the three datasets or stop the page with a helpful message."""
    pk, fl, wn = load_csv(C.PACKET_CSV), load_csv(C.FLOW_CSV), load_csv(C.WINDOW_CSV)
    if pk is None or fl is None or wn is None:
        st.error(t("data_source_no_data"))
        st.stop()
    return pk, fl, wn


def sample(df: pd.DataFrame, n: int = 60000) -> pd.DataFrame:
    return df if len(df) <= n else df.sample(n, random_state=0)


def timeseries(wn: pd.DataFrame, run_id: str, col: str, labels) -> pd.DataFrame:
    """Sum `col` over flows per (label, window); empty windows are filled with 0."""
    d = wn[(wn["run_id"] == run_id) & (wn["label"].isin(labels))]
    if d.empty:
        return pd.DataFrame(columns=["label", "window_start", col])
    d = d.groupby(["label", "window_start"])[col].sum().reset_index()
    step = float(wn["window_s"].iloc[0])
    grid = np.arange(d["window_start"].min(), d["window_start"].max() + 1e-9, step)
    idx = pd.MultiIndex.from_product([list(labels), grid], names=["label", "window_start"])
    return d.set_index(["label", "window_start"]).reindex(idx, fill_value=0.0).reset_index()


def fmt_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if abs(n) < 1024 or unit == "GB":
            return f"{n:,.1f} {unit}"
        n /= 1024
    return str(n)
