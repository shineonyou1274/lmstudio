"""과목별 종합 진단. AI는 쓰지 않는다.

1) 난이도별 정답률 — 통지표의 문항 정답률 구간(A 쉬움 … E 어려움)을 쓴다.
   '같은 점수대 학생들'(같은 시험·같은 과목에서 원점수가 비슷한 학생)과 비교한다.
   전체 학생과 비교하면 점수가 낮은 학생은 모든 난이도에서 낮게 나와, 실수인지 개념 부족인지 구별이 안 되기 때문이다.
   · 쉬운 문항을 같은 점수대보다 더 많이 틀리고 어려운 문항은 비슷하거나 더 맞힘 → '쉬운 문항에서 점수를 잃는 경향'(실수 가능성)
   · 쉬운 문항은 비슷한데 어려운 문항을 더 많이 틀림 → '어려운 문항에서 막히는 경향'(심화 개념·응용 가능성)
   이것은 '경향'이지 원인 판정이 아니다. 그래서 상담 때 확인할 방법(틀린 문항 다시 풀기 등)을 함께 제안한다.
2) 세부영역 흐름 — 통지표의 세부영역(수학: 계산·이해·추론·문제해결 / 국어: 어휘·개념, 사실적·추론적·비판적 이해, 적용·창의 /
   영어: 듣기·읽기·쓰기) 점수를 최근 몇 회에 걸쳐 전국 평균과 비교한다. 한 번만 낮은 것은 약점으로 보지 않는다.
   통지표에는 문항이 어느 세부영역인지 나오지 않으므로, 영역 점수만 쓴다.
"""
from __future__ import annotations

import math
from collections import defaultdict

WINDOW = 3            # 최근 몇 회를 묶어 볼지
PEER_BAND = 0.08      # 같은 점수대: 원점수 차이가 만점의 8% 이내(국수영 8점, 한국사·탐구 4점)
MIN_PEERS = 5
EASY, HARD = ("A", "B"), ("D", "E")
GAP = 12              # 같은 점수대와 %p 차이가 이 이상이면 경향으로 본다(가상 자료로 10·12·15를 비교해 정함)
MIN_EASY_ITEMS, MIN_HARD_ITEMS = 10, 6
SUB_GAP = 15          # 세부영역: 전국 평균과 배점의 15% 이상 차이
SUB_MIN = 8           # 배점 8점 이상인 세부영역만
SUBJECTS = [("국어", "국어"), ("수학", "수학"), ("영어", "영어"), ("한국사", "한국사"), ("사회탐구", "사회"), ("과학탐구", "과학")]
AREA_OF = dict(SUBJECTS)


class ExamCache:
    """한 화면을 그리는 동안 시험·과목별 전체 학생 문항 자료를 한 번만 읽는다."""

    def __init__(self, con):
        self.con, self._items, self._raw = con, {}, {}

    def items(self, exam_id, subject):
        k = (exam_id, subject)
        if k not in self._items:
            m, bands = defaultdict(dict), {}
            for uid, no, ok, band in self.con.execute(
                    "SELECT uid, item_no, ok, band FROM mock_items WHERE exam_id=? AND subject=?", (exam_id, subject)):
                m[uid][no] = ok
                bands[no] = band
            self._items[k] = (dict(m), bands)
        return self._items[k]

    def raws(self, exam_id, area):
        k = (exam_id, area)
        if k not in self._raw:
            self._raw[k] = {u: (r, mx) for u, r, mx in self.con.execute(
                "SELECT uid, raw, max FROM mock_scores WHERE exam_id=? AND area=? AND raw IS NOT NULL", (exam_id, area))}
        return self._raw[k]


def difficulty_profile(cache: ExamCache, uid, subject, exam_ids):
    """최근 시험들을 묶어 난이도(A~E)별 '나'와 '같은 점수대' 정답률."""
    area = AREA_OF[subject]
    acc = {b: {"n": 0, "me": 0, "peer": 0.0} for b in "ABCDE"}
    used, peer_counts = [], []
    for eid in exam_ids:
        m, bands = cache.items(eid, subject)
        raws = cache.raws(eid, area)
        if uid not in m or uid not in raws:
            continue
        my_raw, mx = raws[uid]
        width = (mx or 100) * PEER_BAND
        peers = []
        for mult in (1, 2, 3):
            peers = [u for u, (r, _) in raws.items() if u != uid and u in m and abs(r - my_raw) <= width * mult]
            if len(peers) >= MIN_PEERS:
                break
        if len(peers) < 3:
            continue
        used.append(eid)
        peer_counts.append(len(peers))
        for no, ok in m[uid].items():
            b = bands.get(no)
            if b not in acc:
                continue
            acc[b]["n"] += 1
            acc[b]["me"] += 1 if ok else 0
            acc[b]["peer"] += sum(1 for u in peers if m[u].get(no)) / len(peers)
    rows = {b: {"n": v["n"], "me": 100 * v["me"] / v["n"] if v["n"] else None,
                "peer": 100 * v["peer"] / v["n"] if v["n"] else None} for b, v in acc.items()}

    def group(bs):
        n = sum(acc[b]["n"] for b in bs)
        if not n:
            return None, 0
        return 100 * (sum(acc[b]["me"] for b in bs) - sum(acc[b]["peer"] for b in bs)) / n, n
    easy_gap, n_easy = group(EASY)
    hard_gap, n_hard = group(HARD)
    pattern = None
    if easy_gap is not None and hard_gap is not None and n_easy >= MIN_EASY_ITEMS and n_hard >= MIN_HARD_ITEMS:
        if easy_gap <= -GAP and hard_gap > easy_gap + GAP / 2:
            pattern = "easy_loss"
        elif hard_gap <= -GAP and easy_gap > -GAP / 2:
            pattern = "hard_block"
    return {"bands": rows, "easy_gap": easy_gap, "hard_gap": hard_gap, "n_easy": n_easy, "n_hard": n_hard,
            "exams": used, "peers": round(sum(peer_counts) / len(peer_counts)) if peer_counts else 0, "pattern": pattern}


