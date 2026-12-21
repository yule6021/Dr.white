/* 经营看板与趋势图 */
/* 看板 */
async function getDash() {
    try {
        dash = await req('GET', '/stats/dashboard');
        drawDash();
    } catch (e) {
        tip(e.message, 'error');
    }
}

function drawDash() {
    if (!dash) return;
    const { today: t, yesterday: y, year, low_stock: lowStock, expiring } = dash;
    document.getElementById('dash-date-tag').textContent = '今日 ' + year.end_date;
    document.getElementById('today-sales').textContent = yuan(t.sales);
    delta(document.getElementById('today-sales-foot'), t.sales, y.sales, false, '昨日 ' + yuan(y.sales));
    document.getElementById('today-orders').textContent = num(t.orders);
    delta(document.getElementById('today-orders-foot'), t.orders, y.orders, false, '昨日 ' + num(y.orders) + ' 笔');
    document.getElementById('today-traffic').textContent = num(t.customers);
    delta(document.getElementById('today-traffic-foot'), t.customers, y.customers, false, '昨日 ' + num(y.customers) + ' 人');
    document.getElementById('today-refunds').textContent = yuan(t.refund_amount);
    delta(document.getElementById('today-refunds-foot'), t.refund_amount, y.refund_amount, true, '昨日 ' + yuan(y.refund_amount));
    document.getElementById('year-sales').textContent = yuan(year.sales);
    document.getElementById('year-income').textContent = yuan(year.net_income);
    document.getElementById('year-orders').textContent = num(year.orders);
    document.getElementById('year-traffic').textContent = num(year.customers);
    document.getElementById('year-refunds').textContent = num(year.refund_count);
    document.getElementById('year-refund-amount').textContent = yuan(year.refund_amount);
    document.getElementById('year-range').textContent = `${year.start_date} 至 ${year.end_date}`;
    drawTrend();

    const low = lowStock || [];
    document.getElementById('low-count-tag').textContent = `低库存 ${low.length}`;
    document.getElementById('warn-stock-body').innerHTML = low.map(p => `<tr>
        <td>${esc(p.ProductName)}</td>
        <td>${esc(p.Category || '-')}</td>
        <td>${Number(p.Stock) <= 0
            ? '<span class="badge badge-stock-low">0 · 售罄</span>'
            : `<span class="badge badge-stock-low">${p.Stock} ${esc(p.Unit || '')}</span>`}</td>
        <td>¥${Number(p.SalePrice).toFixed(2)}</td>
    </tr>`).join('');
    setEmpty('warn-stock-wrap', 'warn-stock-empty', low.length > 0);

    const ex = expiring || [];
    document.getElementById('expire-count-tag').textContent = `临期/过期 ${ex.length}`;
    document.getElementById('warn-expire-body').innerHTML = ex.map(r => {
        const d = Number(r.DaysToExpire);
        let badge;
        if (d < 0) badge = `<span class="badge badge-stock-low">已过期 ${Math.abs(d)} 天</span>`;
        else if (d === 0) badge = '<span class="badge badge-warn">今日到期</span>';
        else badge = `<span class="badge badge-warn">${d} 天后到期</span>`;
        return `<tr><td>${esc(r.ProductName)}</td><td>${r.NearestExpireDate || '-'}</td><td>${badge}</td><td>${r.CurrentStock}</td></tr>`;
    }).join('');
    setEmpty('warn-expire-wrap', 'warn-expire-empty', ex.length > 0);
}

function setRange(r) {
    range = r;
    document.querySelectorAll('#trend-range-seg .seg-btn').forEach(b => b.classList.toggle('active', b.dataset.range === r));
    drawTrend();
}

function setMetric(m) {
    metric = m;
    document.querySelectorAll('#trend-metric-seg .seg-btn').forEach(b => b.classList.toggle('active', b.dataset.metric === m));
    drawTrend();
}

function drawTrend() {
    if (!dash) return;
    const points = (dash.trends && dash.trends[range]) || [];
    const labels = points.map(p => p.label);
    const values = points.map(p => Number(p[metric] || 0));
    const isMoney = metric === 'sales';
    const names = { sales: '销售额', orders: '订单量', customers: '客流量' };
    const prefix = range === '30d' ? '近 30 天每日' : '近 12 个月每月';
    document.getElementById('trend-desc').textContent = `${prefix}${names[metric]}`;
    const green = '#2f855a';
    const axis = {
        axisLine: { lineStyle: { color: '#e6e9ed' } },
        axisTick: { show: false },
        axisLabel: { color: '#556170', fontSize: 11, hideOverlap: true }
    };
    const series = isMoney ? [{
        data: values, type: 'line', smooth: false, name: '销售额',
        symbol: 'circle', symbolSize: 5, showSymbol: range === '12m',
        lineStyle: { color: green, width: 2 },
        itemStyle: { color: green, borderColor: '#fff', borderWidth: 1.5 },
        areaStyle: { color: 'rgba(47,133,90,.08)' }
    }] : [{
        data: values, type: 'bar', name: names[metric],
        barMaxWidth: range === '30d' ? 16 : 28,
        itemStyle: { borderRadius: [3, 3, 0, 0], color: green }
    }];
    chart('trendChart', {
        grid: { left: 14, right: 22, top: 22, bottom: 6, containLabel: true },
        tooltip: {
            trigger: 'axis', backgroundColor: '#3b4654', borderWidth: 0,
            padding: [8, 12], textStyle: { color: '#f8fafc', fontSize: 12 },
            extraCssText: 'border-radius:6px;box-shadow:0 6px 16px rgba(31,41,55,.16);',
            valueFormatter: v => isMoney ? yuan(v) : (num(v) + (metric === 'orders' ? ' 笔' : ' 人'))
        },
        xAxis: Object.assign({ type: 'category', data: labels, boundaryGap: !isMoney }, axis),
        yAxis: {
            type: 'value', minInterval: isMoney ? 0 : 1,
            axisLine: { show: false }, axisTick: { show: false },
            axisLabel: {
                color: '#8a95a4', fontSize: 11,
                formatter: v => isMoney && Math.abs(v) >= 10000 ? (v / 10000).toFixed(1).replace(/\.0$/, '') + '万' : v
            },
            splitLine: { lineStyle: { color: '#f0f2f5', type: 'dashed' } }
        },
        series
    });
}

function chart(id, option) {
    if (!charts[id]) charts[id] = echarts.init(document.getElementById(id));
    charts[id].setOption(option, true);
}

window.addEventListener('resize', () => {
    Object.values(charts).forEach(c => c.resize());
});

