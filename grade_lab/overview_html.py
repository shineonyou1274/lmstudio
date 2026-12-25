"""학생 한눈에 화면 조각(HTML·SVG). 색: 내신은 로즈 계열(5등급), 모의는 네이비 계열(9등급), 진할수록 좋은 등급.
내신과 모의는 잣대가 달라 한 그래프에 섞지 않는다."""
from __future__ import annotations

import html

import overview
import visuals

E = lambda s: html.escape("" if s is None else str(s))  # noqa: E731

CSS = """
:root{--g1:#18265c;--g2:#253f88;--g3:#3a59a8;--g4:#5a78bd;--g5:#829cd1;--g6:#a9bce2;--g7:#cbd7ee;--g8:#e2e9f6;--g9:#eff3fa;
  --r1:#7e1d46;--r2:#b03566;--r3:#d4648f;--r4:#ea9fbb;--r5:#f6d4e1;--gt-dark:#ffffff;--gt-light:#1a2140;--sunk:#efecf2;--navy:#2c4a9a;--rose:#d0477b;
  --navy-soft:#e8edf8;--rose-soft:#fbe9f0;--rose-ink:#8c2350;
  --good:#2f7d5b;--good-soft:#e5f3ec;--warn:#b4530a;--warn-soft:#fdf0e3;--warn-ink:#7f3a06}
/* 어두운 화면: 등급 색(진할수록 좋음)은 밝은 화면과 똑같이 둔다(안내와 어긋나지 않게). 둘레 색만 바꾼다. */
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--sunk:#1d2233;--navy:#8fa9ee;--rose:#ef7aa6;--navy-soft:#1f2a47;
  --rose-soft:#3a1d2b;--rose-ink:#f5b6cd;--good:#62c79b;--good-soft:#16302a;--warn:#f0a35a;--warn-soft:#3a2a14;--warn-ink:#f6cf9c}}
:root[data-theme="dark"]{--sunk:#1d2233;--navy:#8fa9ee;--rose:#ef7aa6;--navy-soft:#1f2a47;--rose-soft:#3a1d2b;--rose-ink:#f5b6cd;
  --good:#62c79b;--good-soft:#16302a;--warn:#f0a35a;--warn-soft:#3a2a14;--warn-ink:#f6cf9c}
.lc text{font-size:13px}
.verdict{margin:18px 0 0;padding:18px 20px;border-radius:14px;background:var(--navy-soft);font-size:17px;line-height:1.6}
.verdict b{font-family:"Noto Serif KR","Batang",serif;font-size:21px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,210px),1fr));gap:12px;margin-top:14px}
.kpi{background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:14px 16px;min-width:0}
.kpi .t{font-size:12px;font-weight:600;color:var(--muted);letter-spacing:.04em}
.kpi .v{font-family:"Noto Serif KR","Batang",serif;font-size:34px;font-weight:700;line-height:1.15;margin-top:2px;font-variant-numeric:tabular-nums}
.kpi .v small{font-family:inherit;font-size:14px;color:var(--muted);font-weight:500;margin-left:3px}
.kpi .c{font-size:12.5px;color:var(--ink-2)}
.kpi.n{border-top:4px solid var(--rose)} .kpi.m{border-top:4px solid var(--navy)}
.up{color:var(--good)} .down{color:var(--warn)}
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
.tag2.good{background:var(--good-soft);color:var(--good)} .tag2.weak{background:var(--warn-soft);color:var(--warn-ink)}
.ramp{display:flex;gap:2px;align-items:center;font-size:11px;color:var(--muted);flex-wrap:wrap;margin-top:10px}
.ramp span{width:20px;height:12px;border-radius:3px;display:inline-block}
.sw{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:12px;margin-top:12px}
.sw .box{border-radius:14px;padding:14px 16px}
.sw .good{background:var(--good-soft)} .sw .weak{background:var(--warn-soft)}
.tabbar{position:sticky;top:0;z-index:4;display:flex;gap:8px;flex-wrap:wrap;margin:40px 0 16px;padding:8px 0;background:var(--bg)}
.tabbar button{font:inherit;font-size:14.5px;font-weight:600;border:1px solid var(--line);background:var(--surface);color:var(--ink);padding:10px 12px;border-radius:10px;cursor:pointer;
  flex:1 1 auto;text-align:center;white-space:nowrap;box-shadow:0 1px 0 var(--line),0 2px 5px rgba(20,25,50,.06)}
.tabbar button:hover{border-color:var(--ink-2);box-shadow:0 1px 0 var(--ink-2),0 4px 10px rgba(20,25,50,.10);transform:translateY(-1px)}
.tabbar button[aria-selected="true"]{background:var(--ink);color:var(--bg);border-color:var(--ink);box-shadow:none;transform:none}
.univbar{display:flex;gap:4px;flex-wrap:wrap;margin:16px 0 12px;padding:4px;border-radius:12px;background:var(--sunk)}
.univbar button{font:inherit;font-size:14px;font-weight:600;border:0;background:transparent;color:var(--ink-2);padding:7px 14px;border-radius:9px;cursor:pointer}
.univbar button[aria-selected="true"]{background:var(--surface);color:var(--ink);box-shadow:0 1px 3px rgba(20,25,50,.15)}
.tabpane h3{font-size:16px;margin:0 0 4px}
.sw h3{margin:0 0 6px;font-size:14px}.sw ul{margin:0;padding-left:18px}.sw li{margin:4px 0;font-size:14px}
"""


