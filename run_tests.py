"""엑셀의 TC를 읽어 실행하고, 결과표와 버그 리포트를 만든다."""

import logging
import os
import platform
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from threading import Thread

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

from app.server import BUILD, app
from keywords import NoResponse, Screen, WritingError

ROOT = Path(__file__).parent
CASE_FILE = ROOT / "테스트케이스.xlsx"
COLORS = {"통과": "C6EFCE", "실패": "FFC7CE", "확인 필요": "FFEB9C", "미실행": "E7E6E6"}
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(Path.home() / ".playwright-browsers"))


@dataclass
class Case:
    id: str
    requirement: str
    title: str
    steps: list
    expected: list
    known_bug: str
    fixed_bug: str
    status: str = "미실행"
    note: str = "자동화하지 않은 항목입니다. 직접 확인해 주세요."
    kind: str = ""
    failures: list = field(default_factory=list)
    log: list = field(default_factory=list)


def split_lines(cell):
    """한 칸에 여러 줄로 적은 내용을 나누고 '1.' 같은 번호를 뗀다."""
    lines = [line.strip() for line in str(cell or "").splitlines()]
    return [re.sub(r"^\d+[.)]\s+", "", line) for line in lines if line]


def load_cases():
    book = load_workbook(CASE_FILE, data_only=True)
    items = {row[0]: row[1] for row in book["화면 항목"].iter_rows(min_row=2, values_only=True) if row[0]}
    cases = [
        Case(str(row[0]), row[1] or "", " ".join(str(row[2] or "").split()), split_lines(row[3]), split_lines(row[4]), row[5] or "", row[6] or "")
        for row in book["TC"].iter_rows(min_row=2, max_col=7, values_only=True)
        if row[0]
    ]
    headers, *rows = book["버그 이력"].iter_rows(values_only=True)
    history = [{key: value or "" for key, value in zip(headers, row)} for row in rows if row[0]]
    return cases, items, history


def run_case(browser, url, case, items, folder):
    if not case.steps or not case.expected:
        return
    context = browser.new_context(viewport={"width": 800, "height": 720})
    context.request.post(f"{url}/api/reset")
    page = context.new_page()
    screen = Screen(page, items)
    try:
        screen.open(url)
        for step in case.steps:
            before = screen.snapshot()
            screen.perform(step)
        checks = [screen.check(line) for line in case.expected]
        case.failures = [check for check in checks if check[1] != check[2]]
    except NoResponse as error:
        case.failures = [(f"{error} 버튼", "눌림", "눌리지 않음")]
    except WritingError as error:
        case.status, case.note = "확인 필요", str(error)

    if case.failures:
        # 마지막 동작 뒤에 화면이 그대로면 무반응, 바뀌었는데 기대와 다르면 오작동이다.
        case.kind = "무반응" if screen.snapshot() == before else "오작동"
        case.status, case.note = "실패", f"{case.known_bug or '새로운 결함'} ({case.kind})"
        if case.fixed_bug:
            case.note += f". 해결했던 결함이 다시 나타났는지 확인해 주세요: {case.fixed_bug}"
        page.screenshot(path=folder / f"{case.id}.png")
    elif case.status != "확인 필요" and case.known_bug:
        case.status, case.note = "확인 필요", f"{case.known_bug}이 고쳐진 것 같습니다. 다시 확인해 주세요."
    elif case.status != "확인 필요":
        case.status, case.note = "통과", case.fixed_bug
    case.log = screen.log
    context.close()


def make_bug_reports(cases):
    """실패한 TC를 결함별로 묶는다. 같은 결함은 리포트를 한 번만 만든다."""
    groups = {}
    for case in cases:
        if case.status == "실패":
            groups.setdefault(case.known_bug or f"신규 ({case.id})", []).append(case)
    return [
        {
            "결함 번호": bug,
            "상태": "미해결",
            "제목": group[0].title,
            "유형": group[0].kind,
            "심각도": "직접 판단해 주세요",
            "요구사항": group[0].requirement,
            "관련 TC": ", ".join(case.id for case in group),
            "재현 방법": ["앱을 연다"] + group[0].steps,
            "기대 결과": [f"{name} = {expected}" for name, expected, _ in group[0].failures],
            "실제 결과": [f"{name} = {actual}" for name, _, actual in group[0].failures],
            "로그": group[0].log,
            "스크린샷": f"{group[0].id}.png",
        }
        for bug, group in groups.items()
    ]


def numbered(lines):
    return "\n".join(f"{number}. {line}" for number, line in enumerate(lines, 1))


def summarize(cases):
    counts = {status: sum(case.status == status for case in cases) for status in COLORS}
    return f"총 {len(cases)}개: " + ", ".join(f"{status} {count}" for status, count in counts.items() if count)


def is_fixed(bug):
    return "해결" in bug["상태"].replace("미해결", "")


