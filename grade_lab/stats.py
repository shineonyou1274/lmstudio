"""반 통계: 학생 한 명이 아니라 반 전체를 본다. 가장 최근 모의고사와 내신으로 만든다.

- 과목별 등급 분포: 우리 반 인원(막대)과 학년 전체 비율(가로줄), 지난 시험과의 차이.
- 수능 최저: 자주 쓰는 기준마다 맞춘 학생 수와 '한 등급만 더 올리면 되는' 학생.
- 세부영역: 우리 반 득점률과 전국 평균의 차이.
- 학생 조사 모아 보기: 상담 기록을 볼 수 있는 선생님에게만.
반끼리 순위를 매기는 표는 만들지 않는다(반마다 학생 구성이 달라 잘못 읽기 쉽다).
"""
from __future__ import annotations

import html
import statistics
from collections import Counter
from urllib.parse import quote

import admissions
import insights
import naesin_view
import overview
import survey

E = lambda s: html.escape("" if s is None else str(s))  # noqa: E731
R = admissions.R
# 대학들이 자주 쓰는 기준(국·수·영·탐, 탐구는 잘 본 한 과목). 대학마다 붙는 조건은 학생 카드에서 본다
COMMON = [R(2, 4), R(2, 5), R(2, 6), R(3, 6), R(3, 7), R(3, 9), R(3, None, each=3)]
NAMES = ["2개 합 4", "2개 합 5", "2개 합 6", "3개 합 6", "3개 합 7", "3개 합 9", "3개 각 3등급"]
SURVEY_KEYS = ("way", "track", "aim", "floor", "home", "self_wd", "hard", "why")
CSS = """
.st h2{margin-top:36px}.st .lg{display:flex;gap:16px;flex-wrap:wrap;font-size:12.5px;color:var(--ink-2);margin:0 0 10px}
.st .lg i{display:inline-block;vertical-align:-1px;margin-right:6px}
.st .lg .sq{width:12px;height:12px;border-radius:3px}.st .lg .ln{width:16px;height:0;border-top:2px solid var(--ink)}
.pair{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr));gap:12px;margin-top:12px}
.pair svg{max-width:360px;display:block;margin:6px auto 0}
.dist{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,300px),1fr));gap:12px}
.dist .card b{font-size:16px}.dist .m{font-size:13px;color:var(--ink-2);margin:2px 0 6px}.dist .m b{font-size:13px}
.dist svg text{font-size:11px}.dist svg text.n{fill:var(--ink);font-weight:700;font-size:11.5px}
.minr{display:grid;grid-template-columns:118px minmax(120px,1fr) 62px minmax(0,1.6fr);gap:10px 14px;align-items:center;font-size:14px}
.minr .h{font-size:12px;font-weight:600;color:var(--muted)}.minr .nm{font-weight:700}
.minr .near{font-size:13px;line-height:1.7;min-width:0}.minr .near a{white-space:nowrap}
.hb{display:flex;align-items:center;gap:8px;min-width:0}.hb .t{flex:1;height:12px;border-radius:6px;background:var(--sunk);position:relative;min-width:40px}
.hb .t i{position:absolute;left:0;top:0;bottom:0;border-radius:6px;background:var(--navy)}
.hb .t u{position:absolute;top:-3px;bottom:-3px;width:2px;background:var(--ink);border-radius:1px}
.hb b{font-variant-numeric:tabular-nums;white-space:nowrap;font-size:13.5px}
@media (max-width:700px){.minr{grid-template-columns:92px minmax(0,1fr) 44px}.minr .near{grid-column:1/-1;margin-top:-6px;padding-bottom:8px;border-bottom:1px solid var(--line)}.minr .h.near,.minr .near.none{display:none}}
.sub2{display:grid;grid-template-columns:minmax(0,1.3fr) 150px minmax(120px,1.2fr) 64px;gap:7px 14px;align-items:center;font-size:13.5px}
.sub2 .h{font-size:12px;font-weight:600;color:var(--muted)}.sub2 .a{color:var(--muted);font-size:12px;margin-right:6px}
.dv{height:12px;position:relative;background:linear-gradient(var(--line),var(--line)) center/1px 100% no-repeat}
.dv i{position:absolute;top:0;bottom:0;border-radius:3px}.dv i.lo{background:var(--warn);right:50%}.dv i.hi{background:var(--good);left:50%}
.sub2 .g{font-weight:700;font-variant-numeric:tabular-nums;text-align:right}.sub2 .g.lo{color:var(--warn)}.sub2 .g.hi{color:var(--good)}
@media (max-width:700px){.sub2{grid-template-columns:minmax(0,1fr) 84px 52px}.sub2 .r{display:none}}
.sv2{display:grid;align-items:start;grid-template-columns:repeat(auto-fill,minmax(min(100%,300px),1fr));gap:12px}
.sv2 .rw{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(60px,1fr) 30px;gap:8px;align-items:center;font-size:13px;margin-top:5px}
.sv2 .rw .t{height:10px;border-radius:5px;background:var(--sunk);position:relative}.sv2 .rw .t i{position:absolute;inset:0 auto 0 0;border-radius:5px;background:var(--ink-2)}
.sv2 .rw b{text-align:right;font-variant-numeric:tabular-nums}
"""


