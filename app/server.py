"""연습용 외화 지갑 서버. 실제 돈이나 계정과 연결되지 않는다."""

from decimal import ROUND_DOWN, Decimal, InvalidOperation

from flask import Flask, jsonify, request

BUILD = "1.3.0"
CURRENCIES = {
    "USD": {"rate": Decimal("1385.50"), "unit": Decimal("0.01"), "min": 1, "max": 1000},
    "JPY": {"rate": Decimal("9.27"), "unit": Decimal("1"), "min": 100, "max": 150000},
}

app = Flask(__name__)
balances = {}
transactions = []


class WalletError(Exception):
    pass


def reset():
    balances.update(KRW=Decimal("3000000"), USD=Decimal("0.00"), JPY=Decimal("0"))
    transactions.clear()


def read_request():
    data = request.get_json()
    currency = data.get("currency")
    if currency not in CURRENCIES:
        raise WalletError("INVALID_CURRENCY")
    unit = CURRENCIES[currency]["unit"]
    try:
        amount = Decimal(str(data.get("amount")).strip())
        if not amount.is_finite() or amount <= 0 or amount != amount.quantize(unit):
            raise WalletError("INVALID_AMOUNT")
        return currency, amount.quantize(unit)
    except InvalidOperation:
        raise WalletError("INVALID_AMOUNT")


def add_transaction(kind, currency, amount):
    transactions.insert(0, {
        "id": len(transactions) + 1, "type": kind, "currency": currency, "amount": str(amount), "canceled": False,
    })


def wallet():
    return {
        "build": BUILD,
        "balances": {code: str(value) for code, value in balances.items()},
        "rates": {code: str(rule["rate"]) for code, rule in CURRENCIES.items()},
        "transactions": transactions,
    }


@app.errorhandler(WalletError)
def handle_wallet_error(error):
    return jsonify(error=str(error)), 400


@app.get("/")
def index():
    return app.send_static_file("index.html")


@app.get("/api/wallet")
def get_wallet():
    return jsonify(wallet())


@app.post("/api/exchange")
def exchange():
    currency, amount = read_request()
    rule = CURRENCIES[currency]
    if amount < rule["min"] or amount > rule["max"]:
        raise WalletError("LIMIT_EXCEEDED")
    cost = (amount * rule["rate"]).quantize(Decimal("1"), rounding=ROUND_DOWN)
    if cost > balances["KRW"]:
        raise WalletError("INSUFFICIENT_KRW")
    balances["KRW"] -= cost
    balances[currency] += amount
    add_transaction("exchange", currency, amount)
    return jsonify(wallet())


@app.post("/api/payments")
def pay():
    currency, amount = read_request()
    if amount > balances[currency]:
        raise WalletError("INSUFFICIENT_BALANCE")
    balances[currency] -= amount
    add_transaction("payment", currency, amount)
    return jsonify(wallet())


@app.post("/api/payments/<int:payment_id>/cancel")
def cancel_payment(payment_id):
    for item in transactions:
        if item["id"] == payment_id and item["type"] == "payment" and not item["canceled"]:
            item["canceled"] = True
            balances[item["currency"]] += Decimal(item["amount"])
            return jsonify(wallet())
    raise WalletError("CANNOT_CANCEL")


@app.post("/api/reset")
def reset_wallet():
    reset()
    return jsonify(wallet())


reset()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
