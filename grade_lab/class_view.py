"""반 한눈에: 반 성적 지도(색), 먼저 볼 학생, 핵심 숫자.

색은 학생 카드와 같다: 모의 네이비(9등급), 내신 로즈(5등급), 진할수록 좋은 등급.
"""
from __future__ import annotations

import html
import statistics

import diagnosis
import insights
import naesin_view
import overview
import records
import visuals
from overview_html import g_cell

E = lambda s: html.escape("" if s is None else str(s))  # noqa: E731

CSS = """
.ckpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,160px),1fr));gap:10px;margin-top:16px}
.ckpis .kpi .v{font-size:30px}
.ckpis .kpi.alert .v{color:var(--warn)}
.cgrid{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:14px;margin-top:14px;align-items:start}
@media (max-width:960px){.cgrid{grid-template-columns:1fr}}
.hm{display:grid;grid-template-columns:minmax(118px,1.5fr) repeat(6,minmax(38px,.55fr)) 8px minmax(44px,.55fr) 86px 84px;
  gap:3px;align-items:center;min-width:700px}
.hm .h{font-size:11px;font-weight:600;color:var(--muted);text-align:center;padding-bottom:4px}
.hm .h.l{text-align:left}
.hm a.row{display:contents;color:inherit;text-decoration:none}
.hm .nm{font-size:14px;font-weight:600;padding:6px 8px;border-radius:8px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.hm a.row:hover .nm{background:var(--sunk)}
.hm .cl{height:34px;border-radius:7px;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:14px;position:relative;
  font-variant-numeric:tabular-nums}
.hm .cl i{position:absolute;right:3px;top:0;font-style:normal;font-size:10.5px;font-weight:700;line-height:1.2}
.hm .cl.na{background:var(--sunk);color:var(--muted);font-weight:400}
.hm .dot{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--warn);margin-left:6px;vertical-align:1px}
.chip{display:inline-flex;align-items:center;font-size:11.5px;font-weight:600;padding:3px 8px;border-radius:99px;white-space:nowrap}
.chip.slip{background:var(--warn-soft);color:var(--warn-ink)} .chip.deep{background:var(--sunk);color:var(--ink-2);border:1px solid var(--line)}
.chip.calm{color:var(--muted)}
.flow{font-size:13px;font-variant-numeric:tabular-nums;white-space:nowrap}
.prio{list-style:none;margin:0;padding:0;display:grid;gap:6px}
.prio a{display:grid;grid-template-columns:26px 1fr;gap:8px;padding:9px;border-radius:12px;color:inherit;text-decoration:none}
.prio a:hover{background:var(--sunk)}
.prio .rk{font-family:"Noto Serif KR","Batang",serif;font-weight:700;font-size:20px;color:var(--ink-2);line-height:1}
.prio p{margin:2px 0 0;font-size:12.5px;color:var(--ink-2)}
.sortbar{display:flex;gap:6px;flex-wrap:wrap;align-items:center;font-size:13px}
.sortbar a{padding:4px 10px;border-radius:99px;border:1px solid var(--line);text-decoration:none;color:var(--ink-2)}
.sortbar a.on{background:var(--ink);color:var(--bg);border-color:var(--ink)}
"""


def flow(vals):
    """모의 평균 등급: 처음 → 지금(0.3등급 넘게 좋아지면 초록, 나빠지면 주황)."""
    v = [x for x in vals if x is not None]
    if len(v) < 2:
        return "<span class='na'>—</span>"
    d = v[0] - v[-1]
    cls = "up" if d > 0.3 else ("down" if d < -0.3 else "na")
    return (f"<span class='flow' title='모의 평균 등급(국·수·영·탐구) 첫 회차 → 최근 회차'>{v[0]:.1f}"
            f"<span class='na'> → </span><b class='{cls}'>{v[-1]:.1f}</b></span>")


