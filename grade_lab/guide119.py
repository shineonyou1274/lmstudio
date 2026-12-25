"""전국 대학 찾기와 『2028학년도 대입정보 119』 자료.

대학 이름과 지역(admissions/univ_list.json)은 프로그램에 들어 있고, 대학별 표(인원·방법·최저)는 관리자가 묶음 파일(.zip)을
'자료 올리기'에 한 번 올려 넣는다. 책의 표를 통째로 옮긴 것이라 이용 조건을 확인하기 전에는 공개 저장소에 두지 않는다.

묶음 파일: '단원별/2-4_정시.md'처럼 단원마다 나눈 글 파일. SPEC에 적은 절의 표만 읽는다(책의 대학별 전체 목록).
  - 칸의 글은 책을 옮긴 그대로 보인다. 계산하거나 고치지 않는다.
  - 학교 이름은 base()로 묶는다. 캠퍼스는 줄마다 그대로 보이고, 법으로 정한 분교는 다른 학교로 나눈다.
새 묶음을 넣으면 예전 자료는 통째로 바뀐다. 학생 자료는 없다.
"""
from __future__ import annotations

import html
import json
import re
import zipfile
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

import alumni
import univinfo

E = lambda s: html.escape("" if s is None else str(s))  # noqa: E731
FILE = Path(__file__).parent / "admissions" / "univ_list.json"
SOURCE = "『2028학년도 대입정보 119』"
TABLE = """CREATE TABLE IF NOT EXISTS guide119 (
  id INTEGER PRIMARY KEY, sec TEXT NOT NULL, sub TEXT NOT NULL, univ TEXT NOT NULL, campus TEXT NOT NULL, region TEXT,
  cols TEXT NOT NULL, vals TEXT NOT NULL, page TEXT)"""
MAX_FILE, MAX_TOTAL = 3 * 1024 * 1024, 20 * 1024 * 1024

# (열쇠, 보이는 이름, [(단원 파일 앞 글자, 절 제목 모양)])
SPEC = [
    ("jeongsi", "정시 모집인원", [("2-4", r"2-10\.")]),
    ("open", "무전공(전공자율선택)", [("4-4", r"3-1\.")]),
    ("local", "지역인재전형", [("3-2", r"3-3\.")]),
    ("local_n", "지역인재 인원 변화", [("3-2", r"3-1\.")]),
    ("balance", "지역균형(수도권)", [("2-1b", r"2-1\.")]),
    ("docs", "교과전형의 서류 반영", [("2-1a", r"2-4\.")]),
    ("elective", "진로·융합 과목 반영", [("2-1b", r"2-4\.")]),
    ("essay", "논술", [("2-3", r"3\. ")]),
    ("rural", "농어촌", [("3-1", r"4-[456]\.")]),
    ("equal", "기회균형(통합)", [("3-1", r"4-[123]\.")]),
    ("basic", "기초·차상위·한부모", [("3-1", r"4-[789]\.")]),
    ("voc", "특성화고", [("3-1", r"4-1[01]\.")]),
    ("special", "장애인 등 대상자", [("3-1", r"4-1[23]\.")]),
    ("indep", "자립지원 대상자", [("3-1", r"4-1[45]\.")]),
    ("merit", "국가보훈", [("3-1", r"4-16\.")]),
    ("med", "의·치·약·한·수의예", [("4-1a", r"3-1\."), ("2-2", r"3-4\."), ("4-1be", r"[1-4]-[12]\.")]),
    ("doctor", "지역의사제", [("4-1f", r"3-[13]\.")]),
    ("nurse", "간호 수능 최저(교과)", [("2-1a", r"3-3\.")]),
    ("edu", "교대·초등교육", [("4-2", r"대학별 모집인원 비교표|수시 일반전형|지역인재전형 대학별|정시 일반전형")]),
    ("sci", "이공계 특성화대학", [("4-2", r"대학별 모집인원 요약표|(?:KAIST|GIST|DGIST|UNIST|KENTECH)\(")]),
    ("contract", "계약학과", [("4-5", r"3-[12]\.")]),
    ("newtech", "첨단학과", [("4-5", r"3-[34]\.")]),
    ("arts", "예체능(실기 없는 전형)", [("4-6", r"3-[1-4]-\d+\.")]),
]
LABEL = {k: t for k, t, _ in SPEC}
NOTE = {
    "open": "책의 요약표는 일부 전형만 더한 곳이 있습니다. '대학 알아 두기'의 자율전공·무전공 내용과 다르면 대학 시행계획으로 확인한 그쪽을 먼저 보세요.",
    "contract": "책의 합계가 칸을 더한 값과 다른 곳이 있습니다. '대학 알아 두기'의 계약학과 내용과 다르면 그쪽을 먼저 보세요.",
    "newtech": "학과 목록은 2026학년도 모집요강, 인원은 2028학년도 시행계획 기준이라 실린 대학이 서로 다릅니다.",
    "local": "지역인재는 그 대학이 있는 권역의 고교에서 입학부터 졸업까지 다녀야 합니다. 의·치·한·약·간호는 중학교 조건도 있습니다. 이 표는 예체능을 뺀 것입니다.",
    "rural": "지원 자격(거주·재학 기간, 6년·12년 유형)은 대학마다 다르니 학생마다 모집요강으로 확인해 주세요.",
    "doctor": "중복지원 칸은 2027학년도 내용입니다.",
    "arts": "'←'는 책에서 왼쪽 칸과 한 칸으로 묶여 있다는 뜻입니다.",
    "elective": "'×'는 반영하지 않는다는 책의 표시입니다.",
}
AREAS = {"서울": ("서울",), "경기·인천": ("경기", "인천"), "강원": ("강원",), "충청": ("대전", "세종", "충남", "충북", "충청"), "대구·경북": ("대구", "경북", "경산"),
         "부산·울산·경남": ("부산", "울산", "경남"), "호남": ("광주", "전남", "전북", "호남"), "제주": ("제주",)}