def g_cell(g, kind):
    """kind 'n'(내신 5등급, 로즈) / 'm'(모의 9등급, 네이비). g는 소수일 수 있다."""
    if g is None:
        return None
    if kind == "n9":         # 9등급제 내신: 1~9를 로즈 5칸에 나눠 담는다
        kind, g = "n", 1 + (g - 1) / 2
    k = max(1, min(5 if kind == "n" else 9, round(g)))
    if kind == "n":
        return f"background:var(--r{k});color:{'var(--gt-dark)' if k <= 2 else 'var(--gt-light)'}"
    return f"background:var(--g{k});color:{'var(--gt-dark)' if k <= 4 else 'var(--gt-light)'}"


def fmt(g, d=2):
    """정수면 그대로(2), 아니면 소수 d자리(2.50)."""
    if g is None:
        return "—"
    return f"{g:.0f}" if abs(g - round(g)) < 1e-9 else f"{g:.{d}f}"


def _delta(prev, cur, d=2, label="", big=0.3):
    """지난 값과 견준 변화. big보다 작은 변화는 회색으로 적는다(위쪽 한 줄 평의 '꾸준함'과 같은 잣대)."""
    if prev is None or cur is None:
        return ""
    x = prev - cur
    if abs(x) < 0.1:          # 0.1등급보다 작은 차이는 변화로 보지 않는다
        return f"<span class='c'>{E(label)} {prev:.{d}f}과 비슷</span>" if label else "<span class='c'>비슷함</span>"
    cls = ("up" if x > 0 else "down") if abs(x) >= big - 1e-9 else "c"
    return f"<span class='{cls}'>{'▲' if x > 0 else '▼'} {abs(x):.{d}f}</span>" + (f" <span class='c'>{E(label)} {prev:.{d}f}에서</span>" if label else "")


def verdict(o):
    parts = []
    p = o["pos"]
    if p:
        if p.get("estimated"):
            parts.append(f"<b>학년 {p['band']}</b> · 내신 평균 {p['avg5']:.2f}등급으로 추정한 위치 상위 약 {p['top']:.0f}%")
        else:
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


def kpis(o, ranks=True, parent=False):
    ls, ps, lm, fm = o["last_sem"], o["prev_sem"], o["last_mock"], o.get("ref_mock") or o["first_mock"]
    cards = []
    n_sems = sum(1 for t in o["table"] if t["avg"] is not None)
    cards.append(("n", "내신 전체 평균", fmt(o["overall"]), "등급",
                  f"학기말 {n_sems}개 학기 · 학점 반영 · {o.get('scale', 5)}등급제" if o["overall"] is not None else "학기말 성적이 아직 없습니다"))
    cards.append(("n", f"최근 학기 내신 · {ls['label']}" if ls else "최근 학기 내신", fmt(ls["avg"]) if ls else "—", "등급",
                  (_delta(ps["avg"], ls["avg"], 2, ps["label"]) if ps else "첫 학기말 성적") if ls else ""))
    cards.append(("m", f"모의 평균 등급 · {lm['label']}" if lm else "모의 평균 등급", f"{lm['avg']:.1f}" if lm else "—", "등급",
                  ("국·수·영·탐구 평균(9등급)" + (" · " + _delta(fm["avg"], lm["avg"], 1, fm["label"], 0.5)
                                         if fm and fm is not lm else "")) if lm else "모의고사 자료가 없습니다"))
    mp = o["mock_pos"]
    cards.append(("m", "모의 백분위 · 국·수·탐 평균", f"{lm['pct']:.0f}" if lm and lm["pct"] is not None else "—", "",
                  f"전국 상위 {100 - lm['pct']:.0f}% 정도" + (f" · 같은 회차 저장된 {mp['n']}명 중 {mp['rank']}번째" if mp and ranks else "")
                  if lm and lm["pct"] is not None else ""))
    return "<div class='kpis'>" + "".join(
        f"<div class='kpi {k}'><div class='t'>{E(t)}</div><div class='v'>{v}<small>{u}</small></div><div class='c'>{c}</div></div>"
        for k, t, v, u, c in cards) + "</div>" + (parent_source(o) if parent else source_line(o))


def mini(o):
    """다른 탭을 볼 때 위쪽 요약을 대신하는 한 줄(요약이 화면 절반을 차지하지 않게)."""
    parts = []
    if o["pos"]:
        parts.append(f"학년 <b>{o['pos']['band']}</b>")
    if o["overall"] is not None:
        parts.append(f"내신 전체 <b>{fmt(o['overall'])}</b>")
    if o["last_mock"]:
        parts.append(f"모의 {E(o['last_mock']['label'])} <b>{o['last_mock']['avg']:.1f}</b>")
        if o["last_mock"]["pct"] is not None:
            parts.append(f"백분위 <b>{o['last_mock']['pct']:.0f}</b>")
    if not parts:
        return "<div id='mini' hidden><button type='button' hidden></button></div>"
    return ("<div id='mini' hidden>" + "".join(f"<span>{x}</span>" for x in parts)
            + "<button type='button' class='linkbtn'>요약 펴기</button></div>")


