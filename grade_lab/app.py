"""성적 상담실. 학교 안 컴퓨터에서 돌리는 화면 프로그램. AI는 쓰지 않는다.

실행:
  python grade_lab\\app.py              → 저장된 실제 자료(프로그램 폴더 옆의 성적자료\\school.db), 이 컴퓨터에서만
  python grade_lab\\app.py --share      → 교내 공유: 같은 학교 망의 다른 선생님 PC에서도 접속
  python grade_lab\\app.py --demo       → 연습용 가상 자료(연습용 계정이 로그인 화면에 나온다)
끝낼 때는 이 창에서 Ctrl+C.

선생님마다 계정으로 로그인한다. 보이는 학생은 관리자가 고른 범위(학년별·전교생)를, 상담 기록·의견 쓰기는 맡은 일을 따른다(accounts.py).
누가 어느 학생을 봤는지 기록이 남는다.
--share 없이 켜면 이 컴퓨터 안(127.0.0.1)에서만 접속을 받는다.
"""
from __future__ import annotations

import functools
import html
import re
import socket
import sqlite3
import sys
import threading
import time
import webbrowser
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))

import accounts  # noqa: E402
import admissions  # noqa: E402
import class_view  # noqa: E402
import diagnosis  # noqa: E402
import family_letter  # noqa: E402
import goals  # noqa: E402
import guide119  # noqa: E402
import insights  # noqa: E402
import brief  # noqa: E402
import visuals  # noqa: E402
import naesin_view  # noqa: E402
import overview  # noqa: E402
import pnu  # noqa: E402
import univ2028  # noqa: E402
import alumni  # noqa: E402
import applied  # noqa: E402
import board  # noqa: E402
import courses  # noqa: E402
import overview_html  # noqa: E402
import records  # noqa: E402
import stats  # noqa: E402
import store  # noqa: E402
import survey  # noqa: E402
import updater  # noqa: E402
import uploads  # noqa: E402

E = lambda s: html.escape("" if s is None else str(s))  # noqa: E731
# 저장 요청 확인용 비밀값(token)은 로그인할 때마다 새로 만든다(accounts.Sessions). 이 화면의 입력 칸에만 들어 있어서,
# 다른 인터넷 사이트가 상담실로 몰래 저장 요청을 보내도 거절된다.
SHARED = False   # --share로 켰는지(머리말 안내에만 쓴다)
CLOUD = False    # --cloud: 인터넷(클라우드)에 https 문지기(Caddy) 뒤에서 돈다 → 쿠키 Secure·HSTS·접속 주소는 문지기가 알려 준 것

FONT_DIR = Path(__file__).parent / "fonts"
FONTS = {"Pretendard-Regular.subset.woff2", "Pretendard-SemiBold.subset.woff2", "Pretendard-Bold.subset.woff2", "NotoSerifKR-Bold.subset.woff2"}
CSS = """
@font-face{font-family:"Pretendard";font-weight:400;font-display:swap;src:local("Pretendard Regular"),url(/fonts/Pretendard-Regular.subset.woff2) format("woff2")}
@font-face{font-family:"Pretendard";font-weight:600;font-display:swap;src:local("Pretendard SemiBold"),url(/fonts/Pretendard-SemiBold.subset.woff2) format("woff2")}
@font-face{font-family:"Pretendard";font-weight:700;font-display:swap;src:local("Pretendard Bold"),url(/fonts/Pretendard-Bold.subset.woff2) format("woff2")}
@font-face{font-family:"Noto Serif KR";font-weight:700;font-display:swap;src:local("Noto Serif KR Bold"),url(/fonts/NotoSerifKR-Bold.subset.woff2) format("woff2")}
:root{--bg:#fbf8f6;--surface:#fff;--ink:#18233a;--ink-2:#4a5468;--muted:#7a8293;--line:#e6e0dc;--grid:#efeae6;
  --accent:#c94f7c;--s1:#2f5bb0;--s2:#c94f7c;--tag:#f7e6ec;--tag-ink:#8a2f52;--warn-bg:#fff4e0;--warn-ink:#7a4a00;--up-bg:#e8eefa}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--bg:#0f1420;--surface:#141a26;--ink:#eef1f7;--ink-2:#b8c0d0;
  --muted:#8a93a6;--line:#2a3245;--grid:#222a3a;--accent:#e0608f;--s1:#5d8ae0;--s2:#e0608f;--tag:#3a1f2c;--tag-ink:#f2b3c9;
  --warn-bg:#3a2d10;--warn-ink:#f3d79a;--up-bg:#1b2740}}
:root[data-theme="dark"]{--bg:#0f1420;--surface:#141a26;--ink:#eef1f7;--ink-2:#b8c0d0;--muted:#8a93a6;--line:#2a3245;--grid:#222a3a;
  --accent:#e0608f;--s1:#5d8ae0;--s2:#e0608f;--tag:#3a1f2c;--tag-ink:#f2b3c9;--warn-bg:#3a2d10;--warn-ink:#f3d79a;--up-bg:#1b2740}
*{box-sizing:border-box}[hidden]{display:none!important}
body{margin:0;background:var(--bg);color:var(--ink);font-family:"Pretendard","Apple SD Gothic Neo","Malgun Gothic","Noto Sans KR",sans-serif;line-height:1.6;
  -webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility}
h1,h2,.top .brand,.kpi .v{font-weight:700}
a{color:var(--s1)}
.top{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;padding:12px 20px;border-bottom:1px solid var(--line);background:var(--surface)}
.top b{font-family:"Noto Serif KR","Batang",serif;font-size:18px}.top .k{color:var(--accent);font-size:12px;letter-spacing:.15em;font-weight:700;margin-right:8px}
.top small{color:var(--muted)}
.wrap{max-width:1100px;margin:0 auto;padding:24px 16px 64px}
h1{font-family:"Noto Serif KR","Batang",serif;font-size:clamp(26px,5vw,38px);margin:4px 0 4px;letter-spacing:-.02em}
h2{font-family:"Noto Serif KR","Batang",serif;font-size:21px;margin:32px 0 6px}h2 .no{color:var(--accent);margin-right:8px}
.sub{color:var(--muted);font-size:13px;margin:0 0 12px}
.crumb{font-size:13px;color:var(--muted)}
.backbar{display:flex;gap:6px;align-items:center;margin:0 0 10px}.backbar .linkbtn,.backbar a{font-size:13px;padding:5px 11px;border:1px solid var(--line);border-radius:999px;background:var(--surface);color:var(--ink);text-decoration:none;cursor:pointer}
.backbar .linkbtn:hover,.backbar a:hover{border-color:var(--ink-2)}
.tabpane{scroll-margin-top:72px}
.notice{background:var(--warn-bg);color:var(--warn-ink);border-radius:10px;padding:10px 14px;font-size:13px;margin:12px 0}
.card{background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:16px}
.grid{display:grid;gap:12px;align-items:start;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr))}
.tablewrap{overflow-x:auto;border:1px solid var(--line);border-radius:14px;background:var(--surface)}
table{border-collapse:collapse;width:100%;font-size:14px;font-variant-numeric:tabular-nums}
th,td{padding:8px 10px;text-align:center;border-bottom:1px solid var(--line);white-space:nowrap}
th{color:var(--muted);font-weight:600;font-size:12px}td.l,th.l{text-align:left}tr:last-child td{border-bottom:0}
.up{color:var(--good,#2f7d5b);font-weight:700}.down{color:var(--warn,#b4530a);font-weight:700}.na{color:var(--muted)}
.facts{list-style:none;padding:0;margin:0}.facts li{padding:8px 12px;border-radius:10px;margin:6px 0;font-size:14px}
.facts li.down{background:var(--warn-soft);color:var(--warn-ink);font-weight:400}.facts li.up{background:var(--good-soft);color:var(--ink);font-weight:400}
.facts li.info{background:transparent;border:1px solid var(--line);color:var(--ink-2)}
.facts li b{font-weight:700;margin-right:6px}
.pill{display:inline-block;font-size:12px;border-radius:99px;padding:1px 8px;background:var(--warn-soft);color:var(--warn-ink);font-weight:700}
.classlist{display:flex;flex-wrap:wrap;gap:10px}.classlist a{display:block;padding:14px 18px;border:1px solid var(--line);border-radius:12px;background:var(--surface);text-decoration:none;color:var(--ink);min-width:150px}
.classlist a span{display:block;color:var(--muted);font-size:12px}
svg{display:block;width:100%;height:auto;overflow:visible}svg text{fill:var(--muted);font-size:10px;font-family:inherit}
.legend{display:flex;gap:12px;font-size:12px;color:var(--ink-2);flex-wrap:wrap;margin-top:2px}
.legend i{display:inline-block;width:16px;height:0;border-top:2px solid;vertical-align:middle;margin-right:5px}
.bar{height:8px;border-radius:4px;background:var(--grid);position:relative;margin:4px 0 2px}
.bar i{position:absolute;left:0;top:0;bottom:0;border-radius:4px;background:var(--s1)}
.bar u{position:absolute;top:-3px;bottom:-3px;width:2px;background:var(--accent)}
.btn{font:inherit;font-size:14px;border:1px solid var(--line);border-radius:10px;background:var(--ink);color:var(--bg);padding:8px 14px;cursor:pointer;text-decoration:none;display:inline-block}
a.btn{background:var(--surface);color:var(--ink)}
.linkbtn{font:inherit;font-size:13px;border:0;background:none;color:var(--accent);cursor:pointer;padding:0 0 0 6px;text-decoration:underline;white-space:nowrap}
textarea,input[type=text],input[type=date],select{font:inherit;font-size:14px;padding:8px 10px;border-radius:10px;border:1px solid var(--line);background:var(--surface);color:var(--ink);width:100%}
form label{display:block;font-size:12px;color:var(--muted);margin:6px 0}
.formgrid{display:grid;gap:8px;grid-template-columns:repeat(auto-fit,minmax(130px,1fr))}
.evid button{font:inherit;font-size:12px;border:1px solid var(--line);border-radius:8px;background:var(--surface);color:var(--ink);cursor:pointer;margin-right:6px}
.placeholder{border:1px dashed var(--line);border-radius:14px;padding:16px;color:var(--muted);font-size:14px}
"""


# 위쪽 띠·관리 버튼·휴대폰 배치
RENDER = threading.RLock()


def one_at_a_time(f):
    """계산이 많은 화면은 한 번에 하나씩 만든다. 여럿이 동시에 만들면 파이썬 스레드가 서로 기다리느라 오히려 몇 배 느려진다(4명 6초 → 0.4초)."""
    @functools.wraps(f)
    def g(*a, **k):
        with RENDER:
            return f(*a, **k)
    return g


PHONE_CSS = """
.top{display:flex;align-items:center;gap:18px;flex-wrap:wrap;padding:10px 20px}
.top .brand{font-family:"Noto Serif KR","Batang",serif;font-size:19px;font-weight:700;color:var(--ink);text-decoration:none}
.nav{display:flex;gap:4px;flex-wrap:wrap}
.nav a{color:var(--ink-2);text-decoration:none;font-size:14px;font-weight:600;padding:6px 10px;border-radius:8px}
.nav a:hover{background:var(--sunk);color:var(--ink)}
.me{margin-left:auto;display:flex;gap:12px;align-items:center;font-size:13px;color:var(--muted)}
.me a,.me .linkbtn{color:var(--muted);font-size:13px;padding:0;text-decoration:none}
.me a:hover,.me .linkbtn:hover{color:var(--ink);text-decoration:underline}
.foot-note{margin-top:48px;padding-top:12px;border-top:1px solid var(--line);font-size:12px;color:var(--muted)}
.btn.danger,.linkbtn.danger{background:transparent;color:#b42318;border:1px solid #e9a8a1;border-radius:8px;padding:3px 9px;text-decoration:none;font-size:12.5px}
.btn.soft{background:var(--surface);color:var(--ink);border:1px solid var(--line)}
.scrollhint{position:relative}
#mini{position:relative;display:flex;gap:6px 22px;flex-wrap:wrap;align-items:baseline;justify-content:center;margin-top:14px;padding:12px 96px;border-radius:12px;background:var(--navy-soft);font-size:14.5px}
#mini b{font-variant-numeric:tabular-nums}#mini .linkbtn{position:absolute;right:16px;top:50%;transform:translateY(-50%);padding:0;color:var(--ink-2)}
.sbs td{padding:5px 10px}.sbs tr.sbt td{border-top:1px solid var(--line);padding-top:9px}.sbs tr:not(.sbt) td{border-top:0;padding-bottom:9px}
.sbs .sbk{color:var(--muted);font-size:12px;width:1%}.sbs .sbn{color:var(--rose);font-size:16px;margin:0 2px}.sbs .sbm{color:var(--navy);font-weight:600}
.slot{display:inline-block;border-radius:999px;padding:3px 11px;font-size:12.5px;font-weight:600}.slot.on{background:var(--navy);color:#fff}.slot.off{border:1.5px dashed var(--rose);color:var(--rose)}
.my{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,320px),1fr));gap:12px}
.my .card{padding:18px 20px}.my h3{font-family:"Noto Serif KR","Batang",serif;font-size:22px;margin:0}.my h3 small{font-family:"Pretendard",sans-serif;font-size:13px;color:var(--muted);font-weight:400;margin-left:8px}
.my dl{display:grid;grid-template-columns:auto 1fr;gap:6px 14px;margin:12px 0 14px;font-size:14px}.my dt{color:var(--muted)}.my dd{margin:0;font-weight:600}
.my dd.warn{color:var(--warn)}.my .go{display:flex;gap:6px;flex-wrap:wrap}
a.btn.pri{background:var(--ink);color:var(--bg)}
.btn,.classlist a,.tabbar button,.hm .nm{transition:background .12s,box-shadow .12s,border-color .12s,transform .12s}
.classlist a:hover,.my .card:hover{border-color:var(--ink-2);box-shadow:0 2px 10px rgba(20,25,50,.07)}
a.btn:hover{border-color:var(--ink-2)}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.hero{text-align:center;padding:7vh 0 26px;border-bottom:1px solid var(--line);margin-bottom:22px}
.hero .eyebrow{letter-spacing:.2em;font-weight:700;color:var(--accent);margin:0;font-size:13px}
.hero h1{font-size:clamp(34px,6vw,58px);margin:10px 0 10px;line-height:1.15}.hero .lead{color:var(--ink-2);font-size:17px;margin:0 auto;max-width:34em;word-break:keep-all;text-wrap:balance}
.hero .go{display:flex;gap:8px;justify-content:center;flex-wrap:wrap;margin:22px 0 0}.hero .go .btn{padding:12px 22px;font-size:16px}
.hero.in{padding:3vh 0 22px}.hero.in .pts{display:none}.hero.in h1{font-size:clamp(30px,5vw,44px)}
.hero .meta{color:var(--muted);font-size:13px;margin:14px 0 0;letter-spacing:.04em}
.hero .pts{list-style:none;padding:0;margin:30px auto 0;display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px;max-width:860px;text-align:left}
.hero .pts li{border-top:2px solid var(--ink);padding:10px 2px 0}.hero .pts li:nth-child(2){border-color:var(--s2)}.hero .pts li:nth-child(3){border-color:var(--s1)}
.hero .pts b{font-family:"Noto Serif KR","Batang",serif;font-size:17px;display:block}.hero .pts span{color:var(--muted);font-size:13.5px}
.gh{font-size:14px;color:var(--muted);margin:16px 0 8px;font-weight:600}
.classlist a.mine{border-color:var(--s2);box-shadow:inset 3px 0 0 var(--s2)}.classlist a.lock{background:none;border-style:dashed;color:var(--muted)}
.facts li.fold{list-style:none;background:none;border:0;padding:2px 0}.facts li.fold summary{cursor:pointer;color:var(--ink-2);font-weight:600;font-size:13.5px}
.login{max-width:420px;margin:6vh auto 0}.login h1{font-size:34px}.login .card{padding:22px}
@media (max-width:640px){
  .top{gap:8px;padding:8px 14px}.me span{display:none}.nav a{padding:5px 7px;font-size:13px}
  .wrap{padding-top:14px}
  .kpis,.ckpis{grid-template-columns:repeat(2,minmax(0,1fr))!important;gap:8px}
  .kpi{padding:10px 12px}.kpi .v{font-size:24px!important}.kpi .t{font-size:11px}.kpi .c{font-size:11px}
  .verdict{font-size:15px;padding:14px}.verdict b{font-size:18px}
  .mx td.area{position:sticky;left:0;background:var(--surface);z-index:1}
  .card[style*='overflow-x:auto'],.cgrid .card>div[style*='overflow-x:auto']{
    background:linear-gradient(to left,rgba(0,0,0,.06),transparent 18px) right/18px 100% no-repeat,var(--surface)}
  .hm .nm{position:sticky;left:0;background:var(--surface);z-index:1}
  .tabbar button,.univbar button{padding:7px 10px;font-size:13.5px}
  #mini{justify-content:flex-start;padding:12px 16px}#mini .linkbtn{position:static;transform:none;margin-left:auto}
  .tabbar{flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;margin-top:24px}.tabbar::-webkit-scrollbar{display:none}.tabbar button{white-space:nowrap;flex:none}
  .classlist a{min-width:0;flex:1 1 130px}
  h1{font-size:28px}
}
"""