def _scores(con, exam_id):
    out = {}
    for u, a, g in con.execute("SELECT uid, area, grade FROM mock_scores WHERE exam_id=? AND grade IS NOT NULL", (exam_id,)):
        out.setdefault(u, {})[a] = g
    return out


def _avg(d):
    """국·수·영·탐구 평균(넷이 다 있을 때만). 학생 카드의 모의 평균과 같은 식."""
    g = [d[a] for a in overview.MOCK_AVG_AREAS if a in d]
    t = [d[a] for a in ("사회", "과학") if a in d]
    if t:
        g.append(sum(t) / len(t))
    return sum(g) / 4 if len(g) == 4 else None


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return statistics.fmean(xs) if xs else None


def build(con, y, g, c, survey_members=()):
    members = insights.class_members(con, y, g, c)
    cls = {m["uid"]: m for m in members}
    grade = {u for (u,) in con.execute("SELECT uid FROM enrollments WHERE school_year=? AND grade=?", (y, g))}
    exs = [e for e in insights.exams(con) if e["year"] == y and e["grade"] == g]
    old = False
    if not exs:          # 새 학년 첫 시험 전에는 작년 시험으로
        exs, old = [e for e in insights.exams(con) if e["year"] == y - 1 and e["grade"] == g - 1], True
    out = {"y": y, "g": g, "c": c, "n": len(members), "n_grade": len(grade), "exams": exs, "old": old, "members": members}
    sc = {e["exam_id"]: _scores(con, e["exam_id"]) for e in exs}
    last, prev = (exs[-1] if exs else None), (exs[-2] if len(exs) > 1 else None)
    out["last"], out["prev"] = last, prev
    whole = len(grade) > len(cls)            # 학년에 다른 반이 있어야 학년과 견준다
    out["whole"] = whole
    # 모의 평균 흐름
    out["flow"] = [{"label": e["label"], "cls": _mean(_avg(sc[e["exam_id"]].get(u, {})) for u in cls),
                    "grade": _mean(_avg(sc[e["exam_id"]].get(u, {})) for u in grade) if whole else None} for e in exs]
    # 과목별 등급 분포
    dist = []
    if last:
        S, P = sc[last["exam_id"]], sc[prev["exam_id"]] if prev else {}
        for a in insights.AREAS:
            mine = [S[u][a] for u in cls if a in S.get(u, {})]
            if not mine:
                continue
            allg = [S[u][a] for u in grade if a in S.get(u, {})]
            dist.append({"area": a, "counts": Counter(mine), "n": len(mine), "share": {k: v / len(allg) for k, v in Counter(allg).items()} if whole and allg else None,
                         "mean": _mean(mine), "prev": _mean(P[u][a] for u in cls if a in P.get(u, {})), "grade_mean": _mean(allg) if whole else None})
    out["dist"] = dist
    # 수능 최저
    mins = []
    if last:
        S, P = sc[last["exam_id"]], sc[prev["exam_id"]] if prev else {}
        for name, rule in zip(NAMES, COMMON):
            ok, near, unknown = [], [], 0
            for u, m in cls.items():
                res, _, short = admissions.judge(rule, S.get(u, {}))
                if u not in S or res is None:
                    unknown += 1
                elif res:
                    ok.append(m)
                elif short == 1:
                    near.append(m)
            took = [u for u in grade if u in S]
            mins.append({"name": name, "text": admissions.rule_text(rule), "ok": len(ok), "near": near, "unknown": unknown, "n": len(cls) - unknown,
                         "prev": sum(1 for u in cls if u in P and admissions.judge(rule, P[u])[0] is True) if prev else None,
                         "grade": sum(1 for u in took if admissions.judge(rule, S[u])[0] is True) / len(took) if whole and took else None})
    out["mins"] = mins
    # 세부영역: 우리 반 득점률 − 전국 득점률 (최근 3회까지 되풀이되는지도 본다)
    sub, seen = {}, exs[-3:]
    marks = ",".join("?" * len(cls))
    for e in seen:
        agg = {}
        for a, nm, mx, got, nat in con.execute(f"SELECT area, name, max, got, national FROM mock_subareas WHERE exam_id=? AND uid IN ({marks})", (e["exam_id"], *cls)):
            if mx and got is not None and nat is not None:
                t = agg.setdefault((a, nm), [0, 0, 0])
                t[0] += got
                t[1] += nat
                t[2] += mx
        for k, (got, nat, mx) in agg.items():
            sub.setdefault(k, []).append((e["exam_id"], 100 * got / mx, 100 * nat / mx))
    rows = []
    for (a, nm), hist in sub.items():
        if not last or hist[-1][0] != last["exam_id"]:
            continue
        _, mine, nat = hist[-1]
        rows.append({"area": a, "name": nm, "mine": mine, "nat": nat, "gap": mine - nat, "low": sum(1 for _, m, n in hist if m - n <= -5), "of": len(hist)})
    out["sub"] = sorted(rows, key=lambda r: r["gap"])
    # 내신: 최근 학기 평균
    cache = naesin_view.NaesinCache(con)
    na = {}
    for u in (grade if whole else cls):
        t = [x for x in overview.naesin_table(naesin_view.student_naesin(con, u, cache, rounds=False)) if x["year"] <= y and x["avg"] is not None]
        if t:
            na[u] = t[-1]
    labels = Counter(t["label"] for u, t in na.items() if u in cls)
    out["naesin"] = None
    if labels:
        lab = labels.most_common(1)[0][0]
        mine = [t["avg"] for u, t in na.items() if u in cls and t["label"] == lab]
        allg = [t["avg"] for u, t in na.items() if t["label"] == lab]
        scale = max(t["scale"] for t in na.values())
        band = lambda v: min(scale - 1, int(v))  # noqa: E731
        out["naesin"] = {"label": lab, "scale": scale, "n": len(mine), "counts": Counter(band(v) for v in mine), "mean": _mean(mine), "median": statistics.median(mine),
                         "share": {k: v / len(allg) for k, v in Counter(band(v) for v in allg).items()} if whole else None, "grade_mean": _mean(allg) if whole else None}
    # 학생 조사
    out["survey"] = None
    if survey_members:
        ans = [s["a"] for m in survey_members if (s := survey.load(con, m["uid"]).get(y))]
        if ans:
            out["survey"] = {"n": len(ans), "of": len(survey_members),
                             "items": [(survey.BY[k][1], [(o, sum(1 for a in ans if o == a.get(k) or (isinstance(a.get(k), list) and o in a[k]))) for o in survey.BY[k][3]]) for k in SURVEY_KEYS]}
    return out