def parent_source(o):
    """가정 통신문용: 선생님끼리 쓰는 말(일람표 계산 등) 대신 달라질 수 있다는 것만 알린다."""
    if all(x.get("source") in ("확정(학생부)", "아직 없음", None) for x in o["table"]):
        return ""
    return "<p class='sub src' style='margin:8px 0 0'>학교생활기록부가 확정되기 전의 학기 성적이 들어 있어, 확정되면 조금 달라질 수 있습니다.</p>"


def source_line(o):
    """내신 평균이 무엇으로 계산한 값인지. 예상등급이 섞이면 화면과 인쇄물 모두에서 바로 보이게 한다."""
    t = [x for x in o["table"] if x.get("source") and x["source"] != "아직 없음"]
    if not t:
        return ""
    by = {}
    for x in t:
        by.setdefault(x["source"], []).append(x["label"])
    text = " · ".join(f"{k}({', '.join(v)})" for k, v in by.items())
    warn = "<b>예상등급이 들어 있어 학생부가 확정되면 달라질 수 있습니다.</b> " if "예상" in by else ""
    return f"<p class='sub src' style='margin:8px 0 0'>{warn}내신 자료: {E(text)}</p>"


def line_chart(title, sub, labels, vals, lo, hi, kind, groups=None, missing="없음", W=420, H=210):
    """등급 흐름(위쪽이 1등급). 점마다 값을 적는다."""
    L, R, T, B = 30, 16, 26, 44
    n = len(labels)
    X = lambda i: L + (W - L - R) * (i + 0.5) / max(1, n)  # noqa: E731
    Y = lambda g: T + (H - T - B) * (g - lo) / (hi - lo)  # noqa: E731
    color = "var(--rose)" if kind == "n" else "var(--navy)"
    o = f"<svg class='lc' viewBox='0 0 {W} {H}' role='img' aria-label='{E(title)}'>"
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
            + line_chart("내신 학기별 평균 등급", f"{o.get('scale', 5)}등급제 · 학점 반영 · 위쪽이 1등급" + (f" · {by_year}" if by_year else ""),
                         [x["label"] for x in t], n_vals, 1, o.get("scale", 5), "n", missing="학기말 전")
            + line_chart("모의고사 회차별 평균 등급", "9등급제 · 국·수·영·탐구 평균 · 위쪽이 1등급",
                         [f"{x['month']}월" for x in m], [x["avg"] for x in m], 1, 9, "m", groups, missing="결시")
            + "</div>")