# 법으로 정한 분교는 본교와 다른 학교로 나눈다(합격선과 지원 자격이 다르다)
BRANCH = {"고려대(세종)": "고려대 세종캠퍼스", "연세대(미래)": "연세대 미래캠퍼스", "한양대(ERICA)": "한양대 ERICA",
          "건국대(글로컬)": "건국대 글로컬캠퍼스", "동국대(WISE)": "동국대 WISE캠퍼스"}
SAME = {"한국외국어대": "한국외대", "포항공과대": "POSTECH", "서울과기대": "서울과학기술대", "차 의과학대": "차의과학대"}
SKIP = re.compile(r"합계|소계|공통|전체|^\(|^$")


def base(name: str) -> str:
    """책의 대학 이름(캠퍼스·모집단위가 붙은 것)을 한 학교 이름으로."""
    s = re.sub(r"\s+", " ", (name or "").strip())
    if s in BRANCH.values():
        return s
    for k, v in BRANCH.items():
        if s.startswith(k):
            return v
    s = re.sub(r"\(.*", "", s).strip()                      # 충북대(청주) 약학과 → 충북대
    s = re.sub(r"(?<=대) \S.*$", "", s)                      # 이화여대 약학 · 단국대 천안캠퍼스
    return SAME.get(s, s)


def area_of(region: str) -> str | None:
    r = region or ""
    return next((a for a, xs in AREAS.items() if any(x in r for x in xs)), None)


# ---------- 묶음 파일 읽기 ----------

def _names(z):
    """압축 안의 파일 이름. 한글 표시가 빠진 압축은 이름이 깨져 있어 되살린다."""
    for i in z.infolist():
        n = i.filename
        if not i.flag_bits & 0x800:
            for enc in ("utf-8", "cp949"):
                try:
                    n = i.filename.encode("cp437").decode(enc)
                    break
                except (UnicodeDecodeError, UnicodeEncodeError):
                    pass
        yield i, n.replace("\\", "/").rsplit("/", 1)[-1]


def _units(z):
    """{단원: 묶음 항목}. 이름이 '2-4_….md'인 파일만."""
    want = {p for _, _, xs in SPEC for p, _ in xs}
    out = {}
    for i, n in _names(z):
        m = re.match(r"(\d-\d[a-z]*)_.*\.md$", n)
        if m and "json" not in n and m[1] in want:
            out.setdefault(m[1], i)
    return out


