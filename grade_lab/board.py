"""반 상담 진행판. 누구를 만났고 누구를 아직 못 만났는지 반 전체를 한 장으로 본다.

- 상담 기록(records.counsels)에서 날짜·대상·다음 확인일만 읽는다. 상담 내용은 이 화면에 싣지 않는다.
- 학년도(3월~이듬해 2월) 안의 상담만 센다.
- 볼 수 있는 사람: 상담 기록을 볼 수 있는 사람(지금 담임·학년부장·관리자). 부르는 쪽에서 학생을 걸러서 넘긴다.
"""
from __future__ import annotations

import html
from datetime import date

import records

E = html.escape
MONTHS = (3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 1, 2)
LONG = 30          # 이만큼(일) 넘게 못 만나면 '오래됨'
FILTERS = (("all", "모두"), ("none", "아직 못 만남"), ("due", "확인일 지남"), ("long", f"{LONG}일 넘음"))


def build(con, members, y, today: date | None = None) -> dict:
    """members: [{uid, name, number}] 볼 수 있는 학생만."""
    d = today or date.today()
    lo, hi = f"{y}-03-01", f"{y + 1}-03-01"
    cy, sem = records.current_term(d)
    sem = sem if cy == y else 2
    rows = []
    for m in members:
        cs = con.execute("SELECT day, target, next_day FROM counsels WHERE uid=? AND deleted=0 AND day>=? AND day<? ORDER BY day, id",
                         (m["uid"], lo, hi)).fetchall()
        by_month = {}
        for day, target, _ in cs:
            k = int(day[5:7])
            by_month.setdefault(k, []).append("p" if "학부모" in target else "s")
        last = cs[-1][0] if cs else None
        nxt = cs[-1][2] if cs else None
        left = (date.fromisoformat(nxt) - d).days if nxt else None
        rows.append({
            "m": m, "n": len(cs), "parent": sum(1 for _, t, _ in cs if "학부모" in t), "by_month": by_month,
            "last": last, "since": (d - date.fromisoformat(last)).days if last else None,
            "next": nxt, "left": left,
            "survey": bool(con.execute("SELECT 1 FROM surveys WHERE uid=? AND school_year=?", (m["uid"], y)).fetchone()),
            "opinion": bool(records.latest_opinion(con, m["uid"], y, sem)),
            "target": bool((records.targets(con, m["uid"]) or {}).get("univs")),
        })
    n = len(rows)
    return {"rows": rows, "n": n, "sem": sem, "today": d, "this_month": d.month if cy == y else None,
            "met": sum(1 for r in rows if r["n"]), "parent": sum(1 for r in rows if r["parent"]),
            "due": sum(1 for r in rows if r["left"] is not None and r["left"] < 0),
            "long": sum(1 for r in rows if r["n"] and r["since"] > LONG),
            "survey": sum(1 for r in rows if r["survey"]), "opinion": sum(1 for r in rows if r["opinion"]),
            "total": sum(r["n"] for r in rows)}


def _keep(r, f):
    if f == "none":
        return r["n"] == 0
    if f == "due":
        return r["left"] is not None and r["left"] < 0
    if f == "long":
        return r["n"] > 0 and r["since"] > LONG
    return True


def _bar(done, n, cls=""):
    w = round(done / n * 100) if n else 0
    return f"<i class='bdbar {cls}'><i style='width:{w}%'></i></i>"


def _strip(r, this_month):
    cells = ""
    for k in MONTHS:
        xs = r["by_month"].get(k, [])
        cls = ("p" if "p" in xs else "s") if xs else ""
        now = " now" if k == this_month else ""
        tip = f"{k}월 {len(xs)}번" + (" (학부모 포함)" if "p" in xs else "") if xs else f"{k}월"
        cells += f"<i class='{cls}{now}' title='{tip}'>{len(xs) if len(xs) > 1 else ''}</i>"
    return f"<span class='bdstrip'>{cells}</span>"


