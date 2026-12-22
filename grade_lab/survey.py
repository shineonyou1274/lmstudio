"""학생 조사(학기 초 신상 조사): 종이 양식 · 화면 입력 · 엑셀로 모아 넣기.

- 상담 기록과 같은 자료로 다룬다: 지금 담임·학년부장·관리자만 보고, 담임만 고친다.
- 학생·학년도마다 답 한 벌만 둔다. 고치면 이전 답은 남기지 않고, 모두 비워 저장하면 지운다.
- 부모님의 직업·학력·재산, 질병, 종교는 묻지 않는다. 필요한 이야기는 상담에서 듣는다.
- 농어촌전형 지원 자격은 판정하지 않는다. 학생 답으로 '확인해 볼 만한지'만 알려 준다.
"""
from __future__ import annotations

import html
import io
import json
import re
from urllib.parse import quote

import records
import store

E = lambda s: html.escape("" if s is None else str(s))  # noqa: E731
YN = ("예", "아니요", "잘 모름")
SUBJ = ("국어", "수학", "영어", "사회", "과학", "그 밖")
# (키, 물음, 종류, 보기). 종류: one 하나 고르기 · many 여러 개 · text 짧은 글 · long 긴 글
SECTIONS = [
    ("생활", [
        ("home", "지금 지내는 곳", "one", ("기숙사", "집에서 통학", "자취·하숙", "그 밖")),
        ("commute", "학교까지 걸리는 시간", "one", ("걸어서 15분 안", "30분 안", "1시간 안", "1시간 넘음")),
        ("sleep", "평일에 자는 시간", "one", ("5시간 안 됨", "5~6시간", "6~7시간", "7시간 넘음")),
        ("phone", "공부 말고 휴대전화를 쓰는 시간(하루)", "one", ("1시간 안", "1~2시간", "2~3시간", "3시간 넘음")),
        ("contact", "상담할 때 연락하면 좋은 보호자(관계)", "text", None),
    ]),
    ("공부", [
        ("self_wd", "평일에 혼자 공부하는 시간", "one", ("1시간 안", "1~2시간", "2~3시간", "3~4시간", "4시간 넘음")),
        ("self_we", "주말 하루에 혼자 공부하는 시간", "one", ("2시간 안", "2~4시간", "4~6시간", "6시간 넘음")),
        ("when", "공부가 잘 되는 때", "one", ("아침", "낮", "저녁", "밤늦게")),
        ("place", "주로 공부하는 곳", "many", ("학교 자습실", "기숙사", "집", "독서실·카페", "학원")),
        ("plan", "공부 계획", "one", ("날마다 세움", "주마다 세움", "시험 때만 세움", "잘 세우지 않음")),
        ("help", "학교 수업 밖에서 듣는 것", "many", ("학원", "과외", "인터넷 강의", "없음")),
        ("good", "자신 있는 과목", "many", SUBJ),
        ("hard", "어려운 과목", "many", SUBJ),
        ("why", "어려운 까닭", "many", ("개념을 모르겠음", "문제가 안 풀림", "시간이 모자람", "외울 것이 많음", "실수가 잦음", "공부를 잘 안 함")),
    ]),
    ("지원 자격 확인", [
        ("r_mid", "중학교가 읍·면에 있었나요", "one", YN),
        ("r_live6", "중학교 입학 때부터 지금까지 읍·면에 살았나요", "one", YN),
        ("r_par6", "그동안 부모님도 읍·면에 살았나요", "one", YN),
        ("r_elem", "초등학교도 읍·면에 있었나요", "one", YN),
        ("r_live12", "초등학교 입학 때부터 지금까지 읍·면에 살았나요", "one", YN),
        ("r_want", "농어촌전형에 관심이 있나요", "one", ("있음", "없음", "더 알고 싶음")),
        ("merit", "국가유공자 자녀이거나 손자녀인가요", "one", YN),
        ("equal", "고른기회(기회균형)전형에 해당하나요", "one", ("해당함", "해당 없음", "잘 모름")),
        ("q_other", "그 밖에 확인하고 싶은 지원 자격", "many", ("다자녀 가정", "선생님께 따로 말할게요", "없음")),
    ]),
    ("진로와 진학", [
        ("decided", "진로를 얼마나 정했나요", "one", ("정했음", "몇 가지 중 고민", "아직 모르겠음")),
        ("career", "관심 있는 분야나 하고 싶은 일", "text", None),
        ("dept", "가고 싶은 학과", "text", None),
        ("agree", "부모님과 진로 이야기", "one", ("생각이 비슷함", "생각이 다름", "아직 이야기 안 함")),
        ("way", "수시와 정시 가운데", "one", ("수시 중심", "정시 중심", "둘 다 준비", "아직 모름")),
        ("track", "관심 있는 수시 전형", "many", ("학생부교과", "학생부종합", "논술", "실기·특기", "아직 모름")),
        ("skill", "준비하는 실기", "many", ("체육", "미술", "음악", "그 밖의 실기", "없음")),
        ("aim", "목표로 하는 대학", "many", ("서울대·연세대·고려대", "서성한·중경외시", "서울 안 대학", "수도권 대학", "지방 거점 국립대", "그 밖의 국공립대",
                                     "과학기술원·포스텍", "교대·사범대", "의·치·한·약·수의대", "사관학교·경찰대", "전문대")),
        ("univ", "가고 싶은 대학 이름", "text", None),
        ("floor", "마지노선(적어도 여기까지는 가고 싶다)", "one", ("서울대·연세대·고려대", "서성한·중경외시", "서울 안 대학", "수도권 대학", "지방 거점 국립대", "그 밖의 국공립대",
                                                   "대학보다 학과가 먼저", "아직 모름")),
        ("floor_u", "마지노선으로 생각하는 대학 이름", "text", None),
    ]),
    ("선생님께", [
        ("strong", "내가 잘하는 것, 좋아하는 것", "text", None),
        ("worry", "요즘 고민이나 힘든 점(적고 싶을 때만)", "long", None),
        ("say", "선생님이 알아 두면 좋을 점, 하고 싶은 말", "long", None),
        ("meet", "상담", "one", ("빨리 하고 싶음", "차례대로 해도 됨")),
    ]),
]
BACK = "진로와 진학"        # 종이에서는 이 묶음부터 뒤쪽
ITEMS = [i for _, xs in SECTIONS for i in xs]
BY = {i[0]: i for i in ITEMS}
MAX_FILE = 5 * 1024 * 1024
NOTICE = ("이 조사는 상담에만 씁니다. 담임 선생님과 학년부장 선생님, 자료를 관리하는 선생님만 봅니다. 학년이 바뀌면 다음 담임 선생님이 이어서 봅니다. "
          "적고 싶지 않은 칸은 비워 두어도 되고, 나중에 고치거나 지워 달라고 할 수 있습니다.")
