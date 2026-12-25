"""분석 결과를 한눈에 보여 주는 그림 모음(학생 카드·반 화면). 저장된 자료만 쓰고 새로 추측하지 않는다.

- position: 학년 안 위치(내신·모의를 같은 0~100% 자에)
- balance: 교과별로 자기 평균보다 좋은지 나쁜지(내신·모의를 따로)
- goal: 남은 학기에 몇 등급을 받아야 목표 내신이 되나(학점 반영, 고3 1학기까지)
- univ_table: 대학별 최저·교과 점수·선배 기록 비교표
- class_map: 반 학생 내신 × 모의 분포
내신은 로즈, 모의는 네이비로 화면 전체와 같다.
"""
from __future__ import annotations

import html
import statistics

AREAS = ("국어", "수학", "영어", "한국사", "사회", "과학")
E = lambda s: html.escape("" if s is None else str(s))  # noqa: E731

CSS = """
.vz text{font-size:12px}
.pos{margin-top:2px}.posr{display:grid;grid-template-columns:86px minmax(0,1fr) 82px;column-gap:14px;align-items:center;padding:7px 0}
.posr>b{font-size:14px}.posr .v{text-align:right;font-variant-numeric:tabular-nums}.posr small{grid-column:2/-1;color:var(--muted);font-size:12.5px;margin-top:3px}
.posr .trk{height:10px;border-radius:5px;background:var(--sunk);position:relative}
.posr .trk i{position:absolute;inset:0 auto 0 0;border-radius:5px;opacity:.35}
.posr .trk u{position:absolute;top:50%;width:16px;height:16px;margin:-8px 0 0 -8px;border-radius:50%;border:2px solid var(--surface);box-sizing:border-box}
.posr.ax{padding:0 0 2px}.posr .ticks{position:relative;height:16px;font-size:11.5px;color:var(--muted)}
.posr .ticks i{position:absolute;font-style:normal;transform:translateX(-50%);white-space:nowrap}
.posr .ticks i:first-child{transform:none}.posr .ticks i:last-child{transform:translateX(-100%)}
@media (max-width:640px){.posr{grid-template-columns:74px minmax(0,1fr) 70px;column-gap:8px}.posr>b{font-size:13px}}
.sp{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,128px),1fr));gap:10px;margin:0 0 14px}
.sp .card{padding:12px 14px}.sp .hd{display:flex;justify-content:space-between;align-items:baseline}.sp .hd b{font-size:14px}
.sp .hd span{font-family:"Noto Serif KR","Batang",serif;font-size:22px;font-weight:700;font-variant-numeric:tabular-nums}
.sp svg text{font-size:10.5px}.sp .cap{font-size:11.5px;color:var(--muted);margin-top:2px}
.vz .strong{fill:var(--ink);font-weight:700}
.vz a:hover circle,.vz a:focus circle{stroke:var(--ink);stroke-width:2.5}
.goal input[type=range]{width:100%;accent-color:var(--rose)}
.goal .now{font-family:"Noto Serif KR","Batang",serif;font-size:30px;font-weight:700;font-variant-numeric:tabular-nums}
.goal,.goal+.card,.two>.card{min-width:0}.goal table{margin-top:10px;width:100%}.goal td,.goal th{white-space:normal}.lev td,.lev th{white-space:normal}
.ucmp td,.ucmp th{padding:7px 8px}
.ucmp td{white-space:normal;vertical-align:middle}.ucmp .dots{white-space:nowrap}.ucmp td.l{min-width:92px}.ucmp td[class='l']:not([rowspan]){min-width:170px}
.ubar{display:flex;gap:6px;flex-wrap:wrap;margin:8px 0}.ubar button{font:inherit;font-size:13.5px;font-weight:600;padding:6px 14px;border-radius:99px;border:1px solid var(--line);background:var(--surface);color:var(--ink);cursor:pointer}
.ubar button[aria-pressed=true]{background:var(--ink);color:var(--surface);border-color:var(--ink)}
.ucmp tr.pick td{background:var(--rose-soft)}.ucmp input{accent-color:var(--rose);width:17px;height:17px}
.ucmp tr[data-go]{cursor:pointer}.ucmp .nw{white-space:nowrap}.rfilter select,.rfilter input{width:auto;margin:0}.ucmp .ph{display:none}
@media (max-width:640px){.ucmp .np{display:none}.ucmp .ph{display:block;font-size:12.5px}.ucmp td,.ucmp th{padding:6px 5px}.ucmp td.l{min-width:62px}.ucmp td[class='l']:not([rowspan]){min-width:128px}}
.dots{display:inline-flex;gap:4px;vertical-align:middle}
.dots i{width:17px;height:17px;border-radius:50%;display:inline-flex;align-items:center;justify-content:center;font-style:normal;font-size:10px;font-weight:700;
  border:1.5px solid var(--line);color:var(--muted)}
.dots i.un{border-style:dashed}.dots i.ok{background:var(--navy);border-color:var(--navy);color:var(--surface)}
.top3{list-style:none;margin:12px 0 0;padding:0;display:grid;gap:8px;grid-template-columns:repeat(auto-fit,minmax(min(100%,250px),1fr))}
.top3 li{padding:11px 14px;border-radius:12px;border:1px solid var(--line);background:var(--surface);font-size:14px;line-height:1.5}
.top3 li b{display:block;font-size:12px}
.top3 li.down b{color:var(--warn-ink)}.top3 li.up b{color:var(--good)}.top3 li.info b{color:var(--muted)}
.pn{display:flex;gap:6px;align-items:center;flex-wrap:wrap}
.find{display:flex;gap:6px}.find input[type=text]{width:140px;padding:5px 10px;font-size:13px}
.kpi .t,.sub,.verdict,.facts li,.top3 li,h1,h2,h3{word-break:keep-all;overflow-wrap:anywhere}
"""