def render(d, y, g, c, f="all", sort="") -> str:
    q = f"y={y}&g={g}&c={c}"
    n = d["n"]
    f = f if f in dict(FILTERS) else "all"
    tiles = (
        f"<div><b>{d['met']}<small>/{n}명</small></b><span>한 번 이상 만난 학생</span>{_bar(d['met'], n)}</div>"
        f"<div><b>{n - d['met']}<small>명</small></b><span>아직 못 만난 학생</span>{_bar(n - d['met'], n, 'rose')}</div>"
        f"<div><b>{d['parent']}<small>/{n}명</small></b><span>학부모와 상담한 학생</span>{_bar(d['parent'], n)}</div>"
        f"<div><b>{d['due']}<small>명</small></b><span>다음 확인일이 지난 학생</span>{_bar(d['due'], n, 'rose')}</div>"
        f"<div><b>{d['total']}<small>번</small></b><span>올해 상담 기록</span></div>")
    counts = {"all": n, "none": n - d["met"], "due": d["due"], "long": d["long"]}
    chips = "".join(f"<a class='bdchip{' on' if k == f else ''}' href='/board?{q}&f={k}{'&sort=' + sort if sort else ''}'>{t} <b>{counts[k]}</b></a>" for k, t in FILTERS)
    order = (f"<a class='bdchip{'' if sort else ' on'}' href='/board?{q}&f={f}'>번호순</a>"
             f"<a class='bdchip{' on' if sort == 'old' else ''}' href='/board?{q}&f={f}&sort=old'>오래 못 만난 순</a>")
    rows = [r for r in d["rows"] if _keep(r, f)]
    if sort == "old":
        rows.sort(key=lambda r: (r["n"] > 0, -(r["since"] or 0), r["m"]["number"]))
    head = "".join(f"<i>{k}</i>" for k in MONTHS)
    trs = ""
    for r in rows:
        m = r["m"]
        if not r["n"]:
            last = "<span class='bdtag rose'>아직 못 만남</span>"
        else:
            old = r["since"] > LONG
            last = (f"{E(r['last'][5:].replace('-', '.'))} <span class='{'bdold' if old else 'na'}'>"
                    + ("오늘" if r["since"] == 0 else f"{r['since']}일 전") + "</span>")
        if r["next"] is None:
            nxt = "<span class='na'>—</span>"
        elif r["left"] < 0:
            nxt = f"<span class='bdtag rose'>{-r['left']}일 지남</span>"
        elif r["left"] <= 7:
            nxt = f"<span class='bdtag warn'>{'오늘' if r['left'] == 0 else str(r['left']) + '일 뒤'}</span>"
        else:
            nxt = f"<span class='na'>{E(r['next'][5:].replace('-', '.'))}</span>"
        ticks = "".join(f"<i class='{'on' if r[k] else ''}' title='{t}{'' if r[k] else ' 아직'}'>{s}</i>"
                        for k, t, s in (("survey", "학생 조사", "조"), ("target", "관심 대학", "대"), ("opinion", f"{d['sem']}학기 담임 의견", "의")))
        trs += (f"<tr><td class='num'>{m['number']}</td><td><a href='/student?uid={E(m['uid'])}#records'><b>{E(m['name'])}</b></a></td>"
                f"<td class='num'>{r['n'] or '—'}</td><td class='num'>{r['parent'] or '—'}</td><td>{_strip(r, d['this_month'])}</td>"
                f"<td>{last}</td><td>{nxt}</td><td><span class='bdtick'>{ticks}</span></td></tr>")
    if not trs:
        trs = "<tr><td colspan='8' class='na' style='text-align:center;padding:18px'>여기에 해당하는 학생이 없습니다.</td></tr>"
    return (f"<h1>{g}학년 {c}반 상담 진행판</h1><p class='sub'>{y}학년도(3월~이듬해 2월)의 상담 기록을 모았습니다. 상담 내용은 싣지 않습니다. "
            "지금 담임·학년부장·관리자만 봅니다.</p>"
            f"<div class='apk bdk'>{tiles}</div>"
            f"<div class='bdbarrow noprint'><div>{chips}</div><div>{order}<a class='bdchip' href='/brief/all?{q}'>반 전체 인쇄</a></div></div>"
            "<div class='aplg'><span><i class='bdsq s'></i>학생 상담</span><span><i class='bdsq p'></i>학부모 포함</span>"
            "<span><i class='bdsq now'></i>이번 달</span><span class='bdtick'><i class='on'>조</i>학생 조사 <i class='on'>대</i>관심 대학 <i class='on'>의</i>담임 의견</span></div>"
            f"<div class='card bd' style='padding:0;overflow-x:auto'><table><thead><tr><th>번호</th><th>이름</th><th>상담</th><th>학부모</th>"
            f"<th><span class='bdstrip hd'>{head}</span></th><th>마지막 상담</th><th>다음 확인일</th><th>챙길 것</th></tr></thead><tbody>{trs}</tbody></table></div>"
            f"<p class='sub'>이름을 누르면 학생 카드의 '의견 · 상담' 탭으로 갑니다. 상담은 거기서 적습니다. "
            f"학생 조사 {d['survey']}/{n}명 · {d['sem']}학기 담임 의견 {d['opinion']}/{n}명.</p>")