def is_bundle(path) -> bool:
    try:
        with zipfile.ZipFile(path) as z:
            return len(_units(z)) >= 3
    except (zipfile.BadZipFile, OSError):
        return False


def _cells(line):
    return [re.sub(r"\*\*(.+?)\*\*", r"\1", c.strip()) for c in line.strip().strip("|").split("|")] if line.strip() != "|" else []


def _page(text):
    """'책 197~204쪽(PDF 2~9쪽)' → '197~204'."""
    m = re.search(r"책 ([\d~·, ]+)", re.sub(r"\(PDF[^)]*\)", "", text or ""))
    return m[1].strip(" ,·") if m else ""


KINDS4 = ("교과 일반전형", "종합 일반전형", "논술전형", "정시 일반전형")


def _sub(unit, title, parent, above, nth):
    """표 하나의 이름. 한 갈래에 표가 여럿일 때 구분하는 데 쓴다."""
    if unit == "4-1be":
        dept = re.sub(r"^\d+\. |대학.*|\(.*", "", parent).strip()
        return f"{dept} · " + ("모집인원" if re.match(r"\d-1\.", title) else KINDS4[min(nth, 3)])
    if unit == "4-1a":
        return "의예 · 모집인원"
    if unit == "2-2":
        return "의예 · 종합전형 수능 최저"
    if unit == "2-1a":
        return "간호 모집단위" if title.startswith("3-3") else "서류·성취도를 반영하는 교과전형"
    t = re.sub(r"^[\d-]+\. |\s*[—(].*$", "", title).strip()
    t = t.replace("기초생활수급자·차상위계층·한부모가족 지원대상자", "기초·차상위·한부모").replace(" 특별전형", "").replace("의치약한수계열", "의약계열")
    if unit == "4-1f":
        return "인원" if title.startswith("3-1") else "전형 방법과 수능 최저"
    if unit == "4-2":
        return re.sub(r"^(?:대학별 )?|대학별 전형 방법$", "", t).strip() or t
    m = re.match(r"\*\*(.+?)\*\*", above)
    if m and "의치약한수" in title:
        return f"{t} · {m[1]}"
    return t


def parse(text: str, unit: str):
    """단원 글 하나에서 SPEC에 맞는 표의 줄. [(갈래, 표 이름, 대학, 캠퍼스 이름, 지역, 칸 이름, 값, 쪽)], [읽지 못한 줄]"""
    want = [(k, re.compile(rx)) for k, _, xs in SPEC for p, rx in xs if p == unit]
    lines, out, bad = text.splitlines(), [], []
    title = parent = above = ""
    nth, i = 0, 0
    while i < len(lines):
        ln = lines[i]
        h = re.match(r"(#+) +(.*)", ln)
        if h:
            if len(h[1]) == 2:
                parent = h[2]
            title, above, nth = h[2].strip(), "", 0
        elif ln.strip() and not ln.startswith("|"):
            above = ln.strip()
        if not (ln.startswith("|") and i + 1 < len(lines) and re.fullmatch(r"\|[\s:|-]+", lines[i + 1].strip())):
            i += 1
            continue
        head, j = _cells(ln), i + 2
        while j < len(lines) and lines[j].startswith("|"):
            j += 1
        sec = next((k for k, rx in want if rx.match(title)), None)
        if sec:
            sub, last = _sub(unit, title, parent, above, nth), ""
            nth += 1
            own = re.match(r"(KAIST|GIST|DGIST|UNIST|KENTECH)\(", title)
            for k in range(i + 2, j):
                r = _cells(lines[k])
                if len(r) != len(head):
                    bad.append(f"{unit} {title[:30]} {k + 1}번째 줄: 칸 수가 다름")
                    continue
                d = dict(zip(head, r))
                name = own[1] if own else d.get("대학", "")
                reg = next((d[c] for c in ("지역", "권역", "광역권 묶음") if c in d), "")
                reg = last = reg or last
                if SKIP.search(name) or SKIP.search(base(name)):
                    continue
                page = next((_page(d[c]) or d[c] for c in ("쪽", "쪽수", "책 쪽", "근거") if d.get(c)), "") or _page(title) or _page(above)
                keep = [(c, re.sub(r";? ?세부 기록 3-2", "", v)) for c, v in d.items()
                        if c not in ("번호", "지역", "권역", "대학", "쪽", "쪽수", "책 쪽", "근거", "3-2 대조")]
                out.append((sec, sub, base(name), name, reg, tuple(c for c, _ in keep), tuple(v for _, v in keep), page))
        i = j
    return out, bad