# ---------- 학년 안 위치 ----------

def position(o, min_n=30):
    """상위 몇 %인지. 왼쪽이 하위, 오른쪽이 상위. 기준 집단을 줄마다 밝힌다. 글자 크기가 화면 너비와 함께 줄지 않도록 그림(svg)이 아니라 글과 막대로 만든다."""
    rows = []
    p, mp, lm = o["pos"], o["mock_pos"], o["last_mock"]
    if p:
        rows.append(("내신", "var(--rose)", p["top"], "부산 고2 분포로 추정" if p.get("estimated") else f"우리 학교 {p['n']}명 안에서"))
    if mp and mp["n"] >= min_n:
        rows.append(("모의 · 교내", "var(--navy)", mp["top"], f"{lm['label']} 저장된 {mp['n']}명 안에서"))
    if lm and lm["pct"] is not None:
        rows.append(("모의 · 전국", "var(--navy)", 100 - lm["pct"], f"{lm['label']} 국·수·탐 백분위 평균"))
    if not rows:
        return ""
    h = ("<div class='posr ax'><span></span><div class='ticks'><i style='left:0'>맨 아래</i><i style='left:50%'>가운데</i><i style='left:100%'>맨 위</i></div><span></span></div>")
    for name, color, top, note in rows:
        x = max(0, min(100, 100 - top))
        h += (f"<div class='posr'><b>{E(name)}</b><div class='trk' title='{E(name)} 상위 {top:.0f}%'><i style='width:{x:.1f}%;background:{color}'></i>"
              f"<u style='left:{x:.1f}%;background:{color}'></u></div><b class='v'>상위 {top:.0f}%</b><small>{E(note)}</small></div>")
    return (f"<div class='card'><b>지금 위치</b><p class='sub' style='margin:2px 0 4px'>오른쪽으로 갈수록 앞선 위치입니다. "
            f"줄마다 견준 집단이 다릅니다.</p><div class='pos'>{h}</div></div>")


# ---------- 교과 균형 ----------

def balance(o):
    """교과마다 자기 평균과의 차이. 오른쪽(초록 쪽)이 자기 평균보다 좋은 교과."""
    recent = [m["avg"] for m in o["mocks"] if m["avg"] is not None][-4:]
    m_all = statistics.mean(recent) if recent else None

    def panel(title, color, base, key, step, span):
        rs = [(r["area"], r[key]) for r in o["rows"] if r[key] is not None]
        if base is None or not rs:
            return ""
        W, L, R, rh, T = 340, 52, 40, 28, 20
        mid = L + (W - L - R) / 2
        half = (W - L - R) / 2
        H = T + rh * len(rs)
        s = f"<svg class='vz' viewBox='0 0 {W} {H}' role='img' aria-label='{E(title)}'>"
        s += f"<text x='{mid}' y='11' text-anchor='middle'>내 평균 {base:.2f}</text>"
        for sg in (-1, 1):
            x = mid + sg * half * step / span
            s += f"<line x1='{x:.1f}' x2='{x:.1f}' y1='{T}' y2='{H}' stroke='var(--grid)' stroke-dasharray='3 3'/>"
        for i, (a, g) in enumerate(rs):
            d = max(-span, min(span, base - g))          # +면 자기 평균보다 좋은 등급
            y = T + rh * i + rh / 2
            w = abs(d) / span * half
            x = mid if d >= 0 else mid - w
            s += (f"<text x='0' y='{y + 4}' style='fill:var(--ink-2)'>{E(a)}</text>"
                  f"<rect x='{x:.1f}' y='{y - 7}' width='{max(w, 1):.1f}' height='14' rx='3' fill='{color}' opacity='{1 if abs(d) >= step else .45}'>"
                  f"<title>{E(a)} {g:.2f}등급 · 내 평균보다 {abs(base - g):.2f}등급 {'좋음' if base >= g else '낮음'}</title></rect>"
                  f"<text class='strong' x='{W}' y='{y + 4}' text-anchor='end'>{g:.1f}</text>")
        s += f"<line x1='{mid}' x2='{mid}' y1='{T - 4}' y2='{H}' stroke='var(--ink-2)'/></svg>"
        return f"<div class='card'><b>{E(title)}</b><p class='sub' style='margin:2px 0 6px'>← 낮은 교과 · 좋은 교과 → (점선 {step:g}등급 차이)</p>{s}</div>"
    a = panel("내신 교과 균형 (5등급)", "var(--rose)", o["overall"], "naesin", 0.5, 2.0)
    b = panel("모의 교과 균형 (9등급 · 최근 4회)", "var(--navy)", m_all, "mock", 1.0, 3.0)
    return f"<div class='two'>{a}{b}</div>" if a or b else ""


