"""상담 한 장(선생님용 A4). 상담 바로 전에 훑어보고, 상담하면서 적는 종이다. 학생에게 주는 종이가 아니다.

지난 약속 → 지금 위치 → 달라진 점 → 물어볼 것 → 관심 대학 → 오늘 적을 칸.
상담 기록은 볼 수 있는 선생님(지금 담임·학년부장·관리자)에게만 넣고, 인쇄할 때 뺄 수 있다.
"""
from __future__ import annotations

import html
import re
from datetime import date

import goals
import overview_html
import visuals

E = lambda s: html.escape("" if s is None else str(s))  # noqa: E731

CSS = """
.paper-wrap.sheet{margin-bottom:18px;break-after:page;page-break-after:always}.paper-wrap.sheet:last-of-type{break-after:auto;page-break-after:auto}
@media print{.paper-wrap.sheet{margin:0}}
.brief ul{margin:0;padding-left:18px}.brief li{margin:3px 0;line-height:1.5}
.brief .last{background:#fbe9f0;border-radius:10px;padding:10px 14px;line-height:1.6}
.brief .blank{border:1px solid #d9d5df;border-radius:10px;height:96px;padding:8px 12px;font-size:11.5px;color:#7a7f98}
.brief .vz{max-height:150px}
@media screen and (max-width:640px){.brief.paper{width:auto!important;min-height:0!important;padding:16px!important;zoom:1!important}.brief .two{grid-template-columns:1fr}.brief .kpis{grid-template-columns:1fr 1fr!important}}
.brief table{font-size:12px}.brief td,.brief th{padding:4px 6px;white-space:normal}
"""


def render(pf, ov, fs, dg, counsels, uni, targets, cards=(), notes=(), bare=False):
    """counsels: 볼 수 없으면 None. uni: visuals.univ_rows 결과. targets: {univs, memo}|None.
    cards: 관심 전형(goals.build). 있으면 관심 대학 표 대신 넣는다. notes: 학생 조사에서 볼 점(볼 수 있는 선생님에게만)."""
    cur = pf["enrollments"][-1]
    sec = lambda t, b, k="": f"<div class='psec'{f' data-opt={k}' if k else ''}><h5>{t}</h5>{b}</div>"  # noqa: E731
    last = ""
    if counsels is not None:
        if counsels:
            c = counsels[0]
            last = (f"<div class='last'><b>{E(c['day'])} · {E(c['target'])} · {E(c['topic'])}</b><br>"
                    + (f"약속: {E(c['agreed'])}" if c["agreed"] else "적어 둔 약속 없음")
                    + (f"<br>다음 확인일 {E(c['next_day'])}" if c["next_day"] else "") + "</div>")
        else:
            last = "<p style='margin:0'>첫 상담입니다(저장된 상담 기록 없음).</p>"
        last = sec("지난 상담에서", last, "last")
    downs = [f["text"] for f in fs if f["tone"] == "down"][:3]
    ups = [f["text"] for f in fs if f["tone"] == "up"][:3]
    li = lambda xs, no: "<ul>" + ("".join(f"<li>{E(x)}</li>" for x in xs) or f"<li>{no}</li>") + "</ul>"  # noqa: E731
    qs = [q["text"] + (" " + " / ".join(q["lines"][:2]) if q.get("lines") else "") for q in dg["questions"]][:3]
    pick = (targets or {}).get("univs") or []
    # 전형마다 한 줄. 의예·치의예처럼 따로 정한 기준은 종이가 넘치지 않게 뺀다(학생 카드에는 모두 있다)
    show = lambda r: [ln for ln in r["lines"] if "제외" in ln["label"] or not re.match("의예|치의예|약학부", ln["label"])]  # noqa: E731
    rows = "".join(f"<tr><td class='l'><b>{E(r['univ'])}</b> {r['type']}</td><td class='l'>{E(r['name'])}</td><td class='l'>"
                   + "<br>".join(f"{E(ln['label'])}: " + (f"{E(ln['count'])} · {E(ln['state'])}" if ln["count"] else "최저 없음") for ln in show(r))
                   + f"</td><td>{r['score']}</td></tr>" for r in sorted(uni, key=lambda r: pick.index(r["univ"]) if r["univ"] in pick else 99) if r["univ"] in pick)
    uni_t = (f"<table><tr><th class='l'>대학</th><th class='l'>전형</th><th class='l'>최저 맞춘 회차 · 마지막 모의</th><th>교과 점수</th></tr>{rows}</table>" if rows else
             "<p style='margin:0'>아직 고른 관심 대학이 없습니다. 학생 카드 '진학 참고'에서 고르면 여기 나옵니다.</p>")
    if cards:
        uni_t = goals.brief_table(cards)
    if targets and targets.get("memo"):
        uni_t += f"<p style='margin:4px 0 0'>희망 학과·메모: {E(targets['memo'])}</p>"
    paper = ("<div class='paper brief' id='paper'>"
             f"<div class='ptop'><div><div class='k'>상담 한 장 · 선생님용</div><h4>{E(pf['name'])}</h4></div>"
             f"<div class='who'>{cur['year']}학년도 {cur['grade']}학년 {cur['class']}반 {cur['number']}번<br>{date.today():%Y년 %m월 %d일}</div></div>"
             + last + sec("지금", overview_html.kpis(ov, ranks=False) + visuals.position(ov))
             + "<div class='two'>" + sec("살펴볼 것", li(downs, "특별히 살펴볼 점이 없습니다.")) + sec("먼저 칭찬할 것", li(ups, "꾸준히 이어 온 점을 찾아 이야기해 주세요.")) + "</div>"
             + sec("물어볼 것", li(qs, "요즘 가장 어렵게 느끼는 과목이 무엇인지 먼저 물어보세요."))
             + (sec("학생 조사에서", "<ul>" + "".join(f"<li>{E(x)}</li>" for x in notes) + "</ul>", "survey") if notes else "")
             + sec("관심 전형" if cards else "관심 대학", uni_t)
             + "<div class='two'>" + sec("오늘 나눈 이야기", "<div class='blank'></div>") + sec("다음까지 약속", "<div class='blank'>다음 확인일 &nbsp;&nbsp;&nbsp;&nbsp;월 &nbsp;&nbsp;&nbsp;&nbsp;일</div>") + "</div>"
             "<div class='foot'><span>선생님만 보는 종이입니다. 다 쓰면 파쇄해 주세요. 내용은 학생 카드 '의견 · 상담'에 옮겨 적으면 다음 상담 때 다시 나옵니다.</span></div></div>")
    if bare:                       # 반 전체 인쇄: 종이만 돌려준다
        return paper.replace(" id='paper'", "", 1)
    opt = ("<label><input type='checkbox' id='nolast' checked> 지난 상담 내용 넣기</label>" if counsels is not None else "")
    return (f"<div class='noprint' style='display:flex;justify-content:space-between;align-items:flex-end;gap:12px;flex-wrap:wrap'><div><h1>상담 한 장</h1>"
            f"<p class='sub'>상담 전에 훑어보고, 상담하면서 적는 종이입니다.</p></div><div class='opts' style='display:flex;gap:14px;align-items:center'>{opt}"
            "<button class='btn' type='button' onclick='window.print()'>인쇄하기</button></div></div>"
            f"<div class='paper-wrap'>{paper}</div>"
            "<script>(function(){const P=document.getElementById('paper'),b=document.getElementById('nolast');"
            "function fit(){P.style.zoom='';P.style.minHeight='0';if(innerWidth<=640&&!matchMedia('print').matches)return;const h=P.scrollHeight;P.style.minHeight='';P.style.zoom=h>1110?String(Math.max(.72,1110/h)):'';}"
            "if(b)b.addEventListener('change',()=>{document.querySelector(\"[data-opt='last']\").style.display=b.checked?'':'none';fit();});"
            "window.addEventListener('beforeprint',fit);fit();})();</script>")


