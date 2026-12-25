"""화면에서 성적 파일 올리기. 시험이 끝나면 담임·학년부가 바로 올린다.

- 모의고사 통지표 PDF, 나이스 학교생활기록부 PDF(교과 성적만), 학교 모의고사 성적 시트, 내신 전과목 일람표 엑셀(.xlsx, 구글 시트는 '파일 → 다운로드 → Microsoft Excel'로 받은 것)
- 학년 명부 CSV(관리자만, 학년도 필요)
올린 파일은 성적 저장 파일 옆의 임시 폴더에 잠깐 두었다가 읽고 바로 지운다(원본 파일을 남기지 않는다).
"""
from __future__ import annotations

import email.parser
import email.policy
import secrets
from pathlib import Path

import accounts
import alumni
import courses
import guide119
import hakjeok
import store

MAX_BYTES = 40 * 1024 * 1024       # 한 번에 올리는 크기(통지표 PDF 여러 반)
SCORE_EXT = (".pdf", ".xlsx", ".xlsm", ".zip")


def parse_multipart(content_type: str, body: bytes):
    """multipart/form-data → (필드 dict, [(파일 이름, 내용)])."""
    msg = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(
        b"Content-Type: " + content_type.encode("latin-1") + b"\r\nMIME-Version: 1.0\r\n\r\n" + body)
    if not msg.is_multipart():
        raise ValueError("파일 올리기 형식이 아닙니다")
    fields, files = {}, []
    for part in msg.iter_parts():
        name = part.get_param("name", header="content-disposition")
        fname = part.get_filename()
        data = part.get_payload(decode=True) or b""
        if fname:
            if data:
                files.append((Path(fname).name, data))
        elif name:
            fields[name] = data.decode("utf-8", "replace")
    return fields, files


def can_upload(user) -> bool:
    return bool(user) and (bool(user["is_admin"]) or any(a["kind"] in ("담임", "학년") for a in user["assignments"]))


def _tmp_dir(db_path) -> Path:
    d = Path(db_path).parent / "올린파일_임시"
    d.mkdir(parents=True, exist_ok=True)
    return d


def exam_name(exam_id: str | None) -> str:
    """'2026-10-고2-전국연합' → '2026년 10월 고2 전국연합', '2026-1-고2-지필1' → '2026학년도 1학기 고2 지필 1회'."""
    if not exam_id:
        return "알 수 없는 시험"
    if exam_id == "학생부":
        return "학교생활기록부 교과 성적 (내신)"
    p = exam_id.split("-")
    if len(p) == 4 and p[3].startswith("지필"):
        return f"{p[0]}학년도 {p[1]}학기 {p[2]} 지필 {p[3][2:]}회 (내신)"
    if len(p) == 4 and p[3] == "학기말":
        return f"{p[0]}학년도 {p[1]}학기 {p[2]} 학기말 (내신)"
    if len(p) >= 4:
        return f"{p[0]}년 {int(p[1]) if p[1].isdigit() else p[1]}월 {p[2]} {'-'.join(p[3:])} (모의고사)"
    return exam_id


_leftover: list[Path] = []


def _sweep(db_path):
    """지난번에 못 지운 임시 파일과, 하루가 지난 임시 파일을 지운다."""
    import time
    d = _tmp_dir(db_path)
    for p in list(_leftover) + [p for p in d.glob("*") if time.time() - p.stat().st_mtime > 3600]:
        try:
            p.unlink()
            if p in _leftover:
                _leftover.remove(p)
        except OSError:
            pass


def exam_hint(text: str | None) -> dict | None:
    """화면에 적은 시험 연월 '2026-06', '2026.6', '2026 6' → {year, month}. 비었거나 모르면 None."""
    import re
    m = re.fullmatch(r"\s*(20\d\d)\s*[-./년 ]\s*(1[0-2]|0?[1-9])\s*월?\s*", text or "")
    return {"year": int(m.group(1)), "month": int(m.group(2))} if m else None