def subarea_trend(exams_, area, window=WINDOW):
    """세부영역별 최근 몇 회의 (득점, 배점, 전국평균, 차이%p)."""
    recent = [e for e in exams_ if e["subareas"].get(area)][-window:]
    names, data = [], defaultdict(list)
    for e in recent:
        for r in e["subareas"][area]:
            if r["name"] not in names:
                names.append(r["name"])
            if r["max"] and r["got"] is not None and r["national"] is not None:
                data[r["name"]].append({"label": e["label"], "got": r["got"], "max": r["max"], "national": r["national"],
                                        "gap": 100 * (r["got"] - r["national"]) / r["max"]})
            else:
                data[r["name"]].append({"label": e["label"], "got": None, "max": r["max"], "national": None, "gap": None})
    return [e["label"] for e in recent], [(n, data[n]) for n in names]


def subarea_flags(labels, rows):
    """여러 회에 걸쳐 반복되는 약점·강점만."""
    weak, strong = [], []
    for name, pts in rows:
        pts = [p for p in pts if p["gap"] is not None and p["max"] >= SUB_MIN]
        if not pts:
            continue
        n = len(pts)
        need = max(1, math.ceil(n * 2 / 3))
        low = sum(1 for p in pts if p["gap"] <= -SUB_GAP)
        high = sum(1 for p in pts if p["gap"] >= SUB_GAP)
        mean = sum(p["gap"] for p in pts) / n
        if low >= need and mean <= -SUB_GAP:
            weak.append((mean, name, n, low, pts[-1]))
        if high == n and mean >= SUB_GAP:
            strong.append((mean, name, n, high, pts[-1]))
    return sorted(weak)[:2], sorted(strong, reverse=True)[:1]


def _nos(nums, k=6):
    return ", ".join(map(str, nums[:k])) + (" …" if len(nums) > k else "")


# 세부영역별로 상담 때 확인해 볼 것(질문 제안일 뿐, 원인 판정이 아니다)
SUB_ASK = {
    "계산": "식을 끝까지 쓰고 검산하는지, 계산 실수가 어느 단계에서 나는지",
    "이해": "개념·공식의 뜻을 자기 말로 설명할 수 있는지",
    "추론": "주어진 조건에서 무엇을 끌어내야 하는지 찾는지",
    "문제해결": "여러 단계 문제에서 어느 단계에서 멈추는지",
    "어휘·개념": "어휘·문법 개념을 정확히 알고 있는지",
    "사실적이해": "지문에서 답의 근거를 찾아 표시하며 푸는지",
    "추론적이해": "글에 드러나지 않은 내용을 근거를 들어 추론하는지",
    "비판적이해": "주장·근거의 적절성을 따져 보는지",
    "적용·창의": "지문 내용을 새 상황(보기)에 적용하는지",
    "듣기": "듣기 연습을 얼마나 자주 하는지, 어떤 유형에서 놓치는지",
    "읽기": "글의 중심 내용과 세부 정보를 구분해 읽는지",
    "쓰기": "문장 구조·어법·글의 흐름을 묻는 문항에서 어떤 점이 어려운지",
}

PATTERN_TEXT = {
    "easy_loss": ("쉬운 문제를 점수가 비슷한 학생들보다 자주 놓침", "실수로 점수를 잃는 경향인지 확인", "틀린 쉬운 문항",
                  "답을 보지 않고 다시 풀게 해 보세요. 다시 풀어 맞히면 실수(문제 읽기·검토 습관), 다시 풀어도 못 풀면 개념 부족으로 나눌 수 있어요."),
    "hard_block": ("어려운 문제에서 점수가 비슷한 학생들보다 많이 막힘", "심화 개념·응용에서 막히는 경향인지 확인", "틀린 어려운 문항",
                   "하나를 함께 풀며 어디서 멈추는지 보세요. 개념을 모르는지, 알지만 적용을 못 하는지, 풀이 중간에 계산·해석이 틀리는지 나눌 수 있어요."),
}