# ---------- 그림 ----------

def _bars(counts, share, n, keys, color, unit="등급"):
    """등급마다 우리 반 인원(막대). share가 있으면 학년 비율대로일 때의 인원을 가로줄로 얹는다."""
    W, H, L, T, B = 300, 132, 6, 16, 22
    exp = {k: share.get(k, 0) * n for k in keys} if share else {}
    top = max([counts.get(k, 0) for k in keys] + list(exp.values()) + [1])
    bw = (W - 2 * L) / len(keys)
    Y = lambda v: T + (H - T - B) * (1 - v / top)  # noqa: E731
    s = f"<svg viewBox='0 0 {W} {H}' role='img' aria-label='등급별 인원'><line x1='{L}' x2='{W - L}' y1='{H - B}' y2='{H - B}' stroke='var(--line)'/>"
    for i, k in enumerate(keys):
        x, v = L + bw * i, counts.get(k, 0)
        tip = f"{k}{unit} {v}명" + (f" · 학년 비율대로라면 {exp[k]:.1f}명" if share else "")
        s += f"<g><title>{E(tip)}</title><rect x='{x:.1f}' y='{T}' width='{bw:.1f}' height='{H - T}' fill='transparent'/>"
        if v:
            s += (f"<path d='M{x + 3:.1f},{H - B} V{Y(v) + 3:.1f} q0,-3 3,-3 H{x + bw - 6:.1f} q3,0 3,3 V{H - B} Z' fill='{color}'/>"
                  f"<text class='n' x='{x + bw / 2:.1f}' y='{min(Y(v), Y(exp.get(k, 0))) - 4:.1f}' text-anchor='middle'>{v}</text>")
        if share and exp[k] > 0.05:
            s += f"<line x1='{x + 1:.1f}' x2='{x + bw - 1:.1f}' y1='{Y(exp[k]):.1f}' y2='{Y(exp[k]):.1f}' stroke='var(--ink)' stroke-width='1.6'/>"
        s += f"<text x='{x + bw / 2:.1f}' y='{H - 7}' text-anchor='middle'>{k}</text></g>"
    return s + "</svg>"


