"""Patient Zero: web app. Run: streamlit run app.py"""
import difflib
import html
import json
import re
import time
from urllib.parse import urlparse

import streamlit as st

import research_ui as rui
from patientzero import config, research, trace
from patientzero.textcheck import figure_values

st.set_page_config(page_title="Patient Zero", page_icon="◼", layout="wide", initial_sidebar_state="expanded")

LIVE_PER_SESSION = 3
LIVE_PER_HOUR = 30
REPO = "https://github.com/MalyadriTalentz/patient-zero"
E = html.escape

st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Geist:wght@300..700&family=Geist+Mono:wght@400..600&display=swap');
:root{--card:#ffffff;--sand:#f4f4f5;--brass:#4f46e5;--navy2:#27272a;--serif:'Geist',system-ui,sans-serif;--ease:cubic-bezier(.22,1,.36,1);--ink:#0a0a0a;--paper:#ffffff;--rule:#e4e4e7;--muted:#71717a;--hl:#e0e7ff;--red:#dc2626;--amber:#d97706;--green:#15803d;--grey:#52525b}
html,body,.stMarkdown,p,li,input,textarea,button,label{font-family:'Geist',system-ui,sans-serif}
#MainMenu,footer,[data-testid="stToolbar"],[data-testid="stDecoration"]{visibility:hidden;height:0}
header[data-testid="stHeader"]{background:transparent}
.block-container{max-width:1000px;padding-top:2.6rem;padding-bottom:4rem}
.mono{font-family:'Geist Mono',monospace}
/* product shell */
.block-container{max-width:1080px!important;padding-top:2.2rem!important}
[data-testid="stSidebar"]{background:#fafafa;border-right:1px solid var(--rule)}
[data-testid="stSidebar"] .stButton button{justify-content:flex-start;text-align:left;border:0;background:transparent;font-weight:400;color:#3f3f46;padding:.3rem .6rem;min-height:0;font-size:.86rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
[data-testid="stSidebar"] .stButton button:hover{background:#f4f4f5;color:var(--ink)}
[data-testid="stSidebar"] .stButton button[kind="primary"]{background:var(--ink);color:#fff;justify-content:center;font-weight:500;padding:.5rem .6rem;border-radius:8px;margin-bottom:.4rem}
[data-testid="stSidebar"] [role="radiogroup"] label{padding:.28rem .5rem;border-radius:6px;width:100%}
[data-testid="stSidebar"] [role="radiogroup"] label:hover{background:#f4f4f5}
[data-testid="stSidebar"] [role="radiogroup"] label>div:first-child{display:none!important}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked){background:#e4e4e7;font-weight:600}
.pz-brand{font:600 1.02rem 'Geist',sans-serif;letter-spacing:-.01em;margin:0 0 14px 4px}
.pz-brand span{display:block;font:400 .72rem 'Geist',sans-serif;color:var(--muted);margin-top:1px}
.pz-side{font:600 .68rem 'Geist',sans-serif;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);margin:18px 0 4px 6px}
.pz-side.foot{text-transform:none;font-weight:400;letter-spacing:0;font-size:.78rem}
.pz-hello{text-align:center;margin:9vh auto 26px;max-width:640px}
.pz-hello h1{font:600 2rem/1.2 'Geist',sans-serif;letter-spacing:-.02em;margin:0 0 8px;padding:0}
.pz-hello p{color:var(--muted);font-size:.98rem;line-height:1.5;margin:0}
.pz-hello.sm{text-align:left;margin:0 0 18px;max-width:none}.pz-hello.sm h1{font-size:1.5rem}
.stMain .stButton button{border-radius:10px;border:1px solid var(--rule);font-weight:400;color:#3f3f46}
.stMain .stButton button:hover{border-color:#a1a1aa;color:var(--ink)}
.stMain .stButton button[kind="primary"]{background:var(--ink);border-color:var(--ink);color:#fff;font-weight:500}
.pz-h1,.pz-vt,.pz-q,.pz-askq,.pz-said,.pz-case,.pz-n{letter-spacing:-.01em}
.pz-verdict,.pz-flow div,.pz-tel .card,.pz-diff,.pz-facts,.pz-facts div{border-radius:10px}
.pz-flow div{border-color:var(--rule)}.pz-flow div.hot{border-color:var(--ink)}
.pz-facts b,.pz-guard b{font-weight:600}
.pz-foot{margin-top:40px;font-size:.78rem;color:var(--muted)}
/* masthead */
.pz-top{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;border-top:3px solid var(--ink);border-bottom:1px solid var(--ink);padding:7px 0;font:500 .72rem 'Geist Mono',monospace;letter-spacing:.08em;text-transform:uppercase}
.pz-logo{font-weight:600;letter-spacing:.22em}
.pz-h1{font:400 3.4rem/1.02 'Geist',system-ui,sans-serif;margin:26px 0 8px;letter-spacing:-.01em;color:var(--ink)}
.pz-h1 em{color:var(--amber)}
.pz-lede{max-width:640px;color:#3f3f46;font-size:1rem;line-height:1.5;margin:6px 0 16px}
.pz-strip{display:flex;flex-wrap:wrap;gap:22px;align-items:baseline;border-top:1px solid var(--ink);border-bottom:1px solid var(--rule);padding:8px 0;margin:0 0 18px;font-size:.8rem;color:#3f3f46}
.pz-strip b{font:400 1.7rem/1 'Geist',system-ui,sans-serif;color:var(--ink);margin-right:6px}
.pz-strip a{margin-left:auto;font:.7rem 'Geist Mono',monospace;color:var(--muted)}
.pz-case{font:italic 400 1.25rem/1.3 'Geist',system-ui,sans-serif;margin:4px 0 2px;color:#3f3f46}
.pz-line{display:flex;gap:12px;align-items:baseline;flex-wrap:wrap}
.pz-line .pz-dom{color:var(--ink)!important;text-decoration:none}
.pz-line .pz-dom:hover{color:var(--amber)!important}
.pz-said{font:400 1.12rem/1.35 'Geist',system-ui,sans-serif;margin:8px 0 4px}
.pz-flow{display:flex;align-items:stretch;gap:6px;flex-wrap:wrap}
.pz-flow div{flex:1 1 150px;border:1px solid var(--ink);padding:10px 12px;background:#fafafa;animation:rise .5s ease both}
.pz-flow div.hot{background:var(--ink);color:var(--paper)}
.pz-flow b{display:block;font:600 .72rem 'Geist Mono',monospace;letter-spacing:.08em;text-transform:uppercase;margin-bottom:4px}
.pz-flow span{font-size:.84rem;line-height:1.35}
.pz-flow i{align-self:center;font-style:normal;color:var(--amber);font-family:'Geist Mono',monospace}
.pz-guard{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}
.pz-guard div{border-top:3px solid var(--ink);padding:8px 0}
.pz-guard b{display:block;font:400 1.3rem 'Geist',system-ui,sans-serif}
.pz-guard span{font-size:.82rem;color:#3f3f46}
.pz-facts{display:grid;grid-template-columns:repeat(3,1fr);border-top:1px solid var(--ink);border-bottom:1px solid var(--rule)}
.pz-facts div{padding:12px 16px 12px 0;border-right:1px solid var(--rule);margin-right:16px}
.pz-facts div:last-child{border-right:none}
.pz-facts b{display:block;font:400 2.5rem/1 'Geist',system-ui,sans-serif}
.pz-facts span{font-size:.86rem;color:#3f3f46}
.pz-src{font:.7rem 'Geist Mono',monospace;color:var(--muted);margin:6px 0 20px;letter-spacing:.03em}
.pz-src a{color:var(--muted)}
/* tabs */
[data-baseweb="tab-list"]{gap:26px;border-bottom:1px solid var(--rule)}
[data-baseweb="tab"]{font:500 .9rem 'Geist',sans-serif!important;letter-spacing:-.01em;padding:10px 0!important;color:var(--muted)}
[data-baseweb="tab"][aria-selected="true"]{color:var(--ink)}
[data-baseweb="tab"] p{font:inherit!important}
[data-baseweb="tab-highlight"]{background:var(--brass)!important}
.stTextInput input,.stTextArea textarea,[data-baseweb="select"]>div{border-radius:10px!important}
.stButton button,.stDownloadButton button{font:400 .9rem 'Geist',sans-serif;border-radius:12px}
/* trail */
.pz-k{font:600 .68rem 'Geist Mono',monospace;letter-spacing:.1em;text-transform:uppercase;color:var(--muted)}
.pz-verdict{border-left:8px solid var(--c);background:#fafafa;padding:12px 18px;margin:12px 0 6px}
.pz-verdict .pz-vt{font:400 1.9rem/1.1 'Geist',system-ui,sans-serif;color:var(--c);margin:0 0 4px}
.pz-vm{font:.74rem 'Geist Mono',monospace;color:var(--muted)}
.v-match{--c:var(--green)} .v-changed{--c:var(--amber)} .v-nowhere{--c:var(--red)} .v-unseen{--c:var(--grey)}
.pz-hop{display:grid;grid-template-columns:70px 1fr;position:relative}
.pz-rail{position:relative}
.pz-rail:after{content:"";position:absolute;left:24px;top:52px;bottom:0;border-left:1.5px solid var(--ink)}
.pz-hop.search .pz-rail:after{border-left-style:dashed}
.pz-hop.last .pz-rail:after{display:none}
.pz-n{font:400 2.5rem/1 'Geist',system-ui,sans-serif;color:var(--ink);padding-top:2px}
.pz-body{padding:0 0 26px;min-width:0}
.pz-arrive{font:600 .68rem 'Geist Mono',monospace;letter-spacing:.09em;text-transform:uppercase;color:var(--amber);margin:4px 0 3px}
.pz-dom{font:600 1.05rem 'Geist Mono',monospace;word-break:break-all}
.pz-title{font-size:.88rem;color:#3f3f46!important;text-decoration:underline;text-decoration-color:var(--rule)}
.pz-meta{font:.7rem 'Geist Mono',monospace;color:var(--muted);margin:3px 0 0;letter-spacing:.02em}
.pz-q{font:400 1.32rem/1.35 'Geist',system-ui,sans-serif;margin:12px 0 10px;padding:0 0 0 14px;border-left:3px solid var(--ink);color:var(--ink)}
.pz-q.none{font:italic .95rem 'IBM Plex Sans',sans-serif;color:var(--muted);border-left-color:var(--rule)}
mark{background:linear-gradient(transparent 52%,var(--hl) 52%);color:inherit;padding:0 1px}
.pz-stamps{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0}
.st{font:600 .64rem 'Geist Mono',monospace;letter-spacing:.07em;text-transform:uppercase;border:1px solid currentColor;padding:2px 6px}
.st.ok{color:var(--green)} .st.bad{color:var(--red)} .st.info{color:var(--grey)}
.pz-note{font-size:.86rem;color:#3f3f46;margin:6px 0}
details.pz-ctx{margin:6px 0;font-size:.84rem;color:#3f3f46}
details.pz-ctx summary{font:600 .66rem 'Geist Mono',monospace;letter-spacing:.09em;text-transform:uppercase;color:var(--muted);cursor:pointer}
details.pz-ctx p{margin:6px 0 0;padding:8px 10px;background:#fafafa;border:1px solid var(--rule)}
.pz-change{border:1px solid var(--amber);margin:12px 0 4px;background:#fafafa}
.pz-change .pz-k{color:var(--amber);padding:6px 10px;border-bottom:1px solid var(--amber)}
.pz-cmp{display:grid;grid-template-columns:1fr 1fr}
.pz-cmp div{padding:8px 10px;font:400 1.05rem/1.3 'Geist',system-ui,sans-serif}
.pz-cmp div+div{border-left:1px solid var(--amber)}
.pz-cmp span{display:block;font:600 .62rem 'Geist Mono',monospace;letter-spacing:.09em;text-transform:uppercase;color:var(--muted);margin-bottom:3px}
.pz-ans{white-space:pre-wrap;font-size:.92rem;line-height:1.5;margin:8px 0;padding:10px 12px;background:#fafafa;border:1px solid var(--rule)}
.pz-askq{font:400 1.35rem/1.3 'Geist',system-ui,sans-serif;margin:4px 0}
.pz-end{font:400 1.45rem/1.2 'Geist',system-ui,sans-serif;color:var(--c)}
.pz-running{font:.78rem 'Geist Mono',monospace;color:var(--amber);margin:4px 0 0 70px;display:flex;gap:8px;align-items:center}
.pz-dot{width:8px;height:8px;background:var(--amber);display:inline-block;animation:pz 1s infinite}
@keyframes pz{50%{opacity:.15}}
.pz-foot{margin-top:40px;border-top:1px solid var(--ink);padding-top:8px;font:.7rem 'Geist Mono',monospace;color:var(--muted);letter-spacing:.03em}
.pz-foot a{color:var(--muted)}
.stMarkdown table{border-collapse:collapse;font-size:.86rem}
.stMarkdown th{font:600 .68rem 'Geist Mono',monospace;letter-spacing:.06em;text-transform:uppercase;border-bottom:1.5px solid var(--ink)!important;background:transparent!important}
.stMarkdown td,.stMarkdown th{border:none!important;border-bottom:1px solid var(--rule)!important;padding:5px 10px 5px 0!important}

/* evidence map */
.pz-map{margin:6px 0 18px;border-top:1px solid var(--rule);border-bottom:1px solid var(--rule);padding:6px 0;overflow-x:auto}
.pz-map svg{display:block;min-width:520px}
.pz-map .edge{fill:none;stroke:var(--ink);stroke-width:1.6;stroke-dasharray:var(--len);stroke-dashoffset:var(--len);animation:draw .7s ease forwards}
.pz-map .edge.dash{stroke-dasharray:5 5;stroke-dashoffset:0;animation:fade .6s ease both}
.pz-map .node{transform-box:fill-box;transform-origin:center;animation:pop .45s cubic-bezier(.2,1.6,.4,1) both;cursor:pointer}
.pz-map .node:hover circle,.pz-map .node:hover rect{stroke-width:3.5}
.pz-map text{font-family:'Geist Mono',monospace}
.pz-map .lbl{font-size:11px;fill:var(--ink)} .pz-map .sub{font-size:9.5px;fill:var(--muted);letter-spacing:.06em}
.pz-map .elbl{font-size:9.5px;fill:var(--amber);font-weight:600}
@keyframes draw{to{stroke-dashoffset:0}} @keyframes pop{from{transform:scale(0);opacity:0}to{transform:scale(1);opacity:1}}
@keyframes fade{from{opacity:0}to{opacity:1}}
/* replay animation */
.anim .pz-hop{animation:rise .55s ease both}
@keyframes rise{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
/* word diff */
.pz-diff{margin:10px 0 2px;border:1px dashed var(--amber);padding:8px 10px;background:#fffbeb}
.pz-diff .row{font:400 1.06rem/1.5 'Geist',system-ui,sans-serif;margin:2px 0}
.pz-diff .row span.tag{display:inline-block;width:118px;font:600 .6rem 'Geist Mono',monospace;letter-spacing:.08em;text-transform:uppercase;color:var(--muted)}
.pz-diff del{color:var(--red);text-decoration:line-through;text-decoration-thickness:2px;background:rgba(180,35,24,.08)}
.pz-diff ins{text-decoration:none;background:rgba(180,71,12,.16);color:var(--amber);font-weight:600;padding:0 2px}
/* hero telephone */
.pz-tel{display:grid;grid-template-columns:1fr 34px 1fr 34px 1fr 34px .8fr;align-items:stretch;margin:4px 0 6px}
.pz-tel .card{border:1px solid var(--ink);background:#fafafa;padding:10px 12px;animation:rise .6s ease both}
.pz-tel .card.gone{border-style:dashed;border-color:var(--red);color:var(--red)}
.pz-tel .yr{font:600 .62rem 'Geist Mono',monospace;letter-spacing:.09em;text-transform:uppercase;color:var(--muted)}
.pz-tel .who{font:600 .82rem 'Geist Mono',monospace;margin:2px 0 6px}
.pz-tel .say{font:400 1.08rem/1.3 'Geist',system-ui,sans-serif}
.pz-tel .say b{background:linear-gradient(transparent 52%,var(--hl) 52%);font-weight:400}
.pz-tel .arr{display:flex;align-items:center;justify-content:center;font:1.2rem 'Geist Mono',monospace;color:var(--amber);animation:fade .6s ease both}
@media (max-width:700px){.pz-tel{grid-template-columns:1fr}.pz-tel .arr{transform:rotate(90deg)}}
@media (max-width:700px){.pz-guard{grid-template-columns:1fr 1fr}.pz-strip a{margin-left:0}.pz-h1{font-size:2.2rem}.pz-facts{grid-template-columns:1fr}.pz-facts div{border-right:none}.pz-hop{grid-template-columns:44px 1fr}.pz-n{font-size:1.8rem}.pz-cmp{grid-template-columns:1fr}.pz-running{margin-left:44px}}
/* navy and sand theme */
.stApp,[data-testid="stBottom"]>div,[data-testid="stBottomBlockContainer"]{background:var(--paper)}
[data-testid="stSidebar"]{background:#fafafa;border-right:1px solid var(--rule)}
[data-testid="stSidebar"] *{color:#3f3f46}
[data-testid="stSidebar"] .stButton button{color:#3f3f46;transition:background .18s ease,color .18s ease,transform .18s ease}
[data-testid="stSidebar"] .stButton button:hover{background:rgba(0,0,0,.05);color:#0a0a0a;transform:translateX(2px)}
[data-testid="stSidebar"] .stButton button[kind="primary"]{background:var(--ink);border-radius:10px}
[data-testid="stSidebar"] .stButton button[kind="primary"] *{color:#fff}
[data-testid="stSidebar"] .stButton button[kind="primary"]:hover{background:#27272a;transform:none}
[data-testid="stSidebar"] [role="radiogroup"] label{transition:background .18s ease}
[data-testid="stSidebar"] [role="radiogroup"] label:hover{background:rgba(0,0,0,.05)}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked){background:rgba(0,0,0,.06);box-shadow:inset 2px 0 0 var(--brass)}
.pz-brand{font:500 1.3rem var(--serif);letter-spacing:0;display:flex;flex-direction:column}
.pz-brand span{color:var(--brass)!important;letter-spacing:.12em;text-transform:uppercase;font-size:.62rem;margin-top:2px}
.pz-side{color:#a1a1aa!important}.pz-side.foot a{color:var(--muted)!important}
.pz-hello h1{font:500 2.5rem/1.15 var(--serif);letter-spacing:-.01em}.pz-hello.sm h1{font-size:1.9rem}
.pz-hello h1::after{content:"";display:block;width:44px;height:2px;background:var(--brass);margin:14px auto 0;animation:grow .7s .15s ease both;transform-origin:center}
.pz-hello.sm h1::after{margin-left:0;transform-origin:left}
.pz-hello,.pz-feats{animation:rise .5s ease both}
.stMain .stButton button{background:var(--card);border-color:var(--rule);color:var(--ink);transition:transform .18s ease,box-shadow .18s ease,border-color .18s ease;text-align:left}
.stMain .stButton button:hover{transform:translateY(-2px);border-color:var(--brass);box-shadow:0 6px 18px rgba(0,0,0,.08);color:var(--ink)}
.stMain .stButton button:active{transform:none}
.stMain .stButton button[kind="primary"]{background:var(--ink);color:var(--paper)}
[data-testid="stChatInput"]>div{background:var(--card);border:1px solid var(--rule);border-radius:14px;box-shadow:0 4px 16px rgba(0,0,0,.06);transition:border-color .2s ease,box-shadow .2s ease}
[data-testid="stChatInput"]>div:focus-within{border-color:var(--ink);box-shadow:0 6px 22px rgba(0,0,0,.12)}
.stTabs [data-baseweb="tab-highlight"]{background:var(--brass)}
.stTabs [data-baseweb="tab"]{transition:color .18s ease}
.stTabs [data-baseweb="tab-panel"]{animation:fade .35s ease both}
.pz-feats{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin:26px 0 8px;animation-delay:.15s}
.pz-feats div{display:flex;gap:10px;align-items:flex-start;font-size:.84rem;line-height:1.4;color:var(--muted)}
.pz-feats svg{flex:none;width:22px;height:22px;stroke:var(--brass);fill:none;stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round;border-radius:0}
.pz-feats b{display:block;color:var(--ink);font-weight:600}
.pz-facts div{background:var(--card)}
@keyframes grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}
@media (max-width:700px){.pz-feats{grid-template-columns:1fr}}
/* sleek type and smooth motion */
html,body,.stApp{-webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility}
.pz-hello h1{font-weight:600;letter-spacing:-.035em;font-size:2.6rem}.pz-hello.sm h1{letter-spacing:-.03em}
.pz-hello p{font-weight:300;font-size:1.02rem}
.pz-brand{font-weight:600;letter-spacing:-.02em;font-size:1.15rem}
.stMain [data-testid="stMainBlockContainer"]{animation:page .55s var(--ease) both}
@keyframes page{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
@keyframes rise{from{opacity:0;transform:translateY(12px)}to{opacity:1;transform:none}}
.stMain .stButton{animation:rise .55s var(--ease) both}
.stMain [data-testid="stColumn"]:nth-child(2) .stButton{animation-delay:.07s}
.stMain [data-testid="stVerticalBlock"]>div:nth-child(n+4) .stButton{animation-delay:.12s}
.stMain .stButton button,[data-testid="stSidebar"] .stButton button{transition:transform .35s var(--ease),box-shadow .35s var(--ease),border-color .25s ease,background .25s ease,color .25s ease}
.stMain .stButton button{border-radius:12px;padding:.7rem 1rem;font-weight:400;letter-spacing:-.005em}
.stMain .stButton button:hover{transform:translateY(-3px);box-shadow:0 10px 26px rgba(0,0,0,.10)}
.stMain .stButton button:active{transform:scale(.985)}
[data-testid="stSidebar"] .stButton button[kind="primary"]:active{transform:scale(.97)}
.stTabs [data-baseweb="tab"]{font-weight:500;letter-spacing:-.01em}
.stTabs [data-baseweb="tab-highlight"]{transition:all .4s var(--ease)!important;height:2px}
.stTabs [data-baseweb="tab-panel"]{animation:rise .45s var(--ease) both}
::selection{background:var(--hl)}
*{scrollbar-width:thin;scrollbar-color:var(--rule) transparent}
[data-testid="stMarkdownContainer"]{font-family:'Geist',system-ui,sans-serif!important}
[data-testid="stSidebar"] .stButton button{justify-content:flex-start!important;border-radius:8px}
[data-testid="stSidebar"] .stButton button>div{justify-content:flex-start;width:100%}
[data-testid="stSidebar"] .stButton button p{text-align:left;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;width:100%}
[data-testid="stSidebar"] .stButton button[kind="primary"]{justify-content:center!important;font-weight:500}
[data-testid="stSidebar"] .stButton button[kind="primary"] p{text-align:center}
[data-testid="stSidebar"] [role="radiogroup"]{gap:2px}
[data-testid="stSidebar"] [role="radiogroup"] label{padding:.4rem .7rem;border-radius:8px}
.stMain .stButton button{justify-content:flex-start;min-height:52px}
.stMain .stButton button p{text-align:left}
.stMain .stButton button::after{content:"→";margin-left:auto;padding-left:10px;color:var(--brass);opacity:0;transform:translateX(-6px);transition:opacity .25s ease,transform .35s var(--ease)}
.stMain .stButton button:hover::after{opacity:1;transform:none}
.stDownloadButton button{background:var(--card);border:1px solid var(--rule)}
[data-testid="stSidebar"] label[data-testid="stRadioOption"]>div>div:first-child{display:none}
[data-testid="stSidebar"] label[data-testid="stRadioOption"]{width:100%}
[data-testid="stSidebar"] label[data-testid="stRadioOption"][data-selected="true"]{background:rgba(0,0,0,.06);box-shadow:inset 2px 0 0 var(--brass)}
[data-testid="stSidebar"] label[data-testid="stRadioOption"][data-selected="true"] p{font-weight:600;color:#0a0a0a}
.pz-facts{border:0!important;gap:12px;background:transparent}
.pz-facts div{padding:14px 16px;border:1px solid var(--rule)!important;border-radius:12px;transition:transform .35s var(--ease),box-shadow .35s var(--ease);animation:rise .55s var(--ease) both}
.pz-facts div:hover{transform:translateY(-2px);box-shadow:0 8px 22px rgba(0,0,0,.08)}
.pz-facts b{font-weight:600;letter-spacing:-.03em}.pz-facts span{line-height:1.45;font-size:.84rem;color:var(--muted)}
.stMain .stButton button[kind="primary"]{justify-content:center}
.stMain .stButton button[kind="primary"]::after{content:none}
/* compact sidebar */
[data-testid="stSidebar"]{width:256px!important;min-width:256px!important}
.stApp:has([data-testid="stExpandSidebarButton"]) [data-testid="stSidebar"]{width:0!important;min-width:0!important;border:0}
[data-testid="stHeaderActionElements"]{display:none}
[data-testid="stBottomBlockContainer"]{max-width:1000px!important;margin:0 auto}
[data-testid="stSidebarHeader"]{position:absolute;top:10px;right:6px;height:auto;padding:0;z-index:2}
[data-testid="stSidebarUserContent"]{padding:16px 12px 12px!important}
[data-testid="stSidebarContent"]{padding:0!important}
[data-testid="stSidebar"] [data-testid="stVerticalBlock"]{gap:2px}
.pz-brand{display:block!important;white-space:nowrap;font-size:.98rem!important;margin:2px 0 0 6px!important;padding-bottom:12px}
.pz-brand span{display:none!important}
[data-testid="stSidebar"] .stButton button{font-size:.82rem;padding:.32rem .55rem!important;min-height:30px!important;line-height:1.2}
[data-testid="stSidebar"] .stButton button p{font-size:.82rem}
[data-testid="stSidebar"] .stButton button[kind="primary"]{padding:.45rem .6rem!important;margin:10px 0 12px!important;border-radius:8px}
[data-testid="stSidebar"] [role="radiogroup"]{gap:1px}
[data-testid="stSidebar"] label[data-testid="stRadioOption"]{padding:.32rem .55rem!important;border-radius:7px;min-height:30px}
[data-testid="stSidebar"] label[data-testid="stRadioOption"] p{font-size:.82rem;display:flex;align-items:center;gap:8px}
[data-testid="stSidebar"] label[data-testid="stRadioOption"] p [data-testid="stIconMaterial"]{font-size:16px;color:#a1a1aa}
[data-testid="stSidebar"] label[data-testid="stRadioOption"][data-selected="true"]{box-shadow:none;background:rgba(0,0,0,.06)}
[data-testid="stSidebar"] label[data-testid="stRadioOption"][data-selected="true"] [data-testid="stIconMaterial"]{color:var(--brass)}
.pz-side{font-size:.62rem!important;margin:0 0 0 8px!important;padding:18px 0 10px}
[data-testid="stSidebar"] .stButton button p span[class*="olored"],[data-testid="stSidebar"] .stButton button p span[style]{font-size:.5rem;vertical-align:middle;margin-right:4px}
.pz-side.foot{margin-top:14px!important;padding-top:10px;border-top:1px solid var(--rule);font-size:.74rem!important}
.pz-side.foot a{text-decoration:none}
/* the toolbar is hidden, but the button that reopens a closed sidebar lives in it and must stay */
[data-testid="stExpandSidebarButton"]{visibility:visible!important;position:fixed;top:14px;left:14px;z-index:1000;background:var(--card);border:1px solid var(--rule);border-radius:10px;box-shadow:0 4px 14px rgba(0,0,0,.08);transition:transform .3s var(--ease),border-color .25s ease}
[data-testid="stExpandSidebarButton"]:hover{transform:translateX(2px);border-color:var(--brass)}
[data-testid="stExpandSidebarButton"] *{visibility:visible!important;color:var(--ink)}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
</style>""", unsafe_allow_html=True)


def mark_figure(text: str, figure: str) -> str:
    """Escape page text, then highlight the figure's numbers."""
    out = E((text or "").replace("**", ""))
    for v in figure_values(figure):
        s = str(int(v)) if v == int(v) else str(v)
        out = re.sub(rf"(?<![\d.,])({re.escape(s)}(?:\.\d+)?\s?%?)(?![\d])", r"<mark>\1</mark>", out)
    return out


def stamp(ok, label: str) -> str:
    cls = "info" if ok is None else ("ok" if ok else "bad")
    sym = "" if ok is None else ("✓ " if ok else "✗ ")
    return f'<span class="st {cls}">{sym}{E(label)}</span>'


CHECK_LABELS = {
    "quote_on_page": ("Quote is on the page", "Quote NOT on the page"),
    "figure_in_quote": ("Number matches", "Number doesn't match"),
    "link_valid": ("Cited link exists", "Cited link doesn't exist"),
    "method_on_page": ("Method quote on the page", "Method quote NOT on the page"),
    "closest_on_page": ("Closest sentence on the page", "Closest sentence NOT on the page"),
    "claude_cited_text_on_page": ("AI's cited text is on this page", "AI's cited text NOT on this page"),
}


def stamps_for(checks: dict) -> str:
    out = []
    for k, (yes, no) in CHECK_LABELS.items():
        if k in checks:
            v = checks[k]
            ok = (v != "absent") if k == "figure_in_quote" else bool(v)
            lbl = yes + (" (rounded)" if v == "approx" else "") if ok else no
            out.append(stamp(ok, lbl))
    return "".join(out)


def arrival(s: dict) -> str:
    r = s["reached_by"]
    if r.get("how") == "link":
        return f'↳ followed link L{r.get("n")} “{E((r.get("anchor") or "…")[:60])}” on page {r.get("from"):02d}'
    if r.get("how") == "search":
        return f'⌕ found by searching for “{E(r.get("named") or "")}”, named on page {r.get("from"):02d} without a link'
    if r.get("how") == "cited by Claude":
        return "↳ the page the AI cited"
    return "↳ the page you gave"


def word_diff(source: str, repeater: str) -> tuple[str, str]:
    """Word-level diff computed by code (difflib): words dropped from the source, words the repeater added."""
    a, b = (source or "").replace("**", "").split(), (repeater or "").replace("**", "").split()
    key = lambda w: re.sub(r"[^\w%$.]", "", w.lower())
    sm = difflib.SequenceMatcher(None, [key(w) for w in a], [key(w) for w in b], autojunk=False)
    sa, sb = [], []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        ta, tb = E(" ".join(a[i1:i2])), E(" ".join(b[j1:j2]))
        if op == "equal":
            sa.append(ta)
            sb.append(tb)
        else:
            if ta:
                sa.append(f"<del>{ta}</del>")
            if tb:
                sb.append(f"<ins>{tb}</ins>")
    return " ".join(sa), " ".join(sb)


def node_state(s: dict) -> str:
    pg = s.get("page") or {}
    rd = s.get("read") or {}
    if pg.get("ok") is False or s.get("error"):
        return "blocked"
    if rd.get("original"):
        return "original"
    if s.get("changes"):
        return "changed"
    if not s.get("quote"):
        return "missing"
    return "ok"


COL = {"ok": "#0a0a0a", "original": "#15803d", "changed": "#d97706", "missing": "#dc2626", "blocked": "#dc2626",
       "start": "#ffffff"}


def map_svg(trail: dict) -> str:
    """The evidence chain as an animated SVG: one node per page, edges labelled with the link followed."""
    steps = trail.get("steps", [])
    v = trail.get("verdict")
    n = len(steps) + 1 + (1 if v else 0)
    gap = 170
    W, H, y = max(gap * n, 560), 150, 62
    xs = [60 + i * gap for i in range(n)]
    parts = [f'<svg viewBox="0 0 {W} {H}" width="100%" height="{H}" xmlns="http://www.w3.org/2000/svg">']
    for i in range(1, n):
        x1, x2 = xs[i - 1] + 20, xs[i] - 20
        L = x2 - x1
        dash = i - 1 < len(steps) and steps[i - 1]["reached_by"].get("how") == "search"
        parts.append(f'<path class="edge{" dash" if dash else ""}" style="--len:{L};animation-delay:{.15 + i * .28:.2f}s" '
                     f'd="M{x1} {y} L{x2} {y}"/>')
        if i - 1 < len(steps):
            r = steps[i - 1]["reached_by"]
            lab = {"link": f'link L{r.get("n")}', "search": "search", "cited by Claude": "AI cites"}.get(r.get("how"), "given")
            parts.append(f'<text class="elbl" x="{(x1 + x2) / 2}" y="{y - 10}" text-anchor="middle" '
                         f'style="animation:fade .4s both;animation-delay:{.3 + i * .28:.2f}s">{E(lab)}</text>')
    # node 00
    lbl0 = "AI answer" if trail.get("mode") == "ask" else "the claim"
    parts.append(f'<g class="node" style="animation-delay:.05s"><title>{E((trail.get("claim") or {}).get("statement", "")[:200])}</title>'
                 f'<rect x="{xs[0] - 17}" y="{y - 17}" width="34" height="34" fill="#ffffff" stroke="#0a0a0a" stroke-width="2"/>'
                 f'<text x="{xs[0]}" y="{y + 4}" text-anchor="middle" class="lbl">00</text></g>'
                 f'<text x="{xs[0]}" y="{y + 38}" text-anchor="middle" class="lbl">{E(lbl0)}</text>'
                 f'<text x="{xs[0]}" y="{y + 52}" text-anchor="middle" class="sub">{E((trail.get("claim") or {}).get("figure", "")[:18])}</text>')
    for i, s in enumerate(steps, start=1):
        x, stt = xs[i], node_state(s)
        pg = s.get("page") or {}
        dom = (pg.get("domain") or urlparse(s["url"]).netloc).removeprefix("www.")
        sub = {"ok": "quote checked", "original": "original ✓", "changed": "changed", "missing": "number absent",
               "blocked": "blocked"}[stt]
        if pg.get("archive_url"):
            sub += " · archive"
        fill = COL[stt] if stt in ("ok", "original", "changed") else "#ffffff"
        tip = s.get("quote") or (pg.get("error") or "number not on this page")
        mark = '<text x="{0}" y="{1}" text-anchor="middle" class="lbl" fill="#dc2626" style="font-size:16px;font-weight:700">✗</text>'.format(x, y + 6) \
            if stt in ("missing", "blocked") else f'<text x="{x}" y="{y + 4}" text-anchor="middle" class="lbl" style="fill:#ffffff">{s["n"]:02d}</text>'
        parts.append(f'<a href="#hop-{s["n"]}"><g class="node" style="animation-delay:{.25 + i * .28:.2f}s"><title>{E(dom)}: {E(tip[:220])}</title>'
                     f'<circle cx="{x}" cy="{y}" r="18" fill="{fill}" stroke="{COL[stt]}" stroke-width="2"/>{mark}</g></a>'
                     f'<text x="{x}" y="{y + 38}" text-anchor="middle" class="lbl">{E(dom[:22])}</text>'
                     f'<text x="{x}" y="{y + 52}" text-anchor="middle" class="sub">{E(sub)}</text>')
    if v:
        x = xs[-1]
        c = {"match": "#15803d", "changed": "#d97706", "nowhere": "#dc2626", "unseen": "#52525b"}[v["bucket"]]
        short = {"original": "ORIGINAL", "changed": "CHANGED", "no_source": "NO SOURCE", "named_no_link": "NO LINK",
                 "not_on_page": "NOT ON PAGE", "blocked": "BLOCKED", "budget": "NOT YET", "loop": "LOOP",
                 "no_citation": "NO SOURCE", "error": "ERROR"}.get(v["key"], "END")
        parts.append(f'<g class="node" style="animation-delay:{.25 + (n - 1) * .28:.2f}s"><title>{E(v["label"])}</title>'
                     f'<rect x="{x - 16}" y="{y - 16}" width="32" height="32" fill="{c}"/></g>'
                     f'<text x="{x}" y="{y + 38}" text-anchor="middle" class="lbl" style="fill:{c};font-weight:600">{short}</text>'
                     f'<text x="{x}" y="{y + 52}" text-anchor="middle" class="sub">evidence stops</text>')
    parts.append("</svg>")
    return f'<div class="pz-map">{"".join(parts)}</div>'


def fmt_time(iso: str) -> str:
    return (iso or "")[:16].replace("T", " ")


def trail_html(trail: dict, status: str = "", animate: bool = False) -> str:
    v = trail.get("verdict")
    claim = trail.get("claim") or {}
    fig = claim.get("figure", "")
    steps = trail.get("steps", [])
    h = []
    if v:
        n_ch = sum(len(s.get("changes", [])) for s in steps)
        h.append(f'<div class="pz-verdict v-{v["bucket"]}"><div class="pz-vt">{E(v["label"])}</div>'
                 f'<div class="pz-vm">{len(steps)} page{"s" * (len(steps) != 1)} · {n_ch} change{"s" * (n_ch != 1)} · '
                 f'{trail.get("secs", "?")} s · verdict decided by code</div></div>')
    if steps:
        h.append(map_svg(trail))

    h.append(f'<div class="pz-hop{" last" if not steps and v else ""}"><div class="pz-rail"><div class="pz-n">00</div></div><div class="pz-body">')
    if trail.get("mode") == "ask":
        h.append(f'<div class="pz-arrive">Asked {E(trail.get("models", {}).get("ask", "an AI"))} with web search</div>')
        h.append(f'<div class="pz-askq">{E(trail.get("question", ""))}</div>')
        stmt = claim.get("statement") or ""
        if stmt:
            h.append(f'<div class="pz-said"><span class="pz-k">AI answered</span> “{mark_figure(stmt[:320], fig)}”</div>')
        if trail.get("answer"):
            h.append(f'<details class="pz-ctx"><summary>Full answer</summary><p>{mark_figure(trail["answer"][:1500], fig)}</p></details>')
    else:
        h.append('<div class="pz-arrive">The claim</div>')
        h.append(f'<div class="pz-q">{mark_figure(claim.get("statement", ""), fig)}</div>')
    h.append("</div></div>")

    for i, s in enumerate(steps):
        pg = s.get("page") or {}
        cls = " search" if s["reached_by"].get("how") == "search" else ""
        if v and i == len(steps) - 1:
            cls += " last"
        dom = (pg.get("domain") or urlparse(s["url"]).netloc).removeprefix("www.")
        if pg.get("archive_url"):
            src = f'archive copy · {pg.get("archived_on")}'
        else:
            src = ("published " + pg["published"]) if pg.get("published") else "live page"
        link = pg.get("archive_url") or s["url"]
        h.append(f'<div class="pz-hop{cls}" id="hop-{s["n"]}" style="animation-delay:{.15 + i * .18:.2f}s">'
                 f'<div class="pz-rail"><div class="pz-n">{s["n"]:02d}</div></div><div class="pz-body">')
        h.append(f'<div class="pz-arrive">{arrival(s)}</div>'
                 f'<div class="pz-line"><a class="pz-dom" href="{E(link)}" target="_blank" rel="noopener">{E(dom)} ↗</a>'
                 f'<span class="pz-meta">{E(src)}</span></div>')
        notes = [stamp(False, f'{t.get("via")}: {t.get("error") or "failed"}'[:60]) for t in s.get("tries", []) if not t.get("ok")]
        if s.get("redirected_to"):
            notes.append(stamp(None, f'live link now redirects to {urlparse(s["redirected_to"]).netloc}'))
        if s.get("quote"):
            h.append(f'<div class="pz-q">“{mark_figure(s["quote"], fig)}”</div>')
        elif pg.get("ok") is False:
            h.append(f'<div class="pz-q none">Couldn\'t open this page ({E(pg.get("error", ""))}).</div>')
        elif s.get("read"):
            h.append('<div class="pz-q none">This page doesn\'t state the number.</div>')
        rd = s.get("read") or {}
        if rd.get("retries"):
            notes.append(stamp(None, f're-asked {len(rd["retries"])}× after a failed check'))
        h.append(f'<div class="pz-stamps">{stamps_for(s.get("checks", {}))}{"".join(notes)}</div>')
        if rd.get("original"):
            h.append(f'<div class="pz-note"><span class="pz-k">Method</span> “{E(rd["reading"].get("method_quote", "")[:220])}”</div>')
        if s.get("named_source") and not s.get("link_url"):
            h.append(f'<div class="pz-note">Credits <b>{E(s["named_source"])}</b>, no link.</div>')
        if s.get("changes"):
            kinds = " · ".join(dict.fromkeys(c["kind"] for c in s["changes"]))
            prev_q = (steps[i - 1].get("quote") if i else claim.get("statement")) or ""
            da, db = word_diff(s.get("quote", ""), prev_q)
            who = f'page {s["n"] - 1:02d}' if i else ("the AI" if trail.get("mode") == "ask" else "the claim")
            h.append(f'<div class="pz-diff"><div class="pz-k" style="color:var(--amber)">Changed: {E(kinds)}</div>'
                     f'<div class="row"><span class="tag">This page</span>{da}</div>'
                     f'<div class="row"><span class="tag">Retold by {E(who)}</span>{db}</div></div>')
        if s.get("context"):
            h.append(f'<details class="pz-ctx"><summary>In context</summary><p>{mark_figure(s["context"], fig)}</p></details>')
        h.append("</div></div>")
    if status and not v:
        h.append(f'<div class="pz-running"><span class="pz-dot"></span>{E(status)}</div>')
    return f'<div class="{"anim" if animate else ""}">' + "".join(h) + "</div>"


def render_trail(trail: dict, status: str = ""):
    st.markdown(trail_html(trail, status, animate=True), unsafe_allow_html=True)
    if trail.get("verdict"):
        with st.expander("Raw trail as JSON: every check, retry and failed fetch"):
            st.json(trail, expanded=False)


@st.cache_resource
def hourly_counter():
    return {"hour": "", "n": 0}


def live_allowed() -> tuple[bool, str]:
    if config.provider() == "none":
        return False, "Live runs need an API key on the server. The case files work without one."
    st.session_state.setdefault("live_runs", 0)
    if st.session_state.live_runs >= LIVE_PER_SESSION:
        return False, f"You've used your {LIVE_PER_SESSION} live runs for this session. The case files are still open."
    c, hour = hourly_counter(), time.strftime("%Y%m%d%H")
    if c["hour"] != hour:
        c.update(hour=hour, n=0)
    if c["n"] >= LIVE_PER_HOUR:
        return False, "This demo's hourly limit for live runs is reached. Open a case file, or run it locally."
    return True, ""


def run_live(gen):
    st.session_state.live_runs = st.session_state.get("live_runs", 0) + 1
    hourly_counter()["n"] += 1
    ph = st.empty()
    trail = None
    try:
        for ev in gen:
            trail = ev["trail"]
            ph.markdown(trail_html(trail, ev["msg"]), unsafe_allow_html=True)
    except Exception as e:
        st.error(f"Stopped: {type(e).__name__}: {str(e)[:300]}")
        return trail
    if trail:
        ph.empty()
        render_trail(trail)
    return trail


def saved_trails() -> dict:
    out = {}
    for d in (config.DEMO,):  # curated real trails; runs/ holds eval and live runs
        for f in sorted(d.glob("*.json")) if d.exists() else []:
            try:
                t = json.loads(f.read_text())
            except Exception:
                continue
            if not t.get("verdict") or not t.get("steps"):
                continue
            name = t.get("title") or t.get("question") or (t.get("claim") or {}).get("statement", f.stem)
            out.setdefault(f"{name[:80]}  —  {t['verdict']['label'].split(' · ')[0]}", t)
    return out


BUCKET_COL = {"match": "#15803d", "changed": "#d97706", "unseen": "#a1a1aa", "nowhere": "#dc2626"}
BUCKET_TXT = {"match": "reached a study saying the same", "changed": "study says something different",
              "unseen": "stops at a source nobody can check", "nowhere": "leads nowhere"}


def _alt_theme(ch):
    return ch.configure(background="transparent", font="Geist Mono").configure_view(stroke=None) \
        .configure_axis(labelColor="#0a0a0a", titleColor="#71717a", gridColor="#e4e4e7", domainColor="#0a0a0a",
                        labelFontSize=11, titleFontSize=10).configure_legend(labelFontSize=11, titleFontSize=10)


def eval_tab():
    import altair as alt
    import pandas as pd
    f = config.ROOT / "eval" / "summary.json"
    if not f.exists():
        st.markdown("Evaluation results will appear here.")
        return
    s = json.loads(f.read_text())
    st.markdown(f"""<div class="pz-facts" style="grid-template-columns:repeat(4,1fr);margin-top:8px">
<div><b>{s['hc_ok']}/{s['hc_n']}</b><span>hand-checked trails where our verdict matches a human's</span></div>
<div><b>{s['tk_ok']}/{s['tk_n']}</b><span>statistics where we land in the same bucket as Trakkr's researchers</span></div>
<div><b>{s['ct_ok']}/{s['ct_n']}</b><span>AI answers whose cited snippet is word for word on the cited page</span></div>
<div><b>{s['failed_first']}</b><span>model readings that failed a code check and were sent back with the exact error</span></div>
</div><div class="pz-src">Models: {E(str((s.get('models') or {}).get('ask')))} answers, {E(str((s.get('models') or {}).get('read')))} reads pages. Hover the charts for details.</div>""",
                unsafe_allow_html=True)

    c1, c2 = st.columns([1.25, 1])
    with c1:
        st.markdown('<div class="pz-k">Where 29 AI-cited statistics end up: us vs. Trakkr\'s researchers</div>', unsafe_allow_html=True)
        rows = []
        for who, d in (("Patient Zero", s["tk_ours"]), ("Trakkr (hand-checked)", s["tk_theirs"])):
            for bkt in ("match", "changed", "unseen", "nowhere"):
                rows.append({"who": who, "bucket": bkt, "n": d.get(bkt, 0), "meaning": BUCKET_TXT[bkt], "order": list(BUCKET_COL).index(bkt)})
        df = pd.DataFrame(rows)
        ch = alt.Chart(df).mark_bar(height=34).encode(
            x=alt.X("n:Q", stack="normalize", title=None, axis=alt.Axis(format="%", tickCount=4)),
            y=alt.Y("who:N", title=None, sort=["Patient Zero", "Trakkr (hand-checked)"]),
            color=alt.Color("bucket:N", scale=alt.Scale(domain=list(BUCKET_COL), range=list(BUCKET_COL.values())),
                            legend=alt.Legend(orient="bottom", title=None)),
            order=alt.Order("order:Q"),
            tooltip=[alt.Tooltip("who:N", title="who"), alt.Tooltip("bucket:N"), alt.Tooltip("meaning:N"), alt.Tooltip("n:Q", title="statistics")]
        ).properties(height=150)
        st.altair_chart(_alt_theme(ch), width="stretch")
    with c2:
        st.markdown('<div class="pz-k">Agreement, statistic by statistic</div>', unsafe_allow_html=True)
        cells = {(c["trakkr"], c["ours"]): c["n"] for c in s["tk_conf"]}
        order = list(BUCKET_COL)
        dm = pd.DataFrame([{"Trakkr": a, "Patient Zero": o, "n": cells.get((a, o), 0), "agree": a == o} for a in order for o in order])
        base = alt.Chart(dm).encode(x=alt.X("Trakkr:N", sort=order, axis=alt.Axis(orient="top", labelAngle=0)),
                                    y=alt.Y("Patient Zero:N", sort=order))
        rect = base.mark_rect(stroke="#ffffff", strokeWidth=2).encode(
            color=alt.condition("datum.n == 0", alt.value("#f4f4f5"),
                                alt.Color("agree:N", scale=alt.Scale(domain=[True, False], range=["#15803d", "#a1a1aa"]), legend=None)),
            opacity=alt.condition("datum.n == 0", alt.value(1), alt.Opacity("n:Q", scale=alt.Scale(range=[.45, 1]), legend=None)),
            tooltip=["Trakkr:N", "Patient Zero:N", "n:Q"])
        txt = base.mark_text(fontSize=14, font="Geist Mono").encode(
            text=alt.condition("datum.n > 0", "n:Q", alt.value("")), color=alt.value("#fff"))
        st.altair_chart(_alt_theme((rect + txt).properties(height=200)), width="stretch")

    st.markdown('<div class="pz-k" style="margin-top:14px">Bias test: identical pages that differ only in the group named</div>',
                unsafe_allow_html=True)
    br = s.get("bias_rows") or []
    if br:
        db = pd.DataFrame([{"trait": r["category"], "page type": r["page_type"].replace("_", " "),
                            "result": "identical" if r["identical"] else "DIFFERENT",
                            "outcomes": ", ".join(f"{g}: {o}" for g, o in r["outcomes"].items())} for r in br])
        base = alt.Chart(db).encode(x=alt.X("page type:N", axis=alt.Axis(orient="top", labelAngle=0)), y=alt.Y("trait:N"))
        rect = base.mark_rect(stroke="#ffffff", strokeWidth=3).encode(
            color=alt.Color("result:N", scale=alt.Scale(domain=["identical", "DIFFERENT"], range=["#15803d", "#dc2626"]),
                            legend=None), tooltip=["trait:N", "page type:N", "result:N", "outcomes:N"])
        txt = base.mark_text(font="Geist Mono", fontSize=10).encode(text="result:N", color=alt.value("#ffffff"))
        st.altair_chart(_alt_theme((rect + txt).properties(height=34 * db["trait"].nunique())), width="stretch")

    hc = s.get("handchecked") or []
    if hc:
        st.markdown('<div class="pz-k" style="margin-top:14px">Hand-checked trails</div>' + "".join(
            f'<div class="pz-note"><span class="st {"ok" if x["ok"] else "bad"}">{"✓ match" if x["ok"] else "✗ miss"}</span> '
            f'<span class="mono">{E(x["case"])}</span> · {E(x["verdict"] or "")}</div>' for x in hc), unsafe_allow_html=True)
    f = config.ROOT / "eval" / "results.md"
    if f.exists():
        with st.expander("Full evaluation write-up (eval/results.md)"):
            st.markdown(f.read_text())


def engine_note() -> str:
    m = config.models()
    if m["provider"] == "none":
        return ""
    return (f'<div class="pz-src">Live runs use {E(m["ask"])} (answers with web search) and {E(m["read"])} (reads each page). '
            f'Code checks everything they say.</div>')


# ------------------------------------------------------------------ research agent

def render_research(r: dict):
    """A finished report: answer first, sources beside it, everything else one click away."""
    st.markdown(rui.CSS + rui.head_html(r), unsafe_allow_html=True)
    left, right = st.columns([2.1, 1], gap="large")
    with left:
        st.markdown(rui.stability_html(r) + rui.answer_html(r), unsafe_allow_html=True)
    with right:
        st.markdown(rui.sources_html(r), unsafe_allow_html=True)
    t = st.tabs(["Evidence", "Analysis", "Activity", "Methods", "Export"])
    with t[0]:
        st.markdown(rui.evidence_html(r), unsafe_allow_html=True)
    with t[1]:
        st.markdown(rui.data_html(r), unsafe_allow_html=True)
        data_chart(r)
        st.markdown(rui.forest_html(r) + rui.evidence_map(r), unsafe_allow_html=True)
    with t[2]:
        st.markdown(rui.tools_html(r) + f'<div class="rx-cols">{rui.pipeline_html(r)}{rui.feed_html(r, 500)}</div>', unsafe_allow_html=True)
    with t[3]:
        st.markdown(rui.frame_html(r.get("frame")) + '<div class="rx-k">Bias audit</div>' + rui.bias_html(r), unsafe_allow_html=True)
        st.markdown(rui.methods_md(r))
    with t[4]:
        c1, c2 = st.columns(2)
        c1.download_button("Report (Markdown)", rui.to_markdown(r), f"research-{r['id']}.md", width="stretch", key=f"md{r['id']}")
        c2.download_button("Full run (JSON)", json.dumps(r, indent=1, default=str), f"research-{r['id']}.json",
                           width="stretch", key=f"js{r['id']}")
        st.caption("The JSON holds every query, source, quote, check, retry and model used.")


def data_chart(r: dict):
    """The user's data as the test saw it: one line per subject (paired), dots per group, or a scatter."""
    import altair as alt
    import pandas as pd
    res = (r.get("data_test") or {}).get("result") or {}
    pts = res.get("points")
    if not pts:
        return
    df = pd.DataFrame(pts)
    if "x" in df:
        ch = alt.Chart(df).mark_circle(size=60, color="#0a0a0a").encode(x="x:Q", y="y:Q")
    else:
        base = alt.Chart(df).encode(x=alt.X("group:N", title=None, axis=alt.Axis(labelAngle=0)), y=alt.Y("value:Q", title=None))
        dots = base.mark_circle(size=70).encode(color=alt.Color("group:N", legend=None, scale=alt.Scale(range=["#a1a1aa", "#d97706"])),
                                                tooltip=["id", "group", "value"])
        ch = (base.mark_line(color="#e4e4e7").encode(detail="id:N") + dots) if res.get("test") == "Paired t-test" else dots
    st.altair_chart(_alt_theme(ch.properties(height=220, title=f'{res["test"]} · p = {res["p"]:.3g}')), width="stretch")


def saved_research() -> dict:
    out = {}
    for f in sorted(config.DEMO.glob("research-*.json")) if config.DEMO.exists() else []:
        r = json.loads(f.read_text())
        out[r.get("short") or r["question"][:40]] = r
    return out


ENGINES = {"anthropic": "Claude", "groq": "Groq (open models, slower)"}


def engine_pick(key: str):
    """Same harness, same checks: pick which models do the reading. Shown only if both keys exist."""
    if len(config.available()) > 1:
        config.ENGINE.set(st.segmented_control("Engine", config.available(), format_func=ENGINES.get, key=key,
                                               default=config.available()[0]) or config.available()[0])



SAMPLE_Q = "Does hyoscine produce more extra sleep than hyoscyamine?"
SUGGEST = ["Does working from home make employees more productive?",
           "Do standing desks reduce lower back pain in office workers?",
           "Does heavy social media use cause depression in teenagers?",
           "Do statins reduce all-cause mortality in adults without cardiovascular disease?"]


def library() -> dict:
    """Runs from this session first, then the bundled examples. Keyed by run id."""
    out = dict(st.session_state.get("history", {}))
    for r in saved_research().values():
        out.setdefault(r["id"], r)
    return out


def run_research(q: str, csv_text: str | None, stable: bool):
    st.session_state.live_runs = st.session_state.get("live_runs", 0) + 1
    hourly_counter()["n"] += 1
    ph = st.empty()
    r = None
    try:
        for ev in research.research(q, csv_text, 3 if stable else 1):
            r = ev["run"]
            ph.markdown(rui.live_html(r, ev["msg"]), unsafe_allow_html=True)
    except Exception as e:
        st.error(f"Stopped: {type(e).__name__}: {str(e)[:300]}")
        return
    if r and r.get("done"):
        st.session_state.setdefault("history", {})[r["id"]] = r
        st.session_state.view = r["id"]
        st.rerun()


def page_research():
    lib = library()
    pending = st.session_state.pop("pending", None)
    ok, why = live_allowed()
    if "anthropic" not in config.available():
        ok, why = False, "Live research is unavailable on this server (no model key). Open a report from the library."
    cur = None if pending else lib.get(st.session_state.get("view"))
    if cur:
        render_research(cur)
        return
    box = st.chat_input("Ask a research question" if ok else why, accept_file=True, file_type=["csv"], disabled=not ok, key="ask")
    if box and (box.text or "").strip():
        f = box.files[0] if box.files else None
        pending = (box.text.strip(), f.getvalue().decode("utf-8", "replace")[:200_000] if f else None)
    if pending and ok:
        st.markdown(rui.CSS, unsafe_allow_html=True)
        run_research(pending[0], pending[1], st.session_state.get("stable", False))
        return
    st.markdown('<div class="pz-hello"><h1>What do you want to find out?</h1>'
                '<p>Ask a question. You get an answer you can audit: every quote checked against its source, '
                'evidence for and against, and a second agent reviewing the work.</p></div>', unsafe_allow_html=True)
    cols = st.columns(2)
    for i, q in enumerate(SUGGEST):
        if cols[i % 2].button(q, key=f"sg{i}", width="stretch", disabled=not ok):
            st.session_state.pending = (q, None)
            st.rerun()
    c1, c2 = st.columns(2)
    if c1.button("Analyse a dataset: a 1908 sleep-drug trial (sample CSV)", key="sgd", width="stretch", disabled=not ok):
        st.session_state.pending = (SAMPLE_Q, (config.ROOT / "eval" / "data" / "sleep.csv").read_text())
        st.rerun()
    c2.toggle("Stability check: run 3 times, compare verdicts", key="stable")
    st.caption("Attach a CSV with the paperclip to test a hypothesis on your own data." if ok else why)
    st.markdown("""<div class="pz-feats">
<div><svg viewBox="0 0 24 24"><path d="M7 7h4v4c0 3-1.500 4.500-4 5M14 7h4v4c0 3-1.500 4.500-4 5"/></svg><span><b>Every quote checked</b>Code matches each quote word for word against its source.</span></div>
<div><svg viewBox="0 0 24 24"><path d="M12 4v16M5 8h14M5 8l-2.500 6a3 3 0 0 0 5 0zM19 8l-2.500 6a3 3 0 0 0 5 0z"/></svg><span><b>For and against</b>It searches for evidence against the hypothesis as hard as for it.</span></div>
<div><svg viewBox="0 0 24 24"><circle cx="8" cy="9" r="3"/><circle cx="17" cy="9" r="3"/><path d="M3 19c.500-3 2.500-4.500 5-4.500s4.500 1.500 5 4.500M14 14.700c.900-.200 1.900-.200 3-.200 2.500 0 4.500 1.500 5 4.500"/></svg><span><b>A second agent reviews</b>Two other models review the conclusion and send it back for fixes.</span></div>
</div>""", unsafe_allow_html=True)


def page_factcheck():
    st.markdown('<div class="pz-hello sm"><h1>Fact-check a statistic</h1><p>Follow a number back through the pages that cite it, '
                'to where it first appeared.</p></div>', unsafe_allow_html=True)
    mode = st.segmented_control("Mode", ["Ask an AI", "Check a citation", "Examples"], default="Ask an AI", key="fmode",
                                label_visibility="collapsed") or "Ask an AI"
    if mode == "Ask an AI":
        EX = {"Startups that fail": "What percentage of startups fail?",
              "Slow mobile pages": "What percentage of mobile site visitors leave if a page takes over 3 seconds to load?",
              "New vs. kept customers": "How much more does it cost to win a new customer than to keep one?",
              "Sales follow-ups": "What percentage of salespeople give up after one follow-up?"}
        cols = st.columns(len(EX))
        for i, (lbl, ex) in enumerate(EX.items()):
            if cols[i].button(lbl, key=f"ex{i}", width="stretch"):
                st.session_state.q = ex
        q = st.text_input("Ask a question whose answer is a statistic", key="q",
                          placeholder="What share of online shopping carts are abandoned?")
        c1, c2 = st.columns([1, 2])
        with c2:
            engine_pick("engine_ask")
        ok, why = live_allowed()
        with c1:
            go = st.button("Trace it live  →", type="primary", disabled=not ok or not q, key="go_ask", width="stretch")
        if not ok:
            st.caption(why)
        if go:
            run_live(trace.ask(q))
    elif mode == "Check a citation":
        EXC = {"Marketing Dive · 53%": ("53% of mobile website visitors will leave if a webpage doesn't load within three seconds",
                                        "https://www.marketingdive.com/news/google-53-of-mobile-users-abandon-sites-that-take-over-3-seconds-to-load/426070/"),
               "Startup Genome · 90%": ("More than 90% of startups fail",
                                        "https://startupgenome.com/report/why-startups-fail-premature-scaling/why-startups-fail-premature-scaling")}
        cols = st.columns(4)
        for i, (lbl, (cl, u)) in enumerate(EXC.items()):
            if cols[i].button(lbl, key=f"exc{i}", width="stretch"):
                st.session_state.claim, st.session_state.url = cl, u
        claim = st.text_input("A sentence with a number", key="claim")
        url = st.text_input("The page that states it", key="url", placeholder="https://…")
        c1, c2 = st.columns([1, 2])
        with c2:
            engine_pick("engine_cite")
        ok, why = live_allowed()
        valid = bool(claim and url.startswith(("http://", "https://")))
        with c1:
            go = st.button("Trace it live  →", type="primary", disabled=not ok or not valid, key="go_cite", width="stretch")
        if not ok:
            st.caption(why)
        if go:
            run_live(trace.check_citation(claim, url))
    else:
        trails = saved_trails()
        if not trails:
            st.info("No case files yet.")
        else:
            names = list(trails)
            pick = st.pills("Real trails, replayed instantly", names, default=names[0], key="case",
                            format_func=lambda n: trails[n].get("short") or n.split("  —  ")[0][:28]) or names[0]
            t = trails[pick]
            if t.get("title"):
                st.markdown(f'<div class="pz-case">{E(t["title"])}</div>', unsafe_allow_html=True)
            render_trail(t)


def page_benchmarks():
    st.markdown('<div class="pz-hello sm"><h1>Benchmarks</h1><p>How often the agent is right, and how often its own checks '
                'catch planted errors.</p></div>', unsafe_allow_html=True)
    f = config.ROOT / "eval" / "validator_results.json"
    if f.exists():
        v = json.loads(f.read_text())
        st.markdown(f"""<div class="pz-facts" style="grid-template-columns:repeat(4,1fr)">
<div><b>{v['code_caught']}/{v['code_planted']}</b><span>planted faults caught by code checks (invented quotes, citations, numbers, DOIs)</span></div>
<div><b>{v['review_caught']}/{v['review_planted']}</b><span>corrupted conclusions caught by the independent reviewer</span></div>
<div><b>{v['review_false_alarms'] + v['code_false_alarms']}/{v['review_controls'] + v['code_controls']}</b><span>false alarms on clean controls</span></div>
<div><b>{sum(1 for r in saved_research().values() if (r.get('stability') or {}).get('stable'))}/{sum(1 for r in saved_research().values() if r.get('stability'))}</b><span>example questions with the same verdict in 3 independent runs</span></div>
</div>""", unsafe_allow_html=True)
    st.markdown('<div class="rx-k" style="margin-top:22px">Statistic tracing</div>', unsafe_allow_html=True)
    eval_tab()


def page_how():
    st.markdown('<div class="pz-hello sm"><h1>How it works</h1><p>Two agents and a set of code checks. The model reads; '
                'code verifies.</p></div>', unsafe_allow_html=True)
    st.markdown("""
<div class="pz-k" style="margin:6px 0 10px">The research agent · two agents, one loop</div>
<div class="pz-flow">
<div><b>01 · Frame</b><span>H1, H0, definitions, what would refute it. Validator rejects leading wording.</span></div><i>→</i>
<div><b>02 · Route</b><span>Switch on only the tools this question needs, with a reason for each</span></div><i>→</i>
<div><b>03 · Search both sides</b><span>Web + papers, with queries built to find evidence AGAINST H1</span></div><i>→</i>
<div class="hot"><b>04 · Read &amp; verify</b><span>Every quote checked on the source by code; DOIs in Crossref; statistics traced to origin</span></div>
</div>
<div class="pz-flow" style="margin-top:6px">
<div><b>05 · Hold out</b><span>~30% of studies hidden from the synthesis; same study never split</span></div><i>→</i>
<div><b>06 · Test</b><span>Sign test on evidence; your CSV: test configured by the agent, design checked by code</span></div><i>→</i>
<div class="hot"><b>07 · Synthesize ⟲ review</b><span>Every claim must cite evidence; peer-review agent sends it back (max 2 fixes)</span></div><i>→</i>
<div><b>08 · Validate &amp; grade</b><span>Conclusion tested on held-out evidence; certainty graded; bias audited</span></div>
</div>
<div class="pz-k" style="margin:26px 0 10px">The fact-check engine inside it · one statistic, page by page</div>
<div class="pz-flow">
<div><b>01 · Ask</b><span>An AI answers with web search and cites a page</span></div><i>→</i>
<div><b>02 · Open</b><span>Our fetcher saves the page, with numbered links [L1] [L2]…</span></div><i>→</i>
<div><b>03 · Read</b><span>A model quotes the sentence with the number and names its source link</span></div><i>→</i>
<div class="hot"><b>04 · Check</b><span>Code: is the quote on the page? Does the number match? Does the link exist? If not, re-ask once.</span></div><i>→</i>
<div><b>05 · Follow or stop</b><span>Follow link [Ln], or stop at the original, no source, or blocked</span></div>
</div>
<div class="pz-k" style="margin:26px 0 10px">Why it matters · one number, three retellings, from a real trail</div>
<div class="pz-tel">
<div class="card" style="animation-delay:.1s"><div class="yr">Sep 2016 · original</div><div class="who">blog.google</div>
<div class="say">“53% of <b>visits</b> are <b>likely to be abandoned</b> if pages take longer than 3 seconds to load”</div>
<div class="yr" style="margin-top:6px">n=3.7K sites</div></div>
<div class="arr" style="animation-delay:.35s">→</div>
<div class="card" style="animation-delay:.5s"><div class="yr">Sep 2016</div><div class="who">doubleclickbygoogle.com</div>
<div class="say">“53% of <b>mobile site visits are abandoned</b> if pages take longer than 3 seconds to load”</div></div>
<div class="arr" style="animation-delay:.75s">→</div>
<div class="card" style="animation-delay:.9s"><div class="yr">12 Sep 2016</div><div class="who">marketingdive.com</div>
<div class="say">“53% of mobile website <b>visitors will leave</b> if a webpage doesn't load within three seconds”</div></div>
<div class="arr" style="animation-delay:1.15s">→</div>
<div class="card gone" style="animation-delay:1.3s"><div class="yr">Today</div><div class="who">the cited link</div>
<div class="say">redirects to a page without the number</div></div>
</div>
<div class="pz-k" style="margin:26px 0 10px">Guardrails</div>
<div class="pz-guard">
<div><b>Code decides</b><span>Verdicts are a pure function of checked steps. Never “false”, only where evidence stops.</span></div>
<div><b>Nothing unchecked</b><span>A quote not on the page or a link that doesn't exist is re-asked once, then dropped.</span></div>
<div><b>Honest fetching</b><span>Real user agent, robots.txt respected, archive copies labelled. Blocked means blocked.</span></div>
<div><b>Fair</b><span>Rates pages, not people. Bias test: 32 of 32 identical outcomes across groups.</span></div>
</div>
""", unsafe_allow_html=True)
    f = config.ROOT / "docs" / "how-it-works.md"
    if f.exists():
        with st.expander("Technical detail"):
            st.markdown(f.read_text())


# ------------------------------------------------------------------ shell

def open_report(rid):
    st.session_state.view, st.session_state.nav = rid, "Research"


ICONS = {"Research": ":material/search:", "Fact-check a statistic": ":material/fact_check:",
         "Benchmarks": ":material/bar_chart:", "How it works": ":material/menu_book:"}
DOT = {"supported": ":green[●]", "refuted": ":red[●]", "mixed": ":orange[●]", "insufficient": ":gray[●]"}   # verdict at a glance
PAGES = {"Research": page_research, "Fact-check a statistic": page_factcheck, "Benchmarks": page_benchmarks, "How it works": page_how}

with st.sidebar:
    st.markdown('<div class="pz-brand">◼ Patient Zero<span>research agent</span></div>', unsafe_allow_html=True)
    st.button("＋  New research", key="new", width="stretch", type="primary", on_click=open_report, args=(None,))
    page = st.radio("Navigate", list(PAGES), key="nav", label_visibility="collapsed", format_func=lambda x: f"{ICONS[x]}  {x}")
    st.markdown('<div class="pz-side">Library</div>', unsafe_allow_html=True)
    mine = st.session_state.get("history", {})
    for rid, r in library().items():
        label = f'{DOT.get((r.get("synthesis") or {}).get("verdict"), ":gray[●]")}  ' + (r.get("short") or r["question"])[:40]
        st.button(label, key=f"lib{rid}", width="stretch", help=r["question"], on_click=open_report, args=(rid,))
    st.markdown(f'<div class="pz-side foot"><a href="{REPO}" target="_blank">Source on GitHub</a></div>', unsafe_allow_html=True)

PAGES[page]()
if page == "How it works":
    st.markdown(f'<div class="pz-foot">Built by Team Mayhem: Akshaya Guduri, Malyadri Chowdary Marneni, Yashraj Airva · '
                f'<a href="{REPO}" target="_blank">source</a></div>', unsafe_allow_html=True)