def save_markdown(cases, bugs, history, environment, path):
    text = [f"# 테스트 결과\n\n{summarize(cases)}\n\n{environment}\n", "| TC | 확인 내용 | 결과 | 비고 |\n|---|---|---|---|"]
    text += [f"| {case.id} | {case.title} | {case.status} | {case.note} |" for case in cases]
    text.append("\n# 버그 리포트" if bugs else "\n# 버그 리포트\n\n새로 발견한 결함 없음")
    for bug in bugs:
        text.append(
            f"\n## {bug['결함 번호']}: {bug['제목']}\n\n"
            f"- **유형:** {bug['유형']}\n- **심각도:** {bug['심각도']}\n- **요구사항:** {bug['요구사항']}\n- **관련 TC:** {bug['관련 TC']}\n\n"
            f"**재현 방법**\n\n{numbered(bug['재현 방법'])}\n\n"
            f"**기대 결과:** {', '.join(bug['기대 결과'])}\n\n**실제 결과:** {', '.join(bug['실제 결과'])}\n\n"
            f"**로그:** {', '.join(bug['로그']) or '없음'}\n\n![{bug['제목']}]({bug['스크린샷']})"
        )
    if history:
        text.append("\n## 이전에 발견한 결함\n\n| 결함 | 심각도 | 상태 |\n|---|---|---|")
    for bug in history:
        name = f"{bug['결함 번호']} {bug['제목']}"
        text.append(f"| {f'~~{name}~~' if is_fixed(bug) else name} | {bug['심각도']} | {bug['상태']} |")
    path.write_text("\n".join(text) + "\n", encoding="utf-8")


def add_table(sheet, headers, rows, widths):
    sheet.append(headers)
    for row in rows:
        sheet.append(row)
    for cells in sheet.iter_rows():
        for cell in cells:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="0B5C7A")
    for cell, width in zip(sheet[1], widths):
        sheet.column_dimensions[cell.column_letter].width = width
    sheet.freeze_panes = "A2"


def save_excel(cases, bugs, history, environment, path):
    book = Workbook()
    sheet = book.active
    sheet.title = "테스트 결과"
    rows = [(case.id, case.requirement, case.title, case.status, case.note) for case in cases]
    add_table(sheet, ["TC 번호", "요구사항", "확인 내용", "결과", "비고"], rows, (11, 16, 44, 11, 60))
    for cell in sheet["D"][1:]:
        cell.fill = PatternFill("solid", fgColor=COLORS[cell.value])
    sheet.auto_filter.ref = sheet.dimensions
    sheet.append([])
    sheet.append([summarize(cases)])
    sheet.append([environment])

    sheet = book.create_sheet("버그 리포트")
    headers = ["결함 번호", "상태", "제목", "유형", "심각도", "요구사항", "관련 TC", "재현 방법", "기대 결과", "실제 결과", "로그", "스크린샷"]
    rows = [
        [bug[key] if isinstance(bug[key], str) else numbered(bug[key]) if key == "재현 방법" else "\n".join(bug[key])
         for key in headers]
        for bug in bugs + history
    ]
    add_table(sheet, headers, rows, (14, 16, 34, 10, 18, 12, 16, 36, 36, 36, 32, 16))
    for row, bug in zip(sheet.iter_rows(min_row=2), bugs + history):
        if is_fixed(bug):
            # 해결된 결함은 지우지 않고 번호와 제목에 줄을 긋는다.
            row[0].font = row[2].font = Font(strike=True)
            row[1].fill = PatternFill("solid", fgColor=COLORS["통과"])
        link = row[11]
        if link.value:
            # 버그 이력의 스크린샷은 프로젝트 폴더 기준 경로로 적혀 있다.
            link.hyperlink = link.value if bug in bugs else f"../../{link.value}"
            link.value = Path(link.value).name
            link.style = "Hyperlink"
    book.save(path)


def main():
    cases, items, history = load_cases()
    now = datetime.now()
    folder = ROOT / "results" / f"{now:%Y%m%d_%H%M%S}"
    folder.mkdir(parents=True)

    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    server = make_server("127.0.0.1", 0, app, threaded=True)
    Thread(target=server.serve_forever, daemon=True).start()
    with sync_playwright() as playwright:
        # 내 PC에서는 브라우저 창을 띄워 진행 과정을 보여 준다. GitHub 자동 실행(CI)에는 화면이 없어서 창 없이 실행한다.
        # 일부러 늦추지는 않는다(slow_mo 없음). 성공 안내가 3초 뒤 사라지는 것을 확인하는 TC(TC-25, 26)가 시간에 민감하기 때문이다.
        browser = playwright.chromium.launch(headless=bool(os.environ.get("CI")))
        environment = f"{now:%Y-%m-%d %H:%M}, 빌드 {BUILD}, {platform.system()} {platform.release()}, Chromium {browser.version}"
        for case in cases:
            run_case(browser, f"http://127.0.0.1:{server.server_port}", case, items, folder)
            print(f"{case.id:<8} {case.status}  {case.title}")
        browser.close()
    server.shutdown()

    bugs = make_bug_reports(cases)
    current = {bug["결함 번호"] for bug in bugs}
    history = [bug for bug in history if bug["결함 번호"] not in current]
    save_markdown(cases, bugs, history, environment, folder / "버그리포트.md")
    save_excel(cases, bugs, history, environment, folder / "테스트결과.xlsx")
    print(f"\n{summarize(cases)}\n이번에 발견한 결함 {len(bugs)}건, 해결된 결함 {sum(map(is_fixed, history))}건\n저장 위치: {folder}")

    if "--no-open" not in sys.argv:
        try:
            os.startfile(folder / "테스트결과.xlsx")
        except (AttributeError, OSError):
            print("결과표를 자동으로 열지 못했습니다. 저장 위치에서 직접 열어 주세요.")
    # 새로운 결함이나 확인할 항목이 있으면 GitHub 자동 실행도 실패로 표시한다.
    return any(case.status == "확인 필요" or (case.status == "실패" and not case.known_bug) for case in cases)


if __name__ == "__main__":
    sys.exit(main())