SCHEMA = """
CREATE TABLE IF NOT EXISTS surveys (          -- 학생 조사. 학생·학년도마다 한 벌(이전 답은 남기지 않는다)
  uid TEXT NOT NULL REFERENCES students(uid), school_year INTEGER NOT NULL,
  answers TEXT NOT NULL, author_id INTEGER, updated_at TEXT NOT NULL,
  PRIMARY KEY (uid, school_year)
);
"""
CSS = """
.sform fieldset{border:1px solid var(--line);border-radius:14px;padding:10px 16px 14px;margin:0 0 12px;min-width:0}.sform legend{font-weight:700;padding:0 6px}
.sform .q{margin:10px 0 0}.sform .q>b{display:block;font-size:13.5px;font-weight:600;margin-bottom:4px}
.sform .ch{display:flex;flex-wrap:wrap;gap:6px}.sform .ch label{display:inline-flex;gap:5px;align-items:center;margin:0;padding:5px 11px;border:1px solid var(--line);border-radius:99px;font-size:13.5px;color:var(--ink);cursor:pointer}
.sform .ch label:has(:checked){background:var(--rose-soft);border-color:var(--rose)}.sform .ch input{width:auto;accent-color:var(--rose);margin:0}
.sans{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:12px}
.sans dl{margin:6px 0 0;font-size:13.5px}.sans dt{color:var(--muted);margin-top:7px}.sans dd{margin:0;white-space:pre-wrap;overflow-wrap:anywhere}
.paper.sv{font-size:13px;padding:34px 44px}.sv .ln{display:inline-block;border-bottom:1px solid #1a2140}.paper.sv h4{font-size:24px}.paper.sv .psec{margin-top:16px}.paper.sv h5{margin:0 0 4px;font-size:13.5px;color:#1a2140}
.sv .row{display:grid;grid-template-columns:292px minmax(0,1fr);gap:10px;padding:5px 0;border-bottom:1px solid #eeebf1;line-height:1.5}
.sv .row .o{display:flex;flex-wrap:wrap;gap:0 13px}.sv .box{display:inline-block;width:10px;height:10px;border:1.2px solid #1a2140;border-radius:2px;margin-right:5px;vertical-align:-1px}
.sv .row.long{min-height:104px}.sv .nt{font-size:11.5px;color:#4a5070;line-height:1.55;margin:8px 0 0}.sv .mk{font-size:10.5px;color:#7a7f98}
.paper-wrap+.paper-wrap{margin-top:14px}
@media print{.sv{break-after:page}.paper-wrap:last-of-type .sv{break-after:auto}.paper-wrap+.paper-wrap{margin-top:0}}
"""


