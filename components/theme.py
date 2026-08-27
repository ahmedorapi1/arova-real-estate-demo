from __future__ import annotations

import base64
from functools import lru_cache
from pathlib import Path

import streamlit as st

from src.config import BrandConfig
from src.i18n import t
from src.utils import safe_html


REFERENCE_LOGO_PATH = Path(__file__).resolve().parent.parent / "reference-logo.png"


@lru_cache(maxsize=1)
def _reference_logo_data_uri() -> str:
    try:
        encoded = base64.b64encode(REFERENCE_LOGO_PATH.read_bytes()).decode("ascii")
    except OSError:
        return ""
    return f"data:image/png;base64,{encoded}"


def inject_theme(brand: BrandConfig) -> None:
    st.markdown(
        f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600&family=Noto+Kufi+Arabic:wght@600;700&family=Playfair+Display:wght@600;700&family=Tajawal:wght@400;500;700&display=swap');
:root {{
  --navy: {safe_html(brand.primary_color)};
  --gold: {safe_html(brand.accent_color)};
  --sand: #D6C3A5;
  --off-white: #F8F6F2;
  --charcoal: #1F2937;
  --muted: #6B7280;
  --green: #2E7D5B;
  --border: #E8E2D9;
}}
html {{ scroll-behavior: smooth; direction:rtl; max-width:100%; overflow-x:hidden; }}
.nova-scroll-anchor {{ position:relative; height:0; scroll-margin-top:1rem; }}
body, [data-testid="stAppViewContainer"] {{
  background: var(--off-white);
  color: var(--charcoal);
  font-family: 'Tajawal', 'DM Sans', sans-serif;
  direction:rtl;
  text-align:right;
  max-width:100%; overflow-x:hidden;
}}
[data-testid="stHeader"] {{ background: transparent; height:0; min-height:0; }}
[data-testid="stMain"], [data-testid="stMainBlockContainer"] {{ max-width:100%; overflow-x:clip; }}
[data-testid="stToolbar"], #MainMenu, footer {{ visibility: hidden; }}
.block-container {{ max-width:1240px; padding-top:.6rem; padding-bottom:0; }}
.block-container > [data-testid="stVerticalBlock"] > [data-testid="stElementContainer"]:has(.aqarflow-rtl-marker),
.block-container > [data-testid="stVerticalBlock"] > [data-testid="stElementContainer"]:has(#top),
.block-container > [data-testid="stVerticalBlock"] > [data-testid="stElementContainer"]:has(#properties),
.block-container > [data-testid="stVerticalBlock"] > .st-key-saved_properties_browser_storage {{
  position:absolute !important; width:1px !important; height:1px !important; overflow:hidden !important;
}}
h1, h2, h3 {{ font-family: 'Noto Kufi Arabic', 'Tajawal', sans-serif !important; color: var(--navy); letter-spacing:0; }}
h1 {{ font-size: clamp(2.65rem, 5.7vw, 5rem) !important; line-height: 1.02 !important; }}
h2 {{ font-size: clamp(1.9rem, 3vw, 2.7rem) !important; }}
p {{ line-height: 1.65; }}
a {{ color: inherit; text-decoration: none; }}
.site-header {{
  display:flex; align-items:center; justify-content:space-between; gap:2rem;
  margin:0; padding:.35rem 0 .55rem; border-bottom:1px solid var(--border); direction:rtl;
}}
.brand-lockup {{ display:flex; align-items:center; gap:.9rem; min-width:270px; direction:ltr; }}
.brand-mark {{
  width:42px; height:42px; border:1px solid var(--gold); color:var(--gold);
  display:flex; align-items:center; justify-content:center; font-family:'Playfair Display',serif;
  font-weight:700; font-size:1rem; border-radius:7px;
}}
.brand-logo-frame {{ width:72px; height:66px; overflow:hidden; display:flex; align-items:center; justify-content:center; flex:0 0 72px; }}
.brand-logo-frame .brand-logo {{ width:96px !important; height:96px !important; max-width:none !important; object-fit:contain; flex:0 0 96px; }}
.brand-name {{ font-family:'DM Sans',sans-serif; font-weight:600; color:var(--navy); letter-spacing:.09em; text-transform:uppercase; font-size:1rem; line-height:1.25; direction:ltr; text-align:left; }}
.nav-links {{ display:flex; align-items:center; gap:2rem; color:#3D4655; font-size:.9rem; }}
.nav-links a {{ padding:.55rem .15rem; border-bottom:1px solid transparent; }}
.nav-links a:hover, .nav-links a[aria-current="page"] {{ color:var(--navy); border-bottom-color:var(--gold); }}
.contact-pill {{ background:var(--gold); color:white !important; padding:.7rem 1rem; border-radius:7px; box-shadow:0 5px 16px rgba(201,165,92,.18); }}
.demo-note {{
  margin:.8rem 0 0; padding:.5rem .75rem; border:1px solid #E7D7B9; background:#FBF6EC;
  color:#795F2A; border-radius:7px; font-size:.78rem; display:inline-block;
}}
.hero-copy {{ padding:1.45rem 0 .45rem 1rem; }}
.eyebrow {{ color:var(--gold); font-size:.78rem; letter-spacing:.04em; font-weight:600; margin-bottom:.6rem; }}
.hero-copy h1 {{ font-family:'Tajawal','Noto Kufi Arabic',sans-serif !important; font-weight:700; font-size:clamp(2.3rem,4.15vw,3.6rem) !important; line-height:1.12 !important; margin:.05rem 0 .85rem; max-width:780px; }}
.hero-copy h1 .hero-line {{ display:block; }}
.hero-copy h1 .hero-line-accent {{ color:var(--gold); font-size:.9em; margin-top:.22em; }}
.hero-copy p {{ max-width:620px; color:var(--muted); font-size:1.04rem; margin:.2rem 0 .45rem; }}
.hero-photo {{ height:455px; margin-top:1.45rem; border-radius:12px; background-size:cover; background-position:center; position:relative; overflow:hidden; box-shadow:0 18px 50px rgba(15,23,42,.12); }}
.hero-photo:after {{ content:''; position:absolute; inset:0; background:linear-gradient(180deg,rgba(15,23,42,.02),rgba(15,23,42,.28)); }}
.hero-badge {{ position:absolute; z-index:2; left:1.4rem; bottom:1.4rem; right:1.4rem; color:white; padding:1rem; border-top:1px solid rgba(255,255,255,.5); }}
.hero-badge strong {{ font-family:'Noto Kufi Arabic','Tajawal',sans-serif; font-size:1.15rem; display:block; }}
.search-label {{ color:var(--navy); font-weight:600; margin:.15rem 0 .35rem; }}
[data-testid="stTextArea"] textarea, [data-testid="stTextInput"] input, [data-testid="stSelectbox"] > div > div {{
  background:#fff !important; border-color:#DDD6CC !important; border-radius:8px !important;
  direction:rtl !important; text-align:right !important;
}}
[data-testid="stTextArea"] textarea::placeholder, [data-testid="stTextInput"] input::placeholder {{ text-align:right; }}
[data-testid="stChatInput"] {{ direction:rtl; text-align:right; }}
[data-testid="stChatInput"] textarea {{ direction:rtl; text-align:right; }}
[data-testid="stHorizontalBlock"] {{ direction:rtl; }}
[data-testid="stHorizontalBlock"] > div {{ direction:rtl; text-align:right; }}
[data-testid="stTextArea"] textarea:focus, [data-testid="stTextInput"] input:focus {{ border-color:var(--gold) !important; box-shadow:0 0 0 1px var(--gold) !important; }}
.stButton > button, .stFormSubmitButton > button {{
  border-radius:7px; min-height:2.65rem; font-weight:600; border:1px solid #D9D1C5;
  transition:transform .15s ease, box-shadow .15s ease; background:#fff; color:var(--navy) !important;
  direction:rtl;
}}
.stButton > button *, .stFormSubmitButton > button * {{ color:inherit !important; }}
.stButton > button:hover, .stFormSubmitButton > button:hover {{ border-color:var(--gold); color:var(--navy) !important; transform:translateY(-1px); box-shadow:0 6px 18px rgba(15,23,42,.08); }}
.stButton > button:focus, .stButton > button:focus-visible {{ color:var(--navy) !important; border-color:var(--gold) !important; box-shadow:0 0 0 2px rgba(201,165,92,.25) !important; }}
.stButton > button:active {{ background:#B99043 !important; color:var(--navy) !important; border-color:#B99043 !important; transform:translateY(0); }}
.stButton > button:disabled {{ background:#F3F0EA !important; color:#475569 !important; border-color:#D9D1C5 !important; opacity:.68; }}
.stButton > button[data-testid="stBaseButton-primary"], .stButton > button[kind="primary"] {{
  background:#fff !important; color:var(--navy) !important; border:1px solid var(--gold) !important;
}}
.stButton > button[data-testid="stBaseButton-primary"]:hover, .stButton > button[kind="primary"]:hover,
.stButton > button[data-testid="stBaseButton-primary"]:focus, .stButton > button[kind="primary"]:focus {{
  background:var(--gold) !important; color:var(--navy) !important; border-color:var(--gold) !important;
}}
.stButton > button[data-testid="stBaseButton-primary"]:active, .stButton > button[kind="primary"]:active {{
  background:#B99043 !important; color:var(--navy) !important; border-color:#B99043 !important;
}}
.stButton > button[data-testid="stBaseButton-primary"]:disabled, .stButton > button[kind="primary"]:disabled {{
  background:#F3F0EA !important; color:#475569 !important; border-color:#D9D1C5 !important;
}}
.stFormSubmitButton > button {{ background:var(--navy); border-color:var(--navy); color:white !important; }}
.stFormSubmitButton > button:hover, .stFormSubmitButton > button:focus {{ background:var(--gold); color:var(--navy) !important; }}
[class*="st-key-saved_control_active_"] button {{
  background:var(--gold) !important; color:var(--navy) !important; border-color:var(--gold) !important;
}}
[class*="st-key-saved_control_active_"] button:hover,
[class*="st-key-saved_control_active_"] button:focus,
[class*="st-key-saved_control_active_"] button:active {{
  background:#B99043 !important; color:var(--navy) !important; border-color:#B99043 !important;
}}
[class*="st-key-saved_control_idle_"] button {{
  background:transparent !important; color:#475569 !important; border-color:#D9D1C5 !important;
}}
[class*="st-key-quick_filter_active_"] button {{
  background:#FBF6EC !important; color:var(--navy) !important; border-color:var(--gold) !important;
  box-shadow:inset 0 0 0 1px rgba(201,165,92,.2) !important;
}}
[class*="st-key-quick_filter_active_"] button:hover,
[class*="st-key-quick_filter_active_"] button:focus {{
  background:#F7E9CE !important; color:var(--navy) !important; border-color:var(--gold) !important;
}}
[class*="st-key-quick_filter_idle_"] button {{
  background:white !important; color:#475569 !important; border-color:#D9D1C5 !important;
}}
.st-key-quick_search_cta .stButton > button,
.st-key-quick_search_cta .stButton > button[data-testid="stBaseButton-primary"] {{
  background:var(--navy) !important; color:white !important; border-color:var(--navy) !important;
}}
.st-key-quick_search_cta .stButton > button:hover,
.st-key-quick_search_cta .stButton > button:focus,
.st-key-quick_search_cta .stButton > button[data-testid="stBaseButton-primary"]:hover,
.st-key-quick_search_cta .stButton > button[data-testid="stBaseButton-primary"]:focus {{
  background:var(--gold) !important; color:var(--navy) !important; border-color:var(--gold) !important;
}}
.section-head {{ display:flex; align-items:end; justify-content:space-between; margin:3.5rem 0 1.1rem; }}
.home-section-head {{ margin-top:2rem; }}
.section-head h2 {{ margin:0; }}
.section-head p {{ color:var(--muted); margin:0; }}
.property-card {{ background:#fff; border:1px solid var(--border); border-radius:10px; overflow:hidden; box-shadow:0 6px 22px rgba(15,23,42,.045); min-height:510px; }}
.property-image-wrap {{ position:relative; height:225px; overflow:hidden; background:#E9E4DB; }}
.property-image {{ width:100%; height:100%; object-fit:cover; transition:transform .35s ease; }}
.property-card:hover .property-image {{ transform:scale(1.025); }}
.card-badge {{ position:absolute; right:.8rem; left:auto; bottom:.8rem; background:#F7E5AA; color:#59400A; padding:.4rem .65rem; border-radius:5px; font-size:.75rem; font-weight:600; }}
.card-badge.status-alert {{ background:#FFF1E8; color:#9A3412; border:1px solid #FED7AA; }}
.match-score {{ position:absolute; left:.8rem; right:auto; top:.8rem; background:rgba(15,23,42,.9); color:white; padding:.38rem .58rem; border-radius:5px; font-size:.74rem; font-weight:600; }}
.property-body {{ padding:1.05rem 1.1rem 1.2rem; direction:rtl; text-align:right; }}
.property-location {{ color:var(--muted); font-size:.8rem; margin:.15rem 0 .75rem; }}
.property-title {{ font-family:'Playfair Display','DM Sans',serif; color:var(--navy); font-size:1.28rem; font-weight:700; line-height:1.2; direction:ltr; text-align:right; }}
.property-facts {{ display:flex; gap:1.1rem; font-size:.82rem; color:#4B5563; padding:.6rem 0 .9rem; border-bottom:1px solid #EEE9E2; }}
.property-price {{ font-family:'Tajawal','DM Sans',sans-serif; color:var(--navy); font-size:1.45rem; font-weight:700; margin:.75rem 0 .55rem; }}
.payment-grid {{ display:grid; grid-template-columns:1fr 1fr; gap:.8rem; }}
.payment-grid span {{ display:block; color:var(--muted); font-size:.72rem; margin-bottom:.16rem; }}
.payment-grid strong {{ font-size:.84rem; color:var(--charcoal); }}
.relax-note {{ margin-top:.85rem; padding:.55rem .65rem; background:#FBF6EC; color:#765D2A; border-right:2px solid var(--gold); font-size:.73rem; line-height:1.5; }}
.detail-shell {{ background:white; border:1px solid var(--border); padding:1.25rem; border-radius:11px; box-shadow:0 8px 28px rgba(15,23,42,.05); }}
.detail-kicker {{ color:var(--gold); text-transform:uppercase; letter-spacing:.14em; font-size:.75rem; font-weight:600; }}
.financial-panel, .match-panel, .project-panel {{ background:#fff; border:1px solid var(--border); border-radius:10px; padding:1.2rem; height:100%; }}
.financial-row {{ display:flex; justify-content:space-between; gap:1rem; padding:.5rem 0; border-bottom:1px solid #F0ECE6; font-size:.88rem; }}
.financial-row span {{ color:var(--muted); }}
.check-row {{ padding:.37rem 0; color:#334155; font-size:.9rem; }}
.check-row:before {{ content:'✓'; color:var(--green); font-weight:700; margin-left:.55rem; }}
.compare-wrap {{ overflow-x:auto; background:#fff; border:1px solid var(--border); border-radius:10px; padding:.5rem 1rem 1rem; }}
.compare-table {{ width:100%; border-collapse:collapse; min-width:720px; direction:rtl; }}
.compare-table th, .compare-table td {{ padding:.8rem .7rem; border-bottom:1px solid #EEE9E2; text-align:right; font-size:.85rem; }}
.compare-table th {{ color:var(--navy); font-family:'Noto Kufi Arabic','Tajawal',sans-serif; font-size:.9rem; }}
.compare-table td:first-child {{ color:var(--muted); font-weight:500; }}
.assistant-answer {{ background:var(--navy); color:#F9FAFB; padding:1rem 1.1rem; border-radius:9px; line-height:1.65; }}
.st-key-ask_nova_launcher {{
  position:fixed; right:1.35rem; bottom:1.25rem; z-index:9998; width:auto !important;
}}
.st-key-ask_nova_launcher button {{
  background:var(--navy) !important; color:white !important; border:1px solid rgba(201,165,92,.7) !important;
  border-radius:999px !important; min-height:3.15rem; padding:.7rem 1.05rem !important;
  box-shadow:0 14px 38px rgba(15,23,42,.28) !important;
}}
.st-key-ask_nova_launcher button:hover, .st-key-ask_nova_launcher button:focus {{
  background:var(--gold) !important; color:var(--navy) !important;
}}
.st-key-ask_nova_panel {{
  position:fixed; right:1.25rem; bottom:1.2rem; z-index:9999;
  width:min(430px,calc(100vw - 2rem)); max-height:min(760px,calc(100vh - 2.4rem));
  overflow-y:auto; overscroll-behavior:contain; padding:1rem;
  background:#fff; border:1px solid var(--border); border-radius:16px;
  box-shadow:0 24px 70px rgba(15,23,42,.25); direction:ltr; text-align:left;
  animation:nova-panel-in .18s ease-out;
}}
@keyframes nova-panel-in {{
  from {{ opacity:0; transform:translateY(10px) scale(.985); }}
  to {{ opacity:1; transform:translateY(0) scale(1); }}
}}
.nova-chat-header {{ display:flex; align-items:center; gap:.72rem; padding:.15rem 0 .65rem; }}
.nova-chat-header strong {{ display:block; color:var(--navy); font-family:'DM Sans',sans-serif; font-size:1.03rem; }}
.nova-chat-header span {{ display:block; color:var(--muted); font-size:.78rem; margin-top:.08rem; }}
.nova-ai-mark {{
  width:40px; height:40px; flex:0 0 40px; border-radius:50%; display:flex; align-items:center; justify-content:center;
  background:var(--navy); color:var(--gold); border:1px solid var(--gold); font-size:1.1rem;
}}
.st-key-ask_nova_panel [data-testid="stChatMessage"] {{
  background:#FAF9F6; border:1px solid #EEE9E2; border-radius:12px; padding:.7rem .8rem; margin:.55rem 0;
}}
.st-key-ask_nova_panel [data-testid="stChatMessage"] p {{ margin:.1rem 0; line-height:1.55; }}
.st-key-ask_nova_panel [data-testid="stChatInput"] {{ position:static !important; bottom:auto !important; padding-top:.55rem; }}
.nova-property-card {{
  display:grid; grid-template-columns:92px 1fr; gap:.72rem; margin:.7rem 0 .4rem; padding:.55rem;
  border:1px solid var(--border); border-radius:10px; background:white; text-align:left;
}}
.nova-property-card[dir="rtl"] {{ text-align:right; }}
.nova-property-card img {{ width:92px; height:92px; object-fit:cover; border-radius:7px; }}
.nova-property-copy {{ min-width:0; display:flex; flex-direction:column; gap:.1rem; }}
.nova-property-copy strong {{ color:var(--navy); font-size:.9rem; line-height:1.25; }}
.nova-property-copy span, .nova-property-copy small {{ color:var(--muted); font-size:.72rem; line-height:1.35; }}
.nova-property-copy b {{ color:var(--navy); font-size:.91rem; }}
.nova-property-status {{ color:var(--green); font-size:.68rem; font-weight:700; text-transform:uppercase; letter-spacing:.05em; }}
.nova-project-row {{
  display:flex; flex-direction:column; gap:.12rem; padding:.65rem .75rem; margin:.6rem 0 .35rem;
  border:1px solid var(--border); border-radius:9px; background:white;
}}
.nova-project-row strong {{ color:var(--navy); }}
.nova-project-row span {{ color:var(--muted); font-size:.75rem; }}
.numeric, bdi {{ direction:ltr; unicode-bidi:isolate; display:inline-block; }}
.ltr-content {{ direction:ltr; unicode-bidi:isolate; }}
.follow-up-shell {{ margin-top:1rem; padding:1rem; background:#fff; border:1px solid var(--border); border-radius:10px; box-shadow:0 6px 20px rgba(15,23,42,.04); }}
.project-hero {{ background:#fff; border:1px solid var(--border); border-radius:11px; padding:1.25rem; margin-bottom:1rem; }}
.project-hero p {{ color:var(--muted); }}
.footer-shell {{ margin-top:4rem; background:var(--navy); color:white; padding:2.5rem max(1rem, calc((100vw - 1200px)/2)); width:100vw; position:relative; left:50%; transform:translateX(-50%); }}
body:has(.hero-copy) .footer-shell {{
  padding-inline:max(1rem, calc((100% - 1120px)/2)); width:100%; max-width:100%; position:static; left:auto; transform:none;
}}
.footer-grid {{ display:grid; grid-template-columns:1.2fr 1fr 1fr; gap:2rem; }}
.footer-shell small, .footer-shell p {{ color:#B7C0CF; }}
div[data-testid="stAlert"] {{ border-radius:8px; }}
@media (max-width: 800px) {{
  .block-container {{ padding-top:.35rem; padding-left:1rem; padding-right:1rem; }}
  .site-header {{ padding:.25rem 0 .65rem; flex-direction:column; align-items:stretch; gap:.45rem; }}
  .brand-lockup {{ min-width:0; align-self:flex-start; }}
  .brand-logo-frame {{ width:64px; height:58px; flex-basis:64px; }}
  .brand-logo-frame .brand-logo {{ width:86px !important; height:86px !important; flex-basis:86px; }}
  .brand-name {{ font-size:.94rem; white-space:nowrap; }}
  .nav-links {{ display:flex; width:100%; gap:.45rem .8rem; justify-content:flex-start; flex-wrap:wrap; font-size:.84rem; }}
  .nav-links a {{ min-height:2.5rem; display:flex; align-items:center; }}
  .contact-pill {{ padding:.55rem .75rem; }}
  .hero-copy {{ padding:1.2rem 0 .45rem; }}
  .hero-copy h1 {{ font-size:clamp(2rem,9vw,2.42rem) !important; line-height:1.17 !important; }}
  .hero-copy h1 .hero-line-accent {{ margin-top:.24em; }}
  .hero-photo {{ height:300px; margin-top:.65rem; }}
  [class*="st-key-home_quick_prompts"] [data-testid="stHorizontalBlock"] {{
    display:grid !important; grid-template-columns:repeat(2,minmax(0,1fr)) !important; gap:.55rem !important;
  }}
[class*="st-key-home_quick_prompts"] [data-testid="stHorizontalBlock"] > div {{
    width:auto !important; min-width:0 !important; flex:none !important;
  }}
  [class*="st-key-home_quick_prompts"] .stButton > button {{ min-height:2.8rem; }}
  .property-card {{ min-height:0; }}
  .section-head {{ align-items:flex-start; flex-direction:column; gap:.4rem; }}
  .home-section-head {{ margin-top:2.25rem; }}
  .payment-grid {{ grid-template-columns:1fr; }}
  .footer-grid {{ grid-template-columns:1fr; }}
  .st-key-ask_nova_launcher {{ right:.85rem; bottom:.85rem; }}
  .st-key-ask_nova_panel {{
    inset:.55rem; width:auto; max-height:none; border-radius:13px; padding:.85rem;
  }}
}}
</style>
<div class="aqarflow-rtl-marker" data-language="ar-EG" dir="rtl"></div>
""",
        unsafe_allow_html=True,
    )


def render_header(brand: BrandConfig, active_view: str = "home", saved_count: int = 0) -> None:
    logo_source = brand.logo_url.strip() or _reference_logo_data_uri()
    if logo_source:
        mark = f'<span class="brand-logo-frame"><img class="brand-logo" src="{safe_html(logo_source)}" alt="شعار AROVA Properties"></span>'
    else:
        initials = "".join(part[0] for part in brand.company_name.split()[:2]).upper()
        mark = f'<div class="brand-mark">{safe_html(initials)}</div>'
    st.markdown(
        f"""
<header class="site-header">
  <a class="brand-lockup" href="?view=home" target="_self">{mark}<span class="brand-name">{safe_html(brand.company_name)}</span></a>
  <nav class="nav-links" aria-label="{t('nav.label')}">
    <a href="?view=home" target="_self" {'aria-current="page"' if active_view == 'home' else ''}>{t('nav.home')}</a>
    <a href="?view=properties" target="_self" {'aria-current="page"' if active_view == 'properties' else ''}>{t('nav.properties')}</a>
    <a href="?view=projects" target="_self" {'aria-current="page"' if active_view in {'projects', 'project'} else ''}>{t('nav.projects')}</a>
    <a href="?view=saved" target="_self" {'aria-current="page"' if active_view == 'saved' else ''}>{t('nav.saved')}{f' ({saved_count})' if saved_count else ''}</a>
    <a href="?view=home#contact" target="_self" class="contact-pill">{t('nav.contact')}</a>
  </nav>
</header>
""",
        unsafe_allow_html=True,
    )