def page(title, body, crumb="", user=None):
    where = ("암호화된 연결(https)로만 열립니다" if CLOUD else
             "학교 안에서만 열립니다" if SHARED else "이 컴퓨터 안에서만 열립니다")
    nav = me = ""
    if user:
        links = [("/classes", "반 고르기"), ("/univ", "대학 자료")]
        if uploads.can_upload(user):
            links.append(("/upload", "자료 올리기"))
        if user["is_admin"] or any(x["kind"] in ("담임", "학년") for x in user.get("assignments", [])):
            links.append(("/applied", "지원 · 결과"))
        if user["is_admin"]:
            links.append(("/admin", "관리자"))
        nav = "<nav class='nav'>" + "".join(f"<a href='{h}'>{t}</a>" for h, t in links) + "</nav>" + (
            "<form class='find' method='get' action='/find' role='search'><input type='text' name='q' placeholder='학생 이름·학번' aria-label='학생 이름이나 학번으로 찾기'></form>")
        me = (f"<div class='me'><span>{E(user['name'])} 선생님</span><a href='/password'>비밀번호</a>"
              f"<form method='post' action='/logout' style='display:inline'><input type='hidden' name='token' value='{E(user['csrf'])}'>"
              "<button class='linkbtn' type='submit'>로그아웃</button></form></div>")
    # 첫 화면이 아니면 '이전'과 '처음'을 늘 같은 자리에 둔다(브라우저의 뒤로 가기 대신). 이전 화면이 없으면 처음으로 간다.
    back = ("<div class='backbar noprint' id='backbar' hidden><button type='button' class='linkbtn' id='goback'>← 이전</button>"
            "<a href='/'>처음</a></div><script>(function(){if(location.pathname==='/')return;"
            "document.getElementById('backbar').hidden=false;document.getElementById('goback').addEventListener('click',function(){"
            "if(history.length>1&&document.referrer.indexOf(location.origin)===0)history.back();else location.href='/';});})();</script>")
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{E(title)}</title><style>{CSS}{overview_html.CSS}{class_view.CSS}{family_letter.CSS}{brief.CSS}{visuals.CSS}{goals.CSS}{survey.CSS}{stats.CSS}{courses.CSS}{applied.CSS}{board.CSS}{guide119.CSS}{PHONE_CSS}</style></head><body>
<div class="top"><a class="brand" href="/">성적 상담실</a>{nav}{me or "<div class='me'><a href='/login'>선생님 로그인</a></div>"}</div>
<div class="wrap">{back}{('<div class="crumb">' + crumb + '</div>') if crumb else ''}{body}
<footer class="foot-note noprint">🔒 {where} · 누가 어느 학생 카드를 열었는지 기록됩니다</footer></div></body></html>"""


# ---------- 차트 ----------

def grade_chart(title, labels, groups, values, medians, sub=""):
    """등급 변화(위쪽이 1등급). values·medians: 시험 순서대로, 없으면 None."""
    W, H, L, R, T, B = 300, 168, 24, 10, 22, 34
    n = len(labels)
    X = lambda i: L + (W - L - R) * (i + 0.5) / max(1, n)  # noqa: E731
    Y = lambda g: T + (H - T - B) * (g - 1) / 8  # noqa: E731
    s = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{E(title)} 등급 변화">']
    for g in (1, 3, 5, 7, 9):
        s.append(f'<line x1="{L}" x2="{W - R}" y1="{Y(g)}" y2="{Y(g)}" stroke="var(--grid)"/><text x="{L - 6}" y="{Y(g) + 3}" text-anchor="end">{g}</text>')
    for i, lab in enumerate(labels):
        s.append(f'<text x="{X(i)}" y="{H - 20}" text-anchor="middle">{E(lab)}</text>')
    for g, (start, end) in groups.items():
        x0, x1 = X(start) - 8, X(end) + 8
        s.append(f'<line x1="{x0}" x2="{x1}" y1="{H - 13}" y2="{H - 13}" stroke="var(--line)"/>'
                 f'<text x="{(x0 + x1) / 2}" y="{H - 2}" text-anchor="middle" style="font-weight:700">{E(g)}</text>')

    def path(vals, color, dash):
        d, pen = "", False
        for i, v in enumerate(vals):
            if v is None:
                pen = False
                continue
            d += ("L" if pen else "M") + f"{X(i):.1f},{Y(v):.1f}"
            pen = True
        dash_attr = 'stroke-dasharray="4 4"' if dash else ""
        return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2" {dash_attr}/>' if d else ""
    s.append(path(medians, "var(--muted)", True))
    s.append(path(values, "var(--s1)", False))
    for i, v in enumerate(values):
        if v is None:
            s.append(f'<text x="{X(i)}" y="{T - 8}" text-anchor="middle" style="fill:var(--accent);font-weight:700">결시</text>')
            continue
        med = medians[i] if i < len(medians) else None
        up = Y(v) - 9 if med is None or v <= med or Y(v) + 16 > H - B else Y(v) + 16      # 가운데값 줄과 겹치지 않는 쪽에 적는다
        s.append(f'<circle cx="{X(i)}" cy="{Y(v)}" r="4.5" fill="var(--s1)" stroke="var(--surface)" stroke-width="2"><title>{E(labels[i])}: {v}등급'
                 + (f' · 학년 가운데 {med:g}등급' if med is not None else '') + '</title></circle>'
                 f'<text x="{X(i)}" y="{up:.1f}" text-anchor="middle" style="fill:var(--ink);font-weight:700;font-size:10.5px">{v:g}</text>')
    s.append("</svg>")
    return f'<div class="card"><b>{E(title)}</b><div class="sub" style="margin:0">{E(sub)}</div>{"".join(s)}</div>'


# ---------- 화면 ----------

SHOW_FACTS = 8   # 눈에 띄는 점은 처음에 이만큼만 보이고 나머지는 '더 보기'로

MIN_BAND_ITEMS = 5   # 난이도 구간의 문항이 이보다 적으면 정답률 숫자를 적지 않는다
BAND_NAME = {"A": "A 쉬움", "B": "B", "C": "C", "D": "D", "E": "E 어려움"}
PATTERN = {"easy_loss": ("쉬운 문항에서 점수를 잃는 경향", "down"), "hard_block": ("어려운 문항에서 막히는 경향", "down")}


def difficulty_svg(prof):
    W, L, R, top, rh = 300, 96, 56, 16, 22
    X = lambda v: L + (W - L - R) * v / 100  # noqa: E731
    H = top + rh * 5 + 6
    s = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="난이도별 정답률">']
    for v in (0, 50, 100):
        s.append(f'<line x1="{X(v)}" x2="{X(v)}" y1="{top - 4}" y2="{H - 6}" stroke="var(--grid)"/><text x="{X(v)}" y="10" text-anchor="middle">{v}%</text>')
    for i, b in enumerate("ABCDE"):
        r = prof["bands"][b]
        y = top + rh * i + rh / 2
        s.append(f'<text x="0" y="{y + 3}" style="fill:var(--ink-2)">{BAND_NAME[b]}</text>'
                 f'<text x="{L - 8}" y="{y + 3}" text-anchor="end">{r["n"]}문항</text>'
                 f'<line x1="{X(0)}" x2="{X(100)}" y1="{y}" y2="{y}" stroke="var(--line)"/>')
        if r["me"] is None:
            continue
        if r["n"] < MIN_BAND_ITEMS:      # 문항이 너무 적으면 0%·100%가 쉽게 나오므로 숫자를 내세우지 않는다
            s.append(f'<circle cx="{X(r["me"])}" cy="{y}" r="4" fill="var(--surface)" stroke="var(--muted)" stroke-width="1.5">'
                     f'<title>문항이 {r["n"]}개뿐이라 참고만 하세요 · 이 학생 {r["me"]:.0f}% · 같은 점수대 {r["peer"]:.0f}%</title></circle>'
                     f'<text x="{W}" y="{y + 3}" text-anchor="end">문항 적음</text>')
            continue
        s.append(f'<line x1="{X(r["peer"])}" x2="{X(r["peer"])}" y1="{y - 7}" y2="{y + 7}" stroke="var(--ink-2)" stroke-width="2.5">'
                 f'<title>같은 점수대 {r["peer"]:.0f}%</title></line>'
                 f'<circle cx="{X(r["me"])}" cy="{y}" r="5" fill="var(--s1)" stroke="var(--surface)" stroke-width="1.5"><title>이 학생 {r["me"]:.0f}%</title></circle>'
                 f'<text x="{W}" y="{y + 3}" text-anchor="end" style="fill:var(--ink);font-weight:700">{r["me"]:.0f}'
                 f'<tspan style="fill:var(--muted);font-weight:400"> / {r["peer"]:.0f}</tspan></text>')
    s.append("</svg>")
    return "".join(s)


def diag_card(sd):
    prof = sd["profile"]
    pat = PATTERN.get(prof["pattern"])
    badge = f"<ul class='facts' style='margin:6px 0'><li class='{pat[1]}'><b>경향</b>{pat[0]}</li></ul>" if pat else ""
    span = f"최근 {len(prof['exams'])}회 · 같은 점수대 평균 {prof['peers']}명과 비교" if prof["exams"] else "비교할 같은 점수대 학생이 부족함"
    gaps = ""
    if prof["easy_gap"] is not None and prof["hard_gap"] is not None:
        def say(v, what):
            if abs(v) < 5:
                return f"{what} 문제는 비슷하게 맞힘"
            return f"{what} 문제를 {abs(v):.0f}%p {'덜' if v < 0 else '더'} 맞힘"
        gaps = (f"<p class='sub' style='margin:4px 0 0'>점수가 비슷한 학생들과 견주면: {say(prof['easy_gap'], '쉬운')} · "
                f"{say(prof['hard_gap'], '어려운')}</p>")
    sub = ""
    if sd["sub_rows"]:
        head = "".join(f"<th>{E(l)}</th>" for l in sd["sub_labels"])
        body = ""
        for name, pts in sd["sub_rows"]:
            tds = ""
            for p in pts:
                if p["got"] is None:
                    tds += "<td class='na'>—</td>"
                    continue
                cls = "down" if p["gap"] <= -diagnosis.SUB_GAP and p["max"] >= diagnosis.SUB_MIN else (
                    "up" if p["gap"] >= diagnosis.SUB_GAP and p["max"] >= diagnosis.SUB_MIN else "")
                tds += f"<td><span class='{cls}'>{p['got']:g}/{p['max']:g}</span><br><span class='na' style='font-size:11px'>전국 {p['national']:g}</span></td>"
            body += f"<tr><td class='l'>{E(name)}</td>{tds}</tr>"
        sub = f"<div style='overflow-x:auto;margin-top:10px'><table style='font-size:13px'><tr><th class='l'>세부영역</th>{head}</tr>{body}</table></div>"
    title = sd["subject"] if sd["subject"] == sd["area"] else f"{sd['area']}탐구"
    return (f"<div class='card'><b>{E(title)}</b><p class='sub' style='margin:0'>{E(span)}</p>{badge}"
            f"<p class='sub' style='margin:8px 0 2px'>난이도별 정답률 (● 이 학생 / ┃ 점수가 비슷한 학생들 · 오른쪽 숫자 = 이 학생 / 비슷한 학생들)</p>"
            f"{difficulty_svg(prof)}{gaps}{sub}</div>")


def _g(v):
    return "—" if v is None else f"{v:g}"


def _z(z):
    return "" if z is None else f" · Z {z:+.1f}"


def _place(p):
    """지필 점수 밑에 작게: 지금 점수만으로 본 등급과 석차."""
    if not p:
        return ""
    tie = f"({p['ties']}명)" if p["ties"] > 1 else ""
    return (f"<br><span class='na' style='font-size:11px;white-space:nowrap'>{p['grade']}등급 · {p['rank']}{tie}/{p['n']}등{_z(p['z'])}</span>")


def naesin_html(con, uid, mock_exams):
    sems = naesin_view.student_naesin(con, uid)
    if not sems:
        return "<div class='placeholder'>저장된 내신 자료가 없습니다. 나이스 '전과목 성적 일람표' 엑셀을 넣으면 학기별로 보입니다.</div>"
    cards = ""
    for S in sems:
        rounds = sorted({k for r in S["subjects"] for k in r["rounds"]})
        head = "".join(f"<th>지필 {k}회</th>" for k in rounds)
        off = S.get("official")
        rank_th = "<th>석차등급<br><span style='font-weight:400'>(수강자)</span></th>"
        if off:
            head += "<th>원점수</th><th>과목평균</th><th>성취도</th>" + rank_th
        elif S["has_final"]:
            head += "<th>학기 합계</th><th>원점수</th><th>성취도</th>" + rank_th
        trs = ""
        for r in S["subjects"]:
            tds = "".join(f"<td>{_g(r['rounds'].get(k))}{_place(r.get('round_pos', {}).get(k))}</td>" for k in rounds)
            if off:
                if r.get("official"):
                    grade = (f"<b>{r['grade']}</b> <span class='na'>({r['takers'] if r['takers'] is not None else '—'})</span>"
                             if r.get("grade") else
                             f"<span class='na'>없음{'(성취도만)' if r['pe_arts'] else '(교양)' if r.get('liberal') else ''}</span>")
                    tds += f"<td>{_g(r['total'])}</td><td>{_g(r.get('avg'))}</td><td>{r['achievement'] or '—'}</td><td>{grade}</td>"
                else:
                    tds += "<td colspan=4 class='na'>학생부에 없는 과목</td>"
            elif S["has_final"]:
                if "total" in r:
                    grade = ("<span class='na'>없음(체육·예술)</span>" if r["pe_arts"]
                             else f"<span class='na'>없음{'(교양)' if r.get('liberal') else '(성취도만)'}</span>" if not r.get("grade")
                             else f"<b>{r['grade']}</b> <span class='na'>({r['takers']})</span>")
                    stat = (f"<br><span class='na' style='font-size:11px;white-space:nowrap'>평균 {r['avg']:.1f}{_z(r.get('z'))}</span>"
                            if r.get("avg") is not None else "")
                    tds += f"<td>{r['sum']:g}</td><td>{r['total']}{stat}</td><td>{r['achievement'] or '—'}</td><td>{grade}</td>"
                else:
                    tds += "<td colspan=4 class='na'>학기말 자료 없음</td>"
            trs += f"<tr><td class='l'>{E(r['subject'])} <span class='na'>{r['credits'] or ''}학점</span></td>{tds}</tr>"
        foot = (f"<p class='sub' style='margin:8px 0 0'>학점을 반영한 평균 석차등급: <b>{S['weighted_grade']:.2f}</b> (석차등급이 없는 체육·예술·교양 제외)</p>"
                if S.get("weighted_grade") else
                "<p class='sub' style='margin:8px 0 0'>학기말 자료가 아직 없어 지필 점수만 보입니다.</p>")
        src = " · 나이스 학생부 값" if off else (" · 리로스쿨 예상등급" if S.get("expected") else " · 일람표로 계산한 값" if S["has_final"] else "")
        cards += (f"<div class='card' style='grid-column:1/-1'><b>{E(S['label'])}</b> <span class='na'>({S['year']}학년도{src})</span>"
                  f"<div style='overflow-x:auto;margin-top:6px'><table style='font-size:13px'><tr><th class='l'>과목</th>{head}</tr>{trs}</table></div>{foot}</div>")
    # 나란히 보기
    sb = naesin_view.side_by_side(sems, mock_exams)
    per = sb["periods"]
    head = "".join(f"<th>{y % 100}년 {sem}학기</th>" for y, sem in per)
    trs = ""
    for area in insights.AREAS:
        row = sb["table"].get(area)
        if not row:
            continue
        nae, mk = "", ""
        for p in per:
            c = row.get(p) or {"naesin": [], "mock": []}
            nae += "<td>" + (" ".join(f"<b class='sbn' title='{E(sj)}'>{g}</b>" for sj, g, _ in c["naesin"]) or "<span class='na'>—</span>") + "</td>"
            mk += "<td>" + (" → ".join(f"<span class='sbm' title='{m}월'>{g}</span>" for m, g in c["mock"]) or "<span class='na'>—</span>") + "</td>"
        trs += (f"<tr class='sbt'><td class='l' rowspan='2'><b>{area}</b></td><td class='l sbk'>내신</td>{nae}</tr>"
                f"<tr><td class='l sbk'>모의</td>{mk}</tr>")
    side = (f"<div class='card' style='grid-column:1/-1'><b>내신과 모의고사 나란히</b>"
            f"<p class='sub' style='margin:0'>같은 학기끼리 위아래로 놓았습니다. 내신은 {max(S['scale'] for S in sems)}등급제(우리 학교 수강자 안의 위치), "
            f"모의고사는 9등급(전국 응시자 안의 위치)이라 숫자를 직접 비교하지 않습니다. 모의고사는 그 학기에 본 순서대로입니다.</p>"
            f"<div style='overflow-x:auto;margin-top:6px'><table class='sbs' style='font-size:14px'><tr><th class='l'>영역</th><th></th>{head}</tr>{trs}</table></div></div>")
    note = ("<p class='sub'>'나이스 학생부 값'이라고 적힌 학기는 학교생활기록부에 적힌 성적 그대로입니다. "
            "'일람표로 계산한 값'은 일람표의 학기 합계로 이 프로그램이 계산한 것이라(교육청 지침 기준) "
            "나이스 값과 다를 수 있습니다. 그 학기의 학생부를 올리면 학생부 값으로 바뀝니다. "
            "'리로스쿨 예상등급'은 리로스쿨 자료에 적힌 등급입니다. "
            "지필 점수 밑의 등급·석차와 Z점수((점수 − 과목평균) ÷ 표준편차)는 저장된 수강자 점수로 이 프로그램이 계산합니다. 수행평가를 뺀 위치라 학기말 등급과 다를 수 있습니다.</p>")
    sparks = visuals.naesin_sparks(overview.naesin_table(sems))
    return (sparks + "<h3>학기별 성적표</h3>" + note + f"<div class='grid'>{cards}{side}</div>")


def followups_html(con, members):
    names = {m["uid"]: m["name"] for m in members}
    due = records.due_followups(con, list(names))
    if not due:
        return ""
    items = ""
    for d in due:
        when = f"{-d['days_left']}일 지남" if d["days_left"] < 0 else ("오늘" if d["days_left"] == 0 else f"{d['days_left']}일 남음")
        tone = "down" if d["days_left"] <= 0 else "info"
        items += (f"<li class='{tone}'><b>{E(when)}</b><a href='/student?uid={E(d['uid'])}#records'>{E(names[d['uid']])}</a> · "
                  f"{E(d['topic'])} (상담 {E(d['day'])}, 확인일 {E(d['next_day'])})</li>")
    return ("<h2><span class='no'>●</span>다음 확인일이 다가온 상담</h2><p class='sub'>각 학생의 가장 최근 상담 기록에 적은 '다음 확인일'이 지났거나 7일 안인 경우</p>"
            f"<div class='card'><ul class='facts'>{items}</ul></div>")


def _opt(values, current):
    return "".join(f"<option value='{E(v)}'{' selected' if str(v) == str(current) else ''}>{E(v)}</option>" for v in values)


def _role_label(kind, subject):
    return "담임" if kind == "담임" else f"교과 · {subject}"


def opinions_html(con, user, pf, fs, y, sem, draft, tok, as_role):
    """누적 의견(고1부터, 담임·교과 모두)과 이 선생님이 쓸 수 있는 의견 칸."""
    uid = pf["uid"]
    years = [e["year"] for e in pf["enrollments"]]
    roles = accounts.opinion_roles(con, user, uid, y)
    kind, subject = as_role if as_role in roles else (roles[0] if roles else (None, None))
    if draft.get("_kind") == "opinion" and (draft.get("kind"), draft.get("subject") or None) in roles:
        kind, subject = draft.get("kind"), draft.get("subject") or None

    def link(yy, ss, k=None, sj=None, label=""):
        q = f"/student?uid={quote(uid)}&term={yy}-{ss}" + (f"&as={quote(k + ':' + (sj or ''))}" if k else "")
        return f"<a href='{q}#records' style='margin-right:10px;{'font-weight:700' if label.startswith('★') else ''}'>{E(label.lstrip('★'))}</a>"

    terms = "".join(link(yy, ss, label=('★' if (yy, ss) == (y, sem) else '') + f"{yy}학년도 {ss}학기") for yy in years for ss in (1, 2))
    # 누적 의견 시간표
    cur_year = pf["enrollments"][-1]["year"]
    grade_of = {e["year"]: e["grade"] for e in pf["enrollments"]}
    tl = ""
    for h in records.latest_opinions(con, uid):
        who = E(_role_label(h["kind"], h["subject"])) + (f" · {E(h['author'])}" if h["author"] else "")
        old = " <span class='pill'>지난 학년</span>" if h["year"] < cur_year else ""
        tl += (f"<li class='info'><b>고{grade_of.get(h['year'], '?')} {h['semester']}학기 · {who}</b>{old} "
               f"<span class='na'>{E(h['created_at'][:10])}</span><br><span style='white-space:pre-wrap'>{E(h['text'])}</span></li>")
    timeline = (f"<p class='sub' style='margin:4px 0'>고1부터 쌓인 의견입니다. 담임이 바뀌어도 그대로 이어집니다.</p>"
                f"<ul class='facts'>{tl or '<li class=info>아직 저장된 의견이 없습니다.</li>'}</ul>")
    if not kind:
        form = f"<p class='sub'>{y}학년도에 이 학생의 담임·교과 담당이 아니어서 의견을 쓸 수 없습니다(읽기만 가능).</p>"
    else:
        last = records.latest_opinion(con, uid, y, sem, kind, subject or "", user["id"])
        op_text = draft["text"] if draft.get("_kind") == "opinion" else (last["text"] if last else "")
        pick = ""
        if len(roles) > 1:
            pick = "<p class='sub' style='margin:4px 0'>쓰는 의견: " + "".join(
                link(y, sem, k, sj, ('★' if (k, sj) == (kind, subject) else '') + _role_label(k, sj)) for k, sj in roles) + "</p>"
        evid = "".join(f"<li class='{f['tone']}'><button type='button' class='ins' data-text='{E(f['text'])}'>넣기</button> {E(f['text'])}</li>"
                       for f in fs[:10]) or "<li class='info'>근거로 쓸 '눈에 띄는 점'이 없습니다.</li>"
        form = (f"<p class='sub' style='margin:12px 0 4px'><b>{E(_role_label(kind, subject))} 의견 쓰기</b> · {y}학년도 {sem}학기</p>{pick}"
                f"<form method='post' action='/opinion'>{tok}<input type='hidden' name='year' value='{y}'><input type='hidden' name='semester' value='{sem}'>"
                f"<input type='hidden' name='kind' value='{E(kind)}'><input type='hidden' name='subject' value='{E(subject or '')}'>"
                f"<textarea id='op' name='text' rows='7' style='width:100%' placeholder='학생의 성장과 앞으로의 방향을 선생님의 말로 적어 주세요.'>{E(op_text)}</textarea>"
                f"<div style='display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap'>"
                f"<span class='sub' style='margin:0'>{'마지막 저장: ' + E(last['created_at'].replace('T', ' ')) if last else '아직 저장하지 않음'}</span>"
                f"<button class='btn' type='submit'>의견 저장</button></div></form>"
                f"<p class='sub' style='margin:12px 0 4px'><b>근거로 쓸 수 있는 사실</b> · '넣기'를 누르면 의견 칸에 들어갑니다. 그대로 두지 말고 선생님 말로 다듬어 주세요.</p>"
                f"<ul class='facts evid'>{evid}</ul>")
    hist_rows = records.opinion_history(con, uid)
    hist = "".join(f"<li class='info'><b>{h['year']}-{h['semester']}학기 · {E(_role_label(h['kind'], h['subject']))}"
                   f"{' · ' + E(h['author']) if h['author'] else ''} · {E(h['created_at'].replace('T', ' '))}</b><br>"
                   f"<span style='white-space:pre-wrap'>{E(h['text'])}</span></li>" for h in hist_rows)
    return (f"<div class='card'><b>누적 의견</b><p class='sub' style='margin:4px 0'>{terms}</p>{timeline}{form}"
            f"<details><summary class='sub' style='cursor:pointer'>모든 저장 이력 ({len(hist_rows)}개 · 고쳐 써도 이전 글은 남습니다)</summary>"
            f"<ul class='facts'>{hist}</ul></details></div>")


def counsels_html(con, uid, edit_id, draft, tok, can_write):
    items = records.counsels(con, uid)
    editing = next((c for c in items if str(c["id"]) == str(edit_id)), None) if (edit_id and can_write) else None
    c = editing or {"day": records.date.today().isoformat(), "target": "학생", "method": "대면", "topic": "", "content": "", "agreed": "", "next_day": ""}
    if draft.get("_kind") == "counsel":
        c = dict(c, **{k: draft.get(k, "") for k in ("day", "target", "method", "topic", "content", "agreed", "next_day")})
    form = ""
    if can_write:
        form = (f"<p class='sub' style='margin:4px 0 8px'>{'기록을 고치는 중입니다.' if editing else '새 상담을 적습니다.'}</p>"
                f"<form method='post' action='/counsel'>{tok}{('<input type=hidden name=id value=' + str(c['id']) + '>') if editing else ''}"
                f"<div class='formgrid'><label>날짜<input type='date' name='day' value='{E(c['day'])}' required></label>"
                f"<label>대상<select name='target'>{_opt(records.TARGETS, c['target'])}</select></label>"
                f"<label>방법<select name='method'>{_opt(records.METHODS, c['method'])}</select></label>"
                f"<label>다음 확인일<input type='date' name='next_day' value='{E(c['next_day'] or '')}'></label></div>"
                f"<label>주제<input type='text' name='topic' value='{E(c['topic'])}' maxlength='200' required placeholder='예: 2학기 기말 준비, 진로'></label>"
                f"<label>내용<textarea name='content' rows='5' required>{E(c['content'])}</textarea></label>"
                f"<label>약속한 것<textarea name='agreed' rows='2' placeholder='예: 수학 쉬운 문항 다시 풀기 노트 매주 확인'>{E(c['agreed'])}</textarea></label>"
                f"<div style='display:flex;gap:8px;justify-content:flex-end'>"
                f"{('<a class=btn href=/student?uid=' + quote(uid) + '#records>고치기 취소</a>') if editing else ''}"
                f"<button class='btn' type='submit'>{'고친 내용 저장' if editing else '상담 기록 저장'}</button></div></form>")
    else:
        form = "<p class='sub' style='margin:4px 0 8px'>상담 기록은 지금 담임 선생님만 씁니다(읽기만 가능).</p>"
    lst = ""
    for it in items:
        tools = (f"<span><a href='/student?uid={quote(uid)}&edit={it['id']}#records'>고치기</a> "
                 f"<form method='post' action='/counsel/delete' style='display:inline' class='confirm' data-msg='이 상담 기록을 지울까요?'>{tok}"
                 f"<input type='hidden' name='id' value='{it['id']}'><button class='linkbtn' type='submit'>지우기</button></form></span>") if can_write else ""
        lst += (f"<li class='info'><div style='display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap'>"
                f"<b>{E(it['day'])} · {E(it['target'])} · {E(it['method'])} · {E(it['topic'])}</b>{tools}</div>"
                f"<div style='white-space:pre-wrap;margin-top:4px'>{E(it['content'])}</div>"
                + (f"<div style='margin-top:4px'><b>약속한 것</b> <span style='white-space:pre-wrap'>{E(it['agreed'])}</span></div>" if it["agreed"] else "")
                + (f"<div class='na' style='margin-top:2px'>다음 확인일 {E(it['next_day'])}</div>" if it["next_day"] else "")
                + "</li>")
    deleted = [x for x in records.counsels(con, uid, include_deleted=True) if x["deleted"]] if can_write else []
    restore = "".join(f"<li class='info'>{E(d['day'])} · {E(d['topic'])} <form method='post' action='/counsel/restore' style='display:inline'>{tok}"
                      f"<input type='hidden' name='id' value='{d['id']}'><button class='linkbtn' type='submit'>되살리기</button></form></li>" for d in deleted)
    return (f"<div class='card'><b>상담 기록</b> <span class='na'>· {len(items)}건</span>{form}"
            f"<ul class='facts' style='margin-top:12px'>{lst or '<li class=info>아직 상담 기록이 없습니다.</li>'}</ul>"
            + (f"<details><summary class='sub' style='cursor:pointer'>지운 기록 {len(deleted)}건</summary><ul class='facts'>{restore}</ul></details>" if deleted else "")
            + "</div>")


def records_html(con, user, pf, fs, term, msg, edit_id, draft=None, as_role=None):
    """draft: 저장하지 못한 입력(쓴 내용이 사라지지 않게 다시 채워 넣는다)."""
    draft = draft or {}
    uid = pf["uid"]
    years = [e["year"] for e in pf["enrollments"]]
    cy, cs = records.current_term()
    y, sem = term or ((cy, cs) if cy in years else (years[-1], 2))
    if draft.get("_kind") == "opinion":
        y, sem = int(draft.get("year", y)), int(draft.get("semester", sem))
    tok = f"<input type='hidden' name='token' value='{E(user['csrf'])}'><input type='hidden' name='uid' value='{E(uid)}'>"
    banner = f"<div class='notice'>{E(msg)}</div>" if msg else ""
    opinion = opinions_html(con, user, pf, fs, y, sem, draft, tok, as_role)
    counsel = ""
    if accounts.can_see_counsels(con, user, uid):
        counsel = counsels_html(con, uid, edit_id, draft, tok, accounts.can_write_counsels(con, user, uid))
    script = r"""<script>