def collect(con, y, g, c, can_counsel):
    """can_counsel: 이 선생님이 상담 기록을 볼 수 있는 학생 uid 모음."""
    members = insights.class_members(con, y, g, c)
    cache = diagnosis.ExamCache(con)
    ncache = naesin_view.NaesinCache(con)
    due = {d["uid"]: d for d in records.due_followups(con, [m["uid"] for m in members if m["uid"] in can_counsel], within_days=3)}
    out = []
    for m in members:
        # 지난 학년도 반을 열면 그해까지의 자료만 쓴다(나중 성적이 섞이지 않게)
        all_ex = [e for e in insights.student_exams(con, m["uid"]) if e["year"] <= y]
        ex = [e for e in all_ex if e["year"] == y and e["grade"] == g]
        if not ex:      # 새 학년 첫 시험 전: 작년(한 학년 아래) 시험으로 보여 준다
            ex = [e for e in all_ex if e["year"] == y - 1 and e["grade"] == g - 1]
        last = ex[-1] if ex else None
        prev = ex[-2] if len(ex) > 1 else None
        grades, delta = {}, {}
        for a in insights.AREAS:
            cur = (last["areas"].get(a) or {}).get("grade") if last else None
            pg = (prev["areas"].get(a) or {}).get("grade") if prev else None
            grades[a] = cur
            delta[a] = (pg - cur) if cur is not None and pg is not None else None
        dg = diagnosis.diagnose(con, m["uid"], all_ex, cache)
        fs = insights.facts(all_ex, dg["facts"], dg["easy_loss_areas"])
        slips = [s["area"] for s in dg["subjects"] if s["profile"].get("pattern") == "easy_loss"]
        deeps = [s["area"] for s in dg["subjects"] if s["profile"].get("pattern") == "hard_block"]
        table = overview.naesin_table(naesin_view.student_naesin(con, m["uid"], ncache))
        table = [t for t in table if t["year"] <= y]
        finals = [t for t in table if t["avg"] is not None]
        near = None
        if last and (last["areas"].get("영어") or {}).get("grade"):
            e = last["areas"]["영어"]
            if e["grade"] > 1 and e["raw"] is not None:
                need = insights.ABS_CUTS["영어"][e["grade"] - 2] - e["raw"]
                if 0 < need <= insights.NEAR:
                    near = need
        drops = [a for a, d in delta.items() if d is not None and d <= -2]
        fu = due.get(m["uid"])
        prio = len(drops) * 3 + min(2, len(slips) + len(deeps)) + (4 if fu else 0) + sum(1 for f in fs if f["tone"] == "down") * 0.3
        mavg = [overview.mock_row(e)["avg"] for e in all_ex]
        out.append({"m": m, "last": last, "grades": grades, "delta": delta, "slips": slips, "deeps": deeps,
                    "naesin": finals[-1]["avg"] if finals else None, "naesin_label": finals[-1]["label"] if finals else None,
                    "naesin_all": overview.naesin_overall(finals), "scale": max((t["scale"] for t in finals), default=5),
                    "mavg": mavg, "mock_now": mavg[-1] if mavg else None, "drops": drops, "followup": fu, "near": near,
                    "n_down": sum(1 for f in fs if f["tone"] == "down"), "prio": prio,
                    "up": sum(d for d in delta.values() if d) > 0})
    return out


SHORT = {"국어": "국어", "수학": "수학", "영어": "영어", "한국사": "한국사", "사회": "사회", "과학": "과학"}


