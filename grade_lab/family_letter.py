"""가정 통신문(학생·학부모용 A4 한 장). 그 학생 자료만 넣는다.

- 넣지 않는 것: 다른 학생 이름·성적, 반 안 순위, 상담 기록, 진학 추정(합격선 참고 범위).
- 학년 안 위치(상위 %)는 선생님이 고를 때만 넣는다(기본은 빼 둠).
- 담임 의견은 저장된 최근 담임 의견을 넣고, 인쇄 전에 화면에서 고칠 수 있다(고친 내용은 저장되지 않는다).
- 인쇄는 브라우저의 인쇄(Ctrl+P). 종이에는 통신문만 나오고 고르는 칸은 나오지 않는다.
"""
from __future__ import annotations

import html
from datetime import date

import overview_html
import records

E = lambda s: html.escape("" if s is None else str(s))  # noqa: E731


def ig(word):
    """받침이 있으면 '이', 없으면 '가'."""
    c = word[-1] if word else ""
    return "이" if "가" <= c <= "힣" and (ord(c) - 0xAC00) % 28 else "가"

OPTIONS = [  # (키, 이름, 기본으로 켬)
    ("kpi", "핵심 숫자(내신·모의 평균)", True),
    ("pos", "학년 안 위치(상위 %)", False),
    ("nchart", "내신 흐름 그래프", True),
    ("mchart", "모의고사 흐름 그래프", True),
    ("table", "교과별 성적표", True),
    ("good", "잘하고 있는 점", True),
    ("try", "더 해 볼 점", True),
    ("home", "가정에서 도와주실 점", True),
    ("op", "담임 의견", True),
    ("sign", "학부모 확인 서명 칸", True),
]

LIGHT = """--bg:#fffdfb;--surface:#ffffff;--ink:#1a2140;--ink-2:#4a5070;--muted:#7a7f98;--line:#e4e0e9;--grid:#eeebf1;--sunk:#f3f0f5;
--navy:#2c4a9a;--rose:#d0477b;--navy-soft:#e8edf8;--rose-soft:#fbe9f0;--rose-ink:#8c2350;--gt-dark:#ffffff;--gt-light:#1a2140;
--g1:#18265c;--g2:#253f88;--g3:#3a59a8;--g4:#5a78bd;--g5:#829cd1;--g6:#a9bce2;--g7:#cbd7ee;--g8:#e2e9f6;--g9:#eff3fa;
--r1:#7e1d46;--r2:#b03566;--r3:#d4648f;--r4:#ea9fbb;--r5:#f6d4e1;color-scheme:light"""