# ---------- 목표 내신 ----------

LAST_TERM = (3, 1)       # 수시에 들어가는 마지막 학기


def goal_data(table):
    """지금까지 합(등급×학점)·학점, 남은 학기 수(고3 1학기까지), 학기당 학점(지금까지 평균)."""
    done = [t for t in table if t["avg"] is not None]
    pairs = [(g, c) for t in done for g, c in t["pairs"] if g and c]
    if not pairs or any(g > 5 for g, _ in pairs):
        return None
    last = max((t["school_grade"], t["semester"]) for t in done)
    terms = [(g, s) for g in (1, 2, 3) for s in (1, 2) if last < (g, s) <= LAST_TERM]
    w = sum(c for _, c in pairs)
    return {"sum": sum(g * c for g, c in pairs), "w": w, "per": w / len(done), "left": len(terms),
            "terms": [f"고{g} {s}학기" for g, s in terms], "recent": done[-1]["avg"], "now": sum(g * c for g, c in pairs) / w}


def need(d, target):
    """목표 전체 평균이 되려면 남은 학기에 받아야 할 평균 등급. (값, 상태)"""
    left = d["per"] * d["left"]
    x = (target * (d["w"] + left) - d["sum"]) / left
    if x < 1 - 1e-9:
        return None, "남은 학기를 모두 1등급으로 받아도 닿지 않습니다"
    if x >= 5:
        return 5.0, "이미 넉넉합니다"
    return x, ""


def goal(o):
    d = goal_data(o["table"])
    if not d or not d["left"]:
        return ""
    left = d["per"] * d["left"]
    best = (d["sum"] + left) / (d["w"] + left)
    keep = (d["sum"] + d["recent"] * left) / (d["w"] + left)
    targets = [t / 10 for t in range(10, 50) if t % 5 in (0,) or t in (12, 17, 22, 27)]
    targets = [t for t in targets if best - 0.3 <= t <= d["now"] + 0.25][-6:]
    rows = ""
    for t in targets:
        x, why = need(d, t)
        rows += (f"<tr><td><b>{t:.1f}</b></td><td>{f'<b>{x:.2f}</b>등급' if x is not None and not why else E(why)}</td>"
                 f"<td class='na'>{'' if x is None or why else ('지금보다 어려움' if x < d['recent'] - 0.1 else ('최근 학기만큼' if x <= d['recent'] + 0.1 else '최근 학기보다 여유'))}</td></tr>")
    return (f"<div class='card goal'><b>목표 내신 계산</b><p class='sub' style='margin:2px 0 8px'>수시에 들어가는 고3 1학기까지 "
            f"{d['left']}개 학기({E(' · '.join(d['terms']))})가 남았습니다. 남은 학기 학점은 지금까지와 같다고(학기당 {d['per']:.0f}학점) 두었습니다.</p>"
            f"<label for='gr'>남은 학기 평균을 이만큼 받으면: <b id='gv'>{d['recent']:.1f}</b>등급</label>"
            f"<input id='gr' type='range' min='1' max='5' step='0.1' value='{d['recent']:.1f}' data-s='{d['sum']:.4f}' data-w='{d['w']:g}' data-l='{left:.4f}'>"
            f"<div>전체 평균 <span class='now' id='go'>{(d['sum'] + round(d['recent'], 1) * left) / (d['w'] + left):.2f}</span>등급 "
            f"<span class='sub'>(지금 {d['now']:.2f} · 최근 학기처럼 받으면 {keep:.2f} · 모두 1등급이면 {best:.2f})</span></div>"
            + (f"<div style='overflow-x:auto'><table><tr><th>목표 전체 평균</th><th>남은 학기에 필요한 평균</th><th>견주면</th></tr>{rows}</table></div>" if rows else "")
            + "<script>(function(){const r=document.getElementById('gr');r.addEventListener('input',()=>{const d=r.dataset,v=+r.value;"
              "document.getElementById('gv').textContent=v.toFixed(1);"
              "document.getElementById('go').textContent=((+d.s+v*+d.l)/(+d.w+ +d.l)).toFixed(2);});})();</script></div>")


