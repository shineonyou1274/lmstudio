"""학생 한눈에 화면 조각(HTML·SVG). 색: 내신은 로즈 계열(5등급), 모의는 네이비 계열(9등급), 진할수록 좋은 등급.
내신과 모의는 잣대가 달라 한 그래프에 섞지 않는다."""
from __future__ import annotations

import html

import overview

E = lambda s: html.escape("" if s is None else str(s))  # noqa: E731

CSS = """
:root{--g1:#18265c;--g2:#253f88;--g3:#3a59a8;--g4:#5a78bd;--g5:#829cd1;--g6:#a9bce2;--g7:#cbd7ee;--g8:#e2e9f6;--g9:#eff3fa;
  --r1:#7e1d46;--r2:#b03566;--r3:#d4648f;--r4:#ea9fbb;--r5:#f6d4e1;--gt-dark:#ffffff;--gt-light:#1a2140;--sunk:#efecf2;--navy:#2c4a9a;--rose:#d0477b;
  --navy-soft:#e8edf8;--rose-soft:#fbe9f0;--rose-ink:#8c2350}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--g1:#b9cbff;--g2:#93aef5;--g3:#7493e0;--g4:#5b79c4;--g5:#4864a5;--g6:#3a5185;
  --g7:#2e4067;--g8:#25314d;--g9:#1f283d;--r1:#ffb3cf;--r2:#f487ae;--r3:#d25f8a;--r4:#9c3e63;--r5:#5a2740;--gt-dark:#10131e;--gt-light:#eceef7;
  --sunk:#1d2233;--navy:#7d9ce6;--rose:#ec6b9b;--navy-soft:#1f2a47;--rose-soft:#3a1d2b;--rose-ink:#f5b6cd}}
:root[data-theme="dark"]{--g1:#b9cbff;--g2:#93aef5;--g3:#7493e0;--g4:#5b79c4;--g5:#4864a5;--g6:#3a5185;--g7:#2e4067;--g8:#25314d;--g9:#1f283d;
  --r1:#ffb3cf;--r2:#f487ae;--r3:#d25f8a;--r4:#9c3e63;--r5:#5a2740;--gt-dark:#10131e;--gt-light:#eceef7;--sunk:#1d2233;--navy:#7d9ce6;--rose:#ec6b9b;
  --navy-soft:#1f2a47;--rose-soft:#3a1d2b;--rose-ink:#f5b6cd}
.verdict{margin:18px 0 0;padding:18px 20px;border-radius:14px;background:var(--navy-soft);font-size:17px;line-height:1.6}
.verdict b{font-family:"Noto Serif KR","Batang",serif;font-size:21px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,210px),1fr));gap:12px;margin-top:14px}
.kpi{background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:14px 16px;min-width:0}
.kpi .t{font-size:12px;font-weight:600;color:var(--muted);letter-spacing:.04em}
.kpi .v{font-family:"Noto Serif KR","Batang",serif;font-size:34px;font-weight:700;line-height:1.15;margin-top:2px;font-variant-numeric:tabular-nums}
.kpi .v small{font-family:inherit;font-size:14px;color:var(--muted);font-weight:500;margin-left:3px}
.kpi .c{font-size:12.5px;color:var(--ink-2)}
.kpi.n{border-top:4px solid var(--rose)} .kpi.m{border-top:4px solid var(--navy)}
.up{color:var(--navy)} .down{color:var(--rose)}
.two{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:12px;margin-top:12px;align-items:start}
@media (max-width:820px){.two{grid-template-columns:1fr}}
.mx{border-collapse:separate;border-spacing:3px;width:100%;font-variant-numeric:tabular-nums}
.mx th{font-size:12px;color:var(--muted);font-weight:600;padding:4px 6px;text-align:center;white-space:nowrap;border:0}
.mx th.grp{color:var(--ink);font-size:13px;border-bottom:2px solid var(--line)}
.mx td{height:44px;min-width:58px;text-align:center;border-radius:8px;font-weight:700;font-size:15px;padding:2px 6px;border:0;white-space:nowrap}
.mx td small{display:block;font-size:10.5px;font-weight:500;opacity:.85}
.mx td.area{text-align:left;font-weight:700;background:transparent;min-width:84px}
.mx td.na{background:var(--sunk);color:var(--muted);font-weight:400;font-size:12px}
.mx td.gap{min-width:8px;background:transparent}
.mx tr.avg td.area{color:var(--muted)}
.tag2{display:inline-block;font-size:11px;font-weight:700;padding:1px 7px;border-radius:99px;margin-left:6px;vertical-align:middle}
.tag2.good{background:var(--navy-soft);color:var(--navy)} .tag2.weak{background:var(--rose-soft);color:var(--rose-ink)}
.ramp{display:flex;gap:2px;align-items:center;font-size:11px;color:var(--muted);flex-wrap:wrap;margin-top:10px}
.ramp span{width:20px;height:12px;border-radius:3px;display:inline-block}
.sw{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:12px;margin-top:12px}
.sw .box{border-radius:14px;padding:14px 16px}
.sw .good{background:var(--navy-soft)} .sw .weak{background:var(--rose-soft)}
.tabbar{position:sticky;top:0;z-index:4;display:flex;gap:4px;flex-wrap:wrap;margin:40px 0 16px;padding:5px;border-radius:12px;background:var(--sunk);
  box-shadow:0 0 0 6px var(--bg)}
.tabbar button{font:inherit;font-size:14.5px;font-weight:600;border:0;background:transparent;color:var(--ink-2);padding:9px 16px;border-radius:9px;cursor:pointer}
.tabbar button[aria-selected="true"]{background:var(--surface);color:var(--ink);box-shadow:0 1px 3px rgba(20,25,50,.15)}
.tabpane h3{font-size:16px;margin:0 0 4px}
.sw h3{margin:0 0 6px;font-size:14px}.sw ul{margin:0;padding-left:18px}.sw li{margin:4px 0;font-size:14px}
"""