CSS = """
.rep{display:grid;grid-template-columns:250px minmax(0,1fr);gap:20px;align-items:start}
@media (max-width:980px){.rep{grid-template-columns:1fr}}
.opts label{display:flex;gap:10px;align-items:center;padding:7px 0;border-bottom:1px solid var(--line);font-size:14px;cursor:pointer;margin:0;color:var(--ink)}
.opts input{width:auto;accent-color:var(--navy)}
.paper-wrap{overflow-x:auto;padding:6px 0}
.paper{""" + LIGHT + """;width:794px;min-height:1123px;margin:0 auto;background:var(--bg);color:var(--ink);border-radius:4px;
  box-shadow:0 10px 30px rgba(20,25,50,.12),0 0 0 1px rgba(20,25,50,.06);padding:30px 44px;position:relative;font-size:13.5px}
.paper .card{background:transparent;border:0;padding:0;border-radius:0}
.paper svg text{fill:#7a7f98}
.paper .ptop{display:flex;justify-content:space-between;align-items:flex-start;border-bottom:2px solid #1a2140;padding-bottom:14px}
.paper .ptop .k{font-size:11px;letter-spacing:.16em;font-weight:700;color:#c23e70}
.paper h4{font-family:"Noto Serif KR","Batang",serif;font-size:30px;margin:4px 0 0;line-height:1.15}
.paper .who{text-align:right;font-size:12.5px;color:#4a5070;line-height:1.7}
.paper .lead{font-family:"Noto Serif KR","Batang",serif;font-size:16px;line-height:1.6;margin:14px 0 2px}
.paper .psec{margin-top:10px;break-inside:avoid}
.paper h5{font-size:12.5px;letter-spacing:.06em;margin:0 0 8px;color:#4a5070;display:flex;align-items:center;gap:8px}
.paper h5::after{content:"";flex:1;height:1px;background:#e4e0e9}
.paper .two{margin-top:0;gap:18px;grid-template-columns:1fr 1fr!important}
.paper .kpis{margin-top:0;grid-template-columns:repeat(4,1fr)!important;gap:8px}
.paper .kpi{padding:7px 10px}.paper .kpi .v{font-size:21px}.paper .kpi .t{font-size:10.5px}.paper .kpi .c{font-size:10.5px;line-height:1.4}
.paper svg{max-height:none}
.paper .psec .card b{font-size:13px}.paper .psec .card .sub{font-size:11px;margin:0!important}
.paper ul.l{margin:0;padding-left:18px}.paper ul.l li{margin:2px 0;line-height:1.5}
.paper .good li::marker{color:#2c4a9a}.paper .try li::marker{color:#c23e70}
.paper .note{line-height:1.7;background:#f6f3f7;border-radius:10px;padding:10px 14px;white-space:pre-wrap;min-height:60px;outline:none}
.paper .note:focus{box-shadow:0 0 0 2px #2c4a9a}
.paper .note:empty::before{content:attr(data-ph);color:#9a9eb4}
.paper .homes{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}
.paper .homes div{border:1px solid #e4e0e9;border-radius:10px;padding:8px 10px;font-size:11.5px;line-height:1.45}
.paper .homes b{display:block;font-size:12px;color:#2c4a9a;margin-bottom:3px}
.paper .sign{display:inline-flex;gap:8px;font-size:12.5px;color:#4a5070;align-items:flex-end}
.paper .sign span{border-bottom:1px solid #b7bbd0;min-width:120px;display:inline-block}
.paper .foot{margin-top:10px;display:flex;justify-content:space-between;align-items:flex-end;gap:16px;font-size:10.5px;color:#868aa2;border-top:1px solid #e4e0e9;padding-top:10px}
.paper .mx{border-spacing:2px}
.paper .mx td{height:22px;font-size:12px;min-width:44px;padding:1px 4px}.paper .mx td small{font-size:8.5px;display:inline;margin-left:3px}
.paper .mx th{font-size:10.5px;padding:2px 4px}.paper .mx td.area{min-width:64px}
.paper .table-note{display:none}
.paper .ramp{margin-top:6px}
@media print{
  @page{size:A4;margin:0}
  body{background:#fff!important}
  .top,.crumb,.noprint,.opts-col{display:none!important}
  .wrap{padding:0!important;max-width:none!important}
  .rep{display:block}
  .paper-wrap{overflow:visible;padding:0}
  .paper{box-shadow:none;border-radius:0;margin:0;width:210mm;min-height:0}
  .paper [data-opt].off{display:none!important}
  .paper .note:empty::before{content:''}
  .paper .psec:has(.note:empty){display:none!important}
}
"""


def _home_tips(o, slips, deeps):
    tips = []
    if slips:
        tips.append(("틀린 쉬운 문제 다시 풀기", "틀린 쉬운 문제를 답을 가리고 다시 풀게 해 주세요. 다시 맞히면 실수, 못 풀면 복습이 필요합니다."))
    if deeps:
        tips.append(("어려운 문제 끝까지 풀기", "일주일에 두세 번, 어려운 문제 하나를 끝까지 풀고 풀이를 말로 설명해 보게 해 주세요."))
    for r in o["weak"][:1]:
        tips.append((f"{r['area']} 시간 늘리기", f"{r['area']}{ig(r['area'])} 다른 과목보다 낮습니다. 공부 시간을 조금 더 나누도록 함께 계획해 주세요."))
    tips += [("결과보다 과정 묻기", "점수보다 '어떻게 준비했는지'를 먼저 물어 주세요. 계획과 복습 습관이 성적을 만듭니다."),
             ("규칙적인 생활", "충분한 잠과 규칙적인 생활이 성적을 지키는 가장 큰 힘입니다."),
             ("칭찬 한 가지", "오른 과목이나 꾸준한 과목을 하나 골라 구체적으로 칭찬해 주세요.")]
    return tips[:3]