# ---------- 저장 ----------

def clean(raw: dict) -> dict:
    """{키: 글 또는 목록} → 저장할 답. 보기에 없는 답은 ValueError."""
    out = {}
    for k, title, kind, opts in ITEMS:
        v = raw.get(k)
        if kind == "many":
            v = [x.strip() for x in (v if isinstance(v, (list, tuple)) else (v or "").split(",")) if x and x.strip()]
            bad = [x for x in v if x not in opts]
            v = [o for o in opts if o in v]
        else:
            v = v[0] if isinstance(v, (list, tuple)) and v else (v or "")
            v = records._clean(v, 1000 if kind == "long" else 200)
            bad = [v] if kind == "one" and v and v not in opts else []
        if bad:
            raise ValueError(f"'{title}'에 보기에 없는 답이 있습니다: {bad[0][:30]}")
        if v:
            out[k] = v
    return out


def save(con, uid, year, answers, author_id=None) -> bool:
    old = load(con, uid).get(int(year), {}).get("a", {})
    if old == answers:
        return False
    if answers:
        con.execute("INSERT INTO surveys (uid, school_year, answers, author_id, updated_at) VALUES (?,?,?,?,?) ON CONFLICT(uid, school_year) "
                    "DO UPDATE SET answers=excluded.answers, author_id=excluded.author_id, updated_at=excluded.updated_at",
                    (uid, int(year), json.dumps(answers, ensure_ascii=False), author_id, records.now()))
    else:
        con.execute("DELETE FROM surveys WHERE uid=? AND school_year=?", (uid, int(year)))
    con.commit()
    return True


def load(con, uid) -> dict:
    """{학년도: {a: 답, at: 저장한 때}} 최근 학년도부터."""
    return {y: {"a": json.loads(a), "at": t} for y, a, t in
            con.execute("SELECT school_year, answers, updated_at FROM surveys WHERE uid=? ORDER BY school_year DESC", (uid,))}


# ---------- 읽는 법 ----------