def g_cell(g, kind):
    """kind 'n'(내신 5등급, 로즈) / 'm'(모의 9등급, 네이비). g는 소수일 수 있다."""
    if g is None:
        return None
    k = max(1, min(5 if kind == "n" else 9, round(g)))
    if kind == "n":
        return f"background:var(--r{k});color:{'var(--gt-dark)' if k <= 2 else 'var(--gt-light)'}"
    return f"background:var(--g{k});color:{'var(--gt-dark)' if k <= 4 else 'var(--gt-light)'}"


def fmt(g, d=2):
    """정수면 그대로(2), 아니면 소수 d자리(2.50)."""
    if g is None:
        return "—"
    return f"{g:.0f}" if abs(g - round(g)) < 1e-9 else f"{g:.{d}f}"


def _delta(prev, cur, d=2):
    if prev is None or cur is None:
        return ""
    x = prev - cur
    if abs(x) < 0.005:
        return "<span class='c'>지난번과 같음</span>"
    return f"<span class='{'up' if x > 0 else 'down'}'>{'▲' if x > 0 else '▼'} {abs(x):.{d}f}</span>"


def verdict(o):
    parts = []
    p = o["pos"]
    if p:
        parts.append(f"<b>학년 {p['band']}</b> · 내신 전체 평균으로 학년 {p['n']}명 중 {p['rank']}번째(상위 {p['top']:.0f}%)")
    if o["naesin_trend"]:
        parts.append(f"내신은 {o['naesin_trend']}")
    if o["mock_trend"]:
        parts.append(f"모의는 최근 {o['mock_trend']}")
    if o["good"]:
        parts.append("강점 " + "·".join(r["area"] for r in o["good"]))
    if o["weak"]:
        parts.append("보완 " + "·".join(r["area"] for r in o["weak"]))
    if not parts:
        return ""
    return "<div class='verdict'>" + " · ".join(parts) + "</div>"