def render(con, pf, o, fs, dg, user):
    cur = pf["enrollments"][-1]
    slips = [s["area"] for s in dg["subjects"] if s["profile"].get("pattern") == "easy_loss"]
    deeps = [s["area"] for s in dg["subjects"] if s["profile"].get("pattern") == "hard_block"]
    # 한 줄 요약(학부모용): 순위 낱말 없이 흐름과 강점 중심
    def trend(t):
        return {"오르는 중": "오르는 중입니다", "내려가는 중": "조금 내려가는 중입니다", "꾸준함": "꾸준합니다",
                "지난 학기보다 오름": "지난 학기보다 올랐습니다", "지난 학기보다 내려감": "지난 학기보다 조금 내려갔습니다"}.get(t, "")

    lead = []
    if o["overall"] is not None:
        lead.append(f"내신은 전체 평균 {o['overall']:.2f}등급" + (f"으로 {trend(o['naesin_trend'])}" if o["naesin_trend"] else "입니다"))
    if o["last_mock"]:
        lead.append(f"모의고사는 최근 평균 {o['last_mock']['avg']:.1f}등급" + (f"으로 {trend(o['mock_trend'])}" if o["mock_trend"] else "입니다"))
    if o["good"]:
        lead.append(f"특히 {'·'.join(r['area'] for r in o['good'])}에서 강점을 보입니다")
    lead_txt = ". ".join(lead) + "." if lead else "아직 저장된 성적 자료가 없습니다."
    pos = ""
    if o["pos"]:
        p = o["pos"]
        pos = (f"<div class='psec' data-opt='pos'><h5>학년 안 위치</h5><p style='margin:0'>내신 전체 평균으로 보면 학년 상위 약 "
               f"<b>{p['top']:.0f}%</b>입니다. 학교 공식 석차가 아니라 "
               + ("내신 평균을 부산 지역 고2 누적 분포(부산교육청 자료)에 대어 추정한" if p.get("estimated") else "과목별 석차등급의 평균으로 견준")
               + " 참고 값입니다.</p></div>")
    good = [f"{r['area']}: 내신 평균 {r['naesin']:.2f}등급" + (f", 모의 최근 평균 {r['mock']:.1f}등급" if r["mock"] is not None else "")
            for r in o["good"] if r["naesin"] is not None]
    # 학부모가 바로 알아볼 수 있는 '등급이 오름·유지' 사실만(세부영역·정답률 같은 전문 표현은 뺀다)
    good += [f["text"] for f in fs if f["tone"] == "up" and ("상승" in f["text"] or "유지" in f["text"])][:3]
    tries = [f"{r['area']}{ig(r['area'])} 다른 과목보다 낮습니다(내신 평균 {r['naesin']:.2f}등급"
             + (f", 모의 최근 평균 {r['mock']:.1f}등급" if r["mock"] is not None else "") + ")." for r in o["weak"] if r["naesin"] is not None]
    if slips:
        tries.append(f"{'·'.join(slips[:3])}{' 등' if len(slips) > 3 else ''}에서 쉬운 문제를 놓치는 일이 있습니다. 실수인지 함께 확인해 볼 필요가 있습니다.")
    if deeps:
        tries.append(f"{'·'.join(deeps[:3])}{' 등' if len(deeps) > 3 else ''}의 어려운 문제에서 막히는 편입니다.")
    # 담임 의견: 올해(학생의 지금 학년도) 저장된 담임 의견 중 가장 최근 것
    hr = [h for h in records.latest_opinions(con, pf["uid"]) if h["kind"] == "담임" and h["year"] == cur["year"]]
    op_text = hr[-1]["text"] if hr else ""
    tips = _home_tips(o, slips, deeps)
    sec = lambda k, title, body: f"<div class='psec' data-opt='{k}'><h5>{title}</h5>{body}</div>"  # noqa: E731
    n_chart = overview_html.line_chart("내신 학기별 평균", f"{o['scale']}등급제 · 위쪽이 1등급", [t["label"] for t in o["table"]],
                                       [t["avg"] for t in o["table"]], 1, o["scale"], "n", missing="학기말 전", W=420, H=150)
    groups = {}
    for i, m in enumerate(o["mocks"]):
        k = f"고{m['school_grade']}"
        groups[k] = (groups.get(k, (i, i))[0], i)
    m_chart = overview_html.line_chart("모의고사 평균 등급", "9등급제 · 국·수·영·탐구 평균", [f"{m['month']}월" for m in o["mocks"]],
                                       [m["avg"] for m in o["mocks"]], 1, 9, "m", groups, missing="결시", W=420, H=150)
    # 담임 이름: 그 학생의 올해 반 담임으로 배정된 선생님(통신문을 연 사람이 아니라)
    t = con.execute("SELECT u.name FROM assignments a JOIN users u ON u.id=a.user_id WHERE a.kind='담임' AND a.school_year=? "
                    "AND a.grade=? AND a.class=? AND u.active=1 ORDER BY a.id LIMIT 1", (cur["year"], cur["grade"], cur["class"])).fetchone()
    teacher = t[0] if t else ""
    paper = (
        "<div class='paper' id='paper'>"
        f"<div class='ptop'><div><div class='k'>가정 통신문 · 학업 성장</div><h4>{E(pf['name'])} 학생</h4></div>"
        f"<div class='who'>{cur['year']}학년도 {cur['grade']}학년 {cur['class']}반 {cur['number']}번<br>{date.today():%Y년 %m월 %d일}"
        + (f"<br>담임 {E(teacher)}" if teacher else "") + "</div></div>"
        f"<p class='lead'>{E(lead_txt)}</p>"
        + f"<div class='psec' data-opt='kpi'>{overview_html.kpis(o, ranks=False, parent=True)}</div>"
        + pos
        + "<div class='two'>"
        + f"<div class='psec' data-opt='nchart'>{n_chart}</div><div class='psec' data-opt='mchart'>{m_chart}</div></div>"
        + sec("table", "교과별 성적", overview_html.matrix(o))
        + "<div class='two'>"
        # 근거가 없으면 칸을 만들지 않는다(성적이 없거나 내려가는 학생에게 근거 없는 칭찬이 나가지 않게)
        + (sec("good", "잘하고 있는 점", "<ul class='l good'>" + "".join(f"<li>{E(x)}</li>" for x in good[:4]) + "</ul>") if good else "")
        + (sec("try", "더 해 볼 점", "<ul class='l try'>" + "".join(f"<li>{E(x)}</li>" for x in tries[:3]) + "</ul>") if tries else "")
        + "</div>"
        + sec("home", "가정에서 이렇게 도와주세요", "<div class='homes'>" + "".join(f"<div><b>{E(t)}</b>{E(b)}</div>" for t, b in tips) + "</div>")
        + sec("op", "담임 의견", f"<div class='note' contenteditable='true' spellcheck='false' data-ph='여기를 눌러 담임 의견을 적어 주세요(인쇄용, 저장되지 않음)'>{E(op_text)}</div>")
        + "<div class='foot'><span>모의고사는 전국연합학력평가, 내신은 학교 성적 자료로 계산 · 학생 본인 자료만 담음</span>"
          "<span data-opt='sign' class='sign'>학부모 확인 <span>&nbsp;</span> (서명)</span></div></div>")
    opts = "".join(f"<label><input type='checkbox' data-k='{k}'{' checked' if on else ''}> {E(t)}</label>" for k, t, on in OPTIONS)
    # 내용이 많아 A4(약 1120px)를 넘으면 글자·그래프를 함께 조금 줄여 한 장에 맞춘다(인쇄 직전에도 다시 맞춤)
    script = ("<script>(function(){const box=[...document.querySelectorAll('.opts input')];const P=document.getElementById('paper');"
              "function fit(){P.style.zoom='';P.style.minHeight='0';const h=P.scrollHeight;P.style.minHeight='';"
              "P.style.zoom=h>1110?String(Math.max(0.78,1110/h)):'';}"
              "function sync(){box.forEach(b=>document.querySelectorAll(`[data-opt='${b.dataset.k}']`).forEach(s=>{s.classList.toggle('off',!b.checked);"
              "s.style.display=b.checked?'':'none';}));fit();}box.forEach(b=>b.addEventListener('change',sync));"
              "P.addEventListener('input',fit);window.addEventListener('beforeprint',fit);sync();})();</script>")
    return (f"<div class='noprint'><h1>가정 통신문</h1><p class='sub'>넣을 내용을 고른 뒤 <b>Ctrl+P</b>(인쇄)로 종이나 PDF로 뽑으세요. "
            "인쇄 창에서 '배경 그래픽'을 켜면 색이 나옵니다. 담임 의견은 아래 종이에서 바로 고칠 수 있습니다(저장되지는 않습니다).</p></div>"
            f"<div class='rep'><aside class='card opts-col'><b>넣을 내용</b><div class='opts' style='margin-top:6px'>{opts}</div>"
            "<p class='sub' style='margin-top:10px'>상담 기록, 다른 학생과의 비교, 진학 추정은 넣지 않습니다.</p>"
            "<button class='btn' type='button' onclick='window.print()' style='margin-top:8px;width:100%'>인쇄하기</button></aside>"
            f"<div class='paper-wrap'>{paper}</div></div>{script}")