def _pattern_sentences(patterns, out):
    """같은 경향이 세 과목 이상이면 한 문장으로 묶는다(목록이 길어져 읽기 어려워지지 않게)."""
    for key, hits in patterns.items():
        if not hits:
            continue
        lead, check, items_word, how = PATTERN_TEXT[key]
        nos_text = lambda nos: f"({_nos(nos)}번)" if nos else "(최근 시험에는 없음 — 그 전 시험 문항으로)"  # noqa: E731
        if len(hits) >= 3:
            gaps = [abs(g) for _, g, _, _ in hits]
            names = "·".join(a for a, _, _, _ in hits)
            out["facts"].append({"area": hits[0][0], "tone": "down",
                                 "text": f"여러 과목({names})에서 {lead} (정답률 {min(gaps):.0f}~{max(gaps):.0f}%p 낮음, 최근 3회) — {check}"})
            out["questions"].append({"area": "", "text": f"{items_word}을(를) {how}" if key == "easy_loss" else f"{items_word} {how}",
                                     "lines": [f"{a} {nos_text(n)}" for a, _, _, n in hits]})
        else:
            for area, gap, span, nos in hits:
                out["facts"].append({"area": area, "tone": "down", "text": f"{area}: {lead} (정답률 {abs(gap):.0f}%p 낮음, {span}) — {check}"})
                out["questions"].append({"area": area, "text": f"{area}: {items_word}{nos_text(nos)}을 {how}" if key == "easy_loss"
                                         else f"{area}: {items_word}{nos_text(nos)} {how}"})


def diagnose(con, uid, exams_, cache: ExamCache | None = None) -> dict:
    """학생 카드용 종합 진단: 과목별 난이도 경향·세부영역 흐름·사실 문장·상담 때 확인할 것.
    반 화면처럼 여러 학생을 볼 때는 cache를 함께 넘겨 같은 시험 자료를 다시 읽지 않는다."""
    cache = cache or ExamCache(con)
    out = {"subjects": [], "facts": [], "questions": [], "easy_loss_areas": []}
    patterns = {"easy_loss": [], "hard_block": []}
    weak_lines = []
    last = exams_[-1] if exams_ else None
    for subject, area in SUBJECTS:
        eids = [e["exam_id"] for e in exams_ if subject in e["items"]][-WINDOW:]
        if not eids:
            continue
        prof = difficulty_profile(cache, uid, subject, eids)
        labels, rows = subarea_trend(exams_, area)
        weak, strong = subarea_flags(labels, rows)
        recent_wrong = last["items"].get(subject, {}).get("wrong", []) if last else []
        easy_wrong = [w["no"] for w in recent_wrong if w["band"] in EASY]
        hard_wrong = [w["no"] for w in recent_wrong if w["band"] in HARD]
        span = f"최근 {len(prof['exams'])}회" if prof["exams"] else ""
        if prof["pattern"] == "easy_loss":
            out["easy_loss_areas"].append(area)
            patterns["easy_loss"].append((area, prof["easy_gap"], span, easy_wrong))
        elif prof["pattern"] == "hard_block":
            patterns["hard_block"].append((area, prof["hard_gap"], span, hard_wrong))
        if len(weak) == 1 and weak[0][2] == 1:
            mean, name, n, low, p = weak[0]
            out["facts"].append({"area": area, "tone": "down",
                                 "text": f"{area} {name} {p['got']:g}/{p['max']:g}점 (전국 평균 {p['national']:g}점보다 낮음)"})
        elif weak:
            parts = ", ".join(f"{name} {low}/{n}회" for mean, name, n, low, p in weak)
            out["facts"].append({"area": area, "tone": "down", "text": f"{area} 세부영역이 전국 평균보다 반복해서 낮음 ({parts})"})
        for mean, name, n, low, p in weak:
            weak_lines.append(f"{area} {name}: {SUB_ASK.get(name, '이 영역 문제를 풀 때 어떤 점이 어려운지')}")
        for mean, name, n, high, p in strong:
            text = (f"{area} {name} {p['got']:g}/{p['max']:g}점 (전국 평균 {p['national']:g}점보다 높음)" if n == 1
                    else f"{area} {name}: 최근 {n}회 모두 전국 평균보다 높음 (배점의 평균 {mean:.0f}%만큼)")
            out["facts"].append({"area": area, "tone": "up", "text": text})
        out["subjects"].append({"subject": subject, "area": area, "profile": prof, "sub_labels": labels,
                                "sub_rows": rows, "weak": [w[1] for w in weak], "strong": [s[1] for s in strong]})
    _pattern_sentences(patterns, out)
    if weak_lines:
        out["questions"].append({"area": "", "text": "전국 평균보다 낮은 세부영역이에요. 영역마다 아래를 학생과 함께 확인해 보세요.",
                                 "lines": weak_lines})
    if last:
        blanks = sum(it.get("blank", 0) for it in last["items"].values())
        if blanks >= 2:
            out["questions"].append({"area": "", "text": f"최근 시험에서 답을 표시하지 않은 문항이 {blanks}개 있어요. "
                                                         "시간이 부족했는지, 몰라서 비워 두었는지 물어보세요."})
    return out