def kpis(o):
    ls, ps, lm, fm = o["last_sem"], o["prev_sem"], o["last_mock"], o["first_mock"]
    cards = []
    n_sems = sum(1 for t in o["table"] if t["avg"] is not None)
    cards.append(("n", "내신 전체 평균", fmt(o["overall"]), "등급",
                  f"학기말 {n_sems}개 학기 · 학점 반영 · 5등급제" if o["overall"] is not None else "학기말 성적이 아직 없습니다"))
    cards.append(("n", f"최근 학기 내신 · {ls['label']}" if ls else "최근 학기 내신", fmt(ls["avg"]) if ls else "—", "등급",
                  (_delta(ps["avg"], ls["avg"]) + (f" <span class='c'>{ps['label']} {ps['avg']:.2f}에서</span>" if ps else "")) if ls else ""))
    cards.append(("m", f"모의 평균 등급 · {lm['label']}" if lm else "모의 평균 등급", fmt(lm["avg"]) if lm else "—", "등급",
                  ("국·수·영·탐구 평균(9등급) · " + (_delta(fm["avg"], lm["avg"]) + f" <span class='c'>{fm['label']} {fm['avg']:.2f}에서</span>"
                                               if fm and fm is not lm else "")) if lm else "모의고사 자료가 없습니다"))
    mp = o["mock_pos"]
    cards.append(("m", "모의 백분위 · 국·수·탐 평균", fmt(lm["pct"], 1) if lm and lm["pct"] is not None else "—", "",
                  f"전국 상위 {100 - lm['pct']:.0f}% 정도" + (f" · 같은 회차 저장된 {mp['n']}명 중 {mp['rank']}번째" if mp else "")
                  if lm and lm["pct"] is not None else ""))
    return "<div class='kpis'>" + "".join(
        f"<div class='kpi {k}'><div class='t'>{E(t)}</div><div class='v'>{v}<small>{u}</small></div><div class='c'>{c}</div></div>"
        for k, t, v, u, c in cards) + "</div>"


def line_chart(title, sub, labels, vals, lo, hi, kind, groups=None, missing="없음"):
    """등급 흐름(위쪽이 1등급). 점마다 값을 적는다."""
    W, H, L, R, T, B = 420, 210, 30, 16, 26, 44
    n = len(labels)
    X = lambda i: L + (W - L - R) * (i + 0.5) / max(1, n)  # noqa: E731
    Y = lambda g: T + (H - T - B) * (g - lo) / (hi - lo)  # noqa: E731
    color = "var(--rose)" if kind == "n" else "var(--navy)"
    o = f"<svg viewBox='0 0 {W} {H}' role='img' aria-label='{E(title)}'>"
    for g in range(lo, hi + 1, 1 if hi <= 5 else 2):
        o += f"<line x1='{L}' x2='{W - R}' y1='{Y(g):.1f}' y2='{Y(g):.1f}' stroke='var(--grid)'/><text x='{L - 8}' y='{Y(g) + 4:.1f}' text-anchor='end'>{g}</text>"
    if groups:
        for name, (a, b) in groups.items():
            o += (f"<line x1='{X(a) - 10:.1f}' x2='{X(b) + 10:.1f}' y1='{H - 16}' y2='{H - 16}' stroke='var(--line)'/>"
                  f"<text x='{(X(a) + X(b)) / 2:.1f}' y='{H - 3}' text-anchor='middle' style='fill:var(--ink-2);font-weight:600'>{E(name)}</text>")
    pts = [(X(i), Y(v), v) for i, v in enumerate(vals) if v is not None]
    if len(pts) > 1:
        o += "<path d='" + "".join(f"{'L' if k else 'M'}{x:.1f},{y:.1f}" for k, (x, y, _) in enumerate(pts)) + \
             f"' fill='none' stroke='{color}' stroke-width='2.4' stroke-linejoin='round'/>"
    for i, v in enumerate(vals):
        o += f"<text x='{X(i):.1f}' y='{H - B + 16}' text-anchor='middle'>{E(labels[i])}</text>"
        if v is None:
            o += f"<text x='{X(i):.1f}' y='{Y((lo + hi) / 2):.1f}' text-anchor='middle'>{E(missing)}</text>"
            continue
        o += (f"<circle cx='{X(i):.1f}' cy='{Y(v):.1f}' r='5.5' fill='{color}' stroke='var(--surface)' stroke-width='2'><title>{E(labels[i])} {v:.2f}등급</title></circle>"
              f"<text x='{X(i):.1f}' y='{Y(v) - 10:.1f}' text-anchor='middle' style='fill:var(--ink);font-weight:700'>{v:.1f}</text>")
    return f"<div class='card'><b>{E(title)}</b><p class='sub' style='margin:2px 0 6px'>{E(sub)}</p>{o}</svg></div>"