def _result_of(rep, fname) -> dict:
    r = {"name": fname, "title": exam_name(rep["exam_id"]), "summary": "", "held": [], "problems": []}
    if rep.get("title"):
        r["title"] = rep["title"]
    if rep.get("sheet"):
        r["title"] += f" · {rep['sheet']}"
    # 하나도 저장하지 못했으면(모두 보류) 성공 표시를 하지 않는다
    r["ok"] = (bool(rep["exam_id"]) and not rep["file_problems"]
               and (rep["saved"] + rep["same"] + rep["replaced"] > 0 or not rep["held"]))
    r["summary"] = (f"새로 저장 {rep['saved']}명 · 이미 있음 {rep['same']}명"
                    + (f" · 바꿈 {rep['replaced']}명" if rep["replaced"] else "")
                    + (f" · 저장하지 않음 {len(rep['held'])}건" if rep["held"] else "")
                    + (f" · 지금 명부에 없는 학생 {rep['gone']}명은 " + ("등급 계산에만 넣음" if rep.get("ranked") else "저장하지 않음") if rep.get("gone") else ""))
    if rep.get("roster_made"):
        m = rep["roster_made"]
        r["summary"] += f" · 파일로 명부 만듦(새 학생 {m['new']}명, 작년과 이음 {m['linked']}명, 확인 필요 {len(m['pending'])}명)"
        r["pending"] = [f"명부 확인 필요 · {hb} {name}: {why}" for hb, name, why in m["pending"]]
    if rep["seen_before"]:
        r["summary"] += f" · 이 파일은 {rep['seen_before'][:16].replace('T', ' ')}에 올린 적이 있습니다"
    r["problems"] = list(rep["file_problems"])
    r["held"] = r.pop("pending", []) + [f"{pg}{'쪽' if isinstance(pg, int) else ''}: {why}" for pg, why in rep["held"]]
    r["notes"] = [f"{pg}: {why}" for pg, why in rep.get("warnings", [])]
    return r


def why_failed(e) -> str:
    """읽기 오류를 선생님이 알아볼 말로. 모르는 오류는 원래 글을 괄호에 남긴다."""
    s = str(e)
    if "/Root" in s or "No /Root" in s or type(e).__name__ in ("PDFSyntaxError", "PdfminerException"):
        return "PDF 파일이 깨졌거나 PDF가 아닙니다. 원래 프로그램에서 다시 저장해 주세요."
    if type(e).__name__ == "PDFPasswordIncorrect" or "assword" in s:
        return "비밀번호가 걸린 파일입니다. 비밀번호를 풀고 저장한 파일을 올려 주세요."
    if type(e).__name__ in ("BadZipFile", "InvalidFileException") or "zip file" in s:
        return "엑셀(.xlsx) 파일이 아니거나 깨졌습니다. 엑셀에서 열어 'Excel 통합 문서(.xlsx)'로 다시 저장해 주세요."
    if "database is locked" in s:
        return "다른 선생님이 큰 파일을 저장하는 중입니다. 잠시 뒤 다시 올려 주세요."
    if any("가" <= ch <= "힣" for ch in s):
        return s
    return f"파일 모양이 예상과 다릅니다. 파일 종류를 확인해 주세요(오류: {type(e).__name__})."


class _Results(list):
    """결과 목록. roster_on: 이번에 '명부에 없는 학생도 넣기'를 켜고 올렸는지(화면 안내가 달라진다)."""
    def __init__(self, roster_on=False):
        super().__init__()
        self.roster_on = bool(roster_on)