def rural_hint(a) -> str:
    """대학들이 흔히 쓰는 두 조건(6년: 중·고 재학 + 학생·부모 거주, 12년: 초·중·고 재학 + 학생 거주)에 학생 답을 대 본다."""
    six = [a.get(k) for k in ("r_mid", "r_live6", "r_par6")]
    twelve = [a.get(k) for k in ("r_mid", "r_elem", "r_live6", "r_live12")]
    fit = [n for n, xs in (("6년 조건", six), ("12년 조건", twelve)) if all(x == "예" for x in xs)]
    if fit:
        return f"농어촌전형: 학생 답으로는 {'과 '.join(fit)}에 맞을 수 있음. 주민등록초본·생활기록부와 모집요강으로 확인 필요"
    if any(a.get(k) for k in ("r_mid", "r_live6", "r_par6", "r_elem", "r_live12")):
        if "아니요" in six and "아니요" in twelve:
            return "농어촌전형: 학생 답으로는 6년·12년 조건 모두 맞지 않는 칸이 있음"
        return "농어촌전형: 답이 비었거나 '잘 모름'이 있어 더 물어봐야 함"
    return "농어촌전형에 관심이 있음. 거주·재학 이력을 물어봐야 함" if a.get("r_want") in ("있음", "더 알고 싶음") else ""


def ways(a) -> str:
    """수시·정시 · 수시 전형 · 준비하는 실기를 한 줄로."""
    skill = [x for x in a.get("skill") or [] if x != "없음"]
    return " · ".join(x for x in ("수시·정시 아직 모름" if a.get("way") == "아직 모름" else a.get("way", ""), ", ".join(x if x != "아직 모름" else "수시 전형 아직 모름" for x in a.get("track") or []), "실기 준비: " + ", ".join(skill) if skill else "") if x)


def floor(a) -> str:
    return " · ".join(a[k] for k in ("floor", "floor_u") if a.get(k))


def hints(a, mocks=()) -> list[str]:
    """상담 때 볼 점. 학생이 적은 사실과 성적을 나란히 적기만 한다."""
    out = []
    last = next((m["areas"] for m in reversed(mocks) if any((v or {}).get("grade") for v in m["areas"].values())), {})
    if a.get("meet") == "빨리 하고 싶음":
        out.append("상담을 빨리 하고 싶다고 적음")
    if a.get("worry"):
        out.append("고민을 적음: " + (a["worry"] if len(a["worry"]) <= 60 else a["worry"][:60] + "…"))
    if a.get("agree") == "생각이 다름":
        out.append("부모님과 진로 생각이 다르다고 적음")
    wish = " · ".join(a[k] for k in ("career", "dept", "univ") if a.get(k))
    if wish:
        out.append("희망: " + wish)
    elif a.get("decided") == "아직 모르겠음":
        out.append("진로를 아직 정하지 못함")
    if ways(a):
        out.append("전형: " + ways(a))
    aim = ([f"목표 {', '.join(a['aim'])}"] if a.get("aim") else []) + ([f"마지노선 {floor(a)}"] if floor(a) else [])
    if aim:
        out.append("대학: " + " / ".join(aim))
    for k, t in (("hard", "어려운 과목"), ("good", "자신 있는 과목")):
        if a.get(k):
            out.append(f"{t}: " + ", ".join(s + (f"(마지막 모의 {last[s]['grade']}등급)" if (last.get(s) or {}).get("grade") else "") for s in a[k])
                       + (f" · 까닭: {', '.join(a['why'])}" if k == "hard" and a.get("why") else ""))
    life = [f"지내는 곳 {a[k]}" for k in ("home",) if a.get(k)] + [f"{t} {a[k]}" for k, t in (("sleep", "잠"), ("self_wd", "평일 혼자 공부")) if a.get(k)]
    if life:
        out.append(" · ".join(life))
    r = rural_hint(a)
    if r:
        out.append(r)
    if a.get("merit") == "예":
        out.append("국가유공자 자녀·손자녀라고 적음. 지원할 수 있는 전형과 증명 서류를 모집요강으로 확인 필요")
    if a.get("equal") == "해당함":
        out.append("고른기회(기회균형)전형에 해당한다고 적음. 대학마다 자격이 달라 모집요강과 증명 서류로 확인 필요")
    elif a.get("equal") == "잘 모름":
        out.append("고른기회(기회균형)전형에 해당하는지 잘 모른다고 적음")
    other = [x for x in a.get("q_other") or [] if x != "없음"]
    if other:
        out.append("더 확인할 지원 자격: " + ", ".join(other))
    return out


# ---------- 화면 ----------