def read_zip(path) -> dict:
    rows, bad = [], []
    with zipfile.ZipFile(path) as z:
        units = _units(z)
        if sum(i.file_size for i in units.values()) > MAX_TOTAL or any(i.file_size > MAX_FILE for i in units.values()):
            raise ValueError("묶음 안의 글 파일이 너무 큽니다.")
        for u in sorted(units):
            got, b = parse(z.read(units[u]).decode("utf-8-sig"), u)
            rows += got
            bad += b
    miss = [LABEL[k] for k in LABEL if k not in {r[0] for r in rows}]
    return {"rows": rows, "problems": bad + [f"'{m}' 표를 찾지 못했습니다." for m in miss]}


def save(con, res) -> dict:
    con.execute(TABLE)
    con.execute("DELETE FROM guide119")
    con.executemany("INSERT INTO guide119 (sec, sub, univ, campus, region, cols, vals, page) VALUES (?,?,?,?,?,?,?,?)",
                    [(s, b, u, c, r, json.dumps(h, ensure_ascii=False), json.dumps(v, ensure_ascii=False), p) for s, b, u, c, r, h, v, p in res["rows"]])
    con.commit()
    return stat(con)


def stat(con) -> dict:
    con.execute(TABLE)
    n, u = con.execute("SELECT COUNT(*), COUNT(DISTINCT univ) FROM guide119").fetchone()
    return {"rows": n, "univs": u}


def load(con, univ=None, sec=None) -> list[dict]:
    con.execute(TABLE)
    where = [(c, v) for c, v in (("univ", univ), ("sec", sec)) if v]
    sql = "SELECT sec, sub, univ, campus, region, cols, vals, page FROM guide119" + (" WHERE " + " AND ".join(f"{c}=?" for c, _ in where) if where else "") + " ORDER BY id"
    return [{"sec": s, "sub": b, "univ": u, "campus": c, "region": r, "cols": tuple(json.loads(h)), "vals": json.loads(v), "page": p}
            for s, b, u, c, r, h, v, p in con.execute(sql, [v for _, v in where])]


# ---------- 대학 목록 ----------

@lru_cache(maxsize=1)
def univs() -> tuple:
    """((이름, (권역…), 자세한 탭 이름 또는 None), …) 이름순."""
    d = json.loads(FILE.read_text(encoding="utf-8"))
    return tuple((r["name"], tuple(r["areas"]), alumni.pane_of(r["name"])) for r in d["rows"])


def known(name) -> bool:
    return any(n == name for n, _, _ in univs())


# ---------- 화면 ----------

CSS = """
.uall{margin:0 0 12px;padding:12px 14px;border:1px solid var(--line);border-radius:12px;background:var(--surface)}
.uall .row{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-top:8px}
.uall button,.g119 .chip2{font:inherit;font-size:13.5px;font-weight:600;padding:6px 12px;border-radius:99px;border:1px solid var(--line);background:var(--surface);color:var(--ink);cursor:pointer}
.uall button[aria-pressed=true]{background:var(--ink);color:var(--surface);border-color:var(--ink)}
.uall .names button{border-radius:9px;font-weight:500}.uall .names button.has{border-color:var(--navy);font-weight:700}
.uall input,.ufind input,.ufind select{font:inherit;font-size:14px;padding:8px 12px;border:1px solid var(--line);border-radius:10px;background:var(--surface);color:var(--ink);width:auto;max-width:100%}
.g119 details{margin-top:8px}.g119 summary{cursor:pointer;font-size:14px}
.gt{overflow:auto;max-height:560px;margin:6px 0 10px}.gt table{font-size:13px}.gt td,.gt th{padding:6px 8px;vertical-align:top}
.gt td{white-space:normal;text-align:left;min-width:44px}.gt td.w{min-width:170px}.gt td.m{min-width:92px}.gt th{text-align:left;white-space:nowrap;position:sticky;top:0;background:var(--surface)}
.gt td.u{font-weight:700;white-space:nowrap}.ufind form{min-width:0;max-width:100%}.ufind form div input{min-width:0;flex:1}.ufind .btn{white-space:nowrap}
"""


