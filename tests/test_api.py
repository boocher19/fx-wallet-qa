"""금액 계산과 거절 규칙을 화면 없이 API로도 확인한다. TC 번호는 테스트케이스.xlsx를 따른다."""

import pytest


def exchange(api, currency, amount):
    return api.post("/api/exchange", data={"currency": currency, "amount": amount})


def pay(api, currency, amount):
    return api.post("/api/payments", data={"currency": currency, "amount": amount})


def get_wallet(api):
    return api.get("/api/wallet").json()


@pytest.mark.parametrize(
    "currency, amount, expected_status",
    [
        pytest.param("USD", "0.99", 400, id="TC-01-USD-min-minus"),
        pytest.param("USD", "1", 200, id="TC-01-USD-min"),
        pytest.param("USD", "1000", 200, id="TC-01-USD-max"),
        pytest.param("USD", "1000.01", 400, id="TC-01-USD-max-plus"),
        pytest.param("JPY", "99", 400, id="TC-01-JPY-min-minus"),
        pytest.param("JPY", "100", 200, id="TC-01-JPY-min"),
        pytest.param("JPY", "150000", 200, id="TC-01-JPY-max"),
        pytest.param("JPY", "150001", 400, id="TC-01-JPY-max-plus"),
    ],
)
def test_exchange_limit(api, currency, amount, expected_status):
    assert exchange(api, currency, amount).status == expected_status


@pytest.mark.parametrize(
    "currency, amount, expected_krw",
    [
        # 1.01 × 1,385.50 = 1,399.355원, 101 × 9.27 = 936.27원
        pytest.param("USD", "1.01", 3_000_000 - 1_399, id="TC-02-USD"),
        pytest.param("JPY", "101", 3_000_000 - 936, id="TC-02-JPY"),
    ],
)
def test_exchange_drops_fraction_of_won(api, currency, amount, expected_krw):
    exchange(api, currency, amount)
    assert int(get_wallet(api)["balances"]["KRW"]) == expected_krw


@pytest.mark.parametrize(
    "currency, amount",
    [
        pytest.param("USD", "", id="TC-03-empty"),
        pytest.param("USD", "abc", id="TC-03-text"),
        pytest.param("USD", "0", id="TC-03-zero"),
        pytest.param("USD", "-5", id="TC-03-negative"),
        pytest.param("USD", "1.001", id="TC-03-USD-too-precise"),
        pytest.param("JPY", "100.5", id="TC-03-JPY-decimal"),
    ],
)
def test_invalid_amount_is_rejected(api, currency, amount):
    response = exchange(api, currency, amount)
    assert response.status == 400
    assert response.json()["error"] == "INVALID_AMOUNT"


def test_exchange_without_enough_krw(api):
    """TC-04"""
    exchange(api, "USD", "999")
    exchange(api, "USD", "999")
    before = get_wallet(api)["balances"]

    response = exchange(api, "USD", "999")

    assert response.json()["error"] == "INSUFFICIENT_KRW"
    assert get_wallet(api)["balances"] == before


def test_pay_entire_balance(api):
    """TC-05"""
    exchange(api, "USD", "10")
    assert pay(api, "USD", "10").status == 200
    assert get_wallet(api)["balances"]["USD"] == "0.00"


def test_payment_over_balance_keeps_balance(api):
    """TC-06"""
    exchange(api, "USD", "10")
    response = pay(api, "USD", "10.01")
    assert response.json()["error"] == "INSUFFICIENT_BALANCE"
    assert get_wallet(api)["balances"]["USD"] == "10.00"


def test_failed_payment_is_not_in_history(api):
    """TC-07"""
    pay(api, "USD", "10")
    assert get_wallet(api)["transactions"] == []


def test_payment_is_canceled_only_once(api):
    """REQ-13"""
    exchange(api, "USD", "100")
    payment = pay(api, "USD", "10").json()["transactions"][0]
    url = f"/api/payments/{payment['id']}/cancel"

    assert api.post(url).status == 200
    assert api.post(url).status == 400
    assert get_wallet(api)["balances"]["USD"] == "100.00"