def _diff(prev, cur, word):
    if prev is None or cur is None:
        return ""
    d = prev - cur
    if abs(d) < 0.05:
        return f" · {word}와 비슷"
    return f" · {word}보다 <b class='{'up' if d > 0 else 'down'}'>{'▲' if d > 0 else '▼'} {abs(d):.1f}</b>"


def _flow(rows):
    pts = [r for r in rows if r["cls"] is not None]
    if len(pts) < 2:
        return ""
    W, H, L, R_, T, B = 440, 190, 26, 74, 18, 30
    vals = [v for r in pts for v in (r["cls"], r["grade"]) if v is not None]
    lo, hi = max(1, int(min(vals) - 0.5)), min(9, int(max(vals) + 1.5))
    X = lambda i: L + (W - L - R_) * (i + 0.5) / len(pts)  # noqa: E731
    Y = lambda v: T + (H - T - B) * (v - lo) / (hi - lo)  # noqa: E731
    s = f"<svg viewBox='0 0 {W} {H}' role='img' aria-label='모의 평균 등급 흐름' style='max-width:520px;display:block;margin:auto'>"
    for k in range(lo, hi + 1):
        s += f"<line x1='{L}' x2='{W - R_}' y1='{Y(k):.1f}' y2='{Y(k):.1f}' stroke='var(--grid)'/><text x='{L - 8}' y='{Y(k) + 4:.1f}' text-anchor='end' style='font-size:11.5px'>{k}</text>"
    for key, color, dash, name in (("grade", "var(--muted)", "4 4", "학년"), ("cls", "var(--navy)", "", "우리 반")):
        ps = [(X(i), Y(r[key]), r[key]) for i, r in enumerate(pts) if r[key] is not None]
        if len(ps) < 2:
            continue
        s += (f"<path d='{''.join(('L' if k else 'M') + f'{x:.1f},{y:.1f}' for k, (x, y, _) in enumerate(ps))}' fill='none' stroke='{color}' stroke-width='2.2'"
              + (f" stroke-dasharray='{dash}'" if dash else "") + "/>")
        other = pts[-1]["grade" if key == "cls" else "cls"]
        up = -6 if other is None or ps[-1][2] <= other else 14          # 두 줄 끝 이름이 겹치지 않게 위아래로
        s += f"<text x='{ps[-1][0] + 10:.1f}' y='{ps[-1][1] + up - 2:.1f}' style='font-size:12px;font-weight:700;fill:{'var(--ink)' if key == 'cls' else 'var(--muted)'}'>{name} {ps[-1][2]:.1f}</text>"
        if key == "cls":
            for i, (x, y, v) in enumerate(ps):
                s += (f"<circle cx='{x:.1f}' cy='{y:.1f}' r='5' fill='{color}' stroke='var(--surface)' stroke-width='2'><title>{E(pts[i]['label'])} 우리 반 {v:.2f}등급"
                      + (f" · 학년 {pts[i]['grade']:.2f}" if pts[i]["grade"] is not None else "") + "</title></circle>")
    for i, r in enumerate(pts):
        s += f"<text x='{X(i):.1f}' y='{H - 8}' text-anchor='middle' style='font-size:11.5px'>{E(r['label'])}</text>"
    return s + "</svg>"