def _tables(rows, one=False) -> str:
    """같은 표끼리 모아 그린다. one: 한 대학 화면(캠퍼스가 하나뿐이면 대학 칸을 뺀다)."""
    by = {}
    for r in rows:
        by.setdefault((r["sub"], r["cols"]), []).append(r)
    out, areas = "", {n: a for n, a, _ in univs()}
    for (sub, cols), rs in by.items():
        full = [i for i, c in enumerate(cols) if any(r["vals"][i] for r in rs)]      # 모두 빈 칸은 내지 않는다
        who = not one or any(r["campus"] != r["univ"] for r in rs)
        wide = {i for i in full if max(len(r["vals"][i]) for r in rs) > 14}
        mid = {i for i in full if i not in wide and max(len(r["vals"][i]) for r in rs) > 5}
        th = ("<th>대학</th>" if who else "") + "".join(f"<th>{E(re.sub(r'[(]계산[)]|[(]명[)]', '', cols[i]))}</th>" for i in full) + ("<th>책 쪽</th>" if (pg := any(r["page"] for r in rs)) else "")
        trs = "".join(f"<tr data-name='{E(r['campus'])}' data-area='{E(area_of(r['region']) or '|'.join(areas.get(r['univ'], ())))}'>" + (f"<td class='u'>{E(r['campus'])}</td>" if who else "")
                      + "".join(f"<td{' class=w' if i in wide else ' class=m' if i in mid else ''}>{E(r['vals'][i])}</td>" for i in full) + (f"<td class='na'>{E(r['page'])}</td>" if pg else "") + "</tr>" for r in rs)
        out += (f"<div class='sub' style='margin-top:8px'><b>{E(sub)}</b></div>" if len(by) > 1 else "") + f"<div class='gt'><table><tr>{th}</tr>{trs}</table></div>"
    return out


FOOT = (f"<div class='src' style='margin-top:8px'>출처: {SOURCE}을 옮겨 정리한 파일 · 2026년 5월 시행계획 기준. 책의 글과 숫자를 그대로 옮겼고 원문 안에서 숫자가 맞지 않는 곳도 있습니다. "
        "지원 전에 모집요강으로 다시 확인해 주세요.</div>")


def part_html(con, name: str) -> str | None:
    """한 대학의 자료 조각. 학생 카드와 '대학 자료' 화면이 함께 쓴다."""
    if not known(name):
        return None
    rows = load(con, univ=name)
    body = ""
    for k, t, _ in SPEC:
        rs = [r for r in rows if r["sec"] == k]
        if rs:
            body += (f"<details><summary><b>{t}</b> <span class='sub'>{len(rs)}줄</span></summary>"
                     + (f"<p class='sub' style='margin:4px 0'>{NOTE[k]}</p>" if k in NOTE else "") + _tables(rs, one=True) + "</details>")
    if body:
        body += FOOT
    elif stat(con)["rows"]:
        body = "<p class='sub'>책의 대학별 표에 이 대학이 나오지 않습니다.</p>"
    else:
        body = "<p class='sub'>아직 자료를 올리지 않았습니다. 관리자가 '자료 올리기'에 대입정보 119 묶음 파일(.zip)을 올리면 이 자리에 나옵니다.</p>"
    return f"<div class='card adm g119' style='margin-top:12px'><h4>{E(name)} · 2028 대입정보 119</h4><p class='sub' style='margin:2px 0 0'>갈래를 누르면 표가 펼쳐집니다.</p>{body}</div>"