document.querySelectorAll('.ins').forEach(b => b.addEventListener('click', () => {
  const t = document.getElementById('op'); const add = '· ' + b.dataset.text + '\n';
  const s = t.selectionStart ?? t.value.length;
  t.value = t.value.slice(0, s) + (s && t.value[s - 1] !== '\n' ? '\n' : '') + add + t.value.slice(s);
  t.focus();
}));
document.querySelectorAll('form.confirm').forEach(f => f.addEventListener('submit', e => { if (!confirm(f.dataset.msg)) e.preventDefault(); }));
let pinged = Date.now();   // 글을 쓰는 동안에는 5분에 한 번 알려 로그인이 끝나지 않게 한다
document.querySelectorAll('textarea').forEach(t => t.addEventListener('input', () => {
  if (Date.now() - pinged > 300000) { pinged = Date.now(); fetch('/ping').catch(() => {}); }
}));
</script>"""
    return (banner + "<p class='sub'>여기 적는 내용은 학교 안 성적 저장 파일에만 저장되고, 누가 언제 썼는지 함께 남습니다. "
            "학생·학부모용 출력에는 선생님이 고른 내용만 넣습니다.</p>"
            f"<div class='grid'>{opinion}{counsel}</div>{script}")


def hero(con, user=None):
    sc = accounts.get_school(con)
    name = sc["name"] or "성적 상담실"
    line = sc["line"] or "성적을 한눈에 읽고, 상담을 이어 적고, 진학을 함께 준비합니다."
    go = ("<a class='btn pri' href='/classes'>학급 들어가기</a>"
          + ("" if user else "<a class='btn' href='/login'>선생님 로그인</a>"))
    cl = insights.classes(con)
    meta = ""
    if cl:
        ty = max(r[0] for r in cl)
        now_ = [r for r in cl if r[0] == ty]
        meta = f"<p class='meta'>{ty}학년도 · {len({r[1] for r in now_})}개 학년 · {len(now_)}개 학급</p>"
    return (f"<section class='hero{' in' if user else ''}'><p class='eyebrow'>{'성적 상담실' if sc['name'] else '성적 분석 · 상담'}</p><h1>{E(name)}</h1>"
            f"<p class='lead'>{E(line)}</p><div class='go'>{go}</div>{meta}"
            "<ul class='pts'><li><b>성적 한눈에</b><span>내신과 모의고사를 한 장에 모아 흐름을 봅니다</span></li>"
            "<li><b>상담 이어 적기</b><span>누구를 만났고 무엇을 약속했는지 남깁니다</span></li>"
            "<li><b>진학 준비</b><span>관심 대학, 교과 이수, 지원과 결과를 챙깁니다</span></li></ul></section>")


def view_intro(con):
    """로그인 전 첫 화면. 학교 소개와 '학급 들어가기'만 있고 학생 자료는 없다."""
    return page(accounts.get_school(con)["name"] or "성적 상담실", hero(con)
                + "<p class='sub' style='text-align:center'>학급은 모두 고를 수 있지만, 들어가려면 선생님 계정이 있어야 하고 맡은 학년의 반만 열립니다.</p>")


def view_classes(con, user=None):
    """모든 반을 보여 준다. 반 이름만 싣고, 들어갈 때 계정과 맡은 일을 확인한다."""
    rows = insights.classes(con)
    if not rows:
        return page("반 고르기", "<h1>학급 들어가기</h1><div class='notice'>아직 저장된 자료가 없습니다. 먼저 명부와 통지표를 넣어 주세요.</div>", user=user)
    this_year = max(r[0] for r in rows)
    mine = accounts.my_classes(user) if user else set()
    body = ("<h1>학급 들어가기</h1><p class='sub'>" + (
        "반을 누르면 들어갑니다. 점선으로 된 반은 선생님이 맡은 학년이 아니어서 열리지 않습니다." if user else
        "반을 누르면 선생님 계정으로 로그인한 뒤 들어갑니다. 맡은 학년의 반만 열립니다.") + "</p>")
    for y in sorted({r[0] for r in rows}, reverse=True):
        if y != this_year and not user:
            continue
        part = ""
        for g in sorted({r[1] for r in rows if r[0] == y}):
            tiles = ""
            for _, _, c, n in [r for r in rows if r[0] == y and r[1] == g]:
                ok = bool(user) and accounts.can_view_class(user, y, g, c)
                if user and not ok and y != this_year:
                    continue
                cls = "mine" if ((y, g, c) in mine or (y, g, None) in mine) else "" if ok or not user else "lock"
                note = f"{n}명" if ok else "맡은 학년이 아님" if user else "로그인 뒤 열림"
                tiles += f'<a class="{cls}" href="/class?y={y}&g={g}&c={c}"><b>{g}학년 {c}반</b><span>{note}</span></a>'
            if tiles:
                part += f"<h3 class='gh'>{g}학년</h3><div class='classlist'>{tiles}</div>"
        if part:
            past = ("<p class='sub'>지난 학년도의 반입니다. 지금 학생들이 그때 있던 반이며, 학생은 한 명으로 이어져 있어 "
                    "어느 반에서 들어가도 같은 학생 화면이 열립니다.</p>") if y != this_year else ""
            body += (f"<h2>{y}학년도{'' if y == this_year else ' · 지난 학년도'}</h2>{past}" if user else "") + part
    return page("반 고르기", body, crumb="<a href='/'>처음</a> › 학급 들어가기", user=user)


def view_home(con, user):
    rows = accounts.visible_classes(con, user, insights.classes(con))
    body = hero(con, user)
    if not rows:
        msg = ("아직 저장된 자료가 없습니다. 먼저 명부와 통지표를 넣어 주세요." if not insights.classes(con) else
               "선생님께 맡겨진 학년이 아직 없습니다. 관리자(정보부장)에게 담임·교과·학년 배정을 요청해 주세요.")
        return page("성적 상담실", body + f"<div class='notice'>{msg}</div>", user=user)
    mine = accounts.my_classes(user)

    def is_mine(y, g, c):
        return (y, g, c) in mine or (y, g, None) in mine
    this_year = max(r[0] for r in rows)
    mine_rows = [r for r in rows if is_mine(r[0], r[1], r[2]) and r[0] == this_year]
    if mine_rows:
        cards = ""
        for y, g, c, n in mine_rows[:8]:
            members = insights.class_members(con, y, g, c)
            exs = [e for e in insights.exams(con) if e["year"] == y and e["grade"] == g]
            seen = [m for m in members if accounts.can_see_counsels(con, user, m["uid"])]
            rows_ = [("최근 모의고사", exs[-1]["label"] if exs else "아직 없음", "")]
            if seen:
                bd = board.build(con, seen, y)
                rows_.append(("상담", f"{bd['met']}/{bd['n']}명 만남" + (f" · 확인일 지남 {bd['due']}명" if bd["due"] else ""), "warn" if bd["due"] else ""))
                rows_.append(("학생 조사", f"{bd['survey']}명 저장 · {bd['n'] - bd['survey']}명 남음" if bd["survey"] < bd["n"] else f"{bd['n']}명 모두 저장", ""))
            q = f"y={y}&g={g}&c={c}"
            cards += (f"<div class='card'><h3>{g}학년 {c}반<small>{n}명</small></h3><dl>"
                      + "".join(f"<dt>{E(k)}</dt><dd class='{cl}'>{E(v)}</dd>" for k, v, cl in rows_)
                      + f"</dl><div class='go'><a class='btn pri' href='/class?{q}'>반 성적 지도</a><a class='btn' href='/stats?{q}'>반 통계</a>"
                      + (f"<a class='btn' href='/board?{q}'>상담 진행판</a><a class='btn' href='/survey?{q}'>학생 조사</a>" if seen else "")
                      + (f"<a class='btn' href='/applied?{q}'>지원 · 결과</a>" if seen and g == 3 else "") + "</div></div>")
        body += f"<h2>내가 맡은 반</h2><div class='my'>{cards}</div>"
    if user["is_admin"]:
        who = "관리자는 전교생을 봅니다"
    elif user.get("scope") == "all":
        who = "모든 선생님이 전교생을 볼 수 있습니다"
    else:
        who = "선생님이 맡은 학년의 학생을 볼 수 있습니다(지난해 맡았던 학년의 학생 포함)"
    body += f"<p class='sub' style='margin-top:14px'>{who}. 다른 반은 <a href='/classes'>학급 들어가기</a>에서 고릅니다. 누가 어느 학생을 열었는지는 기록됩니다.</p>"
    return page("성적 상담실", body, user=user)


@one_at_a_time
def view_class(con, y, g, c, user, sort=None):
    if not accounts.can_view_class(user, y, g, c):
        return None
    # 상담 기록은 학생마다 확인한다(지난해 반을 열어도 올해 상담은 보이지 않게)
    members = insights.class_members(con, y, g, c)
    can_counsel = {m["uid"] for m in members if accounts.can_see_counsels(con, user, m["uid"])}
    year_exams = [e for e in insights.exams(con) if e["year"] == y and e["grade"] == g]
    rows = class_view.collect(con, y, g, c, can_counsel)
    last_label = year_exams[-1]["label"] if year_exams else "—"
    if not year_exams:     # 새 학년 첫 시험 전에는 작년 시험을 보여 준다(반 재배정 직후 3월 등)
        prev = [e for e in insights.exams(con) if e["year"] == y - 1 and e["grade"] == g - 1]
        if prev:
            last_label = f"{prev[-1]['label']} (작년 {g - 1}학년 · 올해 첫 시험 전)"
    body = (f"<div class='pn' style='float:right'><a class='btn pri' href='/stats?y={y}&g={g}&c={c}'>반 통계</a><a class='btn' href='/brief/all?y={y}&g={g}&c={c}'>반 전체 인쇄</a>"
            + (f"<a class='btn' href='/board?y={y}&g={g}&c={c}'>상담 진행판</a><a class='btn' href='/survey?y={y}&g={g}&c={c}'>학생 조사</a><a class='btn' href='/applied?y={y}&g={g}&c={c}'>지원 · 결과</a>" if can_counsel else "") + "</div>"
            + class_view.render(y, g, c, rows, sort, bool(can_counsel), last_label))
    if can_counsel:
        body += followups_html(con, [r["m"] for r in rows if r["m"]["uid"] in can_counsel])
    return page(f"{g}학년 {c}반", body, crumb=f"<a href='/classes'>반 고르기</a> › {y}학년도 {g}학년 {c}반", user=user)


@one_at_a_time
def view_stats(con, y, g, c, user):
    if not accounts.can_view_class(user, y, g, c):
        return None
    base = f"y={y}&g={g}&c={c}"
    d = stats.build(con, y, g, c, survey_members(con, user, y, g, c))
    return page(f"{g}학년 {c}반 통계", stats.render(d, base),
                crumb=f"<a href='/classes'>반 고르기</a> › <a href='/class?{base}'>{y}학년도 {g}학년 {c}반</a> › 통계", user=user)


def view_applied(con, user, y=None, g=None, c=None, year=None, result=None):
    """반을 주면 그 반 학생의 지원 현황(이름 있음), 아니면 학교 전체 모아 보기(이름 없음)."""
    if y is None:
        if not (user["is_admin"] or any(a["kind"] in ("담임", "학년") for a in user["assignments"])):
            return None
        return page("지원 · 결과 모아 보기", "<h1>지원 · 결과 모아 보기</h1><p class='sub'>담임이 학생 카드에 적은 지원을 해마다 모았습니다. 이름은 보이지 않습니다.</p>"
                    + applied.summary_html(applied.summary(con, year), applied.years(con)), crumb="<a href='/classes'>반 고르기</a> › 지원 · 결과 모아 보기", user=user)
    ms = survey_members(con, user, y, g, c)
    if not ms:
        return None
    base = f"y={y}&g={g}&c={c}"
    return page(f"{g}학년 {c}반 지원 · 결과", f"<div class='pn' style='float:right'><a class='btn' href='/applied'>학교 전체 모아 보기</a></div><h1>{g}학년 {c}반 지원 · 결과</h1>"
                + applied.class_html(ms, applied.of_uids(con, [m["uid"] for m in ms]), y, g, c,
                                     user["csrf"] if any(accounts.can_write_counsels(con, user, m["uid"]) for m in ms) else None, result),
                crumb=f"<a href='/classes'>반 고르기</a> › <a href='/class?{base}'>{y}학년도 {g}학년 {c}반</a> › 지원 · 결과", user=user)


def view_board(con, user, y, g, c, f="all", sort=""):
    ms = survey_members(con, user, y, g, c)
    if not ms:
        return None
    base = f"y={y}&g={g}&c={c}"
    return page(f"{g}학년 {c}반 상담 진행판", board.render(board.build(con, ms, y), y, g, c, f, sort if sort == "old" else ""),
                crumb=f"<a href='/classes'>반 고르기</a> › <a href='/class?{base}'>{y}학년도 {g}학년 {c}반</a> › 상담 진행판", user=user)


def survey_members(con, user, y, g, c):
    """학생 조사를 볼 수 있는 이 반 학생. 상담 기록과 같은 기준(지금 담임·학년부장·관리자)."""
    if not accounts.can_view_class(user, y, g, c):
        return []
    return [m for m in insights.class_members(con, y, g, c) if accounts.can_see_counsels(con, user, m["uid"])]


def view_survey(con, y, g, c, user, members, result=None, form_only=None):
    crumb = f"<a href='/classes'>반 고르기</a> › <a href='/class?y={y}&g={g}&c={c}'>{g}학년 {c}반</a> › "
    if form_only is not None:
        return page("학생 조사 양식", survey.print_html(y, g, c, members, form_only), crumb + f"<a href='/survey?y={y}&g={g}&c={c}'>학생 조사</a> › 양식", user=user)
    can = any(accounts.can_write_counsels(con, user, m["uid"]) for m in members)
    return page(f"{g}학년 {c}반 학생 조사", survey.class_html(con, y, g, c, members, user["csrf"] if can else None, result), crumb + "학생 조사", user=user)


def tabs_html(tabs, open_="prep"):
    """아래쪽 자세한 자료를 탭으로 묶는다(끝없이 내려가지 않게). 주소 끝 #이름 으로 탭을 바로 열 수 있다."""
    bar = "".join(f"<button type='button' role='tab' data-tab='{k}' aria-selected='{str(k == open_).lower()}'>{E(t)}</button>"
                  for k, t, _ in tabs)
    panes = "".join(f"<section class='tabpane' id='{k}' role='tabpanel'{'' if k == open_ else ' hidden'}>{body}</section>"
                    for k, _, body in tabs)
    script = """<script>(function(){const bs=[...document.querySelectorAll('.tabbar button')];
function go(k,scroll){if(!document.getElementById(k))return;bs.forEach(b=>b.setAttribute('aria-selected',b.dataset.tab===k));
document.querySelectorAll('.tabpane').forEach(p=>p.hidden=p.id!==k);hero(k);
const on=bs.find(b=>b.dataset.tab===k);if(on&&on.scrollIntoView&&on.parentNode.scrollWidth>on.parentNode.clientWidth)on.parentNode.scrollLeft=on.offsetLeft-40;
if(scroll)document.querySelector('.tabbar').scrollIntoView({block:'start'});}
const H=document.getElementById('hero'),M=document.getElementById('mini');let keep=false;
function hero(k){if(!H||!M)return;const small=k!=='sum'&&!keep;H.hidden=small;M.hidden=!small;}
if(M)M.querySelector('button').addEventListener('click',()=>{keep=true;H.hidden=false;M.hidden=true;});
window.addEventListener('hashchange',()=>go(location.hash.slice(1),false));
bs.forEach(b=>b.addEventListener('click',()=>{go(b.dataset.tab,false);history.replaceState(null,'','#'+b.dataset.tab);}));
if(location.hash)go(location.hash.slice(1),true);else{const o=bs.find(b=>b.getAttribute('aria-selected')==='true');if(o)hero(o.dataset.tab);}})();</script>"""
    return (f"<div class='tabbar' role='tablist' aria-label='자세한 자료'>{bar}</div>{panes}{script}")