# ---------- 대학 비교표 ----------

def _dots(hist):
    return "<span class='dots'>" + "".join(
        f"<i class='{'ok' if h['ok'] else ('un' if h['ok'] is None else '')}' title='{E(h['label'])} · {E(h['how'])}'>{'✓' if h['ok'] else ('?' if h['ok'] is None else '✕')}</i>" for h in hist) + "</span>"


def univ_rows(a, kyo=None, pnu_res=None, al=None) -> list[dict]:
    """전형마다 한 줄. 최저·교과 점수·선배 기록은 그 전형의 것만 넣는다(다른 전형 값을 한 줄에 섞으면 잘못 읽는다).
    [{univ, type:'교과'|'종합', name, lines:[{label, text, hist, count, state}], score(교과만), near_n, near_ok, first}]
    선배 기록은 전형유형까지만 알 수 있어, 같은 대학·같은 유형의 첫 줄(first)에만 넣는다."""
    import admissions
    out, seen = [], set()
    for u in admissions.UNIVS:
        for g in a["groups"]:
            r = g["r"]
            kind = {"학생부교과": "교과", "학생부종합": "종합"}.get(r["track"])
            if r["univ"] != u or not kind:
                continue
            first = (u, kind) not in seen
            seen.add((u, kind))
            lines = []
            for ln in g["lines"]:
                if ln["rule"] is None:
                    lines.append({"label": ln["label"], "text": "최저 없음", "hist": [], "count": "", "state": "최저 없음"})
                    continue
                last = next((h for h in reversed(ln["hist"]) if h["ok"] is not None), None)
                state = "—" if not last else "맞춤" if last["ok"] else (f"{ln['short']:g}등급 모자람" if ln["short"] else "못 맞춤")
                lines.append({"label": ln["label"], "text": ln["text"], "hist": ln["hist"], "count": f"{ln['met']}/{ln['n']}" if ln["n"] else "모의 없음", "state": state})
            d = {"univ": u, "type": kind, "name": r["name"], "lines": lines, "first": first, "score": "<span class='na'>—</span>"}
            k = (kyo or {}).get("by", {}).get(u)
            if kind == "교과" and first:         # 교과 점수는 그 대학의 대표 교과전형 식으로 계산한 값이다
                if u == "부산대" and pnu_res and pnu_res.get("ok") and pnu_res.get("gyogwa"):
                    d["score"] = f"{pnu_res['gyogwa']['score']:.2f} / 80"
                elif k and k["status"] == "score" and k["score"] is not None:
                    d["score"] = f"{k['score']:.2f} / {k['max']:g}"
                elif k and k["status"] == "score":      # 인문·자연마다 점수가 다른 대학(국민대·인천대·전북대)
                    d["score"] = "<span class='na'>계열별(대학 탭)</span>"
                elif k and k["status"] == "avg":
                    d["score"] = "<span class='na'>점수표 미공개</span>"
            s = [x for x in (al or {}).get("by_pane", {}).get(u) or [] if kind in x["track"]] if first else []
            d.update(near_n=sum(x["near_n"] for x in s), near_ok=sum(x["near_ok"] for x in s))
            out.append(d)
    return out


FEW = 5            # 선배 사례가 이보다 적으면 비율로 읽히지 않게 건수로 적는다


def _near(r):
    if not r["near_n"]:
        return "<span class='na'>—</span>"
    return f"{r['near_ok']} / {r['near_n']}" if r["near_n"] >= FEW else f"사례 {r['near_n']}건<br><span class='na' style='font-size:11.5px'>합격 {r['near_ok']}</span>"