def full_html(con, name: str) -> str | None:
    """자세한 탭이 없는 대학: 119 자료와 '대학 알아 두기'를 함께."""
    p = part_html(con, name)
    if p is None:
        return None
    return (p + univinfo.name_html(name, base)
            + "<p class='sub' style='margin:10px 0 0'>이 대학은 모의고사와 견준 수능 최저, 교과 점수 계산이 아직 없습니다. 일반 전형의 최저와 반영 방법은 모집요강에서 확인해 주세요.</p>")


def lazy_html(pane: str) -> str:
    """자세한 탭 맨 아래: 누를 때 119 자료를 불러온다(처음부터 넣으면 화면이 무거워진다)."""
    names = [n for n, _, p in univs() if p == pane]
    return "" if not names else ("<div class='g119load' style='margin-top:12px'><b>2028 대입정보 119</b> <span class='sub'>대학을 누르면 정시 인원, 지역인재, 농어촌 등의 표가 나옵니다.</span>"
                                    "<div style='display:flex;gap:6px;flex-wrap:wrap;margin-top:6px'>" + "".join(
        f"<button type='button' class='btn soft' data-u='{E(n)}'>{E(n)}</button>" for n in names) + "</div><div class='g119box'></div></div>")


def finder_html() -> str:
    """대학 탭 아래의 '전국 대학'. 권역을 고르거나 이름을 적으면 그 대학 단추가 나온다."""
    n = len(univs())
    chips = "".join(f"<button type='button' data-a='{a}' aria-pressed='false'>{a} <span class='na'>{sum(a in x for _, x, _ in univs())}</span></button>" for a in AREAS)
    names = "".join(f"<button type='button' hidden data-u='{E(u)}' data-areas='{E('|'.join(a))}'" + (f" class='has' data-pane='{E(p)}'" if p else "") + f">{E(u)}</button>" for u, a, p in univs())
    return (f"<div class='uall noprint'><b>전국 대학 {n}곳에서 찾기</b> <a class='sub' href='/univ'>여러 대학 견주기</a>"
            "<p class='sub' style='margin:2px 0 0'>권역을 누르거나 이름을 적어 주세요. 진한 이름은 위 탭에 자세한 자료가 있는 대학입니다.</p>"
            f"<div class='row areas'>{chips}<input type='search' aria-label='대학 이름으로 찾기' placeholder='대학 이름'></div>"
            f"<div class='row names'>{names}</div></div>"
            "<section class='univother' hidden></section>"
            "<script>(function(){const box=document.querySelector('.uall'),as=[...box.querySelectorAll('.areas button')],ns=[...box.querySelectorAll('.names button')],"
            "q=box.querySelector('input'),other=document.querySelector('.univother'),tabs=[...document.querySelectorAll('.univbar button')];let area='';"
            "function show(){const w=q.value.trim();ns.forEach(b=>b.hidden=!((w&&b.dataset.u.toLowerCase().includes(w.toLowerCase()))||(!w&&area&&b.dataset.areas.split('|').includes(area))));"
            "as.forEach(b=>b.setAttribute('aria-pressed',!w&&b.dataset.a===area));}"
            "as.forEach(b=>b.addEventListener('click',()=>{q.value='';area=area===b.dataset.a?'':b.dataset.a;show();}));q.addEventListener('input',show);"
            "function get(u,full,el){el.innerHTML=\"<p class='sub'>불러오는 중입니다…</p>\";"
            "fetch('/univ/part?u='+encodeURIComponent(u)+(full?'&full=1':'')).then(r=>{if(!r.ok||r.redirected)throw 0;return r.text();}).then(t=>{if(el.dataset.now===u)el.innerHTML=t;})"
            ".catch(()=>{if(el.dataset.now===u)el.innerHTML=\"<div class='notice'>불러오지 못했습니다. 화면을 새로 고친 뒤 다시 눌러 주세요.</div>\";});}"
            "ns.forEach(b=>b.addEventListener('click',()=>{ns.forEach(x=>x.setAttribute('aria-pressed',x===b));"
            "if(b.dataset.pane){const t=tabs.find(x=>x.dataset.univ===b.dataset.pane);if(t){t.click();const g=[...document.querySelectorAll('.g119load button')].find(x=>x.dataset.u===b.dataset.u);if(g){g.click();}ns.forEach(x=>x.setAttribute('aria-pressed',x===b));return;}}"
            "tabs.forEach(x=>x.setAttribute('aria-selected',false));document.querySelectorAll('.univpane').forEach(p=>p.hidden=true);"
            "other.hidden=false;other.dataset.now=b.dataset.u;get(b.dataset.u,1,other);}));"
            "tabs.forEach(t=>t.addEventListener('click',()=>{other.hidden=true;ns.forEach(x=>x.setAttribute('aria-pressed',x.dataset.pane===t.dataset.univ));}));"
            "document.addEventListener('click',e=>{const b=e.target.closest('.g119load button');if(!b)return;const el=b.closest('.g119load').querySelector('.g119box');"
            "el.dataset.now=b.dataset.u;get(b.dataset.u,0,el);});})();</script>")


