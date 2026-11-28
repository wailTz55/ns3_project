# Streamlit Dashboard Documentation

This dashboard provides interactive visualization and machine learning evaluation for **Encrypted Traffic Profiling and Fingerprinting Using Packet Metrics**.

---

## 1. Bilingual Support (Arabic + English)

The dashboard supports full bilingual operation (**English** and **العربية**) with seamless RTL (right-to-left) switching and optional simultaneous bilingual explanations.

### How Language Selection Works
- The active language code is stored in `st.session_state["lang"]` (`"en"` or `"ar"`).
- All UI strings, titles, axis labels, chart captions, and tooltips are resolved through `t("key")` in [`dashboard/i18n.py`](file:///home/zizo/Desktop/ns3_tcp/traffic-fingerprinting/dashboard/i18n.py).
- When Arabic is selected:
  - Text direction becomes RTL (`direction: rtl; text-align: right`).
  - Google Font **Cairo** is applied.
  - Numbers, code snippets, JSON blocks, tables, and Plotly charts remain strictly LTR to preserve technical readability and layout structure.
- **Bilingual Explanations**: A sidebar toggle ("Bilingual explanations (EN + AR)") allows displaying key educational explanations in English followed by Arabic.

### How to Add a New Translated String
1. Open [`dashboard/i18n.py`](file:///home/zizo/Desktop/ns3_tcp/traffic-fingerprinting/dashboard/i18n.py).
2. Locate the `T` dictionary.
3. Add your key to both `"en"` and `"ar"`:
   ```python
   T = {
       "en": {
           "my_new_metric": "Peak Throughput: {val:.2f} Mbit/s",
       },
       "ar": {
           "my_new_metric": "ذروة الإنتاجية: {val:.2f} ميجابت/ثانية",
       }
   }
   ```
4. In your dashboard page, import and use `t()`:
   ```python
   from i18n import t

   st.write(t("my_new_metric", val=42.5))
   ```
   If formatting arguments (`kwargs`) are supplied, `t()` automatically formats the string. If a key is missing in Arabic, it gracefully falls back to English.

---

## 2. Visual Design System & Theme Customization

The dashboard adheres to a unified academic design system defined in [`dashboard/utils.py`](file:///home/zizo/Desktop/ns3_tcp/traffic-fingerprinting/dashboard/utils.py) and [`.streamlit/config.toml`](file:///home/zizo/Desktop/ns3_tcp/traffic-fingerprinting/.streamlit/config.toml).

### Class Color Palette
To ensure visual consistency across all charts and UI chips, the three traffic categories always use the exact same colors:
- **VoIP**: Teal (`#2a9d8f`)
- **Web**: Amber (`#e9a23b`)
- **Video**: Purple (`#6c5ce7`)

### How to Change the Theme
1. **Global Streamlit Theme**: Edit [`.streamlit/config.toml`](file:///home/zizo/Desktop/ns3_tcp/traffic-fingerprinting/.streamlit/config.toml):
   ```toml
   [theme]
   base = "light"
   primaryColor = "#4338ca"
   backgroundColor = "#f8fafc"
   secondaryBackgroundColor = "#eef2f6"
   textColor = "#1e293b"
   font = "sans serif"
   ```
2. **Design System & Card Styling**: Edit `_build_css()` in [`dashboard/utils.py`](file:///home/zizo/Desktop/ns3_tcp/traffic-fingerprinting/dashboard/utils.py):
   - Modify CSS variables (`--bg-card`, `--border-card`, `--text-primary`, `--text-secondary`).
   - Adjust border radii, shadows, or typography.
3. **Plotly Chart Styles**: Edit `style_fig()` in [`dashboard/utils.py`](file:///home/zizo/Desktop/ns3_tcp/traffic-fingerprinting/dashboard/utils.py) to change chart margins, fonts, gridlines, or legend positioning.

---

## 3. Running and Testing the Dashboard

### Run with Streamlit (when installed)
```bash
streamlit run dashboard/app.py
```

### Run Smoke Tests (without Streamlit/Plotly installed)
The automated smoke test verifies all 6 dashboard pages under both English and Arabic modes with zero mocking overhead:
```bash
python3 tests/smoke_dashboard.py
```