def _val(v):
    return ", ".join(v) if isinstance(v, list) else v


def answers_html(a):
    out = ""
    for sec, xs in SECTIONS:
        rows = "".join(f"<dt>{E(t)}</dt><dd>{E(_val(a[k]))}</dd>" for k, t, _, _ in xs if a.get(k))
        if rows:
            out += f"<div class='card'><b>{sec}</b><dl>{rows}</dl></div>"
    return f"<div class='sans'>{out}</div>"


def form_html(a, uid, year, csrf):
    out = ""
    for sec, xs in SECTIONS:
        qs = ""
        for k, t, kind, opts in xs:
            v = a.get(k) or ""
            if kind in ("one", "many"):
                typ = "radio" if kind == "one" else "checkbox"
                sel = v if isinstance(v, list) else [v]
                box = f"<div class='ch' role='group' aria-label='{E(t)}'>" + "".join(
                    f"<label><input type='{typ}' name='{k}' value='{E(o)}'{' checked' if o in sel else ''}>{E(o)}</label>" for o in opts) + "</div>"
            elif kind == "text":
                box = f"<input type='text' name='{k}' maxlength='200' value='{E(v)}' aria-label='{E(t)}'>"
            else:
                box = f"<textarea name='{k}' rows='2' maxlength='1000' aria-label='{E(t)}'>{E(v)}</textarea>"
            qs += f"<div class='q'><b>{E(t)}{' <span class=na>여러 개</span>' if kind == 'many' else ''}</b>{box}</div>"
        out += f"<fieldset><legend>{sec}</legend>{qs}</fieldset>"
    return (f"<form method='post' action='/survey' class='sform'><input type='hidden' name='token' value='{E(csrf)}'><input type='hidden' name='uid' value='{E(uid)}'>"
            f"<input type='hidden' name='year' value='{year}'>{out}<button class='btn' type='submit'>학생 조사 저장</button>"
            "<span class='sub' style='margin-left:10px'>모두 비우고 저장하면 지워집니다.</span></form>"
            # 고른 동그라미를 한 번 더 누르면 풀린다(잘못 누른 답을 비울 수 있게)
            "<script>document.querySelectorAll('.sform input[type=radio]').forEach(r=>{r.addEventListener('mousedown',()=>{r._on=r.checked;});"
            "r.parentElement.addEventListener('mousedown',()=>{r._on=r.checked;});r.addEventListener('click',()=>{if(r._on){r.checked=false;r._on=false;}});});</script>")


def tab_html(all_, uid, cur, mocks, csrf=None, msg=None):
    """학생 카드의 '학생 조사' 탭. csrf: 고칠 수 있는 선생님이면 요청 비밀값."""
    y, now = cur["year"], all_.get(cur["year"])
    out = f"<div class='notice'>{E(msg)}</div>" if msg else ""
    out += "<p class='sub'>상담 기록처럼 지금 담임·학년부장·관리자만 봅니다. 가정 통신문에는 나오지 않습니다.</p>"
    if now:
        lis = "".join(f"<li class='info'>{E(h)}</li>" for h in hints(now["a"], mocks))
        out += ((f"<div class='card' style='margin-bottom:12px'><b>상담 때 볼 점</b><ul class='facts'>{lis}</ul></div>" if lis else "")
                + f"<h3>{y}학년도에 적은 것 <span class='na' style='font-size:13px'>{E(now['at'][:10])} 저장</span></h3>" + answers_html(now["a"]))
    else:
        out += f"<div class='notice'>{y}학년도 학생 조사가 아직 없습니다. <a href='/survey?y={y}&g={cur['grade']}&c={cur['class']}'>종이 양식과 엑셀은 반 화면</a>에 있습니다.</div>"
    if csrf:
        out += (f"<details style='margin-top:14px'{'' if now else ' open'}><summary style='cursor:pointer;font-weight:700;margin-bottom:10px'>{'고치기' if now else '종이를 보고 옮겨 적기'}</summary>"
                + form_html(now["a"] if now else {}, uid, y, csrf) + "</details>")
    for yy, s in all_.items():
        if yy != y:
            out += f"<details style='margin-top:12px'><summary style='cursor:pointer'>{yy}학년도에 적은 것</summary>{answers_html(s['a'])}</details>"
    return out