def matrix(o):
    """교과 × 학기(학년별 묶음 + 학년 평균) 내신, 그리고 모의 최근·최근 4회 평균."""
    pending = [x["label"] for x in o["table"] if not x["has_final"] and not any(v is not None for v in x["areas"].values())]
    t = [x for x in o["table"] if x["label"] not in pending]     # 학기말 성적이 없는 학기는 칸을 빼고 아래에 한 줄로 알린다
    years = []
    for x in t:
        if x["school_grade"] not in years:
            years.append(x["school_grade"])
    kn = 'n9' if o.get('scale') == 9 else 'n'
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
                    tr += "<td class='na'>—</td>"
                else:
                    tr += f"<td style='{g_cell(g, kn)}' title='{E(x['label'])} {a} {g:.2f}등급'>{g:.1f}</td>"
            yv = overview._wavg([(x["areas"][a], 1) for x in cols if x["areas"].get(a) is not None])
            tr += f"<td style='{g_cell(yv, kn)}'>{yv:.2f}</td>" if yv is not None else "<td class='na'>—</td>"
        tr += "<td class='gap'></td>"
        s = lm["areas"].get(a) if lm else None
        if s and s.get("grade"):
            detail = f"{s['raw']:g}점" if a in ("영어", "한국사") and s.get("raw") is not None else (
                f"백분위 {s['percentile']:.0f}" if s.get("percentile") is not None else "")
            tr += f"<td style='{g_cell(s['grade'], 'm')}'>{s['grade']}<small>{E(detail)}</small></td>"
        else:
            tr += "<td class='na'>—</td>"
        mg = [m["areas"][a]["grade"] for m in recent if m["areas"].get(a) and m["areas"][a].get("grade")]
        mv = sum(mg) / len(mg) if mg else None
        tr += f"<td style='{g_cell(mv, 'm')}'>{mv:.1f}</td>" if mv is not None else "<td class='na'>—</td>"
        body += tr + "</tr>"
    # 평균 줄
    tr = "<tr class='avg'><td class='area'>평균</td>"
    for y in years:
        cols = [x for x in t if x["school_grade"] == y]
        for x in cols:
            tr += f"<td style='{g_cell(x['avg'], kn)}'>{x['avg']:.2f}</td>" if x["avg"] is not None else "<td class='na'>—</td>"
        yv = overview._wavg([p for x in cols for p in x["pairs"]])
        tr += f"<td style='{g_cell(yv, kn)}'>{yv:.2f}</td>" if yv is not None else "<td class='na'>—</td>"
    tr += "<td class='gap'></td>"
    tr += (f"<td style='{g_cell(lm['avg'], 'm')}'>{lm['avg']:.1f}</td>" if lm else "<td class='na'>—</td>")
    ra = [m["avg"] for m in recent]
    tr += (f"<td style='{g_cell(sum(ra) / len(ra), 'm')}'>{sum(ra) / len(ra):.1f}</td>" if ra else "<td class='na'>—</td>") + "</tr>"
    ramp = ("<div class='ramp'>내신 1" + "".join(f"<span style='background:var(--r{k})'></span>" for k in range(1, 6))
            + f"{o.get('scale', 5)}등급 &nbsp;·&nbsp; 모의 1" + "".join(f"<span style='background:var(--g{k})'></span>" for k in range(1, 10))
            + "9등급 &nbsp;·&nbsp; 색이 진할수록 좋은 등급</div>")
    return (f"<div class='card' style='overflow-x:auto'><table class='mx'>{head1}{head2}{body}{tr}</table>{ramp}"
            + (f"<p class='sub' style='margin:6px 0 0'>{E('·'.join(pending))}은 학기말 성적이 나오면 표시됩니다.</p>" if pending else "")
            + "<p class='sub table-note' style='margin:6px 0 0'>내신 칸은 그 교과 과목들의 석차등급을 학점으로 평균한 값입니다(체육·예술 제외). "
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
    recent = [m["avg"] for m in o["mocks"] if m["avg"] is not None][-4:]
    if recent:
        base.append(f"모의 최근 {len(recent)}회 평균 {sum(recent) / len(recent):.2f}")
    return ("<div class='sw'>"
            f"<div class='box good'><h3>강점 교과</h3><ul>{good}</ul></div>"
            f"<div class='box weak'><h3>보완할 교과</h3><ul>{weak}</ul></div></div>"
            f"<p class='sub' style='margin:6px 0 0'>이 학생 자신의 평균({' · '.join(base)})과 견주어 정했습니다. 다른 학생과의 비교가 아닙니다.</p>")


def top3(fs):
    """맨 위에서 바로 볼 것 셋: 살펴볼 것 둘과 잘한 점 하나(없으면 있는 것으로 채운다)."""
    down, up = [f for f in fs if f["tone"] == "down"], [f for f in fs if f["tone"] == "up"]
    pick = down[:2] + up[:1]
    pick += [f for f in down[2:] + up[1:] if len(pick) < 3][:3 - len(pick)]
    name = {"down": "살펴볼 것", "up": "잘한 점"}
    return "<ul class='top3'>" + "".join(f"<li class='{f['tone']}'><b>{name[f['tone']]}</b>{E(f['text'])}</li>" for f in pick) + "</ul>" if pick else ""


def render(o):
    """머리(한 줄 요약·핵심 숫자) + 성적 한눈에."""
    return verdict(o) + kpis(o) + body(o)


def body(o):
    return (visuals.position(o) + charts(o)
            + "<h2 style='margin-top:28px'>교과별 · 학기별 성적표</h2>"
              "<p class='sub'>한 줄이 한 교과입니다. 학년별로 묶고 학년 평균을 붙였습니다. 오른쪽은 모의고사입니다.</p>"
            + matrix(o)
            + "<h2 style='margin-top:28px'>강점과 보완점</h2>" + strengths_html(o) + visuals.balance(o))


# ---------- 진학 참고 ----------

VCOLOR = {"안정": "background:var(--g2);color:var(--gt-dark)", "적정": "background:var(--g4);color:var(--gt-dark)",
          "소신": "background:var(--g7);color:var(--gt-light)", "도전": "background:var(--sunk);color:var(--muted)",
          "범위 안": "background:var(--g4);color:var(--gt-dark)", "범위 근처": "background:var(--g7);color:var(--gt-light)", "범위 밖": "background:var(--sunk);color:var(--muted)",
          "실기": "background:transparent;color:var(--muted);border:1px dashed var(--line)"}
CSS += """
.adm-u{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:12px;margin-top:10px}
.adm h4{margin:0;font-size:15px}.adm .src{font-size:11px;color:var(--muted)}
.mins{display:flex;gap:4px;flex-wrap:wrap;margin:8px 0}
.mins span{font-size:11.5px;padding:3px 7px;border-radius:7px;background:var(--sunk);color:var(--muted)}
.mins span.ok{background:var(--navy);color:var(--gt-dark)}
.vchip{display:inline-block;font-size:11.5px;font-weight:700;padding:2px 8px;border-radius:99px}
.cnt{display:flex;gap:6px;flex-wrap:wrap;margin:6px 0}
.ulist{width:100%;border-collapse:collapse;font-size:13px;font-variant-numeric:tabular-nums}
.ulist td,.ulist th{padding:5px 6px;border-bottom:1px solid var(--line);text-align:center;white-space:nowrap}
.ulist td.l,.ulist th.l{text-align:left;white-space:normal}
"""


def _f4(x):
    return f"{float(x):.4f}"


def pnu_html(p):
    """부산대 2028 학생부교과 교과 성적(원문 규칙으로 계산한 값)."""
    import pnu as _p
    if not p["ok"]:
        return ("<div class='card'><b>부산대 2028 학생부교과 교과 성적</b><p class='sub' style='margin:4px 0 0'>"
                + " ".join(E(n) for n in p["notes"]) + "</p></div>")
    g, gn = p["gyogwa"], p["gyogwa_no_history"]
    terms = f"{p['terms'][0]}~{p['terms'][-1]}" if len(p["terms"]) > 1 else p["terms"][0]
    w = g["credits"]
    drop = lambda a, b: float((_p.CONV[a] - _p.CONV[b]) * 4 * _p.SCORE_MAX / 100 / w)
    hist = ""
    if gn and gn["score"] != g["score"]:
        hist = (f"<p class='sub' style='margin:6px 0 0'><b>한국사</b> · 2022 개정 학생부는 한국사를 '사회(역사/도덕포함)' 교과에 적고, 부산대 2027 수시모집요강도 반영교과에 한국사를 넣었으므로(예시 계산 포함) 넣어서 계산했습니다. "
                f"참고로 한국사를 빼면 <b>{_f4(gn['score'])}</b>점입니다. 2028 수시모집요강이 나오면 다시 확인하세요.</p>")
    rows = ""
    for line, (ratio, picks, units) in _p.TAMGU.items():
        t = p["tamgu"][line]
        rt = " ".join(f"{k[0]}{v}" for k, v in ratio.items())
        head = f"<td class='l' style='min-width:8.5em' title='{E(units)}'><b>{line}</b><br><span class='na'>{rt}</span></td>"
        if not t:
            rows += f"<tr>{head}<td colspan='4' class='na'>반영교과 성적이 모자라 계산하지 않음</td></tr>"
            continue
        rows += (f"<tr>{head}"
                 f"<td>{_f4(t['A'])}</td><td title='{E(', '.join(t['ones']))}'>{float(t['B']):.2f} <span class='na'>({len(t['ones'])}과목)</span></td>"
                 f"<td><b>{_f4(t['stage1'])}</b></td><td>{_f4(t['as60'])}</td></tr>")
    return ("<div class='card' style='margin-bottom:14px'><b>부산대 2028 학생부교과 · 교과 성적 계산</b>"
            f"<div style='margin:8px 0 4px;font-size:15px'>교과우수·교과지역(농어촌·지역저소득 같음) <b style='font-size:22px'>{_f4(g['score'])}</b> / 80점"
            f" <span class='na'>· 반영교과 평균 {_f4(g['avg100'])} · 국·수·영·사·과 {g['n']}과목 {w}학점 · {E(terms)}</span></div>"
            f"<p class='sub' style='margin:0'>이 학생 학점 기준으로 4학점 과목 하나가 1→2등급이면 −{drop(1, 2):.2f}점, 2→3등급 −{drop(2, 3):.2f}점, 3→4등급 −{drop(3, 4):.2f}점, "
            f"4→5등급이면 −{drop(4, 5):.2f}점(5등급은 0점)입니다. 학업역량평가 20점은 따로 평가합니다.</p>{hist}"
            "<div class='tablewrap' style='margin-top:10px'><table class='ulist'><tr><th class='l'>탐구전형 계열<br><span class='na'>반영비율 %</span></th>"
            "<th>반영교과 A</th><th>우수과목 B</th><th>1단계(100)</th><th>60점 환산</th></tr>" + rows + "</table></div>"
            "<p class='sub' style='margin:6px 0 0'>탐구전형 계열: " + " · ".join(f"{k} = {u}" for k, (_, _, u) in _p.TAMGU.items()) + ". 1단계 학생부 교과 100%(모집인원의 7~10배수), 2단계 = 1단계 60점 + 교과역량면접 40점, 수능 최저 없음. "
            "우수과목 B는 지정교과(인문·사회 국·영·사, 자연 수·과)의 선택과목(공통과목 제외) 중 1등급 과목 수 × 0.05(최대 0.5).</p>"
            + "".join(f"<p class='sub' style='margin:4px 0 0'>{E(n)}</p>" for n in p["notes"])
            + f"<p class='sub' style='margin:6px 0 0'>출처: {E(_p.SOURCE)}. 계산은 원문 규칙 그대로(소수 다섯째 자리 버림)이고, "
            "아직 5등급제 합격선이 없어 합격 가능성은 판단하지 않습니다. 최종 모집요강에서 바뀔 수 있습니다.</p></div>")


def kyogwa_html(r):
    """univ2028 결과 한 대학 카드."""
    if r["status"] == "score" and r["score"] is not None:
        big = (f"<div style='display:flex;align-items:baseline;gap:8px;flex-wrap:wrap;margin-top:6px'>"
               f"<b style='font-family:\"Noto Serif KR\",serif;font-size:30px'>{r['score']}</b>"
               f"<span class='sub'>/ {r['max']}점</span></div>")
    elif r["status"] == "part":
        big = "<div class='notice' style='margin:6px 0'>반영하는 과목이 아직 다 나오지 않아 합계 점수는 내지 않았습니다</div>"
    elif r["status"] == "avg":
        big = "<div class='notice' style='margin:6px 0'>점수표 미공개 · 반영 과목 평균 등급만 보여 줍니다</div>"
    else:
        big = ""
    parts = "".join(f"<li><b>{E(k)}</b> {E(v)}</li>" for k, v in r["parts"])
    notes = "".join(f"<li>{E(n)}</li>" for n in r["notes"])
    return (f"<div class='card adm' style='border-top:4px solid var(--rose)'><h4>2028 교과 성적 · {E(r['name'])}</h4>{big}"
            f"<ul style='margin:6px 0 0;padding-left:18px;font-size:13.5px'>{parts}</ul>"
            f"<details><summary class='sub' style='cursor:pointer;margin-top:6px'>계산 기준과 빠진 것</summary>"
            f"<ul class='sub' style='margin:4px 0 0;padding-left:18px'>{notes}</ul></details>"
            f"<div class='src' style='margin-top:8px'>출처: {E(r['src'])} (원문 확인) · 합격 판단은 하지 않습니다(5등급제 합격선 없음)</div></div>")


def _rng(t):
    return "" if t["ok_min"] is None else f"{t['ok_min']:g}~{t['ok_max']:g}"


def alumni_card(rows, eq):
    """한 대학 탭의 '우리 학교 선배 기록'(수시)."""
    trs = "".join(
        f"<tr><td class='l'>{E(t['track'])}</td><td>{t['n']}</td><td>{t['ok']}" + (f" <span class='na'>(1차 {t['first']})</span>" if t["first"] else "")
        + f"</td><td>{t['ok_med'] if t['ok_med'] is not None else '—'}</td>"
        f"<td class='na'>{_rng(t)}</td>"
        + (f"<td>{t['near_ok']}/{t['near_n']}</td>" if eq is not None else "") + "</tr>" for t in rows)
    th = ("<tr><th class='l'>전형</th><th>지원</th><th>합격</th><th>합격자 내신 중앙</th><th>범위</th>"
          + ("<th>비슷한 내신 합격/지원</th>" if eq is not None else "") + "</tr>")
    yrs = sorted({y for t in rows for y in t["years"]})
    return (f"<div class='card adm' style='border-top:4px solid var(--navy)'><h4>우리 학교 선배 기록 (수시)</h4>"
            f"<div class='sub' style='margin:2px 0 6px'>{yrs[0] if yrs else ''}{'~' + str(yrs[-1]) if len(yrs) > 1 else ''} 졸업생 · 내신은 9등급"
            + (f" · '비슷한 내신' = 이 학생 9등급 환산 {eq:.2f} ±0.3" if eq is not None else "") + "</div>"
            f"{visuals.alumni_dots(rows, eq)}<div style='overflow-x:auto;margin-top:8px'><table class='ulist'>{th}{trs}</table></div>"
            "<div class='src' style='margin-top:6px'>학교 대입 기록 시트(이름 없이 저장) · 종합전형은 서류가 중심이라 내신만으로 정해지지 않습니다</div></div>")


def alumni_near_html(al):
    """진학 참고 맨 위: 이 학생과 내신이 비슷한 선배들의 합격 사례(모든 대학)."""
    if not al or not al.get("total"):
        return ""
    if al.get("eq") is None or not al["near_ok"]:
        return ("<div class='card' style='margin-top:12px'><b>비슷한 내신 선배 합격 사례</b>"
                "<p class='sub' style='margin:4px 0 0'>" + ("이 학생의 9등급 환산 위치가 아직 없어 견줄 수 없습니다."
                if al.get("eq") is None else "이 학생과 내신이 비슷한(±0.3) 선배의 합격 기록이 없습니다.") + "</p></div>")
    items = "".join(
        f"<li><b>{E(x['univ'])}</b> {E(x['track'])} · {x['n']}명"
        + (f" <span class='na'>({E(', '.join(x['majors']))})</span>" if x["majors"] else "") + "</li>" for x in al["near_ok"][:15])
    more = f"<p class='sub' style='margin:4px 0 0'>그 밖에 {len(al['near_ok']) - 15}곳</p>" if len(al["near_ok"]) > 15 else ""
    return (f"<div class='card' style='margin-top:12px'><b>비슷한 내신 선배 합격 사례</b> "
            f"<span class='sub'>9등급 환산 {al['eq']:.2f} ±0.3 · 수시 · 졸업생 {al['people']}명 기록</span>"
            f"<ul style='margin:6px 0 0;padding-left:18px;columns:2 260px;font-size:13.5px'>{items}</ul>{more}"
            "<p class='sub' style='margin:6px 0 0'>선배 내신은 9등급이고, 이 학생 위치는 부산교육청 대응표로 9등급 환산한 참고값입니다. "
            "같은 학교 선배 사례라 참고가 되지만 해마다 경쟁이 달라 합격을 보장하지 않습니다.</p></div>")


def admissions_html(a, pnu_res=None, kyo=None, al=None, table="", first=None):
    """table: 대학 비교표(visuals.univ_table). first: 처음에 열어 둘 대학(관심 대학이 있으면 그 첫째)."""
    if a["eq"] is None:
        head = "<div class='notice'>내신 학기말 성적이 아직 없어 합격선과 견줄 수 없습니다. 수능 최저는 모의고사로 계산합니다.</div>"
    else:
        import admissions as _ad0
        head = (f"<div class='verdict' style='background:var(--sunk);font-size:15px'>내신 학년 위치{'(추정)' if a.get('estimated') else ''} <b style='font-size:18px'>상위 {'약 ' if a.get('estimated') else ''}{a['top']:.0f}%</b> "
                f"· 지난 합격선(9등급 시절)에 견주면 <b style='font-size:18px'>{_ad0.plain_9(a['eq'])}</b>쯤입니다"
                "<br><span class='sub'>" + ("이 학생은 9등급제라 환산하지 않고 내신 평균을 그대로 썼습니다. " if a.get("nine") else "") + ("학년 학생 성적이 아직 다 들어오지 않아, 내신 평균(5등급)을 부산 지역 고2 15,978명의 누적 분포에 대어 위치를 추정했습니다. "
                if a.get("estimated") else "") + "9등급 환산은 같은 위치(상위 %)의 9등급 평균입니다(부산교육청 실측 대응표, 2026-09, 고2 1학기까지 누적). "
                "공식 환산식이 아니며 대학의 실제 환산 방식과 다릅니다. 종합전형은 서류(학생부) 평가가 중심이어서 "
                "내신만으로 합격이 정해지지 않습니다. 참고 범위로만 보세요.</span></div>")
    from collections import Counter
    import admissions as _ad
    import guide119
    import rural
    import univinfo

    def mins_html(line):
        if line["rule"] is None:
            return ""
        return ("<div class='mins'>" + "".join(
            f"<span class='{'ok' if h['ok'] else ''}' title='{E(h['how'])}'>{E(h['label'])} {'✓' if h['ok'] else ('?' if h['ok'] is None else '✕')}</span>"
            for h in line["hist"]) + (f"<b style='font-size:12px;align-self:center;margin-left:4px'>{line['met']}/{line['n']}</b>" if line["n"] else "")
                + "</div>")

    def card(g):
        r = g["r"]
        lines = ""
        for ln in g["lines"]:
            lines += (f"<div style='margin-top:8px;font-size:13.5px'><b>{E(ln['label'])}</b> · {E(ln['text'])}</div>{mins_html(ln)}")
        units = ""
        rule_lines = [ln for ln in g["lines"] if ln["rule"] is not None and ln["n"]]
        if g["units"]:
            cnt = Counter(u["v"] for u in g["units"])
            chips = "".join(f"<span class='vchip' style='{VCOLOR[v]}'>{v} {cnt[v]}</span>" for v in ("안정", "적정", "소신", "도전", "범위 안", "범위 근처", "범위 밖", "실기") if cnt[v])

            def trs(us):
                return "".join(
                    f"<tr><td class='l'>{E(u['name'])} <span class='na'>{E(u['계열'])}</span></td><td>{u['c1'] if u['c1'] is not None else '—'}</td>"
                    f"<td>{u['c2'] if u['c2'] is not None else '—'}</td><td class='na'>{u['year']}</td>"
                    f"<td><span class='vchip' style='{VCOLOR[u['v']]}'>{u['v']}</span></td></tr>" for u in us)
            k1 = g["units"][0]["k1"] or "기준1"
            k2 = g["units"][0]["k2"] or "—"
            th = f"<tr><th class='l'>모집단위</th><th>{E(k1)}</th><th>{E(k2)}</th><th>연도</th><th>참고</th></tr>"
            # 기본으로는 이 학생과 가까운 모집단위만: 도전·범위 밖은 합격선이 가장 가까운 5개
            key = lambda u: (u["c2"] if u["c2"] is not None else u["c1"])  # noqa: E731
            near = [u for u in g["units"] if u["v"] not in ("도전", "범위 밖", "실기")]
            far = sorted((u for u in g["units"] if u["v"] in ("도전", "범위 밖")), key=lambda u: -key(u))
            near = sorted(near + far[:5], key=key, reverse=True)
            warn = ""
            if rule_lines and all(ln["met"] == 0 for ln in rule_lines):
                warn = ("<div class='notice' style='margin:6px 0'>최근 모의고사로는 수능 최저를 한 번도 맞추지 못했습니다. "
                        "아래 참고 범위는 최저를 맞춘다는 전제입니다.</div>")
            elif rule_lines and all(ln["met"] < ln["n"] / 2 for ln in rule_lines):
                warn = "<div class='notice' style='margin:6px 0'>수능 최저를 맞춘 회차가 절반이 안 됩니다. 최저가 먼저 관건입니다.</div>"
            units = (f"{warn}<div class='cnt'>{chips}</div><div class='sub' style='margin:2px 0'>이 학생과 가까운 모집단위</div>"
                     f"<div style='overflow-x:auto'><table class='ulist'>{th}{trs(near)}</table></div>"
                     f"<details><summary class='sub' style='cursor:pointer;margin-top:6px'>모집단위 {len(g['units'])}개 모두 보기 (합격선 높은 순)</summary>"
                     f"<div style='overflow-x:auto'><table class='ulist'>{th}{trs(g['units'])}</table></div></details>")
        elif r["track"] != "논술" and g["lines"]:
            units = "<p class='sub' style='margin:6px 0 0'>이 전형의 지난 합격선 자료는 아직 없습니다.</p>"
        return (f"<div class='card adm'><h4>{E(r['track'])} · {E(r['name'])}</h4>"
                + (f"<div class='sub' style='margin:2px 0'>{E(r['note'])}</div>" if r.get("note") else "")
                + f"{lines}{units}<div class='src' style='margin-top:8px'>{'최저 출처' if g['lines'] else '출처'}: {E(r['src'])} (원문 확인)</div></div>")

    def summary(univ, gs):
        bits = []
        for g in gs:
            if not g["lines"]:           # 사관학교: 수능 최저로 뽑는 전형이 아니다
                bits.append(f"<li><b>{E(g['r']['name'])}</b> 1차 시험과 2차 시험으로 선발 · {E(g['r']['track'])}(2028 요강이 나오면 다시 확인)</li>")
                continue
            rl = [ln for ln in g["lines"] if ln["rule"] is not None and ln["n"]]
            m = f"수능 최저: 최근 {rl[0]['n']}회 중 {max(ln['met'] for ln in rl)}회 맞춤" if rl else (
                "수능 최저 있음 · 모의고사 자료 없음" if any(ln["rule"] is not None for ln in g["lines"]) else "수능 최저 없음")
            if any(ln["rule"] is None for ln in g["lines"]) and any(ln["rule"] is not None for ln in g["lines"]):
                m += "(최저가 없는 모집단위도 있음)"
            good = sum(1 for u in g["units"] if u["v"] in ("안정", "적정", "범위 안"))
            bits.append(f"<li><b>{E(g['r']['name'])}</b> {m}" + (f" · 지난 등록자 내신 범위 안 {good}개 학과" if g["units"] else "") + "</li>")
        return f"<ul style='margin:6px 0 0;padding-left:18px;font-size:13px'>{''.join(bits)}</ul>"

    out = head + table + alumni_near_html(al) + "<div class='univbar' role='tablist' aria-label='대학'>"
    first = first if first in _ad.UNIVS else _ad.UNIVS[0]
    by = {u: [g for g in a["groups"] if g["r"]["univ"] == u] for u in _ad.UNIVS}
    out += "".join(f"<button type='button' data-univ='{u}' aria-selected='{str(u == first).lower()}'>{u}</button>" for u in by) + "</div>" + guide119.finder_html()
    for u, gs in by.items():
        out += (f"<section class='univpane' data-univ='{u}'{'' if u == first else ' hidden'}>"
                + (pnu_html(pnu_res) if u == "부산대" and pnu_res else "")
                + (kyogwa_html(kyo["by"][u]) if kyo and u in kyo.get("by", {}) else "")
                + (alumni_card(al["by_pane"][u], al.get("eq")) if al and u in al.get("by_pane", {}) else "") +
                f"<div class='card' style='background:var(--sunk);border:0'><b>{u} 한눈에</b>{summary(u, gs)}"
                + ("" if u == "사관학교" else "<p class='sub' style='margin:6px 0 0'>모집단위마다 기준이 다르면 가장 잘 맞춘 기준으로 셌습니다.</p>") + "</div>"
                f"<div class='adm-u'>{''.join(card(g) for g in gs)}</div>{rural.pane_html(u)}{univinfo.pane_html(u)}{guide119.lazy_html(u)}</section>")
    out += ("<script>(function(){const bs=[...document.querySelectorAll('.univbar button')];"
            "bs.forEach(b=>b.addEventListener('click',()=>{bs.forEach(x=>x.setAttribute('aria-selected',x===b));"
            "document.querySelectorAll('.univpane').forEach(p=>p.hidden=p.dataset.univ!==b.dataset.univ);}));})();</script>")
    legend = ("<p class='sub' style='margin-top:14px'><b>참고 범위 뜻</b> · 이 학생의 9등급 환산값을 "
              "지난 등록자 내신의 70%컷에 대어 봅니다. "
              f"<span class='vchip' style='{VCOLOR['범위 안']}'>범위 안</span> 70%컷 안 · "
              f"<span class='vchip' style='{VCOLOR['범위 근처']}'>범위 근처</span> 70%컷보다 0.5등급 이내로 낮음 · "
              f"<span class='vchip' style='{VCOLOR['범위 밖']}'>범위 밖</span> 그보다 낮음 · "
              f"<span class='vchip' style='{VCOLOR['실기']}'>실기</span> 실기·실적이 들어가 내신만으로 견줄 수 없음. "
              "모두 종합전형이라 서류가 중심이고, 지난 등록자에는 특목고·자사고 학생도 있어 <b>합격 가능성으로 읽으면 안 됩니다</b>. "
              "합격선 출처: 학생부 분석기 지식베이스(2027 수시 학과 자료 정리, 등록자 기준). 학교 안 참고용입니다.</p>")
    return out + legend