def charts(o):
    t = [x for x in o["table"]]
    n_labels = [x["label"].replace("고", "고") for x in t]
    n_vals = [x["avg"] for x in t]
    m = o["mocks"]
    groups = {}
    for i, x in enumerate(m):
        k = f"고{x['school_grade']}"
        groups[k] = (groups.get(k, (i, i))[0], i)
    by_year = " · ".join(f"고{g} 평균 {v:.2f}" for g, v in sorted(o["by_year"].items()) if v is not None)
    return ("<div class='two'>"
            + line_chart("내신 학기별 평균 등급", f"5등급제 · 학점 반영 · 위쪽이 1등급" + (f" · {by_year}" if by_year else ""),
                         [x["label"] for x in t], n_vals, 1, 5, "n", missing="학기말 전")
            + line_chart("모의고사 회차별 평균 등급", "9등급제 · 국·수·영·탐구 평균 · 위쪽이 1등급",
                         [f"{x['month']}월" for x in m], [x["avg"] for x in m], 1, 9, "m", groups, missing="결시")
            + "</div>")


def matrix(o):
    """교과 × 학기(학년별 묶음 + 학년 평균) 내신, 그리고 모의 최근·최근 4회 평균."""
    t = o["table"]
    years = []
    for x in t:
        if x["school_grade"] not in years:
            years.append(x["school_grade"])
    good = {r["area"] for r in o["good"]}
    weak = {r["area"] for r in o["weak"]}
    recent = [m for m in o["mocks"] if m["avg"] is not None][-4:]
    lm = o["last_mock"]
    head1 = "<tr><th></th>"
    head2 = "<tr><th></th>"
    for y in years:
        cols = [x for x in t if x["school_grade"] == y]
        head1 += f"<th class='grp' colspan='{len(cols) + 1}'>고{y} 내신</th>"
        head2 += "".join(f"<th>{x['semester']}학기</th>" for x in cols) + "<th>학년 평균</th>"
    head1 += f"<th></th><th class='grp' colspan='2'>모의고사</th></tr>"
    head2 += f"<th></th><th>{E(lm['label']) if lm else '최근'}</th><th>최근 {len(recent)}회 평균</th></tr>"
    body = ""
    for a in overview.AREAS:
        tag = "<span class='tag2 good'>강점</span>" if a in good else ("<span class='tag2 weak'>보완</span>" if a in weak else "")
        tr = f"<tr><td class='area'>{a}{tag}</td>"
        for y in years:
            cols = [x for x in t if x["school_grade"] == y]
            for x in cols:
                g = x["areas"].get(a)
                if g is None:
                    tr += f"<td class='na'>{'학기말 전' if not x['has_final'] else '—'}</td>"
                else:
                    tr += f"<td style='{g_cell(g, 'n')}' title='{E(x['label'])} {a} {g:.2f}등급'>{fmt(g)}</td>"
            yv = overview._wavg([(x["areas"][a], 1) for x in cols if x["areas"].get(a) is not None])
            tr += f"<td style='{g_cell(yv, 'n')}'>{fmt(yv)}</td>" if yv is not None else "<td class='na'>—</td>"
        tr += "<td class='gap'></td>"
        s = lm["areas"].get(a) if lm else None
        if s and s.get("grade"):
            detail = f"{s['raw']:g}점" if a in ("영어", "한국사") and s.get("raw") is not None else (
                f"백분위 {s['percentile']:g}" if s.get("percentile") is not None else "")
            tr += f"<td style='{g_cell(s['grade'], 'm')}'>{s['grade']}<small>{E(detail)}</small></td>"
        else:
            tr += "<td class='na'>—</td>"
        mg = [m["areas"][a]["grade"] for m in recent if m["areas"].get(a) and m["areas"][a].get("grade")]
        mv = sum(mg) / len(mg) if mg else None
        tr += f"<td style='{g_cell(mv, 'm')}'>{fmt(mv, 1)}</td>" if mv is not None else "<td class='na'>—</td>"
        body += tr + "</tr>"
    # 평균 줄
    tr = "<tr class='avg'><td class='area'>평균</td>"
    for y in years:
        cols = [x for x in t if x["school_grade"] == y]
        for x in cols:
            tr += f"<td style='{g_cell(x['avg'], 'n')}'>{fmt(x['avg'])}</td>" if x["avg"] is not None else "<td class='na'>—</td>"
        yv = o["by_year"].get(y)
        tr += f"<td style='{g_cell(yv, 'n')}'>{fmt(yv)}</td>" if yv is not None else "<td class='na'>—</td>"
    tr += "<td class='gap'></td>"
    tr += (f"<td style='{g_cell(lm['avg'], 'm')}'>{lm['avg']:.2f}</td>" if lm else "<td class='na'>—</td>")
    ra = [m["avg"] for m in recent]
    tr += (f"<td style='{g_cell(sum(ra) / len(ra), 'm')}'>{sum(ra) / len(ra):.2f}</td>" if ra else "<td class='na'>—</td>") + "</tr>"
    ramp = ("<div class='ramp'>내신 1" + "".join(f"<span style='background:var(--r{k})'></span>" for k in range(1, 6))
            + "5등급 &nbsp;·&nbsp; 모의 1" + "".join(f"<span style='background:var(--g{k})'></span>" for k in range(1, 10))
            + "9등급 &nbsp;·&nbsp; 색이 진할수록 좋은 등급</div>")
    return (f"<div class='card' style='overflow-x:auto'><table class='mx'>{head1}{head2}{body}{tr}</table>{ramp}"
            "<p class='sub' style='margin:6px 0 0'>내신 칸은 그 교과 과목들의 석차등급을 학점으로 평균한 값입니다(체육·예술 제외). "
            "모의 칸 아래 작은 글씨는 영어·한국사는 원점수, 나머지는 백분위입니다.</p></div>")