def _track_table(rows, kind, picks, al_total, form):
    trs, by = "", {}
    for r in rows:
        if r["type"] == kind:
            by.setdefault(r["univ"], []).append(r)
    for u in sorted(by, key=lambda x: x not in picks):
        on, total = u in picks, sum(len(r["lines"]) for r in by[u])
        cls = f" data-go='{E(u)}'" + (" class=pick" if on else "")
        box = (f"<input form='tgt' type='checkbox' name='univ' value='{E(u)}' aria-label='{E(u)} 관심 대학'{' checked' if on else ''}>" if form else ('★' if on else ''))
        lead = (f"<td rowspan='{total}'>{box}</td><td class='l' rowspan='{total}'><button type='button' class='linkbtn' style='padding:0'><b>{E(u)}</b></button></td>")
        for r in by[u]:
            n = len(r["lines"])
            for i, ln in enumerate(r["lines"]):
                one = lambda c: f"<td class='nw' rowspan='{n}'>{c}</td>" if i == 0 else ""  # noqa: E731, B023
                trs += (f"<tr{cls}>{lead}" + (f"<td class='l' rowspan='{n}'>{E(r['name'])}</td>" if i == 0 else "")
                        + (f"<td class='l na' colspan='3'>최저 없음 · {E(ln['label'])}</td>" if not ln["count"] else
                           f"<td class='l'>{E(ln['label'])}<br><span class='na' style='font-size:11.5px'>{E(ln['text'])}</span><span class='ph'><b>{E(ln['count'])}</b> · {E(ln['state'])}</span></td>"
                           f"<td class='np'>{_dots(ln['hist'])}<br><span class='na' style='font-size:11.5px'>{E(ln['count'])}</span></td><td class='nw np'>{E(ln['state'])}</td>")
                        + (one(r["score"]) if kind == "교과" else "") + "</tr>")
                if lead and al_total:      # 선배 기록은 그 대학의 같은 유형 전체에 하나
                    trs = trs[:-5] + f"<td rowspan='{total}'>{_near(by[u][0])}</td></tr>"
                lead = ""
    return (f"<div style='overflow-x:auto'><table class='ucmp'><tr><th>관심</th><th class='l'>대학</th><th class='l'>전형</th><th class='l'>모집단위와 수능 최저</th><th class='np'>최근 모의</th><th class='np'>마지막 회차</th>"
            + ("<th>교과 점수</th>" if kind == "교과" else "")
            + (f"<th>비슷한 내신 선배<br>{kind} 합격 / 지원</th>" if al_total else "") + f"</tr>{trs}</table></div>")


def univ_table(rows, picks=(), al_total=False, form=None):
    """대학 탭을 하나씩 누르지 않고 먼저 견준다. 교과·종합·농어촌을 나누어 보고, 줄을 누르면 그 대학 탭이 열린다.
    form: 관심 대학을 고칠 수 있으면 {tok, uid, memo}."""
    import rural
    import univinfo
    picks = list(picks)
    save = ""
    if form:
        save = (f"<form method='post' action='/target' id='tgt' style='display:flex;gap:8px;flex-wrap:wrap;align-items:flex-end;margin-top:10px'>{form['tok']}"
                f"<label style='flex:1 1 240px;margin:0'>희망 학과·메모<input type='text' name='memo' maxlength='200' value='{E(form['memo'])}' placeholder='예: 간호학과, 부산권 우선'></label>"
                "<button class='btn' type='submit'>관심 대학 저장</button></form>")
    elif picks:
        save = "<p class='sub' style='margin:6px 0 0'>★ 담임 선생님이 저장한 관심 대학</p>"
    dots = "동그라미는 최근 모의고사 순서이고 ✓가 맞춘 회차, ?는 성적이 없어 모르는 회차입니다. 고1·2 학력평가에는 졸업생이 없어 수능에서는 더 어려울 수 있습니다. "
    pick = "왼쪽 칸에 표시하고 저장하면 관심 대학이 맨 위로 오고 상담 한 장에 나옵니다." if form else ""
    views = (("교과", "학생부교과", f"<p class='sub' style='margin:2px 0 8px'>{dots}교과 점수는 대학마다 만점과 식이 달라 <b>대학끼리 견주는 숫자가 아닙니다</b>. {pick}</p>"
              + _track_table(rows, "교과", picks, al_total, form)),
             ("종합", "학생부종합", f"<p class='sub' style='margin:2px 0 8px'>종합전형은 서류를 함께 보므로 <b>내신만으로 정해지지 않습니다</b>. {dots}{pick}</p>"
              + _track_table(rows, "종합", picks, al_total, form)),
             ("농어촌", "농어촌", rural.table_html(picks)),
             ("정보", "대학 정보", univinfo.table_html(picks)))
    bar = "".join(f"<button type='button' data-v='{k}' aria-pressed='{str(k == '교과').lower()}'>{t}</button>" for k, t, _ in views)
    panes = "".join(f"<div class='uview' data-v='{k}'{'' if k == '교과' else ' hidden'}>{b}</div>" for k, _, b in views)
    return (f"<div class='card' style='margin-top:12px'><b>대학 한눈에 견주기</b><div class='ubar' role='group' aria-label='전형 종류'>{bar}</div>{panes}{save}</div>"
            "<script>(function(){const bs=[...document.querySelectorAll('.ubar button')];bs.forEach(b=>b.addEventListener('click',()=>{"
            "bs.forEach(x=>x.setAttribute('aria-pressed',x===b));document.querySelectorAll('.uview').forEach(v=>v.hidden=v.dataset.v!==b.dataset.v);}));"
            # 같은 대학 칸이 교과·종합 두 표에 있으니 함께 켜고 끈다
            "document.querySelectorAll('.ucmp input[name=univ]').forEach(c=>c.addEventListener('change',()=>document.querySelectorAll('.ucmp input[name=univ]')"
            ".forEach(o=>{if(o.value===c.value)o.checked=c.checked;})));"
            "document.querySelectorAll('.ucmp tr[data-go]').forEach(t=>t.addEventListener('click',e=>{if(e.target.matches('input'))return;"
            "const b=[...document.querySelectorAll('.univbar button')].find(x=>x.dataset.univ===t.dataset.go);"
            "if(b){b.click();b.closest('.univbar').scrollIntoView({block:'start',behavior:'smooth'});}}));})();</script>")