CSS = """
.bdk b small{font-family:"Pretendard",sans-serif;font-size:13px;color:var(--muted);font-weight:400;margin-left:3px}
.bdbar{display:block;height:6px;border-radius:99px;background:var(--grid);margin-top:8px;overflow:hidden}.bdbar i{display:block;height:100%;border-radius:99px;background:var(--s1)}
.bdbar.rose i{background:var(--s2)}
.bdbarrow{display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;margin:6px 0 10px}.bdbarrow>div{display:flex;gap:6px;flex-wrap:wrap}
.bdchip{display:inline-block;padding:6px 12px;border:1px solid var(--line);border-radius:99px;background:var(--surface);color:var(--ink-2);text-decoration:none;font-size:13.5px}
.bdchip b{margin-left:3px;color:var(--ink)}.bdchip.on{background:var(--ink);border-color:var(--ink);color:var(--bg)}.bdchip.on b{color:var(--bg)}
.bd table{width:100%;border-collapse:collapse;font-size:14px}.bd th{font-size:12px;color:var(--muted);font-weight:600;padding:10px 12px;border-bottom:1px solid var(--line);white-space:nowrap}
.bd td{padding:9px 12px;border-bottom:1px solid var(--grid);white-space:nowrap;vertical-align:middle}.bd tr:last-child td{border-bottom:0}.bd th,.bd td{text-align:center}.bd th:nth-child(2),.bd td:nth-child(2),.bd th:nth-child(5),.bd td:nth-child(5){text-align:left}
.bdstrip{display:inline-grid;grid-template-columns:repeat(12,20px);gap:3px}.bdstrip i{display:block;height:20px;border-radius:5px;background:var(--grid);font-style:normal;font-size:11px;line-height:20px;text-align:center;color:#fff;font-weight:700}
.bdstrip i.s{background:var(--s1)}.bdstrip i.p{background:var(--s2)}.bdstrip i.now{box-shadow:0 0 0 2px var(--surface),0 0 0 3px var(--ink-2)}
.bdstrip.hd i{background:none;color:var(--muted);font-weight:600;height:auto;line-height:1.2}
.bdsq{display:inline-block;width:12px;height:12px;border-radius:3px;background:var(--grid);margin-right:5px;vertical-align:-1px}.bdsq.s{background:var(--s1)}.bdsq.p{background:var(--s2)}
.bdsq.now{box-shadow:0 0 0 2px var(--surface),0 0 0 3px var(--ink-2)}
.bdtag{display:inline-block;padding:2px 9px;border-radius:99px;font-size:12.5px;font-weight:600}.bdtag.rose{background:var(--tag);color:var(--tag-ink)}.bdtag.warn{background:var(--warn-bg);color:var(--warn-ink)}
.bdold{color:var(--tag-ink);font-weight:600}
.bdtick{display:inline-flex;gap:4px;align-items:center}.bdtick i{display:inline-block;width:22px;height:22px;border-radius:50%;border:1px dashed var(--line);color:var(--muted);font-style:normal;font-size:11px;line-height:20px;text-align:center}
.bdtick i.on{border:1px solid var(--s1);background:var(--up-bg);color:var(--ink);font-weight:700}
@media print{.bdstrip i.s,.bdstrip i.p{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
"""
