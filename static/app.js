let accountChart;
let stockChart;

function showTab(id) {
  document.querySelectorAll('.tab').forEach(t => t.classList.add('hidden'));
  document.getElementById(id).classList.remove('hidden');
}

async function loadScreener() {
  const params = new URLSearchParams();
  ["price_min","price_max","rsi_min","rsi_max","ps_max","pe_max","market_cap_min","sort_by"].forEach(k => {
    const v = document.getElementById(k).value;
    if (v) params.append(k, v);
  });

  const res = await fetch('/api/screener?' + params.toString());
  const rows = await res.json();
  let html = '<tr><th>Symbol</th><th>Price</th><th>RSI</th><th>P/E</th><th>P/S</th><th>Mkt Cap</th><th>Day%</th><th>Week%</th><th>Month%</th><th>Year%</th><th>Sentiment</th><th>Buy Zone</th></tr>';
  rows.forEach(r => {
    html += `<tr><td>${r.symbol}</td><td>${r.price?.toFixed(2)}</td><td>${r.rsi?.toFixed(1)}</td><td>${(r.pe||0).toFixed(2)}</td><td>${(r.ps||0).toFixed(2)}</td><td>${Math.round((r.market_cap||0)/1e9)}B</td><td>${r.day_pct.toFixed(2)}</td><td>${r.week_pct.toFixed(2)}</td><td>${r.month_pct.toFixed(2)}</td><td>${r.year_pct.toFixed(2)}</td><td>${r.sentiment}</td><td>${r.buy_zone_low.toFixed(2)}-${r.buy_zone_high.toFixed(2)}</td></tr>`;
  });
  document.getElementById('screener-table').innerHTML = html;
}

function projectAccount() {
  const start = parseFloat(document.getElementById('start_capital').value);
  const monthly = parseFloat(document.getElementById('monthly_return').value) / 100;
  const months = parseInt(document.getElementById('months').value, 10);
  const labels = [];
  const values = [];
  let v = start;
  for (let i=0; i<=months; i++) {
    labels.push(`M${i}`);
    values.push(v.toFixed(2));
    v *= (1 + monthly);
  }
  if (accountChart) accountChart.destroy();
  accountChart = new Chart(document.getElementById('accountChart'), {
    type: 'line',
    data: { labels, datasets: [{ label: 'Account Value', data: values }] }
  });
}

async function loadStock() {
  const symbol = document.getElementById('stock_symbol').value;
  const res = await fetch(`/api/stock/${symbol}`);
  const s = await res.json();
  if (s.error) return;
  document.getElementById('stock-summary').innerHTML = `<p><b>${s.symbol}</b> Price: $${s.price.toFixed(2)} | Sentiment: ${s.sentiment} | Buy Zone: $${s.buy_zone_low.toFixed(2)}-$${s.buy_zone_high.toFixed(2)}</p><p>News feed attached in raw RSS for now.</p>`;
  if (stockChart) stockChart.destroy();
  stockChart = new Chart(document.getElementById('stockChart'), {
    type: 'line',
    data: { labels: s.chart.map(c => c.date), datasets: [{ label: `${s.symbol} Close`, data: s.chart.map(c => c.close) }] }
  });
}

loadScreener();
projectAccount();
loadStock();
