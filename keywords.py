"""엑셀에 한국어로 적은 테스트 순서와 기대 결과를 브라우저 동작으로 바꾼다."""

import re
import time
from urllib.parse import urlparse

from playwright.sync_api import Error


def button(page, name):
    return page.get_by_role("button", name=name, exact=True)


ACTIONS = [
    (r"새로고침하기", lambda page: page.reload()),
    (r"(\d+)초 기다리기", lambda page, seconds: page.wait_for_timeout(int(seconds) * 1000)),
    (r"(.+) 두 번 누르기", lambda page, name: button(page, name).dblclick()),
    (r"(.+) 누르기", lambda page, name: button(page, name).click()),
    (r"(.+?)에서 (.+) 선택", lambda page, name, value: page.get_by_label(name).select_option(value)),
    (r"(.+?)에 (.+) 입력", lambda page, name, value: page.get_by_label(name).fill(value)),
    (r"(.+) 비우기", lambda page, name: page.get_by_label(name).fill("")),
    (r"화면 너비를 (\d+)로 변경", lambda page, width: page.set_viewport_size({"width": int(width), "height": 812})),
]


# 거래내역처럼 버튼이 들어 있는 항목은 버튼 이름을 빼고 읽는다.
TEXT_WITHOUT_BUTTONS = """element => {
  const buttons = [...element.querySelectorAll("button")];
  buttons.forEach(button => { button.hidden = true; });
  const text = element.innerText;
  buttons.forEach(button => { button.hidden = false; });
  return text;
}"""


class WritingError(Exception):
    """앱의 결함이 아니라 TC를 잘못 적었을 가능성이 큰 문제."""


class NoResponse(Exception):
    """버튼이 화면에 있는데 눌리지 않는 문제."""


class Screen:
    def __init__(self, page, items):
        self.page = page
        self.items = items
        self.log = []
        self.pending = 0
        page.set_default_timeout(3000)
        page.on("request", lambda request: self._count(1))
        page.on("requestfinished", lambda request: self._count(-1))
        page.on("requestfailed", lambda request: self._count(-1))
        page.on("response", self._record)

    def _count(self, change):
        self.pending += change

    def _record(self, response):
        path = urlparse(response.url).path
        if path.startswith("/api/"):
            self.log.append(f"{response.request.method} {path} → {response.status}")

    def open(self, url):
        self.page.goto(url)
        self._wait_for_server()
        self.log.clear()

    def _wait_for_server(self):
        """서버 응답이 모두 끝나고 0.2초 동안 새 요청이 없을 때까지 기다린다."""
        quiet, deadline = 0, time.monotonic() + 5
        while quiet < 4 and time.monotonic() < deadline:
            self.page.wait_for_timeout(50)
            quiet = 0 if self.pending else quiet + 1

    def perform(self, line):
        for pattern, action in ACTIONS:
            match = re.fullmatch(pattern, line)
            if match:
                try:
                    action(self.page, *match.groups())
                except Error:
                    if line.endswith("누르기") and button(self.page, match.group(1)).count() == 1:
                        raise NoResponse(match.group(1))
                    raise WritingError(f"'{line}'을 실행하지 못했습니다. 이름이 화면과 같은지 확인해 주세요.")
                self._wait_for_server()
                return
        raise WritingError(f"'{line}'은 이해할 수 없는 순서입니다. '작성 방법' 시트를 확인해 주세요.")

    def check(self, line):
        """(항목, 기대값, 실제값)을 돌려준다. 사양서의 판정 기준대로 2초까지 기다린다."""
        name, separator, expected = line.partition(" = ")
        if not separator:
            raise WritingError(f"'{line}'은 '항목 = 값' 형식으로 적어 주세요.")
        deadline = time.monotonic() + 2
        while True:
            actual = self.read(name)
            if actual == expected or time.monotonic() > deadline:
                return name, expected, actual
            self.page.wait_for_timeout(50)

    def snapshot(self):
        """화면이 바뀌었는지 비교할 수 있도록 모든 화면 항목의 글자를 모은다."""
        return {name: self.page.locator(place).all_inner_texts() for name, place in self.items.items()}

    def read(self, name):
        if name == "가로 스크롤":
            scrolls = self.page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
            return "있음" if scrolls else "없음"
        if name.endswith(" 버튼"):
            return "있음" if button(self.page, name.removesuffix(" 버튼")).count() else "없음"
        if name.endswith(" 언어"):
            text = self.read(name.removesuffix(" 언어"))
            if text == "없음":
                return text
            return "한국어" if re.search("[가-힣]", text) else "영어"
        if name not in self.items:
            raise WritingError(f"'{name}'이 '화면 항목' 시트에 없습니다.")
        try:
            text = self.page.locator(self.items[name]).evaluate(TEXT_WITHOUT_BUTTONS)
        except Error:
            raise WritingError(f"'{name}'을 화면에서 찾지 못했습니다. '화면 항목' 시트의 위치를 확인해 주세요.")
        return text.strip().replace("\n", ", ") or "없음"