def paper(y, g, c, m=None):
    """종이 한 장의 앞뒤(A4 두 쪽). m: 이름을 넣어 뽑을 학생."""
    sides = [[], []]
    for sec, xs in SECTIONS:
        rows = ""
        for _, t, kind, opts in xs:
            o = "".join(f"<span><i class='box'></i>{E(x)}</span>" for x in opts or ())
            rows += (f"<div class='row{' long' if kind == 'long' else ''}'><span>{E(t)}{' <span class=mk>여러 개 가능</span>' if kind == 'many' else ''}</span><span class='o'>{o}</span></div>")
        extra = ("<p class='mk' style='margin:2px 0 0'>쓸 수 있는 전형이 있는지 찾을 때 참고합니다. 모르면 비워 두고 집에서 여쭤 보세요. 적기 어려우면 선생님께 직접 말해도 됩니다.</p>"
                 if sec.startswith("지원 자격") else "")
        sides[1 if sides[1] or sec == BACK else 0].append(f"<div class='psec'><h5>{sec}</h5>{extra}{rows}</div>")
    who = (f"{g}학년 {c}반 {m['number']}번 <b>{E(m['name'])}</b>" if m else f"{g}학년 {c}반 <span class='ln' style='width:34px'></span>번 이름 <span class='ln' style='width:96px'></span>")
    return "".join(
        f"<div class='paper-wrap'><div class='paper sv'><div class='ptop' style='padding-bottom:8px'><div><div class='k'>{y}학년도 상담 준비 · {side}</div><h4>학생 조사</h4></div>"
        f"<div class='who' style='align-self:flex-end;font-size:14px'>{who}</div></div>{f'<p class=nt>{NOTICE}</p>' if side == '앞' else ''}{''.join(x)}</div></div>" for side, x in zip("앞뒤", sides))


def print_html(y, g, c, members, each):
    base = f"/survey/print?y={y}&g={g}&c={c}"
    papers = "".join(paper(y, g, c, m) for m in members) if each else paper(y, g, c)
    other = f"<a class='btn soft' href='{base}'>빈 양식 한 장</a>" if each else f"<a class='btn soft' href='{base}&each=1'>학생마다 이름 넣기({len(members)}명)</a>"
    return ("<div class='noprint' style='display:flex;justify-content:space-between;align-items:flex-end;gap:12px;flex-wrap:wrap;margin-bottom:10px'><div><h1>학생 조사 양식</h1>"
            "<p class='sub'>A4 한 장의 앞뒤입니다. 인쇄 창에서 '양면 인쇄'를 골라 주세요. 걷은 종이는 옮겨 적은 뒤 파쇄해 주세요.</p></div>"
            f"<div style='display:flex;gap:8px'>{other}<button class='btn' type='button' onclick='window.print()'>인쇄하기</button></div></div>{papers}")