# ---------- 반 분포 ----------

def class_map(rows):
    """가로 내신 전체 평균(5등급), 세로 모의 최근 평균(9등급). 둘 다 바깥(오른쪽·위)이 좋은 쪽. 점선은 반 가운데값."""
    pts = [(r["naesin_all"], r["mock_now"], r["m"]) for r in rows if r.get("naesin_all") is not None and r["mock_now"] is not None]
    if len(pts) < 5:
        return ""
    W, H, L, R, T, B = 560, 400, 34, 14, 26, 40
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    x0, x1 = max(1, min(xs) - .3), min(5, max(xs) + .3)
    y0, y1 = max(1, min(ys) - .5), min(9, max(ys) + .5)
    X = lambda v: W - R - (W - L - R) * (v - x0) / (x1 - x0)  # noqa: E731
    Y = lambda v: T + (H - T - B) * (v - y0) / (y1 - y0)  # noqa: E731
    mx, my = statistics.median(xs), statistics.median(ys)
    s = f"<svg class='vz' viewBox='0 0 {W} {H}' role='img' aria-label='반 학생 내신과 모의 분포'>"
    for v in range(1, 6):
        if x0 <= v <= x1:
            s += f"<line x1='{X(v):.1f}' x2='{X(v):.1f}' y1='{T}' y2='{H - B}' stroke='var(--grid)'/><text x='{X(v):.1f}' y='{H - B + 16}' text-anchor='middle'>{v}</text>"
    for v in range(1, 10):
        if y0 <= v <= y1:
            s += f"<line x1='{L}' x2='{W - R}' y1='{Y(v):.1f}' y2='{Y(v):.1f}' stroke='var(--grid)'/><text x='{L - 8}' y='{Y(v) + 4:.1f}' text-anchor='end'>{v}</text>"
    s += (f"<line x1='{X(mx):.1f}' x2='{X(mx):.1f}' y1='{T}' y2='{H - B}' stroke='var(--muted)' stroke-dasharray='5 4'/>"
          f"<line x1='{L}' x2='{W - R}' y1='{Y(my):.1f}' y2='{Y(my):.1f}' stroke='var(--muted)' stroke-dasharray='5 4'/>"
          f"<text x='{L + 6}' y='{T - 10}'>모의가 더 좋은 편</text><text x='{W - R}' y='{T - 10}' text-anchor='end'>둘 다 좋은 편</text>"
          f"<text x='{L + 6}' y='{H - B - 8}'>둘 다 낮은 편</text><text x='{W - R - 4}' y='{H - B - 8}' text-anchor='end'>내신이 더 좋은 편</text>"
          f"<text x='{(L + W - R) / 2}' y='{H - 4}' text-anchor='middle'>내신 전체 평균(5등급) · 오른쪽이 좋음</text>")
    pos = [[X(a), Y(b)] for a, b, _ in pts]
    for _ in range(60):                 # 겹친 점은 조금씩 밀어 번호가 보이게 한다
        moved = False
        for i in range(len(pos)):
            for j in range(i):
                dx, dy = pos[i][0] - pos[j][0], pos[i][1] - pos[j][1]
                d = (dx * dx + dy * dy) ** .5
                if d < 23:
                    ux, uy = (dx / d, dy / d) if d > .01 else (1, 0)
                    k = (23 - d) / 2
                    pos[i][0] += ux * k; pos[i][1] += uy * k; pos[j][0] -= ux * k; pos[j][1] -= uy * k  # noqa: E702
                    moved = True
        if not moved:
            break
    for (a, b, m), (x, y) in zip(pts, pos):
        x, y = max(L + 11, min(W - R - 11, x)), max(T + 11, min(H - B - 11, y))
        s += (f"<a href='/student?uid={E(m['uid'])}'><circle cx='{x:.1f}' cy='{y:.1f}' r='11' fill='var(--surface)' stroke='var(--navy)' stroke-width='1.6'/>"
              f"<text class='strong' x='{x:.1f}' y='{y + 4:.1f}' text-anchor='middle' style='font-size:11px'>{m['number']}</text>"
              f"<title>{m['number']}. {E(m['name'])} · 내신 {a:.2f} · 모의 {b:.1f}</title></a>")
    skipped = len(rows) - len(pts)
    return ("<div class='card' style='margin-top:14px'><b style='font-size:17px'>내신과 모의, 어느 쪽이 앞서나</b>"
            "<p class='sub' style='margin:2px 0 8px'>동그라미 속 숫자는 번호입니다. 점선은 우리 반 가운데값입니다. "
            "수시·정시 가운데 무엇을 먼저 이야기할지 고를 때 참고하세요. 유불리를 정해 주는 그림은 아닙니다."
            + (f" 내신이나 모의가 없는 {skipped}명은 빠졌습니다." if skipped else "")
            + f"</p><div style='max-width:680px;margin:0 auto'>{s}</svg></div></div>")