def render(y, g, c, rows, sort, counsel_ok, year_label):
    n = len(rows)
    kp = [("지난 시험보다 오른 학생", sum(r["up"] for r in rows), "명", ""),
          ("2등급 이상 내린 과목이 있는 학생", sum(1 for r in rows if r["drops"]), "명", "alert"),
          ("영어 다음 등급까지 4점 이내", sum(1 for r in rows if r["near"]), "명", "")]
    if counsel_ok:
        kp.insert(2, ("상담 확인일이 3일 안·지남", sum(1 for r in rows if r["followup"]), "명", "alert"))
    naes = [r["naesin"] for r in rows if r["naesin"] is not None]
    mocks = [r["mock_now"] for r in rows if r["mock_now"] is not None]
    # 내신(5등급)과 모의(9등급)는 잣대가 달라 한 칸에 섞지 않는다
    kp.append(("반 평균 내신 · 최근 학기", f"{statistics.mean(naes):.2f}" if naes else "—", "등급", "n"))
    kp.append(("반 평균 모의 · 최근 회차", f"{statistics.mean(mocks):.1f}" if mocks else "—", "등급", "m"))
    kpis = "<div class='ckpis'>" + "".join(
        f"<div class='kpi {k if (k != 'alert' or (isinstance(v, int) and v > 0)) else ''}'><div class='t'>{E(t)}</div><div class='v'>{v}<small>{u}</small></div></div>"
        for t, v, u, k in kp) + "</div>"
    key = {"prio": lambda r: -r["prio"], "no": lambda r: r["m"]["number"],
           "naesin": lambda r: (r["naesin"] is None, r["naesin"] or 0),
           "mock": lambda r: (r["mock_now"] is None, r["mock_now"] or 0)}.get(sort)
    rs = sorted(rows, key=key or (lambda r: -r["prio"]))
    base = f"/class?y={y}&g={g}&c={c}"
    sorts = "".join(f"<a class='{'on' if s == (sort or 'prio') else ''}' href='{base}&sort={s}'>{t}</a>"
                    for s, t in (("prio", "살펴볼 순서"), ("no", "번호 순"), ("naesin", "내신 순"), ("mock", "모의 순")))
    h = ("<div class='h l'>학생</div>" + "".join(f"<div class='h'>{SHORT[a]}</div>" for a in insights.AREAS)
         + "<div></div><div class='h'>내신</div><div class='h'>모의 처음→지금</div><div class='h'>문항 경향</div>")
    for r in rs:
        m = r["m"]
        cells = ""
        for a in insights.AREAS:
            gv, d = r["grades"][a], r["delta"][a]
            if gv is None:
                cells += "<div class='cl na'>—</div>"
                continue
            mark = (f"<i style='color:{'var(--gt-dark)' if gv <= 4 else 'var(--good)'}'>▲</i>" if d and d >= 1
                    else ("<i style='color:var(--warn)'>▼</i>" if d is not None and d <= -2 else ""))
            tip = f"{a} {gv}등급" + (f" (지난 시험 {gv + d}등급)" if d is not None else "")
            cells += f"<div class='cl' style='{g_cell(gv, 'm')}' title='{E(tip)}'>{gv}{mark}</div>"
        nv = r["naesin"]
        ncell = (f"<div class='cl' style='{g_cell(nv, 'n9' if r['scale'] == 9 else 'n')}' title='{E(r['naesin_label'])} 내신 평균 {nv:.2f}'>{nv:.1f}</div>"
                 if nv is not None else "<div class='cl na'>—</div>")
        chip = (f"<span class='chip slip' title='쉬운 문제를 점수가 비슷한 학생들보다 자주 놓치는 과목: {E('·'.join(r['slips']))}'>실수 {len(r['slips'])}과목</span>" if r["slips"] else
                f"<span class='chip deep' title='어려운 문제에서 점수가 비슷한 학생들보다 막히는 과목: {E('·'.join(r['deeps']))}'>심화 {len(r['deeps'])}과목</span>" if r["deeps"]
                else "<span class='chip calm'>—</span>")
        flag = "<span class='dot' title='상담 확인일이 3일 안이거나 지났습니다'></span>" if r["followup"] else ""
        h += (f"<a class='row' href='/student?uid={E(m['uid'])}'><div class='nm'>{m['number']}. {E(m['name'])}{flag}</div>{cells}<div></div>"
              f"{ncell}<div>{flow(r['mavg'])}</div><div>{chip}</div></a>")
    ramp = ("<div class='ramp'>모의 1" + "".join(f"<span style='background:var(--g{k})'></span>" for k in range(1, 10))
            + "9등급 · 내신 1" + "".join(f"<span style='background:var(--r{k})'></span>" for k in range(1, 6))
            + "5등급 · 색이 진할수록 좋은 등급 · ▲ 지난 시험보다 오름 · ▼ 2등급 이상 내림"
            + (" · <span style='white-space:nowrap'><span class='dot' style='display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--warn);margin-right:4px'></span>상담 확인일</span>" if counsel_ok else "") + "<br>"
            "실수 n과목 = 쉬운 문제를 점수가 비슷한 학생들보다 자주 놓치는 과목 수 · 심화 n과목 = 어려운 문제에서 막히는 과목 수</div>")
    top = [r for r in sorted(rows, key=lambda r: -r["prio"]) if r["prio"] > 0][:6]
    pr = ""
    for k, r in enumerate(top, 1):
        why = []
        if r["followup"]:
            dl = r["followup"]["days_left"]
            why.append("상담 확인일이 지났습니다" if dl < 0 else ("오늘 상담 확인일" if dl == 0 else f"상담 확인일까지 {dl}일"))
        if r["drops"]:
            why.append(f"{'·'.join(r['drops'])} 2등급 이상 하락")
        def subj(xs):
            return "·".join(xs) if len(xs) <= 2 else f"{len(xs)}과목"
        if r["slips"]:
            why.append(f"{subj(r['slips'])}에서 쉬운 문항 놓침")
        if r["deeps"]:
            why.append(f"{subj(r['deeps'])}에서 어려운 문항 막힘")
        if not why:
            why.append(f"살펴볼 점 {r['n_down']}개")
        pr += (f"<li><a href='/student?uid={E(r['m']['uid'])}'><span class='rk'>{k}</span><div><b>{E(r['m']['name'])}</b>"
               f"<p>{E(' · '.join(why))}</p></div></a></li>")
    near = ", ".join(f"<a href='/student?uid={E(r['m']['uid'])}' title='영어 {r['last']['areas']['영어']['raw']:g}점'>{E(r['m']['name'])}</a> "
                     f"<b>{r['near']:g}점</b>" for r in sorted(rows, key=lambda r: r["near"] or 99) if r["near"])
    return (f"<h1>{g}학년 {c}반</h1><p class='sub'>{y}학년도 · {n}명 · 가장 최근 모의고사: {E(year_label)} · 학생을 누르면 학생 카드가 열립니다.</p>"
            + kpis
            + "<div class='cgrid'><div class='card' style='min-width:0'>"
              "<div style='display:flex;justify-content:space-between;align-items:flex-end;gap:10px;flex-wrap:wrap;margin-bottom:10px'>"
              "<div><b style='font-size:17px'>반 성적 지도</b><p class='sub' style='margin:2px 0 0'>모의 최근 등급(네이비) · 내신 최근 학기 평균(로즈) · 모의 흐름 · 문항 경향</p></div>"
              f"<div class='sortbar'>{sorts}</div></div>"
              f"<div style='overflow-x:auto'><div class='hm'>{h}</div></div>{ramp}</div>"
              "<aside class='card'><b style='font-size:17px'>먼저 볼 학생</b>"
              "<p class='sub' style='margin:2px 0 10px'>상담 확인일, 큰 하락, 반복되는 문항 경향을 함께 보고 정했습니다.</p>"
              f"<ol class='prio'>{pr or '<li class=sub>지금 특별히 먼저 볼 학생이 없습니다.</li>'}</ol>"
              + (f"<p class='sub' style='margin:14px 0 4px'><b>영어 다음 등급까지 4점 이내</b> (남은 점수)</p><p style='font-size:13px;line-height:1.8;margin:0'>{near}</p>" if near else "")
            + "</aside></div>" + visuals.class_map(rows))
