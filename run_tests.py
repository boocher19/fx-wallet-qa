"""전체 테스트를 실행하고 TC 번호별 결과를 엑셀 파일로 저장한다."""

import os
import re
import sys
from datetime import datetime
from pathlib import Path

import pytest
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

ROOT = Path(__file__).parent
COLORS = {"통과": "C6EFCE", "실패": "FFC7CE", "확인 필요": "FFEB9C", "미실행": "E7E6E6"}


class ResultCollector:
    """테스트 결과를 TC 번호별로 모은다."""

    def __init__(self):
        self.tc_of_test = {}
        self.results = {}

    def pytest_collection_modifyitems(self, items):
        for item in items:
            found = re.search(r"TC-\d+", f"{item.name} {item.function.__doc__}")
            if found:
                self.tc_of_test[item.nodeid] = found.group()

    def pytest_runtest_logreport(self, report):
        tc = self.tc_of_test.get(report.nodeid)
        if tc is None or (report.when != "call" and report.passed):
            return
        if hasattr(report, "wasxfail"):
            result = ("실패", report.wasxfail)
        elif report.passed:
            result = ("통과", "")
        elif "XPASS" in str(report.longrepr):
            result = ("확인 필요", "알려진 결함이 고쳐진 것 같습니다. 다시 확인해 주세요.")
        else:
            crash = getattr(report.longrepr, "reprcrash", None)
            message = crash.message if crash else str(report.longrepr)
            result = ("실패", "새로운 실패: " + message.splitlines()[0])
        self.results.setdefault(tc, []).append(result)

    def summary(self, tc):
        results = self.results.get(tc)
        if not results:
            return "미실행", "자동화되지 않은 항목입니다. 직접 확인해 주세요."
        for status in ("실패", "확인 필요"):
            notes = [note for result, note in results if result == status]
            if notes:
                return status, "\n".join(dict.fromkeys(notes))
        return "통과", ""


def read_test_cases():
    lines = (ROOT / "docs" / "test-cases.md").read_text(encoding="utf-8").splitlines()
    for line in lines:
        if line.startswith("| TC-"):
            tc, requirement, _, check, expected, _ = [cell.strip() for cell in line.strip("|").split("|")]
            yield tc, requirement, check, expected


def save_excel(collector):
    rows = [(*case, *collector.summary(case[0])) for case in read_test_cases()]
    counts = {status: sum(row[4] == status for row in rows) for status in COLORS}
    total = ", ".join(f"{status} {count}" for status, count in counts.items() if count)

    book = Workbook()
    sheet = book.active
    sheet.title = "테스트 결과"
    sheet.append([f"{datetime.now():%Y-%m-%d %H:%M} 실행: 총 {len(rows)}개 ({total})"])
    sheet["A1"].font = Font(bold=True, size=14)
    sheet.append(["TC 번호", "요구사항", "확인 내용", "기대 결과", "결과", "비고"])
    for cell in sheet[2]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="0B5C7A")
    for row in rows:
        sheet.append(row)
        sheet.cell(sheet.max_row, 5).fill = PatternFill("solid", fgColor=COLORS[row[4]])
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="center")
    for column, width in zip("ABCDEF", (10, 14, 42, 34, 11, 52)):
        sheet.column_dimensions[column].width = width
    sheet.freeze_panes = "A3"
    sheet.auto_filter.ref = f"A2:F{sheet.max_row}"

    path = ROOT / "results" / f"테스트결과_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
    path.parent.mkdir(exist_ok=True)
    book.save(path)
    print(f"\n총 {len(rows)}개: {total}\n결과표: {path}")
    return path


if __name__ == "__main__":
    collector = ResultCollector()
    pytest.main(["-q", "--tb=no", "-W", "ignore", str(ROOT / "tests")], plugins=[collector])
    result_file = save_excel(collector)
    if "--no-open" not in sys.argv:
        try:
            os.startfile(result_file)
        except (AttributeError, OSError):
            print("결과표를 자동으로 열지 못했습니다. 위 파일을 직접 열어 주세요.")
