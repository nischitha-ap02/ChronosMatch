
from flask import Flask, render_template_string, request, redirect, url_for
from src.order_book import OrderBook

app = Flask(__name__)
book = OrderBook()

HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>ChronosMatch | Trading Engine</title>
<style>
* { box-sizing: border-box; }
body {
    margin: 0;
    background: #080f1d;
    color: #edf4ff;
    font-family: "Segoe UI", Arial, sans-serif;
}
header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 22px 5%;
    background: #0c1627;
    border-bottom: 1px solid #243247;
}
.brand { display: flex; align-items: center; gap: 13px; }
.logo {
    background: #102b40;
    color: #43d9ff;
    padding: 12px;
    border-radius: 10px;
    font-size: 22px;
}
h1 { font-size: 22px; margin: 0; letter-spacing: 2px; }
.subtitle { color: #8ea4bc; font-size: 12px; margin-top: 6px; }
.status {
    color: #35d49a;
    border: 1px solid #236b55;
    background: #102b29;
    padding: 8px 12px;
    border-radius: 20px;
    font-size: 11px;
    letter-spacing: 1px;
}
main { max-width: 1250px; margin: 32px auto; padding: 0 24px; }
.section-title {
    color: #8ea4bc;
    font-size: 12px;
    letter-spacing: 2px;
    margin-bottom: 16px;
}
.cards {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 16px;
    margin-bottom: 28px;
}
.card {
    background: #101c2e;
    border: 1px solid #24354a;
    border-radius: 12px;
    padding: 22px;
}
.card-label { color: #a9b9cc; font-size: 13px; }
.card-value { font-size: 32px; font-weight: 650; margin: 17px 0 8px; }
.card-note { color: #8195ad; font-size: 12px; }
.cyan { color: #43d9ff; }
.green { color: #35d49a; }
.red { color: #ff7185; }
.purple { color: #b8a0ff; }
.layout {
    display: grid;
    grid-template-columns: minmax(280px, 0.8fr) minmax(0, 1.6fr);
    gap: 18px;
    margin-bottom: 20px;
}
.panel {
    background: #101c2e;
    border: 1px solid #24354a;
    border-radius: 12px;
    padding: 22px;
    min-width: 0;
}
h2 { font-size: 16px; margin: 0 0 7px; }
.description { color: #8195ad; font-size: 12px; margin-bottom: 20px; }
label { display: block; font-size: 13px; color: #b8c7d9; margin: 14px 0 7px; }
input, select {
    width: 100%;
    padding: 12px;
    background: #091423;
    color: #edf4ff;
    border: 1px solid #304258;
    border-radius: 7px;
    outline: none;
}
input:focus, select:focus { border-color: #43d9ff; }
button {
    width: 100%;
    margin-top: 20px;
    padding: 13px;
    border: 0;
    border-radius: 7px;
    background: #13a77a;
    color: white;
    font-weight: 700;
    cursor: pointer;
}
button:hover { background: #0d8964; }
table { width: 100%; border-collapse: collapse; font-size: 13px; }
th, td { text-align: left; padding: 13px 9px; border-bottom: 1px solid #243247; }
th { color: #8195ad; font-weight: 500; }
td { color: #dce7f5; }
.empty { color: #8195ad; padding: 16px 0; font-size: 13px; }
.message {
    background: #102b29;
    color: #69e5b6;
    border: 1px solid #236b55;
    border-radius: 8px;
    padding: 13px 16px;
    margin-bottom: 20px;
    font-size: 13px;
}
.error { background: #351923; color: #ff9baa; border-color: #803747; }
.full-panel { margin-bottom: 20px; }
footer {
    text-align: center;
    padding: 25px;
    border-top: 1px solid #243247;
    color: #71859d;
    font-size: 12px;
}
@media (max-width: 850px) {
    .cards { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .layout { grid-template-columns: 1fr; }
}
@media (max-width: 480px) {
    .cards { grid-template-columns: 1fr 1fr; gap: 9px; }
    .card { padding: 14px; }
    .card-value { font-size: 25px; }
    main { padding: 0 12px; }
    header { padding: 18px 12px; }
    h1 { font-size: 17px; }
    .status { font-size: 9px; }
}
</style>
</head>
<body>
<header>
    <div class="brand">
        <div class="logo">↗</div>
        <div>
            <h1>CHRONOS<span class="cyan">MATCH</span></h1>
            <div class="subtitle">ORDER MATCHING ENGINE · CONTROL PANEL</div>
        </div>
    </div>
    <div class="status">● LOCAL DEMO</div>
</header>

<main>
    {% if message %}
    <div class="message {{ 'error' if is_error else '' }}">{{ message }}</div>
    {% endif %}

    <div class="section-title">ENGINE OVERVIEW</div>
    <section class="cards">
        <div class="card">
            <div class="card-label">Open BUY Orders</div>
            <div class="card-value green">{{ buys|length }}</div>
            <div class="card-note">Waiting to buy</div>
        </div>
        <div class="card">
            <div class="card-label">Open SELL Orders</div>
            <div class="card-value red">{{ sells|length }}</div>
            <div class="card-note">Waiting to sell</div>
        </div>
        <div class="card">
            <div class="card-label">Executed Trades</div>
            <div class="card-value cyan">{{ trades|length }}</div>
            <div class="card-note">Successfully matched</div>
        </div>
        <div class="card">
            <div class="card-label">Shares Traded</div>
            <div class="card-value purple">{{ total_quantity }}</div>
            <div class="card-note">Total matched quantity</div>
        </div>
    </section>

    <section class="layout">
        <div class="panel">
            <h2>Submit Order</h2>
            <div class="description">Add a BUY or SELL order to the engine</div>
            <form method="POST" action="/submit">
                <label for="order_id">Order ID</label>
                <input id="order_id" name="order_id" placeholder="e.g. B101" required>
                <label for="side">Order Side</label>
                <select id="side" name="side">
                    <option value="BUY">BUY</option>
                    <option value="SELL">SELL</option>
                </select>
                <label for="price">Price (₹)</label>
                <input id="price" name="price" type="number" min="1" step="1" placeholder="100" required>
                <label for="quantity">Quantity (shares)</label>
                <input id="quantity" name="quantity" type="number" min="1" step="1" placeholder="5" required>
                <button type="submit">SUBMIT ORDER →</button>
            </form>
        </div>
        <div class="panel">
            <h2>Open BUY Orders</h2>
            <div class="description">Orders waiting for a matching seller</div>
            {% if buys %}
            <table>
                <tr><th>ORDER ID</th><th>PRICE</th><th>REMAINING</th></tr>
                {% for o in buys %}
                <tr><td class="green">{{ o.order_id }}</td><td>₹{{ o.price }}</td><td>{{ o.quantity }}</td></tr>
                {% endfor %}
            </table>
            {% else %}
            <div class="empty">No open BUY orders.</div>
            {% endif %}
            <div style="height:25px"></div>
            <h2>Open SELL Orders</h2>
            <div class="description">Orders waiting for a matching buyer</div>
            {% if sells %}
            <table>
                <tr><th>ORDER ID</th><th>PRICE</th><th>REMAINING</th></tr>
                {% for o in sells %}
                <tr><td class="red">{{ o.order_id }}</td><td>₹{{ o.price }}</td><td>{{ o.quantity }}</td></tr>
                {% endfor %}
            </table>
            {% else %}
            <div class="empty">No open SELL orders.</div>
            {% endif %}
        </div>
    </section>

    <section class="panel full-panel">
        <h2>Executed Trades</h2>
        <div class="description">Orders successfully matched by the engine</div>
        {% if trades %}
        <table>
            <tr><th>BUY ORDER</th><th>SELL ORDER</th><th>TRADE PRICE</th><th>QUANTITY</th></tr>
            {% for t in trades|reverse %}
            <tr>
                <td class="green">{{ t.buy_order_id }}</td>
                <td class="red">{{ t.sell_order_id }}</td>
                <td>₹{{ t.price }}</td>
                <td>{{ t.quantity }}</td>
            </tr>
            {% endfor %}
        </table>
        {% else %}
        <div class="empty">No trades yet. Submit compatible BUY and SELL orders to create a trade.</div>
        {% endif %}
    </section>
    <div class="description">Educational simulation · No real-money trading or live market data</div>
</main>
<footer>CHRONOSMATCH · PYTHON ORDER MATCHING ENGINE</footer>
</body>
</html>
"""


@app.route("/")
def dashboard():
    total_quantity = sum(trade.quantity for trade in book.trades)
    return render_template_string(
        HTML,
        buys=book.buys,
        sells=book.sells,
        trades=book.trades,
        total_quantity=total_quantity,
        message=request.args.get("message", ""),
        is_error=request.args.get("error") == "1",
    )


@app.route("/submit", methods=["POST"])
def submit_order():
    order_id = request.form.get("order_id", "").strip()
    side = request.form.get("side", "")
    price_text = request.form.get("price", "")
    quantity_text = request.form.get("quantity", "")

    try:
        if not price_text.isdigit() or not quantity_text.isdigit():
            raise ValueError("Price and quantity must be positive whole numbers.")

        price = int(price_text)
        quantity = int(quantity_text)
        book.submit_order(order_id, side, price, quantity)

        return redirect(url_for(
            "dashboard",
            message=f"{side} order {order_id} submitted successfully."
        ))
    except (ValueError, TypeError) as exc:
        return redirect(url_for(
            "dashboard",
            message=str(exc),
            error="1"
        ))


if __name__ == "__main__":
    app.run(debug=True)