def neighbors(con, uid, cur):
    """같은 반 앞뒤 번호 학생."""
    ms = insights.class_members(con, cur["year"], cur["grade"], cur["class"])
    i = next((k for k, m in enumerate(ms) if m["uid"] == uid), None)
    if i is None:
        return None, None
    return (ms[i - 1] if i else None), (ms[i + 1] if i + 1 < len(ms) else None)


def adm_parts(con, uid, ov):
    adm, sems = admissions.build(ov), naesin_view.student_naesin(con, uid)
    p, k, al = pnu.build(sems), univ2028.build(sems), alumni.build(con, adm["eq"])
    return adm, p, k, al, visuals.univ_rows(adm, k, p, al)


def view_find(con, user, q):
    """이름이나 학번으로 학생 찾기(볼 수 있는 학생만)."""
    q = store.norm_name(q)[:30]
    out = {}
    if q:
        for u, nm, y, g, c, n, hb in con.execute("SELECT uid, name, school_year, grade, class, number, hakbun FROM enrollments ORDER BY school_year DESC, grade, class, number"):
            if u not in out and (q in store.norm_name(nm) or q == hb) and accounts.can_view_student(con, user, u):
                out[u] = (nm, y, g, c, n)
                if len(out) >= 60:
                    break
    items = "".join(f"<a href='/student?uid={quote(u)}'><b>{E(nm)}</b><span>{y}학년도 {g}학년 {c}반 {n}번</span></a>" for u, (nm, y, g, c, n) in out.items())
    return page("학생 찾기", f"<h1>학생 찾기</h1><p class='sub'>'{E(q)}' · {len(out)}명</p>"
                + (f"<div class='classlist'>{items}</div>" if items else "<div class='notice'>찾는 학생이 없습니다. 이름 일부나 학번을 적어 보세요. 맡은 학년의 학생만 나옵니다.</div>"),
                crumb="<a href='/classes'>반 고르기</a> › 학생 찾기", user=user)


@one_at_a_time
def brief_paper(con, uid, user, pf, bare=False):
    ex = insights.student_exams(con, uid)
    dg = diagnosis.diagnose(con, uid, ex)
    fs = insights.facts(ex, dg["facts"], dg["easy_loss_areas"])
    ov = overview.build(con, uid, ex)
    parts = adm_parts(con, uid, ov)
    rows, cards = parts[-1], goals.build(goals.load(con, uid), parts[0], parts[-1], ov["mocks"])
    see = accounts.can_see_counsels(con, user, uid)
    cs = records.counsels(con, uid) if see else None
    sv = survey.load(con, uid).get(pf["enrollments"][-1]["year"]) if see else None
    return brief.render(pf, ov, fs, dg, cs, rows, records.targets(con, uid), cards,
                        survey.hints(sv["a"], ov["mocks"]) if sv else (), bare=bare)


def view_brief(con, uid, user):
    pf = insights.profile(con, uid)
    if not pf or not accounts.can_view_student(con, user, uid):
        return None
    return page(f"상담 한 장 · {pf['name']}", brief_paper(con, uid, user, pf),
                crumb=f"<a href='/classes'>반 고르기</a> › <a href='/student?uid={quote(uid)}'>{E(pf['name'])}</a> › 상담 한 장", user=user)


@one_at_a_time
def view_brief_all(con, user, y, g, c):
    """반 전체 인쇄: 볼 수 있는 학생의 상담 한 장을 번호순으로 잇는다."""
    if not accounts.can_view_class(user, y, g, c):
        return None, []
    ms = [m for m in insights.class_members(con, y, g, c) if accounts.can_view_student(con, user, m["uid"])]
    if not ms:
        return None, []
    papers = [brief_paper(con, m["uid"], user, insights.profile(con, m["uid"]), bare=True) for m in ms]
    see = any(accounts.can_see_counsels(con, user, m["uid"]) for m in ms)
    base = f"y={y}&g={g}&c={c}"
    return page(f"{g}학년 {c}반 상담 한 장 모음", brief.render_all(f"{g}학년 {c}반 상담 한 장 모음", papers, see),
                crumb=f"<a href='/classes'>반 고르기</a> › <a href='/class?{base}'>{y}학년도 {g}학년 {c}반</a> › 반 전체 인쇄", user=user), [m["uid"] for m in ms]


@one_at_a_time
def view_student(con, uid, user, msg=None, term=None, edit_id=None, draft=None, as_role=None, saved=None, rq=None):
    pf = insights.profile(con, uid)
    if not pf or not accounts.can_view_student(con, user, uid):
        return None
    ex = insights.student_exams(con, uid)
    all_ex = insights.exams(con)
    # 이 학생이 다닌 학년의 시험만 x축에 둔다(결시도 빈칸으로 보이게)
    years = {(e["year"], e["grade"]) for e in pf["enrollments"]}
    axis = [e for e in all_ex if (e["year"], e["grade"]) in years]
    got = {e["exam_id"]: e for e in ex}
    labels = [f"{e['month']}월" for e in axis]
    groups = {}
    for i, e in enumerate(axis):
        k = f"고{e['grade']}"
        groups[k] = (groups.get(k, (i, i))[0], i)
    med = insights.peer_medians(con)
    charts = ""
    for a in insights.AREAS:
        vals = [got[e["exam_id"]]["areas"].get(a, {}).get("grade") if e["exam_id"] in got else None for e in axis]
        if all(v is None for v in vals) and not any(e["exam_id"] not in got for e in axis):
            continue
        meds = [med.get((e["exam_id"], a)) for e in axis]
        sub = "절대평가 (원점수 기준)" if a in insights.ABS_CUTS else "상대평가 (표준점수 기준)"
        names = {got[e["exam_id"]]["areas"].get(a, {}).get("subject_name") for e in axis if e["exam_id"] in got} - {None}
        title = a + (f" · {', '.join(sorted(names))}" if names else "")
        charts += grade_chart(title, labels, groups, vals, meds, sub)
    # 점수 표
    head = "".join(f"<th>{E(e['label'])}</th>" for e in axis)
    trs = ""
    for a in insights.AREAS:
        tds = ""
        for e in axis:
            s = got.get(e["exam_id"], {}).get("areas", {}).get(a) if e["exam_id"] in got else None
            if not s:
                tds += "<td class='na'>결시</td>" if e["exam_id"] not in got else "<td class='na'>—</td>"
                continue
            detail = ((f"{s['raw']:g}점" if s.get("raw") is not None else "") if a in insights.ABS_CUTS
                      else (f"백분위 {s['percentile']:g}" if s.get("percentile") is not None else ""))
            tds += f"<td><b>{s['grade']}</b><br><span class='na' style='font-size:11px'>{detail}</span></td>"
        trs += f"<tr><td class='l'>{a}</td>{tds}</tr>"
    dg = diagnosis.diagnose(con, uid, ex)
    fs = insights.facts(ex, dg["facts"], dg["easy_loss_areas"])
    tone_label = {"down": "살펴볼 것", "up": "잘한 점", "info": "참고"}
    items = [f"<li class='{f['tone']}'><b>{tone_label[f['tone']]}</b>{E(f['text'])}</li>" for f in fs]
    flist = "".join(items[:SHOW_FACTS]) or "<li class='info'>최근 시험에서 특별히 눈에 띄는 점이 없습니다.</li>"
    if len(items) > SHOW_FACTS:
        flist += (f"</ul><details><summary class='sub' style='cursor:pointer;margin-top:8px'>더 보기 ({len(items) - SHOW_FACTS}개)</summary>"
                  f"<ul class='facts'>{''.join(items[SHOW_FACTS:])}")
    qlist = "".join(f"<li class='info'>{E(q['text'])}" + ("<br>" + "<br>".join("· " + E(x) for x in q["lines"]) if q.get("lines") else "")
                    + "</li>" for q in dg["questions"]) \
        or "<li class='info'>특별히 확인할 점이 없습니다. 학생이 스스로 느끼는 어려움을 먼저 물어보세요.</li>"
    diag_html = "".join(diag_card(s) for s in dg["subjects"])
    ov = overview.build(con, uid, ex)
    cur = pf["enrollments"][-1]
    pv, nx = neighbors(con, uid, cur)
    pn = (f"<a class='btn' href='/student?uid={quote(pv['uid'])}' title='{E(pv['name'])}'>← {pv['number']}번</a>" if pv else "") + (
        f"<a class='btn' href='/student?uid={quote(nx['uid'])}' title='{E(nx['name'])}'>{nx['number']}번 →</a>" if nx else "")
    adm, pr, kyo, al, urows = adm_parts(con, uid, ov)
    tg = records.targets(con, uid) or {"univs": [], "memo": ""}
    form = ({"tok": f"<input type='hidden' name='token' value='{E(user['csrf'])}'><input type='hidden' name='uid' value='{E(uid)}'>", "memo": tg["memo"]}
            if accounts.can_write_counsels(con, user, uid) else None)
    utable = visuals.univ_table(urows, tg["univs"], bool(al.get("total")), form)
    can_write = accounts.can_write_counsels(con, user, uid)
    gcards = goals.html_(goals.build(goals.load(con, uid), adm, urows, ov["mocks"]), uid, user["csrf"] if can_write else None, saved)
    surv, sv_ans, ap_tab = [], None, []
    if accounts.can_see_counsels(con, user, uid):
        sv_ans = next((v["a"] for v in survey.load(con, uid).values()), None)
        ap_msg = {"a1": "지원을 더했습니다.", "a2": "결과를 저장했습니다.", "a0": "바뀐 내용이 없어 저장하지 않았습니다.", "a3": "지원을 지웠습니다. 아래 '지운 지원'에서 되살릴 수 있습니다.", "a4": "지원을 되살렸습니다."}.get(saved)
        ap_tab = [("applied", "지원 · 결과", applied.tab_html(con, uid, applied.entry_year(cur["year"], cur["grade"]), user["csrf"] if can_write else None, ap_msg, [n for n, _, _ in guide119.univs()] + ["육군사관학교", "해군사관학교", "공군사관학교"]))]
        surv = [("survey", "학생 조사", survey.tab_html(survey.load(con, uid), uid, cur, ov["mocks"], user["csrf"] if can_write else None,
                                                    {"s1": "학생 조사를 저장했습니다.", "s0": "바뀐 내용이 없어 저장하지 않았습니다."}.get(saved)))]
    course = courses.html_(courses.build(con, naesin_view.student_naesin(con, uid), cur["grade"], goals.load(con, uid), sv_ans, rq), uid, uploads.can_upload(user))
    hist = " → ".join(f"{e['year']} {e['hakbun']}" for e in pf["enrollments"])
    body = (f"<div style='display:flex;justify-content:space-between;align-items:flex-end;gap:12px;flex-wrap:wrap'><h1>{E(pf['name'])}</h1>"
            f"<div class='pn'>{pn}<a class='btn' href='/brief?uid={quote(uid)}'>상담 한 장</a><a class='btn' href='/letter?uid={quote(uid)}'>가정 통신문</a></div></div><p class='sub'>{cur['year']}학년도 {cur['grade']}학년 {cur['class']}반 {cur['number']}번 · "
            f"고유번호 {E(pf['uid'])} · 학번 이력 {E(hist)}</p>"
            f"<div id='hero'>{overview_html.verdict(ov)}{overview_html.kpis(ov)}{overview_html.top3(fs)}</div>{overview_html.mini(ov)}"
            + tabs_html([
                ("sum", "성적 한눈에", overview_html.body(ov)),
                ("prep", "상담 준비",
                 "<h3>눈에 띄는 점</h3><p class='sub'>자료로 확인되는 사실만 적었습니다. 원인은 자료로 알 수 없습니다.</p>"
                 f"<div class='card'><ul class='facts'>{flist}</ul></div>"
                 "<h3 style='margin-top:20px'>상담 때 확인할 것</h3><p class='sub'>자료만으로는 실수인지 개념 부족인지 단정할 수 없어, 학생과 함께 확인하는 방법을 적었습니다.</p>"
                 f"<div class='card'><ul class='facts'>{qlist}</ul></div>"
                 + (f"<h3 style='margin-top:20px'>목표 잡기</h3><div class='two'>{visuals.goal(ov)}{visuals.leverage(ov)}</div>" if visuals.goal(ov) else "")),
                ("adm", "진학 참고", {"1": "<div class='notice'>관심 대학을 저장했습니다.</div>", "0": "<div class='notice'>바뀐 내용이 없어 저장하지 않았습니다.</div>"}.get(saved, "")
                 + gcards + overview_html.admissions_html(adm, pr, kyo, al, utable, (tg["univs"] or [None])[0])),
                ("course", "교과 이수", course),
                ("diag", "과목별 진단",
                 "<p class='sub'><b>난이도별 정답률</b>: 통지표의 문항 정답률 구간(A 쉬움 … E 어려움)별로, 이 학생(●)과 <b>같은 점수대 학생들</b>(회색 눈금)을 비교합니다. "
                 "쉬운 문항을 더 놓치면 실수 가능성, 어려운 문항에서 더 막히면 심화·응용 가능성입니다. "
                 "<b>세부영역</b>: 최근 3회 전국 평균과 비교(주황 = 배점의 15% 이상 낮음, 초록 = 15% 이상 높음).</p>"
                 f"<div class='grid'>{diag_html or '<div class=placeholder>문항 자료 없음</div>'}</div>"),
                ("mock", "모의고사",
                 "<p class='sub'>위쪽이 1등급입니다. 점 위의 숫자가 이 학생의 등급입니다. 영어·한국사는 절대평가, 나머지는 상대평가입니다.</p>"
                 "<div class='legend' style='margin-bottom:10px'><span><i style='color:var(--s1)'></i>이 학생</span><span><i style='color:var(--muted);border-top-style:dashed'></i>같은 학년 가운데 학생</span></div>"
                 f"<div class='grid'>{charts}</div>"
                 f"<div class='tablewrap' style='margin-top:12px'><table><tr><th class='l'>영역</th>{head}</tr>{trs}</table></div>"),
                ("naesin", "내신 상세", naesin_html(con, uid, ex)),
            ] + surv + ap_tab + [
                ("records", "의견 · 상담", records_html(con, user, pf, fs, term, msg, edit_id, draft, as_role)),
            ], open_="records" if (msg or edit_id or draft or term or as_role) else "sum"))
    if user["is_admin"]:
        body += f"<p class='sub' style='margin-top:24px'><a href='/admin/audit?uid={quote(uid)}'>이 학생 카드를 누가 열었는지 보기</a></p>"
    cls_link = (f"<a href='/class?y={cur['year']}&g={cur['grade']}&c={cur['class']}'>{cur['grade']}학년 {cur['class']}반</a>"
                if accounts.can_view_class(user, cur["year"], cur["grade"], cur["class"]) else f"{cur['grade']}학년 {cur['class']}반")
    crumb = f"<a href='/classes'>반 고르기</a> › {cls_link} › {E(pf['name'])}"
    return page(pf["name"], body, crumb, user=user)


# ---------- 관리자 화면 ----------

def _admin_tabs(cur):
    tabs = [("/admin", "선생님 계정"), ("/admin/roster", "명부 확인"), ("/admin/audit", "열람 기록")]
    return "<p class='sub' style='margin:8px 0 16px'>" + " · ".join(
        f"<b>{t}</b>" if p == cur else f"<a href='{p}'>{t}</a>" for p, t in tabs) + "</p>"


