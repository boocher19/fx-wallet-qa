import os
from pathlib import Path
from threading import Thread

import pytest
from werkzeug.serving import make_server

from app.server import app

# 브라우저를 AppData 밖에 둔다. Claude 앱에서 AppData에 설치하면 앱 전용 폴더로
# 돌려져서 창을 띄우는 모드(--headed)가 실행되지 않는다.
os.environ.setdefault(
    "PLAYWRIGHT_BROWSERS_PATH", str(Path.home() / ".playwright-browsers")
)


@pytest.fixture(scope="session")
def base_url():
    """테스트하는 동안 앱을 비어 있는 포트에 띄운다."""
    server = make_server("127.0.0.1", 0, app, threaded=True)
    Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.fixture
def api(playwright, base_url):
    """잔액과 거래내역을 초기화한 뒤 API 요청 도구를 넘겨준다."""
    context = playwright.request.new_context(base_url=base_url)
    context.post("/api/reset")
    yield context
    context.dispose()


@pytest.fixture
def wallet_page(api, page):
    page.goto("/")
    return page