def render_all(title, papers, has_last=True):
    """반 전체 인쇄. papers: render(..., bare=True)로 만든 종이들. 학생마다 한 장씩 끊어 찍는다."""
    opt = "<label><input type='checkbox' id='nolast' checked> 지난 상담 내용 넣기</label>" if has_last else ""
    return (f"<div class='noprint' style='display:flex;justify-content:space-between;align-items:flex-end;gap:12px;flex-wrap:wrap'><div><h1>{E(title)}</h1>"
            f"<p class='sub'>학생마다 상담 한 장을 번호순으로 이었습니다. 모두 {len(papers)}장입니다. 선생님만 보는 종이이니 다 쓰면 파쇄해 주세요.</p></div>"
            f"<div class='opts' style='display:flex;gap:14px;align-items:center'>{opt}"
            "<button class='btn pri' type='button' onclick='window.print()'>모두 인쇄하기</button></div></div>"
            + "".join(f"<div class='paper-wrap sheet'>{p}</div>" for p in papers)
            + "<script>(function(){const Ps=[...document.querySelectorAll('.paper.brief')],b=document.getElementById('nolast');"
            "function fit(){for(const P of Ps){P.style.zoom='';P.style.minHeight='0';if(innerWidth<=640&&!matchMedia('print').matches){P.style.minHeight='';continue;}"
            "const h=P.scrollHeight;P.style.minHeight='';P.style.zoom=h>1110?String(Math.max(.72,1110/h)):'';}}"
            "if(b)b.addEventListener('change',()=>{document.querySelectorAll(\"[data-opt='last']\").forEach(e=>e.style.display=b.checked?'':'none');fit();});"
            "window.addEventListener('beforeprint',fit);fit();})();</script>")