def handle(con, db_path, user, fields, files) -> list[dict]:
    """파일마다 결과: {name, ok, title, lines:[], held:[], problems:[]}. 학년 시트가 여럿인 모의 시트는 시트마다 하나."""
    # 이미 저장된 성적을 새 파일로 바꾸는 일은 관리자만(학교 전체 성적을 덮어쓸 수 있으므로)
    replace = fields.get("replace") == "1" and bool(user["is_admin"])
    make_roster = fields.get("make_roster") == "1" and bool(user["is_admin"])
    hint = exam_hint(fields.get("exam_ym"))
    _sweep(db_path)
    out = _Results(make_roster)
    for fname, data in files:
        ext = Path(fname).suffix.lower()
        r = {"name": fname, "ok": False, "title": "", "summary": "", "held": [], "problems": []}
        out.append(r)
        if ext == ".csv":
            if not user["is_admin"]:
                r["problems"].append("명부는 관리자만 넣을 수 있습니다.")
                continue
            try:
                year = int(fields.get("year") or 0)
                if not 2000 <= year <= 2100:
                    raise ValueError
            except ValueError:
                r["problems"].append("명부를 넣으려면 학년도(예: 2026)를 적어 주세요.")
                continue
        elif ext not in SCORE_EXT:
            r["problems"].append("모의고사 통지표·학생부(PDF), 모의고사 성적 시트·내신 일람표(엑셀 .xlsx), 명부(나이스 학년이력 PDF 또는 CSV)만 올릴 수 있습니다. "
                                 "구글 시트는 '파일 → 다운로드 → Microsoft Excel(.xlsx)'로 받아 올려 주세요.")
            continue
        tmp = _tmp_dir(db_path) / f"{secrets.token_hex(8)}{ext}"
        try:
            tmp.write_bytes(data)
            if ext == ".zip":
                # 대입정보 119 묶음(학생 자료 없음). 통째로 바뀌므로 관리자만
                r["title"] = "대입정보 119"
                if not user["is_admin"]:
                    r["problems"].append("대입정보 119 묶음은 관리자만 넣을 수 있습니다.")
                    continue
                if not guide119.is_bundle(tmp):
                    r["problems"].append("대입정보 119 묶음 파일이 아닙니다. 압축 파일(.zip)은 '단원별' 글이 든 대입정보 119 묶음만 받습니다. 성적 파일은 압축을 풀어 올려 주세요.")
                    continue
                res = guide119.read_zip(tmp)
                if not res["rows"]:
                    r["problems"] += res["problems"] or ["읽은 줄이 없습니다."]
                    continue
                rep = guide119.save(con, res)
                r["ok"] = True
                r["summary"] = f"대학 {rep['univs']}곳 · 표 {rep['rows']}줄 · 위쪽 '대학 자료'와 학생 카드 '진학 참고'에서 보입니다 · 예전 119 자료는 이 파일로 바꿨습니다"
                r["held"] = res["problems"][:30]
                accounts.log(con, user["id"], "upload", detail=f"대입정보 119: {fname} · {r['summary']}")
                continue
            history = ext == ".pdf" and hakjeok.is_history(tmp)
            if history and not user["is_admin"]:
                r["title"] = "나이스 학년이력(명부)"
                r["problems"].append("명부는 관리자만 넣을 수 있습니다.")
                continue
            if ext == ".csv" or history:
                res = hakjeok.read_pdf(tmp) if history else {"problems": []}
                if history:       # 적은 학년도가 있으면 그것을, 없으면 출력일로 정한다
                    y = (fields.get("year") or "").strip()
                    year = int(y) if y.isdigit() and 2000 <= int(y) <= 2100 else res["year"]
                    if not year:
                        r["title"] = "나이스 학년이력(명부)"
                        r["problems"].append("파일에서 출력일을 찾지 못했습니다. 아래 학년도 칸에 올해 학년도를 적고 다시 올려 주세요.")
                        continue
                rows = res["students"] if history else store.read_roster_csv(tmp)
                r["title"] = f"{year}학년도 명부" + (" · 나이스 학년이력 " + ", ".join(sorted({f"{s['grade']}학년 {s['class']}반" for s in rows})) if history else "")
                if history and not rows:
                    r["problems"] += [f"{w}: {why}" for w, why in res["problems"]] or ["읽은 학생이 없습니다. 나이스에서 학년이력을 PDF로 다시 저장해 주세요."]
                    accounts.log(con, user["id"], "upload_fail", detail=f"명부 {year}: {fname} · 읽은 학생 없음")
                    continue
                if not rows:
                    r["problems"].append("읽은 학생이 없습니다. 첫 줄에 '학번, 이름'(또는 '학년, 반, 번호, 이름')이 있고 쉼표로 나뉜 CSV인지 확인해 주세요. "
                                         "엑셀에서 '다른 이름으로 저장 → CSV(쉼표로 분리)'로 만들면 됩니다.")
                    accounts.log(con, user["id"], "upload_fail", detail=f"명부 {year}: {fname} · 읽은 학생 없음")
                    continue
                rep = store.import_history(con, year, rows) if history else store.import_roster(con, year, rows)
                r["ok"] = True
                r["summary"] = ((f"{len(rows)}명 읽음 · " if history else "")
                                + f"새 학생 {rep['new']}명 · 작년과 이음 {rep['linked']}명 · 이미 있음 {rep['already']}명"
                                + (f" · 지난 학년도 자리 {rep['past']}개도 채움" if rep.get("past") else "")
                                + (f" · 반·번호 바뀜 {len(rep['moved'])}명" if rep["moved"] else "")
                                + (f" · 새 명부에 없어 자리를 비움 {len(rep['left'])}명" if rep["left"] else "")
                                + (f" · 확인 필요 {len(rep['pending'])}명은 '관리자 → 명부 확인'에서 이어 주세요" if rep["pending"] else ""))
                r["held"] = [f"{w}: {why}" for w, why in res["problems"]] + [f"{hb} {nm}: {why}" for hb, nm, why in rep["pending"]]
                r["notes"] = ([f"{nm}: {a} → {b}로 옮김(성적은 그대로 이어짐)" for a, b, nm in rep["moved"]]
                              + [f"{hb} {nm}: 새 명부에 없어 올해 반에서 뺌(지난 성적은 남아 있음)" for hb, nm in rep["left"]]
                              + rep.get("notes", []))
                accounts.log(con, user["id"], "upload", detail=f"명부 {year}: {fname}")
                continue
            if ext in (".xlsx", ".xlsm") and courses.is_course_workbook(tmp):
                # 학과별 권장과목(학생 자료 없음). 통째로 바뀌므로 관리자만
                r["title"] = "학과별 권장과목"
                if not user["is_admin"]:
                    r["problems"].append("학과별 권장과목은 관리자만 넣을 수 있습니다.")
                    continue
                res = courses.read_xlsx(tmp)
                if not res["rows"]:
                    r["problems"] += res["problems"] or ["읽은 줄이 없습니다."]
                    continue
                rep = courses.save(con, res)
                r["ok"] = True
                r["summary"] = (f"'{res['sheet']}' 탭 · 대학 {rep['univs']}곳 · 모집단위 {rep['rows']}줄 · "
                                "학생 카드의 '교과 이수' 탭에서 보입니다 · 예전 권장과목 자료는 이 파일로 바꿨습니다")
                accounts.log(con, user["id"], "upload", detail=f"학과별 권장과목: {fname} · {r['summary']}")
                continue
            if ext in (".xlsx", ".xlsm") and alumni.is_alumni_workbook(tmp):
                # 선배 대입 기록(이름·반·번호는 읽지 않음). 통째로 바뀌므로 관리자만
                r["title"] = "선배 대입 기록"
                if not user["is_admin"]:
                    r["problems"].append("선배 대입 기록은 관리자만 넣을 수 있습니다.")
                    continue
                res = alumni.read_xlsx(tmp)
                if not res["rows"]:
                    r["problems"] += res["problems"] or ["읽은 줄이 없습니다."]
                    continue
                rep = alumni.save(con, res)
                r["ok"] = True
                yrs = f"{rep['years'][0]}~{rep['years'][-1]} 졸업" if rep["years"] else "졸업연도 없음"
                r["summary"] = (f"'{res['sheet']}' 탭 · 지원 {rep['rows']}건 · 학생 {rep['people']}명 · {yrs} · "
                                "이름·반·번호는 저장하지 않았습니다 · 예전 선배 기록은 이 파일로 바꿨습니다")
                r["held"] = res["problems"][:30] + ([f"… 그 밖에 {len(res['problems']) - 30}줄"] if len(res["problems"]) > 30 else [])
                accounts.log(con, user["id"], "upload", detail=f"선배 대입 기록: {fname} · {r['summary']}")
                continue
            rep = store.import_file(con, tmp, replace, file_name=fname, exam=hint, make_roster=make_roster)
            if "parts" in rep:          # 학교 모의고사 성적 시트: 학년 시트마다 결과 하나
                out.pop()
                if rep["file_problems"] or not rep["parts"]:
                    r["title"] = "성적 엑셀 파일"
                    r["problems"] = list(rep["file_problems"]) or ["읽을 학년 시트가 없음"]
                    out.append(r)
                for part in rep["parts"]:
                    pr = _result_of(part, fname)
                    out.append(pr)
                    accounts.log(con, user["id"], "upload", detail=f"{pr['title']}: {fname} · {pr['summary']}")
                continue
            r.update(_result_of(rep, fname))
            accounts.log(con, user["id"], "upload", detail=f"{r['title']}: {fname} · {r['summary']}")
        except Exception as e:  # 읽다가 깨진 파일 등: 반쯤 저장된 것은 되돌리고, 이유를 보여 주고, 다른 파일은 계속
            con.rollback()
            r["ok"] = False
            r["problems"].append(f"파일을 읽지 못해 끝까지 넣지 못했습니다. {why_failed(e)} 시험이 여러 개 든 파일이면 앞부분은 이미 저장되었을 수 있습니다. "
                                 "같은 파일을 다시 올려도 겹쳐 저장되지 않습니다.")
            accounts.log(con, user["id"], "upload_fail", detail=f"{fname} · {type(e).__name__}")
        finally:
            try:
                tmp.unlink()
            except FileNotFoundError:
                pass
            except OSError:      # 윈도에서 백신 등이 잠깐 잡고 있으면: 화면 처리는 계속하고 나중에 지운다
                _leftover.append(tmp)
    return out