# ---------- 내신 교과별 흐름(작은 그림 여러 개) ----------

def naesin_sparks(table):
    """교과마다 학기별 석차등급의 흐름. 표를 읽기 전에 어느 교과가 움직였는지 먼저 보이게 한다."""
    T = [t for t in table if t["avg"] is not None]
    if not T:
        return ""
    scale = max(t["scale"] for t in T)
    W, H, L, R, Tp, B = 150, 62, 6, 6, 8, 14
    cards = ""
    for a in ("전체",) + tuple(AREAS):
        vals = [(t["avg"] if a == "전체" else t["areas"].get(a)) for t in T]
        have = [(i, v) for i, v in enumerate(vals) if v is not None]
        if not have:
            continue
        X = lambda i: L + (W - L - R) * (i + 0.5) / len(T)  # noqa: E731
        Y = lambda v: Tp + (H - Tp - B) * (v - 1) / (scale - 1)  # noqa: E731
        g = f"<svg viewBox='0 0 {W} {H}' role='img' aria-label='{E(a)} 내신 등급 흐름'>"
        g += f"<line x1='{L}' x2='{W - R}' y1='{Y(1):.1f}' y2='{Y(1):.1f}' stroke='var(--grid)'/><line x1='{L}' x2='{W - R}' y1='{Y(scale):.1f}' y2='{Y(scale):.1f}' stroke='var(--grid)'/>"
        if len(have) > 1:
            g += "<path d='" + "".join(("L" if k else "M") + f"{X(i):.1f},{Y(v):.1f}" for k, (i, v) in enumerate(have)) + "' fill='none' stroke='var(--rose)' stroke-width='2' stroke-linejoin='round'/>"
        for i, v in have:
            last = i == have[-1][0]
            g += (f"<circle cx='{X(i):.1f}' cy='{Y(v):.1f}' r='{4.5 if last else 3.2}' fill='var(--rose)' stroke='var(--surface)' stroke-width='1.6'>"
                  f"<title>{E(T[i]['label'])} {v:.2f}등급</title></circle>")
        for i, t in enumerate(T):
            g += f"<text x='{X(i):.1f}' y='{H - 2}' text-anchor='middle'>{t['school_grade']}-{t['semester']}</text>"
        now, was = have[-1][1], have[-2][1] if len(have) > 1 else None
        d = (was - now) if was is not None else 0
        cap = ("첫 학기" if was is None else "지난 학기와 같음" if abs(d) < 0.05 else
               f"<span class='{'up' if d > 0 else 'down'}'>{'▲' if d > 0 else '▼'} {abs(d):.2f}</span> 지난 학기보다")
        cards += (f"<div class='card'><div class='hd'><b>{E(a)}</b><span>{now:.2f}</span></div>{g}</svg><div class='cap'>{cap}</div></div>")
    return ("<h3>교과별 흐름</h3><p class='sub'>학기말 석차등급(" + str(scale) + "등급제, 학점 반영)입니다. 위쪽이 1등급이고, 큰 숫자는 가장 최근 학기입니다. 가로축은 학년-학기입니다.</p>"
            f"<div class='sp'>{cards}</div>")


# ---------- 선배 지원 점 그림 ----------

MIN_DOTS = 5       # 이보다 적으면 점으로 그리지 않는다(누구인지 짐작될 수 있고, 모양으로 읽으면 틀리기 쉽다)


