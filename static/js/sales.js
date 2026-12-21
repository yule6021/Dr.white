/* 销售账单与导出 */
/* 销售账单 */
function setSaleDates() {
    const s = document.getElementById('sale-start'), e = document.getElementById('sale-end');
    if (!s.value && !e.value) {
        const t = today();
        s.value = t; e.value = t;
    }
}

async function getSales(page = 1) {
    setSaleDates();
    const start = document.getElementById('sale-start').value;
    const end = document.getElementById('sale-end').value;
    if (start && end && start > end) { tip('开始日期不能晚于结束日期', 'error'); return; }
    try {
        const qs = new URLSearchParams({ start, end, page: String(page), page_size: '50' });
        const data = await req('GET', '/sales?' + qs.toString());
        sPage = data.page;
        document.getElementById('sales-table-body').innerHTML = data.items.map(s => `<tr>
            <td>${s.SaleID}</td>
            <td>${esc(s.ProductName)}</td>
            <td>${s.Quantity}</td>
            <td>¥${Number(s.UnitPrice).toFixed(2)}</td>
            <td>¥${Number(s.SubTotal).toFixed(2)}</td>
            <td>${esc(s.PayMethod)}</td>
            <td>${s.CustomerCount}</td>
            <td>${String(s.SaleTime).slice(0, 16)}</td>
        </tr>`).join('');
        setEmpty('sales-table-wrap', 'sales-empty', data.items.length > 0);
        document.getElementById('sales-summary').textContent = data.total
            ? `共 ${num(data.total)} 条销售明细（${num(data.order_count)} 笔订单）· 合计 ${yuan(data.total_amount)}`
            : '当前日期范围内暂无销售记录';
        pager('sales-pager', data.page, data.total_pages, data.total, 'goSales');
    } catch (e) {
        tip(e.message, 'error');
    }
}
function goSales(step) { getSales(sPage + step); }

function resetSale() {
    const t = today();
    document.getElementById('sale-start').value = t;
    document.getElementById('sale-end').value = t;
    getSales(1);
}

async function exportCsv() {
    setSaleDates();
    const start = document.getElementById('sale-start').value;
    const end = document.getElementById('sale-end').value;
    if (start && end && start > end) { tip('开始日期不能晚于结束日期', 'error'); return; }
    try {
        const rows = await req('GET', `/export/preview-sales?start=${encodeURIComponent(start)}&end=${encodeURIComponent(end)}`);
        if (!rows.length) { tip('当前筛选条件下没有可导出的销售记录', 'error'); return; }
        const head = ['销售单号', '商品', '数量', '单价', '小计', '支付方式', '客流人数', '订单总额', '操作员', '销售时间'];
        const cell = v => {
            const s = v == null ? '' : String(v);
            return /[",\r\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
        };
        const lines = [head.join(',')].concat(rows.map(r => [
            r.SaleID, r.ProductName, r.Quantity,
            Number(r.UnitPrice).toFixed(2), Number(r.SubTotal).toFixed(2),
            r.PayMethod, r.CustomerCount, Number(r.TotalAmount).toFixed(2),
            r.Operator, String(r.SaleTime).slice(0, 19)
        ].map(cell).join(',')));
        const blob = new Blob(['\uFEFF' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8;' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `销售明细_${start || '开始'}_${end || '至今'}.csv`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
        tip(`已导出 ${num(rows.length)} 条销售明细`);
    } catch (e) {
        tip(e.message, 'error');
    }
}