def _survey(sv, base):
    if not sv:
        return ""
    cards = ""
    for title, opts in sv["items"]:
        top = max(n for _, n in opts) or 1
        cards += (f"<div class='card'><b>{E(title)}</b>" + "".join(
            f"<div class='rw'><span>{E(o)}</span><div class='t'><i style='width:{100 * n / top:.0f}%'></i></div><b>{n}</b></div>" for o, n in opts if n) + "</div>")
    return (f"<h2>학생 조사 모아 보기 <span class='na' style='font-size:14px'>{sv['n']}명이 낸 답</span></h2>"
            f"<p class='sub'>지금 담임·학년부장·관리자에게만 보입니다. 고르는 물음만 모았고, 글로 적은 답은 넣지 않았습니다. 여러 개를 고르는 물음은 합이 학생 수보다 많을 수 있습니다. "
            f"<a href='/survey?{base}'>학생별로 보기</a></p><div class='sv2'>{cards}</div>")


def render(d, base):
    y, g, c = d["y"], d["g"], d["c"]
    head = (f"<div class='pn' style='float:right'><a class='btn' href='/class?{base}'>반 성적 지도</a></div>"
            f"<h1>{g}학년 {c}반 통계</h1>")
    if not d["last"]:
        return (f"<div class='st'>{head}<div class='notice'>저장된 모의고사가 아직 없습니다. 통지표를 올리면 성적 통계가 나옵니다.</div>"
                + _survey(d["survey"], base) + "</div>")
    lab = d["last"]["label"] + (" (작년 시험 · 올해 첫 시험 전)" if d["old"] else "")
    whole = d["whole"]
    out = head + (f"<p class='sub'>{y}학년도 · {d['n']}명 · 가장 최근 모의고사 {E(lab)}" + (f" · 학년 {d['n_grade']}명과 견줌" if whole else "")
                  + " · 반끼리 순위는 매기지 않습니다.</p>")
    na, fl = d["naesin"], d["flow"][-1] if d["flow"] else None
    r25 = next((m for m in d["mins"] if m["name"] == "2개 합 5"), None)
    kp = [("m", f"모의 평균 · {d['last']['label']}", f"{fl['cls']:.1f}" if fl and fl["cls"] is not None else "—", "등급",
           ("국·수·영·탐구 평균" + (f" · 학년 {fl['grade']:.1f}" if fl and fl["grade"] is not None else "")))]
    if na:
        kp.append(("n", f"내신 평균 · {na['label']}", f"{na['mean']:.2f}", "등급", f"가운데 학생 {na['median']:.2f}" + (f" · 학년 {na['grade_mean']:.2f}" if na["grade_mean"] is not None else "")))
    if r25:
        kp.append(("m", "'2개 합 5'를 맞춘 학생", str(r25["ok"]), "명", f"{r25['n']}명 가운데 · 한 등급만 더 {len(r25['near'])}명"))
    if d["survey"]:
        kp.append(("", "학생 조사", str(d["survey"]["n"]), "명", f"{d['survey']['of']}명 가운데 저장"))
    out += "<div class='kpis'>" + "".join(f"<div class='kpi {k}'><div class='t'>{E(t)}</div><div class='v'>{v}<small>{u}</small></div><div class='c'>{E(cap)}</div></div>" for k, t, v, u, cap in kp) + "</div>"

    # 1. 과목별 등급 분포
    lg = ("<div class='lg'><span><i class='sq' style='background:var(--navy)'></i>우리 반 학생 수</span>"
          + ("<span><i class='ln'></i>학년 전체 비율대로라면 나올 학생 수</span>" if whole else "") + "</div>")
    cards = ""
    for x in d["dist"]:
        cards += (f"<div class='card'><b>{x['area']}</b><div class='m'>평균 <b>{x['mean']:.1f}</b>등급{_diff(x['prev'], x['mean'], '지난 시험')}"
                  + (f" · 학년 {x['grade_mean']:.1f}" if x["grade_mean"] is not None else "") + f"</div>{_bars(x['counts'], x['share'], x['n'], range(1, 10), 'var(--navy)')}</div>")
    out += (f"<h2>과목별 등급 분포 <span class='na' style='font-size:14px'>{E(d['last']['label'])}</span></h2>"
            "<p class='sub'>모의고사 9등급입니다. 막대 위 숫자가 학생 수이고, 왼쪽이 좋은 등급입니다.</p>" + lg + f"<div class='dist'>{cards}</div>")
    flow = _flow(d["flow"])
    pair = ""
    if flow:
        pair += ("<div class='card'><b>모의 평균 등급 흐름</b><p class='sub' style='margin:2px 0 6px'>국·수·영·탐구 평균 · 위쪽이 좋은 등급"
                 + (" · 점선은 학년 전체" if whole else "") + f"</p>{flow}</div>")
    if na:
        keys = range(1, na["scale"])
        pair += (f"<div class='card'><b>내신 평균 분포</b> <span class='na'>{E(na['label'])}</span>"
                 f"<p class='sub' style='margin:2px 0 6px'>학점을 반영한 학기 평균 석차등급({na['scale']}등급제) · '1'은 1점대(1.00~1.99)</p>"
                 f"<div class='m'>반 평균 <b>{na['mean']:.2f}</b>등급 · {na['n']}명"
                 + (" · 가로줄은 학년 전체 비율대로일 때" if na["share"] else "") + "</div>"
                 f"{_bars(na['counts'], na['share'], na['n'], keys, 'var(--rose)', '점대')}</div>")
    if pair:
        out += f"<div class='pair'>{pair}</div>"

    # 2. 수능 최저
    rows = "<div class='h'>기준</div><div class='h'>맞춘 학생</div><div class='h'>지난번</div><div class='h near'>한 등급만 더 올리면 되는 학생</div>"
    for m in d["mins"]:
        pct = 100 * m["ok"] / m["n"] if m["n"] else 0
        mark = f"<u style='left:{100 * m['grade']:.1f}%' title='학년 전체 {100 * m['grade']:.0f}%'></u>" if m["grade"] is not None else ""
        near = ", ".join(f"<a href='/student?uid={quote(s['uid'])}#adm'>{E(s['name'])}</a>" for s in m["near"])
        none = "" if near else " none"
        near = near or "<span class='na'>—</span>"
        rows += (f"<div class='nm' title='{E(m['text'])}'>{m['name']}</div>"
                 f"<div class='hb' title='{m['n']}명 가운데 {m['ok']}명'><div class='t'><i style='width:{pct:.1f}%'></i>{mark}</div><b>{m['ok']}명</b></div>"
                 f"<div class='na'>{'—' if m['prev'] is None else str(m['prev']) + '명'}</div><div class='near{none}'>{near}</div>")
    unk = max((m["unknown"] for m in d["mins"]), default=0)
    out += (f"<h2>수능 최저를 맞추는 학생 <span class='na' style='font-size:14px'>{E(d['last']['label'])}</span></h2>"
            "<p class='sub'>국·수·영·탐구 가운데 잘 본 과목으로 센 것입니다(탐구는 한 과목). 대학마다 '수학 포함', 한국사 같은 조건이 더 붙으니 학생별로는 학생 카드의 관심 전형에서 확인해 주세요. "
            "고1·2 모의고사에는 졸업생이 없어 수능에서는 더 어려울 수 있습니다.</p>"
            + ("<div class='lg'><span><i class='sq' style='background:var(--navy)'></i>우리 반에서 맞춘 비율</span><span><i class='ln' style='width:0;height:14px;border-top:0;border-left:2px solid var(--ink)'></i>학년 전체에서 맞춘 비율</span></div>" if whole else "")
            + f"<div class='card'><div class='minr'>{rows}</div>"
            + (f"<p class='sub' style='margin:10px 0 0'>성적이 없어 셀 수 없는 학생 {unk}명은 뺐습니다.</p>" if unk else "") + "</div>")

    # 3. 세부영역
    if d["sub"]:
        span = max(8, max(abs(r["gap"]) for r in d["sub"]))

        def line(r):
            w = 50 * min(abs(r["gap"]), span) / span
            cls = "lo" if r["gap"] <= -1 else "hi" if r["gap"] >= 1 else ""
            rep = f"<span class='pill'>최근 {r['of']}회 중 {r['low']}회 낮음</span>" if r["low"] >= 2 else ""
            return (f"<div><span class='a'>{E(r['area'])}</span>{E(r['name'])} {rep}</div><div class='r na'>우리 반 {r['mine']:.0f}% · 전국 {r['nat']:.0f}%</div>"
                    f"<div class='dv' title='우리 반 {r['mine']:.1f}% · 전국 {r['nat']:.1f}%'>" + (f"<i class='{cls}' style='width:{w:.1f}%'></i>" if cls else "") + "</div>"
                    f"<div class='g {cls}'>{r['gap']:+.0f}%p</div>")
        h = "<div class='h'>세부영역</div><div class='h r'>득점률</div><div class='h' style='text-align:center'>전국보다 낮음 ← → 높음</div><div class='h' style='text-align:right'>차이</div>"
        low = [r for r in d["sub"] if r["gap"] < 0][:8]
        rest = [r for r in d["sub"] if r not in low]
        out += (f"<h2>반이 함께 약한 영역 <span class='na' style='font-size:14px'>{E(d['last']['label'])}</span></h2>"
                "<p class='sub'>통지표의 세부영역마다 우리 반이 얻은 점수의 비율을 전국 평균과 견주었습니다. 전국보다 낮은 것부터 놓았습니다. 수업에서 함께 다룰 곳을 고를 때 참고하세요.</p>"
                f"<div class='card'><div class='sub2'>{h}{''.join(line(r) for r in low) or '<div class=na style=grid-column:1/-1>전국 평균보다 낮은 세부영역이 없습니다.</div>'}</div>"
                + (f"<details style='margin-top:12px'><summary class='sub' style='cursor:pointer'>나머지 {len(rest)}개 영역 보기</summary><div class='sub2' style='margin-top:8px'>{''.join(line(r) for r in rest)}</div></details>" if rest else "")
                + "</div>")

    out += _survey(d["survey"], base)
    return f"<div class='st'>{out}</div>"