def view(con, q: dict) -> str:
    """'대학 자료' 화면: 한 대학(u) 또는 한 갈래(sec)를 전국 대학끼리."""
    u, sec = q.get("u", ""), q.get("sec", "")
    sec = sec if sec in LABEL else SPEC[0][0]
    if u and not known(u):
        near = [n for n, _, _ in univs() if u.strip().lower() in n.lower()]
        u = near[0] if len(near) == 1 else ""
    names = "".join(f"<option value='{E(n)}'>" for n, _, _ in univs())
    opts = "".join(f"<option value='{k}'{' selected' if k == sec and not u else ''}>{t}</option>" for k, t, _ in SPEC)
    top = ("<div class='card ufind' style='display:flex;gap:18px;flex-wrap:wrap'>"
           f"<form method='get' action='/univ'><b>한 대학 보기</b><div style='display:flex;gap:6px;margin-top:6px'><input name='u' list='ulist' value='{E(u or q.get('u', ''))}' placeholder='대학 이름' aria-label='대학 이름'>"
           f"<datalist id='ulist'>{names}</datalist><button class='btn' type='submit'>보기</button></div></form>"
           f"<form method='get' action='/univ'><b>갈래별로 견주기</b><div style='display:flex;gap:6px;margin-top:6px'><select name='sec' aria-label='갈래'>{opts}</select>"
           "<button class='btn' type='submit'>보기</button></div></form></div>")
    if u:
        return top + full_html(con, u)
    if q.get("u"):
        return top + f"<div class='notice'>'{E(q['u'])}'에 맞는 대학을 하나로 찾지 못했습니다. 이름을 조금 더 적어 주세요.</div>"
    rows = load(con, sec=sec)
    if not rows:
        return top + "<div class='notice'>아직 자료를 올리지 않았습니다. 관리자가 '자료 올리기'에 대입정보 119 묶음 파일(.zip)을 올리면 여기에서 전국 대학을 견줄 수 있습니다.</div>"
    areas = "".join(f"<option>{a}</option>" for a in AREAS)
    return (top + f"<div class='card g119' style='margin-top:12px'><h3 style='margin:0'>{LABEL[sec]}</h3>"
            + (f"<p class='sub' style='margin:4px 0'>{NOTE[sec]}</p>" if sec in NOTE else "")
            + "<div class='ufind' style='display:flex;gap:8px;flex-wrap:wrap;margin:8px 0'>"
            f"<select id='uarea' aria-label='권역'><option value=''>모든 권역</option>{areas}</select><input type='search' id='uname' placeholder='대학 이름' aria-label='대학 이름으로 거르기'>"
            "<span class='sub' id='ucount' style='align-self:center'></span></div>" + _tables(rows) + FOOT + "</div>"
            "<script>(function(){const a=document.getElementById('uarea'),n=document.getElementById('uname'),rs=[...document.querySelectorAll('.gt tr[data-name]')];"
            "a.hidden=!rs.some(r=>r.dataset.area);function go(){let c=0;rs.forEach(r=>{const ok=(!a.value||r.dataset.area.split('|').includes(a.value))&&r.dataset.name.toLowerCase().includes(n.value.trim().toLowerCase());r.hidden=!ok;c+=ok;});"
            "document.getElementById('ucount').textContent=c+'줄';}a.addEventListener('input',go);n.addEventListener('input',go);go();})();</script>")