def _job_text(a):
    return (f"{a['year']} {a['kind']} {a['grade']}학년" + (f" {a['class']}반" if a["class"] else "")
            + (f" {a['subject']}" if a["subject"] else ""))


def _pw_table(created):
    if not created:
        return ""
    rows = "".join(f"<tr><td class='l'>{E(c['아이디'])}</td><td class='l'>{E(c['이름'])}</td><td><code>{E(c['임시비밀번호'])}</code></td></tr>"
                   for c in created)
    return ("<div class='notice'><b>임시 비밀번호</b> · 이 화면을 벗어나면 다시 볼 수 없습니다. 선생님마다 따로 전해 주세요. "
            "첫 로그인 때 새 비밀번호로 바꾸게 됩니다.</div>"
            f"<div class='tablewrap' style='margin-bottom:16px'><table><tr><th class='l'>아이디</th><th class='l'>이름</th><th>임시 비밀번호</th></tr>{rows}</table></div>")


def scope_card(con, tok):
    cur = accounts.get_scope(con)
    opts = "".join(
        f"<label style='display:block;margin:4px 0'><input type='radio' name='scope' value='{k}'{' checked' if k == cur else ''}> <b>{v}</b> · {d}</label>"
        for k, v, d in (("grade", "학년별", "선생님은 맡은 학년(담임·교과·학년부장)의 학생만 봅니다. 지난해 맡았던 학년의 학생도 계속 봅니다."),
                        ("all", "전교생", "모든 선생님이 전교생을 봅니다.")))
    return (f"<div class='card' style='margin-top:12px'><b>학생 보기 범위</b> <span class='na'>· 지금: {accounts.SCOPES[cur]}</span>"
            f"<form method='post' action='/admin/scope' style='margin-top:6px'>{tok}{opts}"
            "<p class='sub' style='margin:4px 0 8px'>관리자는 늘 전교생을 봅니다. 상담 기록은 범위와 상관없이 지금 담임·학년부장·관리자만 봅니다. "
            "새 학년도가 되면 선생님마다 그해 맡은 일을 더해야 새 학생이 보입니다.</p>"
            "<button class='btn soft' type='submit'>바꾸기</button></form></div>")


def school_card(con, tok):
    sc = accounts.get_school(con)
    return ("<div class='card' style='margin-top:12px'><b>첫 화면의 학교 이름</b> <span class='na'>· 로그인 전에도 보입니다</span>"
            f"<form method='post' action='/admin/school' style='margin-top:6px'>{tok}"
            f"<div style='display:flex;gap:10px;flex-wrap:wrap'><label style='flex:1 1 180px'>학교 이름<input type='text' name='name' maxlength='30' value='{E(sc['name'])}' placeholder='예: ○○고등학교'></label>"
            f"<label style='flex:2 1 280px'>한 줄 소개<input type='text' name='line' maxlength='80' value='{E(sc['line'])}' placeholder='비우면 기본 문구가 나옵니다'></label></div>"
            "<button class='btn soft' type='submit' style='margin-top:8px'>저장</button></form></div>")


def view_admin(con, user, msg="", created=None, problems=None, pasted=""):
    tok = f"<input type='hidden' name='token' value='{E(user['csrf'])}'>"
    cy = records.current_term()[0]
    out = ""
    for u in accounts.users(con):
        jobs = "".join(
            f"<li>{E(_job_text(a))} <form method='post' action='/admin/unassign' style='display:inline' class='confirm' data-msg='{E(u['name'])} 선생님의 맡은 일에서 {E(_job_text(a))}을(를) 뺄까요?'>{tok}"
            f"<input type='hidden' name='id' value='{a['id']}'><button class='linkbtn' type='submit' title='이 맡은 일 빼기'>빼기</button></form></li>"
            for a in u["assignments"]) or "<li class='na'>맡은 일 없음</li>"
        add_job = (f"<details><summary class='sub' style='cursor:pointer;margin:4px 0'>맡은 일 더하기</summary>"
                   f"<form method='post' action='/admin/assign' class='formgrid' style='margin-top:6px'>{tok}"
                   f"<input type='hidden' name='user_id' value='{u['id']}'>"
                   f"<label>학년도<input type='text' name='year' value='{cy}' inputmode='numeric'></label>"
                   f"<label>구분<select name='kind'>{_opt(accounts.KINDS, '담임')}</select></label>"
                   f"<label>학년<input type='text' name='grade' inputmode='numeric' required></label>"
                   f"<label>반(교과는 1,2,3)<input type='text' name='class'></label>"
                   f"<label>과목(교과만)<input type='text' name='subject'></label>"
                   f"<label>&nbsp;<button class='btn' type='submit'>더하기</button></label></form></details>")

        def act(path, label, extra="", ask="", danger=False):
            cf = f" class='confirm' data-msg='{E(ask)}'" if ask else ""
            return (f"<form method='post' action='{path}' style='display:inline'{cf}>{tok}<input type='hidden' name='user_id' value='{u['id']}'>"
                    f"{extra}<button class='linkbtn{' danger' if danger else ''}' type='submit'>{label}</button></form> ")
        acts = (act("/admin/reset", "임시 비밀번호", ask=f"{u['name']} 선생님의 비밀번호를 새 임시 비밀번호로 바꿀까요? 지금 비밀번호는 쓸 수 없게 되고 바로 로그아웃됩니다.")
                + act("/admin/active", "풀기" if not u["active"] else "막기", f"<input type='hidden' name='on' value='{0 if u['active'] else 1}'>",
                      "" if not u["active"] else f"{u['name']} 선생님 계정을 막을까요? 바로 로그아웃됩니다.", danger=bool(u["active"]))
                + act("/admin/admin", "관리자 해제" if u["is_admin"] else "관리자로", f"<input type='hidden' name='on' value='{0 if u['is_admin'] else 1}'>",
                      f"{u['name']} 선생님을 " + ("관리자에서 해제할까요?" if u["is_admin"] else "관리자로 지정할까요? 계정 관리와 상담 기록 열람 권한이 생깁니다."),
                      danger=bool(u["is_admin"]))
                + f" <a href='/admin/audit?user_id={u['id']}' style='font-size:13px;padding-left:6px'>기록</a>")
        state = ("<span class='pill'>막힘</span> " if not u["active"] else "") + ("<b>관리자</b> " if u["is_admin"] else "") + \
                ("<span class='na'>첫 로그인 전</span>" if u["must_change"] else "")
        out += (f"<tr{' style=opacity:.55' if not u['active'] else ''}><td class='l'><b>{E(u['name'])}</b><br><span class='na'>{E(u['login'])}</span></td>"
                f"<td class='l' style='white-space:normal'><ul style='margin:0;padding-left:16px'>{jobs}</ul>{add_job}</td>"
                f"<td class='l'>{state}</td><td class='l' style='white-space:normal'>{acts}</td></tr>")
    prob = ""
    if problems:
        prob = "<div class='notice'><b>넣지 못한 줄</b><br>" + "<br>".join(E(p) for p in problems) + "</div>"
    body = (f"<h1>관리자</h1>{_admin_tabs('/admin')}" + (f"<div class='notice'>{E(msg)}</div>" if msg else "")
            + _pw_table(created) + prob
            + "<div class='grid'>"
            f"<div class='card'><b>선생님 한 명 더하기</b><form method='post' action='/admin/user/add'>{tok}"
            "<div class='formgrid'><label>아이디<input type='text' name='login' required autocomplete='off'></label>"
            "<label>이름<input type='text' name='name' required></label></div>"
            "<div style='margin-top:8px'><button class='btn' type='submit'>계정 만들기</button></div></form>"
            "<p class='sub' style='margin-top:8px'>임시 비밀번호가 화면에 한 번 나옵니다. 맡은 일은 아래 표에서 더합니다.</p></div>"
            f"<div class='card'><b>명단 붙여넣기</b><p class='sub' style='margin:4px 0'>엑셀에서 <code>아이디, 이름, 학년도, 구분, 학년, 반, 과목</code> "
            "칸을 머리말째 복사해 붙여 넣습니다. 한 줄에 맡은 일 하나. 이미 있는 아이디는 맡은 일만 더합니다.</p>"
            f"<form method='post' action='/admin/import'>{tok}<textarea name='text' rows='6' placeholder='아이디&#9;이름&#9;학년도&#9;구분&#9;학년&#9;반&#9;과목'>{E(pasted)}</textarea>"
            "<div style='margin-top:8px'><button class='btn' type='submit'>명단 넣기</button></div></form></div></div>"
            + scope_card(con, tok) + school_card(con, tok) +
            f"<div class='card' style='margin-top:12px'><b>프로그램 업데이트</b> <span class='na'>· 지금 버전 {E(updater.current_version()[:7] or '확인 전')}</span>"
            "<p class='sub' style='margin:4px 0 8px'>새 버전을 인터넷(GitHub)에서 받아 바꿉니다. 학생 자료는 보내지 않고, 성적 저장 파일은 그대로 둡니다. "
            "바꾼 뒤에는 성적 상담실 실행 창(검은 창)을 닫았다가 다시 켜야 적용됩니다.</p>"
            f"<form method='post' action='/admin/update' class='confirm' data-msg='새 버전을 받아 바꿀까요? 1분쯤 걸릴 수 있습니다.'>{tok}"
            "<button class='btn soft' type='submit'>새 버전 받기</button></form></div>"
            f"<h2>선생님 계정 <span class='na' style='font-size:14px'>{len(accounts.users(con))}명</span></h2>"
            "<p class='sub'>'막기'를 누르면 그 선생님은 바로 로그아웃되고 다시 들어올 수 없습니다(기록은 남습니다). "
            "새 학년도가 되면 맡은 일을 새로 더하고, 지난 맡은 일은 그대로 두어도 됩니다.</p>"
            f"<div class='tablewrap'><table style='min-width:640px'><tr><th class='l'>선생님</th><th class='l'>맡은 일</th><th class='l'>상태</th><th class='l'>관리</th></tr>{out}</table></div>"
            "<script>document.querySelectorAll('form.confirm').forEach(f => f.addEventListener('submit', e => "
            "{ if (!confirm(f.dataset.msg)) e.preventDefault(); }));</script>")
    return page("관리자", body, crumb="<a href='/classes'>반 고르기</a> › 관리자", user=user)


def view_roster(con, user, msg=""):
    """명부를 넣을 때 자동으로 잇지 못한 학생(전입생, 같은 이름, 이름이 바뀐 학생)을 화면에서 잇는다."""
    tok = f"<input type='hidden' name='token' value='{E(user['csrf'])}'>"
    rows = store.pending(con)
    body = f"<h1>관리자</h1>{_admin_tabs('/admin/roster')}" + (f"<div class='notice'>{E(msg)}</div>" if msg else "")
    body += ("<p class='sub'>새 학년 명부를 넣으면 작년 명부와 이름으로 학생을 잇습니다. 같은 이름이 여럿이거나, 작년 명부에 없는 학생"
             "(전입생 등)은 여기 남습니다. 작년 학생과 잇거나 새 학생으로 등록해 주세요. 잇기 전에는 그 학생의 지난 성적이 새 반에 보이지 않습니다.</p>")
    undo = ("<details class='card' style='margin-top:14px'><summary><b>잘못 이은 학생 떼기</b></summary><p class='sub' style='margin:8px 0'>다른 학생과 잘못 이었으면 여기서 떼어 "
            "확인 목록으로 돌려보냅니다. 그 학년도 성적을 넣기 전에만 할 수 있습니다.</p>"
            f"<form method='post' action='/admin/unlink' style='display:flex;gap:8px;flex-wrap:wrap;align-items:flex-end'>{tok}"
            "<label>학년도<input type='text' name='year' inputmode='numeric' required style='max-width:110px'></label>"
            "<label>올해 학번<input type='text' name='hakbun' required style='max-width:130px'></label><button class='btn soft' type='submit'>떼기</button></form></details>")
    if not rows:
        return page("명부 확인", body + "<div class='notice'>확인할 학생이 없습니다. 명부가 모두 이어졌습니다.</div>" + undo,
                    crumb="<a href='/classes'>반 고르기</a> › 관리자", user=user)
    trs = ""
    for r in rows:
        opts = "".join(f"<option value='{'move:' if c.get('now') else ''}{E(c['uid'])}'>{E(c['name'])} · {'올해' if c.get('now') else '올해 자리 비움' if c.get('gone') else '작년'} {E(c['hakbun'])}"
                       + (" (같은 이름)" if store.norm_name(c["name"]) == r["name"] else "") + "</option>" for c in r["cands"])
        hidden = f"{tok}<input type='hidden' name='year' value='{r['year']}'><input type='hidden' name='hakbun' value='{E(r['hakbun'])}'>"
        link = (f"<form method='post' action='/admin/link' style='display:flex;gap:6px;flex-wrap:wrap;align-items:center'>{hidden}"
                f"<select name='uid' style='max-width:260px'>{opts}</select><button class='btn' type='submit'>이 학생과 잇기</button></form>"
                if r["cands"] else "<span class='na'>이어 줄 작년 학생이 없습니다</span>")
        new = (f"<form method='post' action='/admin/link' class='confirm' data-msg='{E(r['name'])} 학생을 새 학생(전입생 등)으로 등록할까요?' "
               f"style='margin-top:6px'>{hidden}<input type='hidden' name='uid' value='new'>"
               f"<button class='linkbtn' type='submit'>새 학생(전입생)으로 등록</button></form>")
        if r["seat"] and store.norm_name(r["seat"]) != r["name"]:      # 그 번호에 다른 이름이 있다: 이름 고치기만 할 수 있다
            link = (f"<form method='post' action='/admin/link' class='confirm' data-msg='{E(r['seat'])} 학생의 이름을 {E(r['name'])}(으)로 고칠까요? 성적은 그대로 이어집니다.'>"
                    f"{hidden}<input type='hidden' name='uid' value='rename'><button class='btn' type='submit'>'{E(r['seat'])}' 이름 고치기</button></form>")
            new = "<p class='sub' style='margin:6px 0 0'>다른 학생이면 그 학년 전체 명부를 다시 올려 자리를 정리해 주세요.</p>"
        trs += (f"<tr><td class='l'><b>{r['year']}학년도 {r['grade']}학년 {r['class']}반 {r['number']}번</b><br>{E(r['name'])} "
                f"<span class='na'>{E(r['hakbun'])}</span></td><td class='l' style='white-space:normal'>{E(r['why'])}</td>"
                f"<td class='l' style='white-space:normal'>{link}{new}</td></tr>")
    body += (f"<div class='tablewrap'><table><tr><th class='l'>학생</th><th class='l'>이유</th><th class='l'>잇기</th></tr>{trs}</table></div>{undo}"
             "<script>document.querySelectorAll('form.confirm').forEach(f => f.addEventListener('submit', e => "
             "{ if (!confirm(f.dataset.msg)) e.preventDefault(); }));</script>")
    return page("명부 확인", body, crumb="<a href='/classes'>반 고르기</a> › 관리자", user=user)


def view_audit(con, user, q):
    us = accounts.users(con)
    sel_user = q.get("user_id", "")
    sel_act = q.get("action", "")
    uid = q.get("uid", "")
    rows = accounts.audit_rows(con, limit=500, uid=uid or None, user_id=int(sel_user) if sel_user else None, action=sel_act or None)
    trs = "".join(
        f"<tr><td>{E(r['at'].replace('T', ' '))}</td><td class='l'>{E(r['name'] or '-')}</td>"
        f"<td class='l'>{E(accounts.ACTION_NAME.get(r['action'], r['action']))}</td>"
        f"<td class='l'>{('<a href=/admin/audit?uid=' + quote(r['uid']) + '>' + E(r['student'] or r['uid']) + '</a>') if r['uid'] else ''}</td>"
        f"<td class='l na'>{E(r['detail'] or '')}</td></tr>" for r in rows)
    user_opts = "<option value=''>모든 선생님</option>" + "".join(
        f"<option value='{u['id']}'{' selected' if str(u['id']) == sel_user else ''}>{E(u['name'])} ({E(u['login'])})</option>" for u in us)
    act_opts = "<option value=''>모든 일</option>" + "".join(
        f"<option value='{k}'{' selected' if k == sel_act else ''}>{E(v)}</option>" for k, v in accounts.ACTION_NAME.items())
    who = ""
    if uid:
        pf = insights.profile(con, uid)
        who = f"<div class='notice'>학생 <b>{E(pf['name'] if pf else uid)}</b>의 기록만 보는 중 · <a href='/admin/audit'>모두 보기</a></div>"
    body = (f"<h1>관리자</h1>{_admin_tabs('/admin/audit')}{who}"
            "<form method='get' action='/admin/audit' class='formgrid' style='max-width:640px'>"
            + (f"<input type='hidden' name='uid' value='{E(uid)}'>" if uid else "")
            + f"<label>선생님<select name='user_id'>{user_opts}</select></label><label>한 일<select name='action'>{act_opts}</select></label>"
            "<label>&nbsp;<button class='btn' type='submit'>보기</button></label></form>"
            f"<p class='sub'>최근 {len(rows)}건(최대 500건). 학생 이름을 누르면 그 학생 카드를 누가 열었는지 봅니다.</p>"
            f"<div class='tablewrap'><table><tr><th>시각</th><th class='l'>선생님</th><th class='l'>한 일</th><th class='l'>학생</th><th class='l'>비고</th></tr>"
            f"{trs or '<tr><td colspan=5 class=na>기록 없음</td></tr>'}</table></div>")
    return page("열람 기록", body, crumb="<a href='/classes'>반 고르기</a> › <a href='/admin'>관리자</a> › 열람 기록", user=user)