def class_html(con, y, g, c, members, csrf=None, result=None):
    """반 화면: 누가 냈는지, 양식·엑셀, 표로 보기. members: 볼 수 있는 학생만."""
    got = {m["uid"]: load(con, m["uid"]).get(y) for m in members}
    done = sum(bool(v) for v in got.values())
    q = f"y={y}&g={g}&c={c}"
    trs = ""
    for m in members:
        s = got[m["uid"]]
        a = s["a"] if s else {}
        rh = rural_hint(a)
        rt = "농어촌 확인해 볼 만함" if "맞을 수" in rh else "농어촌 안 맞는 칸" if "맞지 않는" in rh else "농어촌 더 물어보기" if rh else ""
        quals = " · ".join(x for x in (rt, "유공자" if a.get("merit") == "예" else "", "고른기회" if a.get("equal") == "해당함" else "", "따로 상담" if "선생님께 따로 말할게요" in (a.get("q_other") or []) else "") if x)
        cell = "<td class='l' style='white-space:normal;min-width:130px'>"
        trs += (f"<tr><td>{m['number']}</td><td class='l'><a href='/student?uid={quote(m['uid'])}#survey'>{E(m['name'])}</a></td>"
                + (f"<td>{E(a.get('home') or '—')}</td>{cell}{E(' · '.join(a[k] for k in ('career', 'dept') if a.get(k)) or '—')}</td>"
                   f"{cell}{E(ways(a) or '—')}</td>{cell}{E(floor(a) or '—')}</td>{cell}{E(quals or '—')}</td><td>{'<b>빨리</b>' if a.get('meet') == '빨리 하고 싶음' else '—'}</td>" if s
                   else "<td class='na l' colspan='6'>아직 없음</td>") + "</tr>")
    res = ""
    if result:
        res = f"<div class='notice'><b>{E(result['title'])}</b>" + ("<ul style='margin:6px 0 0;padding-left:18px'>" + "".join(f"<li>{E(p)}</li>" for p in result["problems"][:40]) + "</ul>" if result["problems"] else "") + "</div>"
    up = ("" if not csrf else
          f"<form method='post' action='/survey/upload' enctype='multipart/form-data' style='display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:10px'>"
          f"<input type='hidden' name='token' value='{E(csrf)}'><input type='hidden' name='y' value='{y}'><input type='hidden' name='g' value='{g}'><input type='hidden' name='c' value='{c}'>"
          "<input type='file' name='file' accept='.xlsx' required aria-label='학생 조사 엑셀' style='width:auto;flex:1 1 220px'><button class='btn' type='submit'>엑셀 넣기</button></form>")
    return (f"<h1>{g}학년 {c}반 학생 조사</h1><p class='sub'>{y}학년도 · {len(members)}명 중 <b>{done}명</b> 저장 · 지금 담임·학년부장·관리자만 봅니다.</p>{res}"
            "<div class='two'><div class='card'><b>종이로 받기</b><p class='sub'>양식을 뽑아 나누어 주고, 걷은 뒤 학생 카드나 엑셀에 옮겨 적습니다.</p>"
            f"<a class='btn' href='/survey/print?{q}'>양식 보기 · 인쇄</a></div>"
            "<div class='card'><b>엑셀로 한꺼번에 넣기</b><p class='sub'>우리 반 이름이 들어 있는 엑셀입니다. 빈칸은 이미 저장된 답을 지우지 않습니다.</p>"
            f"<a class='btn soft' href='/survey/xlsx?{q}'>우리 반 엑셀 받기</a>{up}</div></div>"
            "<div class='tablewrap' style='margin-top:14px'><table><tr><th>번호</th><th class='l'>이름</th><th>지내는 곳</th><th class='l'>관심 분야 · 학과</th><th class='l'>전형</th><th class='l'>마지노선</th><th class='l'>지원 자격</th><th>상담</th></tr>"
            f"{trs}</table></div><p class='sub' style='margin-top:8px'>농어촌은 학생이 적은 답을 흔한 6년·12년 조건에 대 본 것입니다. 대학마다 조건이 다르니 서류와 모집요강으로 확인해 주세요.</p>")


# ---------- 엑셀 ----------

