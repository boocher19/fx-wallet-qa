"""사용자가 보는 화면과 흐름을 확인한다. TC 번호는 docs/test-cases.md와 같다."""

import pytest
from playwright.sync_api import Page, expect


def exchange(page: Page, currency: str, amount: str):
    page.get_by_label("환전 통화").select_option(currency)
    page.get_by_label("환전 금액").fill(amount)
    page.get_by_role("button", name="환전하기").click()


def test_exchange_then_pay(wallet_page: Page):
    """TC-08"""
    exchange(wallet_page, "USD", "100")
    expect(wallet_page.get_by_test_id("balance-KRW")).to_have_text("2,861,450")
    expect(wallet_page.get_by_test_id("balance-USD")).to_have_text("100.00")

    wallet_page.get_by_label("결제 금액").fill("30.50")
    wallet_page.get_by_role("button", name="결제하기").click()

    expect(wallet_page.get_by_test_id("balance-USD")).to_have_text("69.50")
    expect(wallet_page.get_by_test_id("history").get_by_role("listitem")).to_have_text(
        ["결제 USD 30.50", "환전 USD 100.00"]
    )


def test_estimate_follows_amount(wallet_page: Page):
    """TC-09"""
    amount = wallet_page.get_by_label("환전 금액")
    amount.fill("10")
    expect(wallet_page.get_by_test_id("estimate")).to_have_text("13,855")
    amount.fill("20")
    expect(wallet_page.get_by_test_id("estimate")).to_have_text("27,710")


@pytest.mark.xfail(reason="BUG-004: 통화를 바꿔도 예상 원화 금액이 그대로임", strict=True)
def test_estimate_follows_currency(wallet_page: Page):
    """TC-13"""
    wallet_page.get_by_label("환전 금액").fill("100")
    wallet_page.get_by_label("환전 통화").select_option("JPY")
    expect(wallet_page.get_by_test_id("estimate")).to_have_text("927", timeout=1000)


def test_invalid_amount_message_in_english(wallet_page: Page):
    """TC-10"""
    wallet_page.get_by_role("button", name="English").click()
    wallet_page.get_by_label("Exchange amount").fill("abc")
    wallet_page.get_by_role("button", name="Exchange now").click()
    expect(wallet_page.get_by_role("alert")).to_have_text("Enter a valid amount.")


@pytest.mark.xfail(reason="BUG-003: 영어 화면에 한국어 오류 메시지가 표시됨", strict=True)
def test_insufficient_balance_message_in_english(wallet_page: Page):
    """TC-11"""
    wallet_page.get_by_role("button", name="English").click()
    wallet_page.get_by_label("Payment amount").fill("10")
    wallet_page.get_by_role("button", name="Pay now").click()
    alert = wallet_page.get_by_role("alert")
    expect(alert).not_to_be_empty()
    assert alert.inner_text().isascii(), alert.inner_text()


def test_mobile_layout(wallet_page: Page):
    """TC-12"""
    wallet_page.set_viewport_size({"width": 375, "height": 812})
    exchange(wallet_page, "JPY", "1000")
    expect(wallet_page.get_by_test_id("balance-JPY")).to_have_text("1,000")
    page_width = wallet_page.evaluate("document.documentElement.scrollWidth")
    assert page_width <= 375


def test_limit_message_in_english(wallet_page: Page):
    """TC-14"""
    wallet_page.get_by_role("button", name="English").click()
    wallet_page.get_by_label("Exchange amount").fill("5000")  # 한도를 벗어난 금액
    wallet_page.get_by_role("button", name="Exchange now").click()
    expect(wallet_page.get_by_role("alert")).to_have_text("Check the exchange limit.")  # 화면에서 본 메시지