def strengths_html(o):
    def line(r):
        bits = []
        if r["naesin"] is not None:
            bits.append(f"내신 평균 {r['naesin']:.2f}등급")
        if r["mock"] is not None:
            bits.append(f"모의 최근 평균 {r['mock']:.1f}등급")
        return f"<li><b>{r['area']}</b> · {' · '.join(bits)}</li>"
    good = "".join(line(r) for r in o["good"]) or "<li>다른 교과보다 두드러지게 좋은 교과는 아직 없습니다(고르게 비슷함).</li>"
    weak = "".join(line(r) for r in o["weak"]) or "<li>다른 교과보다 두드러지게 낮은 교과는 없습니다.</li>"
    base = []
    if o["overall"] is not None:
        base.append(f"내신 전체 평균 {o['overall']:.2f}")
    if o["last_mock"]:
        base.append(f"모의 평균 {o['last_mock']['avg']:.2f}")
    return ("<div class='sw'>"
            f"<div class='box good'><h3>강점 교과</h3><ul>{good}</ul></div>"
            f"<div class='box weak'><h3>보완할 교과</h3><ul>{weak}</ul></div></div>"
            f"<p class='sub' style='margin:6px 0 0'>이 학생 자신의 평균({' · '.join(base)})과 견주어 정했습니다. 다른 학생과의 비교가 아닙니다.</p>")


def render(o):
    return (verdict(o) + kpis(o) + charts(o)
            + "<h2 style='margin-top:28px'>교과별 · 학기별 성적표</h2>"
              "<p class='sub'>한 줄이 한 교과입니다. 학년별로 묶고 학년 평균을 붙였습니다. 오른쪽은 모의고사입니다.</p>"
            + matrix(o)
            + "<h2 style='margin-top:28px'>강점과 보완점</h2>" + strengths_html(o))