def post_admin(con, user, path, form, sessions):
    """관리자 요청 처리. (화면 HTML, 상태코드) 또는 (None, 이동할 주소)를 돌려준다."""
    msg = ""
    try:
        if path == "/admin/user/add":
            pw = accounts.temp_password()
            accounts.add_user(con, form.get("login"), form.get("name"), pw)
            accounts.log(con, user["id"], "admin", detail=f"계정 만듦: {form.get('login')}")
            return view_admin(con, user, "계정을 만들었습니다.", created=[{"아이디": form.get("login"), "이름": form.get("name"), "임시비밀번호": pw}]), 200
        if path == "/admin/import":
            rep = accounts.import_teachers(con, accounts.parse_pasted(form.get("text", "")))
            accounts.log(con, user["id"], "admin", detail=f"명단 넣기: 새 계정 {len(rep['created'])}, 맡은 일 {rep['assigned']}")
            return view_admin(con, user, f"새 계정 {len(rep['created'])}개, 맡은 일 {rep['assigned']}건을 넣었습니다.",
                              created=rep["created"], problems=rep["problems"],
                              pasted=form.get("text", "") if rep["problems"] else ""), 200
        if path == "/admin/update":
            try:
                rep = updater.run(store.DEFAULT_DB.parent)
            except RuntimeError as e:
                return view_admin(con, user, f"업데이트하지 못했습니다: {e}"), 200
            if rep["status"] == "same":
                msg = f"이미 최신 버전입니다({rep['version'][:7]})."
            elif CLOUD:
                # 클라우드: 잠시 뒤 스스로 끝내면 서버 관리 프로그램(systemd)이 새 버전으로 다시 켠다
                import os
                threading.Timer(2.0, lambda: os._exit(0)).start()
                msg = f"새 버전({rep['version'][:7]})으로 바꿨습니다. 바뀐 파일 {len(rep['changed'])}개. 몇 초 뒤 저절로 다시 켜집니다(잠깐 접속이 끊깁니다)."
            else:
                msg = (f"새 버전({rep['version'][:7]})으로 바꿨습니다. 바뀐 파일 {len(rep['changed'])}개. "
                       "성적 상담실 실행 창(검은 창)을 닫았다가 다시 켜야 적용됩니다(그동안 다른 선생님은 잠깐 접속이 끊깁니다).")
            accounts.log(con, user["id"], "admin", detail=msg)
            return view_admin(con, user, msg), 200
        if path == "/admin/school":
            accounts.set_school(con, form.get("name", ""), form.get("line", ""))
            msg = "첫 화면의 학교 이름을 저장했습니다."
            accounts.log(con, user["id"], "admin", detail=msg)
            return None, "/admin?msg=" + quote(msg)
        if path == "/admin/scope":
            accounts.set_scope(con, form.get("scope", ""))
            msg = f"학생 보기 범위를 '{accounts.SCOPES[form['scope']]}'(으)로 바꿨습니다."
            accounts.log(con, user["id"], "admin", detail=msg)
            return None, "/admin?msg=" + quote(msg)
        if path == "/admin/link":
            year, hb, uid = int(form.get("year") or 0), form.get("hakbun", ""), form.get("uid") or "new"
            try:
                got = store.link(con, year, hb, uid)
            except ValueError as e:
                return view_roster(con, user, f"잇지 못했습니다: {e}"), 400
            name = con.execute("SELECT name FROM students WHERE uid=?", (got,)).fetchone()[0]
            msg = f"{year}학년도 {hb} {name} 학생을 " + {"new": "새 학생으로 등록했습니다.", "rename": "이름으로 고쳤습니다."}.get(uid, "저장된 학생과 이었습니다.")
            accounts.log(con, user["id"], "admin", detail=msg)
            return None, "/admin/roster?msg=" + quote(msg)
        if path == "/admin/unlink":
            try:
                name = store.unlink(con, int(form.get("year") or 0), (form.get("hakbun") or "").strip())
            except ValueError as e:
                return view_roster(con, user, f"떼지 못했습니다: {e if '가' <= str(e)[-1:] <= '힣' or ')' in str(e) else '학년도는 숫자로 적어 주세요'}"), 400
            msg = f"{form.get('year')}학년도 {form.get('hakbun')} {name} 학생을 떼었습니다. 아래에서 다시 이어 주세요."
            accounts.log(con, user["id"], "admin", detail=msg)
            return None, "/admin/roster?msg=" + quote(msg)
        target = accounts.get_user(con, int(form.get("user_id") or 0)) if form.get("user_id") else None
        if path == "/admin/unassign":
            got = accounts.unassign(con, form["id"])
            msg = f"맡은 일을 뺐습니다: {got}" if got else "이미 뺀 일입니다."
        elif not target:
            return None, "/admin?msg=" + quote("선생님을 찾지 못했습니다.")
        elif path == "/admin/reset":
            pw = accounts.temp_password()
            accounts.set_password(con, target["id"], pw, must_change=True)
            sessions.drop_user(target["id"])
            accounts.log(con, user["id"], "admin", detail=f"임시 비밀번호: {target['login']}")
            return view_admin(con, user, f"{target['name']} 선생님의 임시 비밀번호를 만들었습니다.",
                              created=[{"아이디": target["login"], "이름": target["name"], "임시비밀번호": pw}]), 200
        elif path == "/admin/active":
            on = form.get("on") == "1"
            if not on and target["id"] == user["id"]:
                raise ValueError("자기 계정은 막을 수 없습니다")
            accounts.set_active(con, target["id"], on)
            if not on:
                sessions.drop_user(target["id"])
            msg = f"{target['name']} 선생님 계정을 {'풀었' if on else '막았'}습니다."
        elif path == "/admin/admin":
            on = form.get("on") == "1"
            accounts.set_admin(con, target["id"], on)
            msg = f"{target['name']} 선생님을 관리자{'로 지정했' if on else '에서 해제했'}습니다."
        elif path == "/admin/assign":
            classes = [c for c in (form.get("class") or "").replace(" ", "").split(",") if c] or [None]
            try:       # 하나라도 틀리면 아무것도 넣지 않는다
                year, grade, classes = int(form.get("year") or 0), int(form.get("grade") or 0), [None if c is None else int(c) for c in classes]
            except ValueError:
                raise ValueError("학년도·학년·반은 숫자로 적어 주세요(반이 여럿이면 1,2,3)") from None
            for c in classes:
                accounts.assign(con, target["id"], year, form.get("kind"), grade, c, (form.get("subject") or "").strip() or None)
            what = accounts.job_text({"year": year, "grade": grade, "class": ",".join(str(c) for c in classes if c), "kind": form.get("kind"),
                                      "subject": (form.get("subject") or "").strip()})
            msg = f"{target['name']} 선생님에게 맡은 일을 더했습니다: {what}"
        else:
            return None, None
    except (ValueError, KeyError) as e:
        return view_admin(con, user, f"하지 못했습니다: {e if any('가' <= ch <= '힣' for ch in str(e)) else '빈 칸이나 잘못 적은 칸이 있습니다'}"), 400
    accounts.log(con, user["id"], "admin", detail=msg)
    return None, "/admin?msg=" + quote(msg)


# ---------- 가정 통신문 ----------

@one_at_a_time
def view_letter(con, uid, user):
    pf = insights.profile(con, uid)
    if not pf or not accounts.can_view_student(con, user, uid):
        return None
    ex = insights.student_exams(con, uid)
    dg = diagnosis.diagnose(con, uid, ex)
    fs = insights.facts(ex, dg["facts"], dg["easy_loss_areas"])
    body = family_letter.render(con, pf, overview.build(con, uid, ex), fs, dg, user)
    return page(f"가정 통신문 · {pf['name']}", body,
                crumb=f"<a href='/classes'>반 고르기</a> › <a href='/student?uid={quote(uid)}'>{E(pf['name'])}</a> › 가정 통신문", user=user)


# ---------- 대학 자료 ----------

def view_univ(con, user, q):
    return page("대학 자료", "<h1>대학 자료</h1><p class='sub'>전국 대학의 2028학년도 전형 자료입니다. 학생 자료는 없습니다.</p>" + guide119.view(con, q),
                crumb="<a href='/classes'>반 고르기</a> › 대학 자료", user=user)


# ---------- 자료 올리기 ----------

def upload_slots(con):
    """한 번 올려 두는 참고 자료가 들어 있는지. 무엇을 올려야 하는지 잊지 않게 자리부터 보여 준다."""
    def last(word):
        r = con.execute("SELECT at FROM audit WHERE action='upload' AND detail LIKE ? ORDER BY id DESC LIMIT 1", (word + "%",)).fetchone()
        return r[0][:10] if r else None
    recs = courses.load(con)
    al = alumni.load(con)
    g9 = guide119.stat(con)
    slots = [("학과별 권장과목", "구글 시트 '학생부 분석기 지식베이스' → 파일 → 다운로드 → Microsoft Excel(.xlsx)", "학생 카드 '교과 이수' 탭",
              f"대학 {len({r['univ'] for r in recs})}곳 · 모집단위 {len(recs)}줄" if recs else None, last("학과별 권장과목")),
             ("선배 대입 기록", "구글 시트 '우리학교 대입 univ_master' → 파일 → 다운로드 → Microsoft Excel(.xlsx)", "학생 카드 '진학 참고' 탭",
              f"지원 {len(al)}건" if al else None, last("선배 대입 기록")),
             ("2028 대입정보 119", "대입정보 119를 대학별 목록으로 정리한 묶음 파일(.zip)을 풀지 않고 그대로", "위쪽 '대학 자료', 학생 카드 '진학 참고' 탭",
              f"대학 {g9['univs']}곳 · 표 {g9['rows']}줄" if g9["rows"] else None, last("대입정보 119"))]
    rows = ""
    for name, how, where, have, at in slots:
        state = (f"<span class='slot on'>✓ 들어 있음</span><div class='na' style='font-size:12.5px;margin-top:3px'>{E(have)}" + (f" · {at} 올림" if at else "") + "</div>"
                 if have else "<span class='slot off'>아직 안 올림</span>")
        rows += f"<tr><td class='l'><b>{name}</b><div class='na' style='font-size:12.5px'>쓰이는 곳: {where}</div></td><td class='l' style='font-size:13px'>{how}</td><td class='l'>{state}</td></tr>"
    return ("<h2 style='margin-top:18px'>한 번 올려 두는 참고 자료 <span class='na' style='font-size:14px'>관리자</span></h2>"
            "<p class='sub'>성적 파일과 같은 자리(위 상자)에 끌어다 놓으면 됩니다. 시트가 바뀌면 다시 올리세요. 올릴 때마다 통째로 바뀝니다. 학생 이름은 저장하지 않습니다.</p>"
            f"<div class='tablewrap'><table><tr><th class='l'>자료</th><th class='l'>받는 방법</th><th class='l'>지금</th></tr>{rows}</table></div>")