def alumni_dots(rows, eq):
    """rows: [{track, points:[(내신 9등급, '합격'|'불합격')]}]. 전형마다 한 줄. ●합격 ×불합격, 세로선은 이 학생."""
    rows = [r for r in rows if len(r.get("points") or []) >= MIN_DOTS]
    if not rows:
        return ""
    every = [g for r in rows for g, _ in r["points"]] + ([eq] if eq is not None else [])
    x0, x1 = max(1, min(every) - .3), min(9, max(every) + .3)
    W, L, R, T, rh = 720, 130, 14, 30, 44
    H = T + rh * len(rows) + 22
    X = lambda g: L + (W - L - R) * (x1 - g) / (x1 - x0)  # noqa: E731
    s = f"<svg class='vz' viewBox='0 0 {W} {H}' role='img' aria-label='선배 지원 결과 분포'>"
    for g in range(1, 10):
        if x0 <= g <= x1:
            s += (f"<line x1='{X(g):.1f}' x2='{X(g):.1f}' y1='{T}' y2='{H - 20}' stroke='var(--grid)'/>"
                  f"<text x='{X(g):.1f}' y='{H - 5}' text-anchor='middle'>{g}등급</text>")
    for i, r in enumerate(rows):
        y = T + rh * i + rh / 2
        s += (f"<text class='strong' x='0' y='{y - 1:.0f}'>{E(r['track'])[:12]}</text><text x='0' y='{y + 14:.0f}'>합격 {sum(k == '합격' for _, k in r['points'])} / {len(r['points'])}건</text>"
              f"<line x1='{L}' x2='{W - R}' y1='{y + rh / 2:.1f}' y2='{y + rh / 2:.1f}' stroke='var(--grid)'/>")
        for ok in (False, True):
            for g, k in r["points"]:
                if (k == "합격") != ok:
                    continue
                x, yy = X(g), y + (-9 if ok else 9)      # 합격은 윗줄, 불합격은 아랫줄(색을 못 가려도 읽히게)
                s += (f"<circle cx='{x:.1f}' cy='{yy:.1f}' r='4.5' fill='var(--navy)' fill-opacity='.7' stroke='var(--surface)'><title>합격 · 내신 {g:.2f}</title></circle>" if ok else
                      f"<path d='M{x - 3.5:.1f},{yy - 3.5:.1f}l7,7m0,-7l-7,7' stroke='var(--muted)' stroke-width='1.6'><title>불합격 · 내신 {g:.2f}</title></path>")
    if eq is not None:
        s += (f"<line x1='{X(eq):.1f}' x2='{X(eq):.1f}' y1='{T - 8}' y2='{H - 20}' stroke='var(--rose)' stroke-width='2.5'/>"
              f"<text x='{max(L + 60, min(W - 70, X(eq))):.1f}' y='{T - 14}' text-anchor='middle' style='fill:var(--rose);font-weight:700'>이 학생 환산 {eq:.2f}</text>")
    return ("<div style='overflow-x:auto;margin-top:8px'><div style='min-width:460px'>" + s + "</svg></div></div>"
            "<p class='sub' style='margin:4px 0 0'>● 합격(윗줄) · × 불합격(아랫줄) · 오른쪽이 좋은 내신. 선배 내신은 9등급, 이 학생은 5등급을 환산한 값이라 오차가 있습니다. "
            f"학과·연도·최저가 섞여 있어 합격 가능성을 뜻하지 않습니다. 결과가 {MIN_DOTS}건 미만인 전형은 그리지 않습니다.</p>")


# ---------- 한 등급 올리면 ----------

def leverage(o):
    """다음 학기에 그 교과를 한 등급 올리면 전체 평균이 얼마나 움직이나(교과별 학기당 평균 학점)."""
    d = goal_data(o["table"])
    if not d or not d["left"]:
        return ""
    done = [t for t in o["table"] if t["avg"] is not None]
    last = done[-1]
    rs = [(a, c) for a, c in (last.get("area_credits") or {}).items() if c]
    if not rs:
        return ""
    w = d["w"] + d["per"]
    rs = sorted(((a, c, c / w, last["areas"].get(a)) for a, c in rs), key=lambda r: -r[2])
    top = max([v for _, _, v, g in rs if not (g and g <= 1)] or [1])
    rs.sort(key=lambda r: (bool(r[3] and r[3] <= 1), -r[2]))          # 이미 1등급인 교과는 올릴 데가 없으니 맨 아래, 막대 없이
    bar = lambda v: f"<span style='display:inline-block;height:12px;border-radius:3px;background:var(--rose);width:{70 * v / top:.0f}%;vertical-align:middle'></span> <b>{v:.2f}</b>"  # noqa: E731
    tr = "".join(f"<tr><td class='l'><b>{E(a)}</b> <span class='na'>{c:g}학점</span></td><td>{f'{g:.1f}' if g else '—'}</td>"
                 f"<td class='l' style='width:45%'>{'<span class=na>이미 1등급</span>' if g and g <= 1 else bar(v)}</td></tr>" for a, c, v, g in rs)
    return (f"<div class='card'><b>어느 교과를 올리면 전체가 많이 움직이나</b><p class='sub' style='margin:2px 0 8px'>다음 학기에 그 교과를 모두 한 등급 올렸을 때 "
            f"전체 평균이 좋아지는 폭입니다. {E(last['label'])}와 학점이 같다고 두었고, 과목 난이도는 넣지 않았습니다.</p>"
            f"<table class='lev' style='width:100%'><tr><th class='l'>교과</th><th>최근 등급</th><th class='l'>한 등급 올리면</th></tr>{tr}</table></div>")
