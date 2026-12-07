import streamlit as st


def apply_theme():
    st.markdown("""
    <style>
    @import url('https://googleapis.com');

    :root {
      --bg: #F4F1EA;
      --surface: #FFFFFF;
      --surface-2: #F9F8F4;
      --surface-3: #EBF1F0;
      --line: #CBD2CC;
      --text: #121A1F;
      --muted: #465359;
      --orange: #D94E1F;
      --amber: #E59227;
      --teal: #0F8291;
      --teal-soft: #DCF0F2;
      --danger: #B83B2B;
      --shadow: 0 8px 24px rgba(18, 26, 31, 0.06);
    }

    .stApp {
      background:
        radial-gradient(circle at 6% 4%, rgba(229, 146, 39, 0.10), transparent 24%),
        radial-gradient(circle at 94% 14%, rgba(15, 130, 145, 0.09), transparent 24%),
        var(--bg);
      color: var(--text);
    }
    [data-testid="stHeader"] { background: rgba(244, 241, 234, 0.85); }
    .block-container { max-width: 1380px; padding-top: 1.0rem; padding-bottom: 2.5rem; }
    html, body, [class*="css"] { font-family: 'DM Sans', sans-serif; color: var(--text); font-size: 15px; }
    h1, h2, h3, h4 { font-family: 'Space Grotesk', sans-serif; color: var(--text); letter-spacing: -0.025em; }

    /* Compact, crisp hero banner to eliminate excessive vertical scrolling */
    .hero {
      position: relative;
      overflow: hidden;
      padding: 1.65rem 2.2rem 1.55rem;
      border: 1px solid var(--line);
      border-radius: 20px;
      background:
        radial-gradient(circle at 88% 25%, rgba(15, 130, 145, 0.14), transparent 30%),
        radial-gradient(circle at 72% 115%, rgba(217, 78, 31, 0.15), transparent 38%),
        linear-gradient(135deg, #FFFFFF 0%, #F9F8F4 100%);
      margin-bottom: 0.9rem;
      box-shadow: var(--shadow);
    }
    .hero::after {
      content: ""; position: absolute; width: 170px; height: 170px; right: -55px; bottom: -85px;
      border: 26px solid rgba(217, 78, 31, 0.08); border-radius: 50%;
    }
    .hero-kicker { color: var(--orange); font-size: 0.76rem; font-weight: 800; letter-spacing: 0.15em; }
    .hero h1 { font-size: 2.55rem; line-height: 1.02; margin: 0.3rem 0 0.45rem; }
    .hero h1 span { color: var(--orange); }
    .hero h1 small {
      color: var(--teal); font-size: 0.95rem; font-family: 'JetBrains Mono', monospace;
      background: var(--teal-soft); padding: 0.15rem 0.5rem; border-radius: 8px; vertical-align: middle;
    }
    .hero p { color: var(--muted); margin: 0; max-width: 760px; font-size: 0.96rem; line-height: 1.5; }
    .hero-tagline {
      margin-top: 0.75rem; font-family: 'JetBrains Mono', monospace; font-size: 0.78rem;
      font-weight: 700; color: var(--text); letter-spacing: 0.06em;
    }

    /* Higher contrast & legible section headers */
    .section-label { color: var(--text); font-size: 0.78rem; font-weight: 800; letter-spacing: 0.13em; margin: 0.85rem 0 0.55rem; }
    .section-label::before { content: ""; display: inline-block; width: 20px; height: 3px; background: var(--orange); margin: 0 8px 3px 0; border-radius: 3px; }
    [data-testid="stHorizontalBlock"] { gap: 0.75rem; }

    /* Precision metric cards with hover lift and tabular monospace numerals */
    .metric-card {
      border: 1px solid var(--line); border-radius: 16px; padding: 0.9rem 1.05rem;
      background: var(--surface); min-height: 92px; position: relative; overflow: hidden;
      box-shadow: 0 4px 14px rgba(18, 26, 31, 0.04);
      transition: transform 0.18s ease, box-shadow 0.18s ease;
    }
    .metric-card:hover { transform: translateY(-2px); box-shadow: 0 8px 20px rgba(18, 26, 31, 0.08); }
    .metric-card::after { content: ""; position: absolute; width: 64px; height: 64px; border-radius: 50%; right: -28px; top: -28px; background: rgba(15, 130, 145, 0.06); }
    .metric-label { color: var(--muted); font-size: 0.72rem; letter-spacing: 0.09em; font-weight: 800; }
    .metric-value { font-family: 'JetBrains Mono', 'Space Grotesk', monospace; font-size: 1.28rem; font-weight: 700; margin-top: 0.38rem; color: var(--text); }
    .metric-card.gold { border-top: 3.5px solid var(--amber); }
    .metric-card.violet { border-top: 3.5px solid var(--teal); }
    .metric-card.green { border-top: 3.5px solid var(--teal); }
    .metric-card.rose { border-top: 3.5px solid var(--orange); }
    .metric-card.phase { border-top: 3.5px solid var(--orange); }

    .panel-title { font-family: 'Space Grotesk', sans-serif; font-weight: 700; font-size: 1.08rem; margin-top: 0.4rem; color: var(--text); }
    .phase-note, .method-note, .limit-card, .why-card {
      border: 1px solid var(--line); background: var(--surface);
      border-radius: 14px; padding: 0.9rem 1.05rem; color: var(--muted);
      font-size: 0.90rem; line-height: 1.55; box-shadow: 0 4px 14px rgba(18, 26, 31, 0.04);
    }
    .method-note { margin-top: 1rem; border-left: 4px solid var(--orange); }
    .limit-card { border-left: 4px solid var(--teal); }
    .why-card { background: linear-gradient(135deg, #FFFFFF, #F4F9F8); }
    .phase-note b, .method-note b, .limit-card b, .why-card b { color: var(--text); }
    .scope-strip {
      border: 1px solid rgba(217, 78, 31, 0.28); background: rgba(217, 78, 31, 0.065);
      color: var(--text); border-radius: 12px; padding: 0.72rem 0.95rem;
      font-size: 0.86rem; line-height: 1.5; margin: 0.5rem 0 0.8rem;
    }
    .scope-strip b { color: var(--text); }
    .muted { color: var(--muted); font-weight: 600; }

    /* Navigation tabs */
    .stTabs [data-baseweb="tab-list"] { gap: 0.45rem; background: transparent; margin-bottom: 0.2rem; }
    .stTabs [data-baseweb="tab"] {
      background: rgba(255, 255, 255, 0.78); border: 1px solid var(--line); border-radius: 11px;
      color: var(--muted); padding: 0.55rem 1.05rem; font-weight: 700; font-size: 0.92rem;
    }
    .stTabs [aria-selected="true"] {
      color: var(--text); border-color: var(--orange); background: var(--surface);
      box-shadow: 0 4px 12px rgba(18, 26, 31, 0.07);
    }

    /* Buttons & controls */
    div.stButton > button, div.stDownloadButton > button {
      border-radius: 11px; border: 1px solid var(--line); background: var(--text);
      color: #FFFFFF; font-weight: 700; font-size: 0.92rem; min-height: 42px; transition: 0.18s ease;
    }
    div.stButton > button:hover, div.stDownloadButton > button:hover {
      border-color: var(--orange); background: var(--orange); color: #FFFFFF; transform: translateY(-1px);
    }
    [data-testid="stSlider"] [data-baseweb="slider"] div[role="slider"] { background: var(--orange); }
    [data-testid="stProgress"] > div > div { background: var(--orange); }
    .stCaption, [data-testid="stMarkdownContainer"] p { color: var(--muted); font-size: 0.90rem; }

    div[data-baseweb="select"] > div, div[data-baseweb="input"] > div {
      background: var(--surface); border-color: var(--line); border-radius: 10px;
    }
    [data-testid="stExpander"] { border: 1px solid var(--line); border-radius: 12px; background: rgba(255, 255, 255, 0.78); }
    [data-testid="stDataFrame"] { border: 1px solid var(--line); border-radius: 12px; overflow: hidden; }
    </style>
    """, unsafe_allow_html=True)