def view_upload(user, results=None, con=None):
    tok = f"<input type='hidden' name='token' value='{E(user['csrf'])}'>"
    res = ""
    for r in results or []:
        tone = "up" if r["ok"] and not r["held"] else ("info" if r["ok"] else "down")
        lines = "".join(f"<li class='down'>{E(p)}</li>" for p in r["problems"])
        held = [f"<li class='info'>저장하지 않음 · {E(h)}</li>" for h in r["held"][:300]]
        if len(r["held"]) > 300:
            held.append(f"<li class='info'>… 외 {len(r['held']) - 300}건</li>")
        lines += "".join(held[:3])
        if len(held) > 3:        # 긴 목록은 접어 둔다(올리기 상자가 아래로 밀리지 않게)
            lines += (f"<li class='fold'><details><summary>저장하지 않은 나머지 {len(r['held']) - 3}건 보기</summary>"
                      f"<ul class='facts' style='margin-top:6px'>{''.join(held[3:])}</ul></details></li>")
        lines += "".join(f"<li class='info'>참고 · {E(h)}</li>" for h in (r.get("notes") or [])[:30])
        res += (f"<div class='card' style='margin-top:10px'><ul class='facts'><li class='{tone}'><b>{'✓' if r['ok'] else '✕'} {E(r['title'] or r['name'])}</b>"
                f"<span class='na'> · {E(r['name'])}</span><br>{E(r['summary'])}</li>{lines}</ul></div>")
    want_roster = bool(user["is_admin"]) and any("명부" in h and "없음" in h for r in results or [] for h in r["held"] + r["problems"])
    roster_on = bool(getattr(results, "roster_on", False))
    if want_roster and roster_on:
        res = ("<div class='notice'><b>'명부에 없는 학생도 넣기'를 켜고 올렸지만, 명부에 넣지 못한 학생이 있습니다.</b> "
               "아래 '명부 확인 필요' 줄에 까닭이 있으면 관리자 화면의 '명부'에서 확인해 주세요. 까닭이 없는 줄은 파일에 지금 학번이 없는 학생(전출 등)입니다. "
               "같은 파일을 다시 올려도 달라지지 않습니다.</div>") + res
    elif want_roster:
        res = ("<div class='notice'><b>명부에 없는 학생이 있어 그 학생의 성적은 저장하지 않았습니다.</b> 이번에는 '명부에 없는 학생도 넣기'가 <b>꺼진 채로</b> 올라왔습니다. "
               "성적은 그 학년도 명부의 반·번호로 학생을 찾는데, 그 자리에 학생이 없었습니다(그해 명부를 아직 넣지 않았거나 일부만 넣은 경우). "
               "<a href='#upform'>아래 올리기 상자</a>에 '명부에 없는 학생도 넣기'를 켜 두었습니다. 이 화면에서 바로 같은 파일을 다시 골라 올리면 "
               "파일의 반·번호·이름으로 명부를 채우고 저장합니다. 화면을 새로 고치면 표시가 풀리니 다시 켜 주세요.</div>") + res
    if results:
        res = ("<h2>올린 결과</h2><p class='sub'>검산이 맞지 않거나 명부에 없는 학생은 저장하지 않고 이유를 보여 줍니다. "
               "명부를 고친 뒤 같은 파일을 다시 올리면 됩니다(이미 저장된 학생은 그대로 둡니다).</p>" + res)
    admin_roster = ("<label style='margin-top:10px'>명부를 올릴 때: 학년도 <span class='na'>(CSV는 꼭, 학년이력 PDF는 비워 두면 출력일로 정함)</span> <input type='text' name='year' inputmode='numeric' "
                    "placeholder='예: 2026' style='max-width:140px'></label>") if user["is_admin"] else ""
    body = (f"<h1>자료 올리기</h1><p class='sub'>시험이 끝나면 파일을 여기에 끌어다 놓으세요. 학생마다 자동으로 나뉘어 저장되고, 학생 카드에 바로 나옵니다.</p>"
            f"{res}"
            "<div class='grid' style='margin-top:16px'>"
            f"<form method='post' action='/upload' enctype='multipart/form-data' class='card' id='upform'>{tok}"
            "<label for='files' id='drop' style='display:block;border:2px dashed var(--line);border-radius:14px;padding:34px 16px;text-align:center;cursor:pointer;margin:0'>"
            "<b style='font-size:17px;color:var(--ink)'>여기로 파일을 끌어다 놓거나 눌러서 고르기</b><br>"
            "<span class='sub'>여러 개를 한꺼번에 올릴 수 있습니다</span><br>"
            "<span class='btn' style='display:inline-block;margin-top:10px;background:var(--surface);color:var(--ink);border:1px solid var(--line)'>파일 고르기</span>"
            "<div id='picked' class='sub' style='margin-top:8px;font-weight:600'>아직 고른 파일이 없습니다</div></label>"
            "<input type='file' id='files' name='files' multiple accept='.pdf,.xlsx,.xlsm,.csv,.zip' style='position:absolute;left:-9999px'>"
            + ("<label style='display:flex;gap:10px;align-items:flex-start;margin-top:12px;padding:10px 12px;border:1px solid var(--line);border-radius:10px'>"
               "<input type='checkbox' name='make_roster' value='1' style='width:auto;margin-top:3px'"
               + (" checked" if want_roster else "") + ">"
               "<span><b>명부에 없는 학생도 넣기</b> <span class='na'>(관리자만)</span><br>"
               "<span class='sub'>학생부·모의고사 성적 시트·리로스쿨 엑셀에 있는 반·번호·이름으로 명부를 만들고 성적을 저장합니다. "
               "학생부는 1학년 학번과 2학년 학번을 같은 학생으로 잇습니다. 명부를 아직 넣지 않았을 때 켜세요.</span></span></label>"
               if user["is_admin"] else "")
            + 
            "<label style='margin-top:10px'>모의고사 성적 시트의 시험 연월 <span class='na'>(파일 이름에 '2026'과 '6월'이 없을 때만)</span> "
            "<input type='text' name='exam_ym' placeholder='예: 2026-06' style='max-width:140px'></label>"
            f"{admin_roster}"
            + ("<label style='display:flex;gap:8px;align-items:center;margin-top:10px'><input type='checkbox' name='replace' value='1' style='width:auto'> "
               "이미 저장된 같은 시험 성적을 새 파일 내용으로 바꾸기 <span class='na'>(성적이 정정되었을 때만 · 관리자만)</span></label>"
               if user["is_admin"] else "<p class='sub' style='margin-top:10px'>이미 저장된 성적을 고쳐야 하면 관리자에게 새 파일로 바꿔 달라고 하세요.</p>")
            + 
            "<div style='margin-top:12px'><button class='btn' type='submit' id='go'>올리기</button></div></form>"
            "<div class='card'><b>무엇을 올리나요?</b><ul class='facts' style='margin-top:8px'>"
            "<li class='info'><b>모의고사</b> 학교로 온 <b>개인별 성적통지표 PDF</b>(반별 파일 그대로). 문항별 정오와 세부영역까지 읽습니다.</li>"
            "<li class='info'><b>학생부</b> 나이스 <b>학교생활기록부 PDF</b>(반 전체를 한 파일로 출력해도 됩니다). <b>교과학습발달상황의 성적 표만</b> 읽고, "
            "인적사항·세부능력 및 특기사항·행동특성 같은 글은 읽지도 저장하지도 않습니다. 학기 성적은 일람표 계산값보다 학생부 값을 먼저 씁니다.</li>"
            "<li class='info'><b>내신</b> 나이스 <b>전과목 성적 일람표 엑셀</b>(지필 회차별 또는 학기말). 석차등급을 학년 수강자 안에서 계산하므로 <b>학년 전체</b> 파일을 올려 주세요.</li>"
            "<li class='info'><b>모의고사 성적 시트</b> OMR로 만든 학교 성적 시트(시트 이름 '1학년 data'·'2학년 data'·'3학년_data'). 학년 시트마다 따로 저장합니다. 원점수·표준점수·백분위·등급만 있고 문항 정오는 없습니다.</li>"
            "<li class='info'><b>리로스쿨 성적 모음 엑셀</b> 시험마다 시트가 하나씩 있는 파일. 모의고사와 내신을 한꺼번에 읽습니다. "
            "새 시험이 더해지면 파일을 통째로 다시 올리세요. 이미 있는 성적은 그대로 두고 새 시험만 저장합니다. 학번과 현재학번이 있어 명부도 함께 만들 수 있습니다(관리자).</li>"
            "<li class='info'><b>구글 시트</b> '파일 → 다운로드 → Microsoft Excel(.xlsx)'로 받은 파일을 올리면 됩니다.</li>"
            + ("<li class='info'><b>명부</b> 나이스 <b>'학교생활기록부 학년이력' PDF</b>(반마다 한 파일, 여러 개 한꺼번에). 지난 학년 반·번호가 있어 학생이 정확히 이어집니다. 담임 이름은 저장하지 않습니다. 학번·이름 CSV도 됩니다(관리자).</li>"
               "<li class='info'><b>선배 대입 기록</b> 학교 '대입 univ_master' 구글 시트를 엑셀(.xlsx)로 받아 올립니다(관리자). "
               "'통합_master' 탭을 읽고 이름·반·번호는 저장하지 않습니다. 올릴 때마다 통째로 바뀝니다.</li>"
               "<li class='info'><b>학과별 권장과목</b> '학생부 분석기 지식베이스' 구글 시트를 엑셀(.xlsx)로 받아 올립니다(관리자). "
               "'학과별권장과목' 탭을 읽습니다. 이 화면 아래 표에서 들어 있는지 볼 수 있습니다.</li>"
               "<li class='info'><b>2028 대입정보 119</b> 대학별 전체 목록 묶음 파일(.zip)을 풀지 않고 올립니다(관리자).</li>" if user["is_admin"] else "")
            + "</ul><p class='sub'>올린 파일 자체는 남기지 않고, 읽은 성적만 저장합니다. 누가 무엇을 올렸는지는 기록됩니다.</p></div></div>"
            + (upload_slots(con) if con is not None and user["is_admin"] else "") +
            ""
            "<script>(function(){const f=document.getElementById('files'),d=document.getElementById('drop'),p=document.getElementById('picked');"
            "const show=()=>{p.style.color='';d.style.borderColor='';p.textContent=f.files.length?'고른 파일: '+[...f.files].map(x=>x.name).join(', '):'아직 고른 파일이 없습니다';};f.addEventListener('change',show);"
            "['dragover','dragenter'].forEach(t=>d.addEventListener(t,e=>{e.preventDefault();d.style.borderColor='var(--navy)';}));"
            "d.addEventListener('dragleave',()=>d.style.borderColor='');"
            "d.addEventListener('drop',e=>{e.preventDefault();d.style.borderColor='';f.files=e.dataTransfer.files;show();});"
            "document.getElementById('upform').addEventListener('submit',e=>{if(!f.files.length){e.preventDefault();"
            "p.textContent='먼저 파일을 고르거나 끌어다 놓으세요. (결과 화면이 나온 뒤에는 파일을 다시 골라야 합니다)';p.style.color='var(--accent)';"
            "d.style.borderColor='var(--accent)';return;}const mb=[...f.files].reduce((a,x)=>a+x.size,0);if(mb>" + str(uploads.MAX_BYTES - 200_000) + "){e.preventDefault();"
            "p.textContent='고른 파일을 합친 크기가 " + str(uploads.MAX_BYTES // (1024 * 1024)) + "MB를 넘습니다. 몇 개씩 나눠 올려 주세요.';p.style.color='var(--accent)';return;}"
            "const b=document.getElementById('go');b.textContent='읽는 중… (PDF가 크면 1분쯤)';b.disabled=true;});})();</script>")
    return page("자료 올리기", body, crumb="<a href='/classes'>반 고르기</a> › 자료 올리기", user=user)


# ---------- 로그인 화면 ----------

DEMO_PW = "demo-pass-2026"
DEMO_USERS = [  # (아이디, 이름, 관리자, [(학년도, 구분, 학년, 반, 과목)])
    ("demo-admin", "연습 관리자", True, []),
    ("demo-hr21", "연습 2-1 담임", False, [(2026, "담임", 2, 1, None)]),
    ("demo-math", "연습 수학", False, [(2026, "교과", 2, 1, "수학"), (2026, "교과", 2, 2, "수학")]),
    ("demo-grade2", "연습 2학년부장", False, [(2026, "학년", 2, None, None)]),
    ("demo-hr11", "연습 작년 1-1 담임", False, [(2025, "담임", 1, 1, None)]),
]


def ensure_demo_users(con):
    if con.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
        return
    for login, name, admin, jobs in DEMO_USERS:
        i = accounts.add_user(con, login, name, DEMO_PW, is_admin=admin, must_change=False)
        for y, k, g, c, sj in jobs:
            accounts.assign(con, i, y, k, g, c, sj)
    accounts.set_school(con, "연습고등학교", "")


def view_login(msg="", demo=False, next_="", carry=None):
    """carry: 로그인이 끝난 사이에 저장하려던 글. 숨겨서 함께 보내고, 로그인하면 쓰던 화면에 다시 채운다."""
    hint = "".join(f"<input type='hidden' form='login' name='carry_{E(k)}' value='{E(v)}'>" for k, v in (carry or {}).items())
    if demo:
        hint += ("<div class='notice'><b>연습용 계정</b> (비밀번호는 모두 <code>" + DEMO_PW + "</code>)<br>"
                + "<br>".join(f"<code>{lg}</code> {E(nm)}" for lg, nm, _, _ in DEMO_USERS)
                + "<br>선생님은 맡은 학년의 학생만 보고(관리자는 전교생), 상담 기록과 의견 쓰기는 맡은 일에 따라 다릅니다.</div>")
    body = (f"<div class='login'><p class='sub' style='letter-spacing:.14em;font-weight:700;color:var(--accent);margin:0'>성적 분석 · 상담</p>"
            f"<h1>성적 상담실</h1><p class='sub'>선생님 계정으로 들어갑니다. 누가 어느 학생 카드를 열었는지 기록됩니다.</p>"
            + (f"<div class='notice'>{E(msg)}</div>" if msg else "") + hint
            + f"<div class='card' style='max-width:420px'><form method='post' action='/login' id='login'>"
            f"<input type='hidden' name='next' value='{E(next_)}'>"
            "<label>아이디<input type='text' name='login' autocomplete='username' required autofocus></label>"
            "<label>비밀번호<input type='password' name='password' autocomplete='current-password' required></label>"
            "<div style='margin-top:10px'><button class='btn' type='submit'>들어가기</button></div></form>"
            "<p class='sub' style='margin-top:10px'>비밀번호를 잊었으면 관리자(정보부장)에게 임시 비밀번호를 받으세요.</p></div></div>")
    return page("로그인", body)


def view_password(user, msg=""):
    first = "<div class='notice'>처음 로그인했습니다. 다른 사람이 모르는 비밀번호로 바꿔 주세요.</div>" if user["must_change"] else ""
    body = (f"<h1>비밀번호 바꾸기</h1>{first}" + (f"<div class='notice'>{E(msg)}</div>" if msg else "")
            + f"<div class='card' style='max-width:420px'><form method='post' action='/password'>"
            f"<input type='hidden' name='token' value='{E(user['csrf'])}'>"
            "<label>지금 비밀번호<input type='password' name='old' autocomplete='current-password' required></label>"
            f"<label>새 비밀번호({accounts.MIN_PW}자 이상)<input type='password' name='new' autocomplete='new-password' required></label>"
            "<label>새 비밀번호 한 번 더<input type='password' name='new2' autocomplete='new-password' required></label>"
            "<div style='margin-top:10px'><button class='btn' type='submit'>바꾸기</button></div></form></div>")
    return page("비밀번호 바꾸기", body, user=user)


def view_error(code, text, user=None):
    head = {403: "요청을 받지 못했습니다", 404: "화면을 찾을 수 없습니다", 413: "파일이 너무 큽니다", 500: "처리하지 못했습니다"}.get(code, "요청이 잘못되었습니다")
    return page(head, f"<h1>{head}</h1><p class='sub'>{E(text)}</p><p><a class='btn' href='/'>처음으로</a> "
                "<button class='btn soft' type='button' onclick='history.back()'>앞 화면으로</button></p>", user=user)


def view_kept(form, user, why="지금 다른 저장이 길어지고 있습니다. 쓴 글은 아래에 그대로 있습니다. 복사해 두고 잠시 뒤 다시 저장해 주세요."):
    """저장이 안 되었을 때 쓴 글을 보여 준다(복사해 둘 수 있게)."""
    parts = "".join(f"<label>{n}<textarea rows='{r}'>{E(form[k])}</textarea></label>" for k, n, r in
                    (("text", "의견", 10), ("topic", "주제", 2), ("content", "상담 내용", 10), ("agreed", "약속", 3), ("memo", "메모", 2)) if form.get(k))
    return page("저장하지 못했습니다", "<h1>저장하지 못했습니다</h1><p class='sub'>" + E(why) +
                f"</p><div class='card'>{parts}</div>", user=user)


def view_denied(user):
    return page("볼 수 없음", "<h1>볼 수 없는 화면입니다</h1><p class='sub'>이 화면은 맡은 일(담임·학년부장·관리자 등)에 따라 열립니다. "
                "배정이 잘못되었으면 관리자(정보부장)에게 알려 주세요.</p><p><a class='btn' href='/'>처음으로</a></p>", user=user)


# ---------- 서버 ----------

COOKIE = "gl_sid"
_SAFE_NEXT = re.compile(r"/(?![/\\])[A-Za-z0-9/_\-.?=&%#]*")


def safe_next(nxt):
    """로그인 뒤 돌아갈 주소: 이 프로그램 안의 주소만(다른 사이트로 보내거나 머리말을 끼워 넣지 못하게)."""
    return nxt if nxt and _SAFE_NEXT.fullmatch(nxt) else "/"
SECURE = ""      # 클라우드에서는 '; Secure'(쿠키를 https로만 보냄)


def cloud_headers():
    return {"Strict-Transport-Security": "max-age=31536000"} if CLOUD else {}


SECURITY_HEADERS = {
    "Cache-Control": "no-store",                       # 공용 PC 브라우저에 학생 화면을 남기지 않는다
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    # no-referrer로 두면 크롬이 저장 요청에 Origin: null을 붙여 같은 화면에서 보낸 요청인지 확인할 수 없다
    "Referrer-Policy": "same-origin",
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; "
                               "form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
}


CARRY_PATHS = ("/opinion", "/counsel")
CARRY_KEYS = ("uid", "id", "year", "semester", "kind", "subject", "text", "day", "target", "method", "topic", "content", "agreed", "next_day")


def carried(form) -> dict:
    """로그인 화면에 실어 보낸 글(carry_…)만 꺼낸다."""
    return {k[6:]: v for k, v in form.items() if k.startswith("carry_") and k[6:] in CARRY_KEYS + ("path",)}


def make_handler(db_path, sessions=None, demo=False):
    sessions = sessions or accounts.Sessions()

    class H(BaseHTTPRequestHandler):
        # --- 공통 ---
        def _sid(self):
            c = SimpleCookie(self.headers.get("Cookie") or "")
            return c[COOKIE].value if COOKIE in c else None

        def _user(self, con):
            s = sessions.get(self._sid())
            if not s:
                return None
            u = accounts.get_user(con, s["user_id"])
            if not u or not u["active"]:
                return None
            u["csrf"] = s["csrf"]
            return u

        def _send(self, out, status=200, cookie=None):
            data = out.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            for k, v in {**SECURITY_HEADERS, **cloud_headers()}.items():
                self.send_header(k, v)
            if cookie is not None:
                self.send_header("Set-Cookie", cookie)
            self.end_headers()
            self.wfile.write(data)

        def _file(self, data, name):
            self.send_response(200)
            self.send_header("Content-Type", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            self.send_header("Content-Disposition", f"attachment; filename=\"survey.xlsx\"; filename*=UTF-8''{quote(name)}")
            self.send_header("Content-Length", str(len(data)))
            for k, v in {**SECURITY_HEADERS, **cloud_headers()}.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def send_error(self, code, message=None, explain=None):
            """영어 오류 화면 대신 돌아갈 길이 있는 한국어 화면."""
            text = explain or {404: "주소가 바뀌었거나 없는 화면입니다."}.get(code, "주소나 요청이 잘못되었습니다.")
            self.close_connection = True
            try:
                self._send(view_error(code, text), code)
            except OSError:
                pass

        def _drain(self, length):
            """받지 않을 파일도 읽어 버린 뒤 답한다(그냥 끊으면 브라우저가 안내 대신 '연결이 재설정됨'을 보여 준다)."""
            left = min(max(length, 0), 300 * 1024 * 1024)
            self.connection.settimeout(20)
            try:
                while left > 0:
                    got = self.rfile.read(min(left, 1 << 16))
                    if not got:
                        break
                    left -= len(got)
            except OSError:
                pass

        def _redirect(self, loc, cookie=None):
            self.send_response(303)
            self.send_header("Location", loc)
            self.send_header("Cache-Control", "no-store")
            if cookie is not None:
                self.send_header("Set-Cookie", cookie)
            self.end_headers()

        def _ip(self):
            """접속한 곳의 주소. 클라우드에서는 같은 컴퓨터의 문지기(Caddy)가 알려 준 주소를 쓴다."""
            peer = self.client_address[0]
            if CLOUD and peer in ("127.0.0.1", "::1"):
                fwd = (self.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
                if fwd:
                    return fwd
            return peer

        def _same_origin(self):
            # 다른 사이트에서 보낸 저장 요청을 거절한다(브라우저가 붙이는 Origin과 접속한 주소가 같아야 함)
            origin = self.headers.get("Origin")
            return not origin or urlparse(origin).netloc == (self.headers.get("Host") or "")

        # --- 화면 ---
        def do_GET(self):
            u = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            con = store.connect(db_path)
            try:
                if u.path == "/ping":            # 글을 쓰는 동안 로그인이 끝나지 않게 화면이 가끔 부른다
                    self._send("ok" if sessions.get(self._sid()) else "no")
                    return
                if u.path.startswith("/fonts/"):  # 글꼴은 학생 정보가 아니라서 로그인 없이, 브라우저에 오래 둔다
                    name = u.path[7:]
                    if name not in FONTS or not (FONT_DIR / name).exists():
                        self.send_error(404)
                        return
                    data = (FONT_DIR / name).read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "font/woff2")
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("Cache-Control", "public, max-age=31536000, immutable")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.end_headers()
                    self.wfile.write(data)
                    return
                if u.path == "/login":
                    self._send(view_login(demo=demo, next_=q.get("next", "")))
                    return
                user = self._user(con)
                if not user and u.path in ("/", "/classes"):
                    self._send(view_intro(con) if u.path == "/" else view_classes(con))
                    return
                if not user:
                    self._redirect("/login" + (f"?next={quote(self.path)}" if u.path != "/" else ""))
                    return
                if u.path == "/password":
                    self._send(view_password(user, q.get("msg", "")))
                    return
                if user["must_change"]:
                    self._redirect("/password")
                    return
                if u.path.startswith("/admin"):
                    if not user["is_admin"]:
                        out = None
                    elif u.path == "/admin":
                        out = view_admin(con, user, q.get("msg", ""))
                    elif u.path == "/admin/audit":
                        out = view_audit(con, user, q)
                    elif u.path == "/admin/roster":
                        out = view_roster(con, user, q.get("msg", ""))
                    else:
                        self.send_error(404)
                        return
                elif u.path == "/brief/all":
                    y, g, c = int(q["y"]), int(q["g"]), int(q["c"])
                    out, uids = view_brief_all(con, user, y, g, c)
                    accounts.log(con, user["id"], "brief_all" if out else "class_denied", detail=f"{y}학년도 {g}학년 {c}반 상담 한 장 {len(uids)}명")
                elif u.path in ("/letter", "/student", "/brief") and not insights.profile(con, q["uid"]):
                    self._send(page("없음", "<h1>학생을 찾을 수 없습니다</h1><p><a class='btn' href='/'>처음으로</a></p>", user=user), 404)
                    return
                elif u.path == "/letter":
                    out = view_letter(con, q["uid"], user)
                    accounts.log(con, user["id"], "letter" if out else "denied", uid=q["uid"])
                elif u.path == "/brief":
                    out = view_brief(con, q["uid"], user)
                    accounts.log(con, user["id"], "brief" if out else "denied", uid=q["uid"])
                elif u.path == "/univ":
                    out = view_univ(con, user, q)
                elif u.path == "/univ/part":
                    out = (guide119.full_html if q.get("full") else guide119.part_html)(con, q["u"])
                    if out is None:
                        self.send_error(404)
                        return
                elif u.path == "/find":
                    out = view_find(con, user, q.get("q", ""))
                elif u.path == "/upload":
                    out = view_upload(user, con=con) if uploads.can_upload(user) else None
                elif u.path == "/":
                    out = view_home(con, user)
                elif u.path == "/classes":
                    out = view_classes(con, user)
                elif u.path == "/board":
                    y, g, c = int(q["y"]), int(q["g"]), int(q["c"])
                    out = view_board(con, user, y, g, c, q.get("f", "all"), q.get("sort", ""))
                    accounts.log(con, user["id"], "board" if out else "class_denied", detail=f"{y}학년도 {g}학년 {c}반 상담 진행판")
                elif u.path == "/class":
                    out = view_class(con, int(q["y"]), int(q["g"]), int(q["c"]), user, q.get("sort"))
                    accounts.log(con, user["id"], "class" if out else "class_denied", detail=f"{int(q['y'])}학년도 {int(q['g'])}학년 {int(q['c'])}반")
                elif u.path == "/applied/xlsx":
                    y, g, c = int(q["y"]), int(q["g"]), int(q["c"])
                    ms = survey_members(con, user, y, g, c)
                    if ms:
                        accounts.log(con, user["id"], "applied_file", detail=f"{y}학년도 {g}학년 {c}반")
                        self._file(applied.to_xlsx(ms, applied.of_uids(con, [m["uid"] for m in ms])), f"{g}학년{c}반_지원결과_{y}.xlsx")
                        return
                    out = None
                    accounts.log(con, user["id"], "class_denied", detail=f"{y}학년도 {g}학년 {c}반 지원·결과 엑셀")
                elif u.path == "/applied":
                    if "y" in q:
                        out = view_applied(con, user, int(q["y"]), int(q["g"]), int(q["c"]))
                        accounts.log(con, user["id"], "applied_view" if out else "class_denied", detail=f"{int(q['y'])}학년도 {int(q['g'])}학년 {int(q['c'])}반 지원·결과")
                    else:
                        out = view_applied(con, user, year=int(q["year"]) if q.get("year", "").isdigit() else None)
                        accounts.log(con, user["id"], "applied_view" if out else "denied", detail="학교 전체")
                elif u.path == "/stats":
                    out = view_stats(con, int(q["y"]), int(q["g"]), int(q["c"]), user)
                    accounts.log(con, user["id"], "class" if out else "class_denied", detail=f"{int(q['y'])}학년도 {int(q['g'])}학년 {int(q['c'])}반 통계")
                elif u.path in ("/survey", "/survey/print", "/survey/xlsx"):
                    y, g, c = int(q["y"]), int(q["g"]), int(q["c"])
                    ms = survey_members(con, user, y, g, c)
                    where = f"{y}학년도 {g}학년 {c}반"
                    if not ms:
                        out = None
                        accounts.log(con, user["id"], "class_denied", detail=where + " 학생 조사")
                    elif u.path == "/survey/xlsx":
                        accounts.log(con, user["id"], "survey_file", detail=where)
                        self._file(survey.to_xlsx(con, y, ms), f"{g}학년{c}반_학생조사_{y}.xlsx")
                        return
                    elif u.path == "/survey":
                        out = view_survey(con, y, g, c, user, ms)
                        accounts.log(con, user["id"], "survey_view", detail=where)
                    else:
                        out = view_survey(con, y, g, c, user, ms, form_only=q.get("each") == "1")
                elif u.path == "/student":
                    term = tuple(int(x) for x in q["term"].split("-")) if q.get("term") else None
                    as_role = None
                    if q.get("as"):
                        k, _, sj = q["as"].partition(":")
                        as_role = (k, sj or None)
                    out = view_student(con, q["uid"], user, msg=q.get("msg"), term=term, edit_id=q.get("edit"), as_role=as_role, saved=q.get("saved"), rq=q.get("rq"))
                    accounts.log(con, user["id"], "view" if out else "denied", uid=q["uid"])
                else:
                    self.send_error(404)
                    return
                if out is None:
                    self._send(view_denied(user), 403)
                    return
                self._send(out)
            except (KeyError, ValueError, OverflowError):
                self.send_error(400, "Bad Request", "주소가 잘못되었습니다.")
            except Exception:  # 어떤 오류든 빈 화면 대신 안내를 보여 준다
                self._oops()
            finally:
                con.close()

        def _oops(self):
            import traceback
            traceback.print_exc()
            try:
                self.send_error(500, "Server Error", "처리하지 못했습니다. 잠시 뒤 다시 해 보고, 계속되면 관리자에게 알려 주세요.")
            except Exception:
                pass

        def do_POST(self):
            try:
                self._do_post()
            except OverflowError:       # 저장할 수 없을 만큼 큰 수(손으로 고친 요청)
                self.send_error(400, "Bad Request", "숫자가 너무 큽니다.")
            except Exception:
                self._oops()

        def _do_post(self):
            u = urlparse(self.path)
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            if length < 0:
                self.send_error(400, "Bad Request", "요청이 잘못되었습니다.")
                return
            limit = uploads.MAX_BYTES if u.path == "/upload" else survey.MAX_FILE if u.path in ("/survey/upload", "/applied/upload") else 200_000
            if length > limit:
                self._drain(length)
                self.send_error(413, "Too Large", "파일이 너무 큽니다. 몇 개씩 나눠 올려 주세요.")
                return
            if not self._same_origin():
                self.send_error(403, "Forbidden", "다른 곳에서 보낸 요청이라 거절했습니다.")
                return
            if u.path in ("/upload", "/survey/upload", "/applied/upload") and not sessions.get(self._sid()):
                self._drain(length)
                # 큰 파일은 로그인한 사람에게서만 받는다(읽기 전에 확인)
                self.send_error(403, "Forbidden", "로그인이 끝났습니다. 다시 로그인한 뒤 올려 주세요.")
                return
            raw = self.rfile.read(length)
            files = []
            if u.path in ("/upload", "/survey/upload", "/applied/upload"):
                try:
                    form, files = uploads.parse_multipart(self.headers.get("Content-Type", ""), raw)
                except ValueError:
                    self.send_error(400)
                    return
            else:
                multi = parse_qs(raw.decode("utf-8", "replace"), keep_blank_values=True)
                form = {k: v[0] for k, v in multi.items()}
                form["lists"] = multi                         # 학생 조사는 여러 개 고르는 칸이 많다
                form["univ_all"] = multi.get("univ", [])      # 관심 대학은 여러 칸을 함께 보낸다
            con = store.connect(db_path)
            try:
                if u.path == "/login":
                    try:
                        sid, _ = sessions.login(con, form.get("login"), form.get("password"), ip=self._ip())
                    except ValueError as e:
                        self._send(view_login(str(e), demo=demo, next_=form.get("next", ""), carry=carried(form)), 401)
                        return
                    ck = f"{COOKIE}={sid}; Path=/; HttpOnly; SameSite=Strict{SECURE}"
                    out = self._restore(con, sid, carried(form))
                    if out:
                        self._send(out, cookie=ck)
                        return
                    self._redirect(safe_next(form.get("next")), cookie=ck)
                    return
                user = self._user(con)
                if not user and u.path in CARRY_PATHS:
                    # 쓰는 사이 로그인이 끝났다: 글을 들고 로그인 화면으로 간다(들어오면 그대로 다시 채운다)
                    self._send(view_login("쓰는 동안 로그인이 끝났습니다. 쓴 글은 그대로 가지고 있습니다. 다시 로그인하면 쓰던 화면이 열립니다.", demo=demo,
                                          next_=f"/student?uid={quote(form.get('uid', ''))}",
                                          carry={"path": u.path, **{k: v for k, v in form.items() if k in CARRY_KEYS}}), 403)
                    return
                if not user or form.get("token") != user["csrf"]:
                    # 상태 줄에는 영어만 쓸 수 있어 한국어 안내는 본문에 넣는다
                    self.send_error(403, "Forbidden", "로그인이 끝났거나 이 화면에서 보낸 요청이 아닙니다. 화면을 새로 고친 뒤 다시 해 주세요.")
                    return
                if u.path == "/logout":
                    sessions.logout(self._sid())
                    accounts.log(con, user["id"], "logout")
                    self._redirect("/login", cookie=f"{COOKIE}=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict{SECURE}")
                    return
                if u.path == "/password":
                    try:
                        if not accounts.check_pw(form.get("old", ""), con.execute("SELECT pw_hash FROM users WHERE id=?", (user["id"],)).fetchone()[0]):
                            raise ValueError("지금 비밀번호가 맞지 않습니다")
                        if form.get("new") != form.get("new2"):
                            raise ValueError("새 비밀번호 두 개가 다릅니다")
                        if form.get("new") == form.get("old"):
                            raise ValueError("지금과 다른 비밀번호를 써 주세요")
                        accounts.set_password(con, user["id"], form.get("new", ""))
                        sessions.drop_user(user["id"], keep=self._sid())   # 다른 곳에 열린 로그인은 끝낸다
                    except ValueError as e:
                        self._send(view_password(user, f"바꾸지 못했습니다: {e}"), 400)
                        return
                    accounts.log(con, user["id"], "password")
                    self._redirect("/")
                    return
                if user["must_change"]:
                    self._redirect("/password")
                    return
                if u.path == "/upload":
                    if not uploads.can_upload(user):
                        self._send(view_denied(user), 403)
                        return
                    if not files:      # 파일 없이 '올리기'를 눌렀거나, 끌어온 곳이 빈 파일을 넘긴 경우
                        self._send(view_upload(user, [{"name": "", "ok": False, "title": "파일이 오지 않았습니다", "summary": "",
                                                       "held": [], "problems": [
                            "파일을 고르지 않았거나 내용이 비어 있습니다. 파일을 폴더(바탕화면 등)에 먼저 저장한 뒤 "
                            "'파일 고르기'로 다시 골라 올려 주세요. 결과 화면이 나온 뒤에는 파일을 다시 골라야 합니다."]}]))
                        return
                    self._send(view_upload(user, uploads.handle(con, db_path, user, form, files), con))
                    return
                if u.path == "/applied/upload":
                    try:
                        y, g, c = (int(form.get(k) or "") for k in "ygc")
                    except ValueError:
                        self.send_error(400, "Bad Request", "반이 잘못되었습니다.")
                        return
                    ms = survey_members(con, user, y, g, c)
                    mine = [m for m in ms if accounts.can_write_counsels(con, user, m["uid"])]
                    if not mine:
                        self._refuse(con, user, u.path, None)
                        return

                    def snap(uid):
                        ov = overview.build(con, uid)
                        return applied.entry_year(y, g), ov["overall"], ov["scale"], (ov["last_mock"] or {}).get("avg")
                    res = (applied.from_xlsx(con, mine, files[0][1], snap, user["id"]) if files else {"title": "파일을 고르지 않았거나 비어 있습니다.", "problems": [], "uids": []})
                    for x in res["uids"]:
                        accounts.log(con, user["id"], "applied", uid=x, detail="엑셀")
                    self._send(view_applied(con, user, y, g, c, result=res))
                    return
                if u.path == "/survey/upload":
                    try:
                        y, g, c = (int(form.get(k) or "") for k in "ygc")
                    except ValueError:
                        self.send_error(400, "Bad Request", "반이 잘못되었습니다.")
                        return
                    ms = survey_members(con, user, y, g, c)
                    mine = [m for m in ms if accounts.can_write_counsels(con, user, m["uid"])]
                    if not mine:
                        self._refuse(con, user, u.path, None)
                        return
                    res = (survey.from_xlsx(con, y, mine, files[0][1], user["id"]) if files else {"title": "파일을 고르지 않았거나 비어 있습니다.", "problems": [], "uids": []})
                    for x in res["uids"]:
                        accounts.log(con, user["id"], "survey", uid=x)
                    self._send(view_survey(con, y, g, c, user, ms, res))
                    return
                if u.path.startswith("/admin/"):
                    if not user["is_admin"]:
                        self._send(view_denied(user), 403)
                        return
                    out, nxt = post_admin(con, user, u.path, form, sessions)
                    if out is not None:
                        self._send(out, nxt)
                    elif nxt:
                        self._redirect(nxt)
                    else:
                        self.send_error(404)
                    return
                self._post_record(con, user, u.path, form)
            finally:
                con.close()

        def _restore(self, con, sid, carry):
            """로그인 전에 저장하려던 글을 쓰던 화면에 다시 채운다(저장은 선생님이 단추를 다시 눌러야 한다)."""
            if not carry or carry.get("path") not in CARRY_PATHS:
                return None
            s = sessions.get(sid)
            user = dict(accounts.get_user(con, s["user_id"]), csrf=s["csrf"])
            uid = carry.get("uid", "")
            if user["must_change"] or not insights.profile(con, uid):
                return None
            kind = "opinion" if carry["path"] == "/opinion" else "counsel"
            if kind == "opinion" and not (carry.get("year", "").isdigit() and carry.get("semester") in ("1", "2")):
                return None
            if not accounts.can_write_counsels(con, user, uid) if kind == "counsel" else not accounts.can_view_student(con, user, uid):
                return view_kept(carry, user, "지금 로그인한 선생님은 이 학생의 기록을 쓸 권한이 없습니다. 쓴 글은 아래에 그대로 있으니 복사해 두고, 권한이 있는 계정으로 다시 로그인해 주세요.")
            out = view_student(con, uid, user, msg="아직 저장되지 않았습니다. 쓰던 글을 아래에 다시 채웠습니다. 확인하고 저장을 눌러 주세요.",
                               edit_id=carry.get("id") if (carry.get("id") or "").isdigit() else None, draft=dict(carry, _kind=kind))
            accounts.log(con, user["id"], "view", uid=uid)
            return out

        def _post_record(self, con, user, path, form):
            try:
                self._record(con, user, path, form)
            except sqlite3.OperationalError:       # 다른 저장이 길어져 기다리다 끝난 경우: 쓴 글은 돌려준다
                con.rollback()
                self._send(view_kept(form, user), 503)

        def _refuse(self, con, user, path, uid):
            accounts.log(con, user["id"], "save_denied", uid=uid, detail=path)
            self._send(view_denied(user), 403)

        def _record(self, con, user, path, form):
            uid = form.get("uid", "")
            if not insights.profile(con, uid):
                self.send_error(404)
                return
            msg, extra, changed = "저장했습니다.", "", True
            try:
                if path == "/opinion":
                    int(form.get("year") or ""), int(form.get("semester") or "")
            except ValueError:
                self.send_error(400, "Bad Request", "학년도·학기가 잘못되었습니다.")
                return
            if path in ("/counsel/delete", "/counsel/restore") and not (form.get("id") or "").isdigit():
                self.send_error(400, "Bad Request", "지울 기록을 찾지 못했습니다.")
                return
            try:
                if path == "/opinion":
                    kind, subject = form.get("kind", ""), form.get("subject") or None
                    if (kind, subject) not in accounts.opinion_roles(con, user, uid, int(form.get("year") or 0)):
                        self._refuse(con, user, path, uid)
                        return
                    saved = records.save_opinion(con, uid, form.get("year"), form.get("semester"), form.get("text"),
                                                 kind=kind, subject=subject or "", author_id=user["id"])
                    changed = bool(saved)
                    msg = f"{kind} 의견을 저장했습니다." if saved else "바뀐 내용이 없어 저장하지 않았습니다."
                    extra = f"&term={int(form['year'])}-{int(form['semester'])}&as={quote(kind + ':' + (subject or ''))}"
                elif path == "/target":
                    if not accounts.can_write_counsels(con, user, uid):
                        self._refuse(con, user, path, uid)
                        return
                    saved = records.save_targets(con, uid, form.get("univ_all") or [], form.get("memo"), user["id"])
                    if saved:
                        accounts.log(con, user["id"], "target", uid=uid)
                    self._redirect(f"/student?uid={quote(uid)}&saved={'1' if saved else '0'}#adm")
                    return
                elif path in ("/goal/add", "/goal/remove", "/survey"):
                    if not accounts.can_write_counsels(con, user, uid):
                        self._refuse(con, user, path, uid)
                        return
                    if path == "/survey":
                        year = insights.profile(con, uid)["enrollments"][-1]["year"]
                        if form.get("year") != str(year):       # 학년이 바뀐 뒤 옛 화면에서 저장하면 다른 해에 섞인다
                            raise ValueError("학년도가 바뀌었습니다. 학생 카드를 새로 열어 주세요.")
                        ok = survey.save(con, uid, year, survey.clean({k: form["lists"].get(k) for k in survey.BY}), user["id"])
                        back = "&saved=" + ("s1" if ok else "s0") + "#survey"
                    else:
                        (goals.add if path == "/goal/add" else goals.remove)(con, uid, form.get("key", ""), form.get("dept", ""), user["id"])
                        ok, back = True, "&saved=" + ("g1" if path == "/goal/add" else "g2") + "#adm"
                    if ok:
                        accounts.log(con, user["id"], "survey" if path == "/survey" else "goal", uid=uid)
                    self._redirect(f"/student?uid={quote(uid)}{back}")
                    return
                elif path in ("/applied/add", "/applied/update", "/applied/remove", "/applied/restore"):
                    if not accounts.can_write_counsels(con, user, uid):
                        self._refuse(con, user, path, uid)
                        return
                    code = "a1"
                    if path == "/applied/add":
                        cur = insights.profile(con, uid)["enrollments"][-1]
                        ov = overview.build(con, uid)
                        applied.add(con, uid, form, applied.entry_year(cur["year"], cur["grade"]), ov["overall"], ov["scale"],
                                    (ov["last_mock"] or {}).get("avg"), user["id"])
                    elif path == "/applied/update":
                        code = "a2" if applied.update(con, uid, int(form.get("id") or 0), form) else "a0"
                    else:
                        applied.remove(con, uid, int(form.get("id") or 0), restore=path.endswith("restore"))
                        code = "a4" if path.endswith("restore") else "a3"
                    if code != "a0":
                        accounts.log(con, user["id"], "applied", uid=uid, detail=path.rsplit("/", 1)[-1])
                    self._redirect(f"/student?uid={quote(uid)}&saved={code}#applied")
                    return
                elif path in ("/counsel", "/counsel/delete", "/counsel/restore"):
                    if not accounts.can_write_counsels(con, user, uid):
                        self._refuse(con, user, path, uid)
                        return
                    if path == "/counsel":
                        records.save_counsel(con, uid, form, form.get("id") or None, author_id=user["id"])
                        msg = "상담 기록을 저장했습니다."
                    elif path == "/counsel/delete":
                        records.delete_counsel(con, uid, form["id"])
                        msg = "상담 기록을 지웠습니다. 아래 '지운 기록'에서 되살릴 수 있습니다."
                    else:
                        records.delete_counsel(con, uid, form["id"], restore=True)
                        msg = "상담 기록을 되살렸습니다."
                else:
                    self.send_error(404)
                    return
            except ValueError as e:
                # 입력이 잘못되면 저장하지 않고, 쓴 내용이 사라지지 않게 그대로 다시 보여 준다
                if path not in ("/opinion", "/counsel"):
                    self._send(view_student(con, uid, user, msg=f"하지 못했습니다: {e}"))
                    return
                kind = "opinion" if path == "/opinion" else "counsel"
                self._send(view_student(con, uid, user, msg=f"저장하지 못했습니다: {e} (쓴 내용은 아래에 그대로 있습니다)",
                                        edit_id=form.get("id"), draft=dict(form, _kind=kind)))
                return
            if changed:
                accounts.log(con, user["id"], path.strip("/").replace("/", "_"), uid=uid)
            self._redirect(f"/student?uid={quote(uid)}&msg={quote(msg)}{extra}#records")

        def log_message(self, *a):  # 화면에 접속 기록을 남기지 않는다(열람 기록은 저장 파일의 audit 표에 남긴다)
            pass
    return H


def lan_addresses():
    """이 컴퓨터의 학교 망 주소(다른 선생님이 접속할 주소). 바깥으로 아무것도 보내지 않는다."""
    out = set()
    try:
        out.update(a for a in socket.gethostbyname_ex(socket.gethostname())[2] if not a.startswith("127."))
    except OSError:
        pass
    return sorted(out)


class Server(ThreadingHTTPServer):
    """다른 프로그램이 이미 쓰는 문(포트)은 함께 열지 않는다.
    윈도는 SO_REUSEADDR이 켜져 있으면 같은 포트를 두 프로그램이 함께 열 수 있어, 브라우저가 엉뚱한 프로그램으로 들어간다."""
    # 리눅스·맥의 SO_REUSEADDR은 방금 닫은 포트를 다시 여는 것만 허락하므로 켜 두고, 윈도에서만 끈다(혼자 쓰기로 대신)
    allow_reuse_address = not hasattr(socket, "SO_EXCLUSIVEADDRUSE")
    daemon_threads = True

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):          # 윈도에만 있는 '혼자 쓰기' 설정
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def open_server(host, port, handler, tries=20):
    """port가 이미 쓰이고 있으면 다음 번호로 옮겨 연다. (서버, 실제 포트)."""
    last = None
    for p in range(port, port + tries):
        try:
            srv = Server((host, p), handler)
            return srv, srv.server_address[1]
        except OSError as e:
            last = e
    raise OSError(f"{port}~{port + tries - 1}번 포트를 모두 다른 프로그램이 쓰고 있습니다: {last}")


def start_daily_backup(db):
    """켤 때 오늘 백업이 없으면 만들고, 켜 둔 동안 한 시간마다 날짜가 바뀌었는지 보고 하루 한 벌을 더 만든다."""
    import backup

    def once():
        rep = backup.daily(db)
        if rep and rep["made"]:
            print(backup.report(rep))
        elif rep and rep["extra_problem"]:
            print(rep["extra_problem"])

    def loop():
        while True:
            time.sleep(3600)
            once()

    once()
    threading.Thread(target=loop, daemon=True).start()


def main(argv):
    global SHARED, CLOUD, SECURE
    import os
    port = int(os.environ.get("GRADE_LAB_PORT") or 8765)
    db = Path(os.environ["GRADE_LAB_DB"]) if os.environ.get("GRADE_LAB_DB") else store.DEFAULT_DB
    demo = "--demo" in argv
    if demo:
        import demo_data
        db = demo_data.DEMO_DB
        if not db.exists():
            demo_data.build(db)
    if "--db" in argv:
        db = Path(argv[argv.index("--db") + 1])
    if "--port" in argv:
        port = int(argv[argv.index("--port") + 1])
    SHARED = "--share" in argv
    CLOUD = "--cloud" in argv or os.environ.get("GRADE_LAB_CLOUD") == "1"
    if CLOUD:
        SECURE = "; Secure"
        SHARED = False          # 클라우드에서는 문지기(Caddy)만 이 프로그램에 닿는다(127.0.0.1)
    con = store.connect(db)   # 새 표(계정·의견·상담 기록)가 없으면 만든다
    if demo:
        ensure_demo_users(con)
    n_admin = con.execute("SELECT COUNT(*) FROM users WHERE is_admin=1 AND active=1").fetchone()[0]
    con.close()
    if not n_admin:
        print("아직 관리자 계정이 없습니다. 먼저 관리자 계정을 만들어 주세요"
              + (" (서버에서: sudo grade-lab-admin). 만들면 바로 로그인할 수 있습니다." if CLOUD else " ('8_관리자_계정_만들기.bat')."))
        if not CLOUD:            # 클라우드는 계속 켜 둔다(서버 관리 프로그램이 다시 켜기를 반복하지 않게)
            return 1
    host = "0.0.0.0" if SHARED else "127.0.0.1"
    want = port
    try:
        srv, port = open_server(host, port, make_handler(str(db), demo=demo))
    except OSError as e:
        print(f"성적 상담실을 열지 못했습니다. {e}")
        return 1
    if port != want:
        print(f"{want}번 포트는 이 컴퓨터의 다른 프로그램이 쓰고 있어 {port}번으로 열었습니다.")
    url = f"http://127.0.0.1:{port}/"
    print(f"성적 상담실을 열었습니다: {url}  (자료: {db})")
    if SHARED:
        addrs = lan_addresses()
        print("교내 공유 중입니다. 다른 선생님은 인터넷 창 주소칸에 아래 주소를 넣으면 됩니다:")
        for a in addrs or ["(이 컴퓨터의 학교 망 주소를 찾지 못했습니다. 정보부에서 IP를 확인해 주세요)"]:
            print(f"   http://{a}:{port}/")
        print("윈도 방화벽 창이 뜨면 '개인/도메인 네트워크'만 허용하고 '공용 네트워크'는 허용하지 마세요.")
    if not demo and not CLOUD:     # 클라우드는 서버가 매일 새벽 따로 백업한다(deploy/setup.sh)
        start_daily_backup(db)
    print("끝내려면 Ctrl+C")
    if "--no-browser" not in argv and not CLOUD:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