def to_xlsx(con, y, members) -> bytes:
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter as L
    from openpyxl.worksheet.datavalidation import DataValidation
    wb = openpyxl.Workbook()
    ws, ref = wb.active, wb.create_sheet("보기")
    ws.title = "학생 조사"
    heads = ["학번", "이름"] + [t for _, t, _, _ in ITEMS]
    ws.append(heads)
    last = max(2, len(members) + 1)

    def put(cell, v):
        cell.value = v
        if isinstance(v, str):
            cell.data_type = "s"          # '='로 시작하는 글이 계산식이 되지 않게
    for r, m in enumerate(members, 2):
        a = (load(con, m["uid"]).get(y) or {"a": {}})["a"]
        for i, v in enumerate([m["hakbun"], m["name"]] + [_val(a.get(k)) for k, *_ in ITEMS], 1):
            if v:
                put(ws.cell(r, i), v)
    for i, (k, t, kind, opts) in enumerate(ITEMS, 3):
        ws.column_dimensions[L(i)].width = 18 if opts else 28
        if opts:
            ref.cell(1, i - 2, t)
            for j, o in enumerate(opts, 2):
                ref.cell(j, i - 2, o)
        if kind == "one":
            dv = DataValidation(type="list", formula1=f"'보기'!${L(i - 2)}$2:${L(i - 2)}${len(opts) + 1}", allow_blank=True)
            dv.error, dv.errorTitle, dv.showErrorMessage = "보기에서 골라 주세요.", "학생 조사", True
        elif kind == "many":
            dv = DataValidation(type="custom", formula1="TRUE", allow_blank=True)
            dv.prompt, dv.promptTitle, dv.showInputMessage = ("쉼표로 나누어 적습니다: " + ", ".join(opts))[:250], "여러 개 가능", True
        else:
            continue
        ws.add_data_validation(dv)
        dv.add(f"{L(i)}2:{L(i)}{last}")
    for cell in ws[1]:
        cell.font, cell.fill = Font(bold=True), PatternFill("solid", fgColor="FBE9F0")
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    ws.row_dimensions[1].height = 48
    ws.freeze_panes = "C2"
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def _h(s):
    return re.sub(r"[^0-9A-Za-z가-힣]", "", str(s or ""))


def from_xlsx(con, y, members, data, author_id=None) -> dict:
    """{title, problems, uids}. 학번으로 학생을 찾고 물음 제목으로 칸을 찾는다. 틀린 칸은 그 칸만 넣지 않고 알려 준다."""
    import openpyxl
    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        sheets = [[list(r) for r in ws.iter_rows(values_only=True, max_row=1000, max_col=100)] for ws in wb.worksheets]
    except Exception:
        return {"title": "엑셀을 읽지 못했습니다. .xlsx 파일인지, 비밀번호가 걸려 있지 않은지 확인해 주세요.", "problems": [], "uids": []}
    want = {_h(t): k for k, t, _, _ in ITEMS}
    rows = next((rs for rs in sheets if rs and any(_h(x) == "학번" for x in rs[0]) and any(_h(x) in want for x in rs[0])), None)
    if rows is None:
        return {"title": "첫 줄에 '학번'과 조사 물음이 있는 시트를 찾지 못했습니다. 이 화면에서 받은 엑셀을 써 주세요.", "problems": [], "uids": []}
    head = [_h(x) for x in rows[0]]
    hb, nm = head.index("학번"), head.index("이름") if "이름" in head else None
    by = {str(m["hakbun"]): m for m in members}
    problems, uids, same = [], [], 0
    for r in rows[1:]:
        cell = lambda i: "" if i is None or i >= len(r) or r[i] is None else str(r[i]).strip()  # noqa: E731, B023
        num = cell(hb).removesuffix(".0")
        new = {want[h]: cell(i) for i, h in enumerate(head) if h in want and cell(i)}
        if not new:
            continue
        m = by.get(num)
        if not m:
            problems.append(f"학번 {num or '(빈칸)'}: 이 반에서 찾지 못해 넣지 않았습니다.")
            continue
        if cell(nm) and store.norm_name(cell(nm)) != store.norm_name(m["name"]):
            problems.append(f"학번 {num}: 이름이 명부와 달라 넣지 않았습니다.")
            continue
        ok = {}
        for k, v in new.items():
            try:
                ok.update(clean({k: v}))
            except ValueError as e:
                problems.append(f"{m['number']}번 {m['name']}: {e}")
        old = (load(con, m["uid"]).get(y) or {"a": {}})["a"]
        if ok and save(con, m["uid"], y, {k: v for k in BY if (v := ok.get(k) or old.get(k))}, author_id):
            uids.append(m["uid"])
        else:
            same += 1
    return {"title": f"{len(uids)}명의 답을 저장했습니다." + (f" {same}명은 바뀐 것이 없습니다." if same else ""), "problems": problems, "uids": uids}
