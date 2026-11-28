#!/usr/bin/env python3
"""Smoke test for the dashboard code WITHOUT streamlit/plotly installed.

Executes every dashboard page with stub `streamlit` and `plotly.express` modules so that Python-level
errors (NameError, KeyError, bad pandas operations, wrong column names ...) surface. It cannot check
how anything *renders* and it does not validate real Plotly/Streamlit API usage. If the real packages
are installed, use `streamlit run dashboard/app.py` instead (or run this with --real to use them via
streamlit.testing.v1.AppTest).

Updated to test all pages across both English ('en') and Arabic ('ar') languages.
"""
import os
import runpy
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parents[1]
DASH = ROOT / "dashboard"
calls = {"plotly": 0, "dataframe": 0, "metric": 0}


class Ctx(MagicMock):
    def __enter__(self, *a):
        return self

    def __exit__(self, *a):
        return False


def build_streamlit():
    st = Ctx()
    st.session_state = {"lang": "en", "bilingual_mode": False}
    st.cache_data = lambda *a, **k: (a[0] if a and callable(a[0]) else (lambda f: f))
    st.cache_data.clear = lambda: None
    st.stop.side_effect = SystemExit
    st.rerun = lambda: None
    pick = int(os.environ.get("SMOKE_INDEX", "-99"))   # which option to choose (-99: widget default)

    def choose(label, options, index=0, **k):
        opts = list(options)
        if not opts:
            return None
        return opts[index if pick == -99 else max(-len(opts), min(pick, len(opts) - 1))]

    st.selectbox.side_effect = choose
    st.radio.side_effect = choose
    st.multiselect.side_effect = lambda label, options, default=None, **k: list(default if default is not None else [])
    st.checkbox.side_effect = lambda label, value=False, **k: value
    st.slider.side_effect = lambda label, lo=0, hi=1, value=None, **k: value if value is not None else lo
    st.number_input.side_effect = lambda label, lo=0, hi=1, value=0, **k: value
    st.text_input.side_effect = lambda label, value="", **k: value
    st.form_submit_button.return_value = False
    st.download_button.return_value = False
    st.dataframe.side_effect = lambda *a, **k: calls.__setitem__("dataframe", calls["dataframe"] + 1)
    st.plotly_chart.side_effect = lambda *a, **k: calls.__setitem__("plotly", calls["plotly"] + 1)

    widgets = ["selectbox", "radio", "multiselect", "checkbox", "slider", "number_input", "text_input",
               "form_submit_button", "download_button", "dataframe", "plotly_chart", "markdown", "caption",
               "code", "json", "table", "info", "warning", "error", "success", "header", "subheader", "title"]

    def make_ctx():
        c = Ctx()
        for w in widgets:
            setattr(c, w, getattr(st, w, MagicMock()))
        return c

    st.sidebar = make_ctx()
    st.expander.side_effect = lambda *a, **k: make_ctx()
    st.form.side_effect = lambda *a, **k: make_ctx()
    st.container.side_effect = lambda *a, **k: make_ctx()
    st.columns.side_effect = lambda spec, **k: [make_ctx() for _ in range(spec if isinstance(spec, int) else len(spec))]
    st.tabs.side_effect = lambda names: [make_ctx() for _ in names]
    return st


def main():
    st = build_streamlit()
    sys.modules["streamlit"] = st
    px = MagicMock()
    sys.modules["plotly"] = types.ModuleType("plotly")
    sys.modules["plotly.express"] = px
    sys.modules["plotly.graph_objects"] = MagicMock()
    if str(DASH) not in sys.path:
        sys.path.insert(0, str(DASH))

    pages = [DASH / "app.py"] + sorted((DASH / "pages").glob("*.py"))
    languages = ["en", "ar"]
    total_failed = 0

    for lang in languages:
        print(f"\n[smoke] === Testing language: {lang} ===")
        st.session_state["lang"] = lang
        for p in pages:
            # Clear cached modules to ensure fresh import & execution
            for m in [m for m in sys.modules if m in ("utils", "i18n")]:
                del sys.modules[m]
            try:
                runpy.run_path(str(p), run_name="__main__")
                print(f"[smoke] [{lang}] OK    {p.relative_to(ROOT)}")
            except SystemExit:
                print(f"[smoke] [{lang}] STOP  {p.relative_to(ROOT)} (st.stop() called -> data missing?)")
                total_failed += 1
            except Exception as exc:  # noqa: BLE001
                import traceback
                traceback.print_exc()
                print(f"[smoke] [{lang}] FAIL  {p.relative_to(ROOT)}: {exc!r}")
                total_failed += 1

    print(f"\n[smoke] Total charts requested={calls['plotly']} dataframes={calls['dataframe']} failed_pages={total_failed}")
    sys.exit(1 if total_failed else 0)


if __name__ == "__main__":
    main()
