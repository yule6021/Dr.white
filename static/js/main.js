/* 小票弹窗与启动初始化 */
function showReceipt({ title, meta, items, total, totalLabel }) {
    document.getElementById('report-title').textContent = title;
    document.getElementById('report-meta').innerHTML = meta.map(([k, v]) =>
        `<div><span>${esc(k)}</span><span>${esc(v)}</span></div>`).join('');
    document.getElementById('report-items').innerHTML = items.map(it => `<tr>
        <td>${esc(it.ProductName)}</td>
        <td>¥${Number(it.UnitPrice).toFixed(2)}</td>
        <td>${it.Quantity}</td>
        <td>¥${Number(it.SubTotal).toFixed(2)}</td>
    </tr>`).join('');
    document.getElementById('report-total-label').textContent = totalLabel || '合计';
    document.getElementById('report-total').textContent = money(total);
    bootstrap.Modal.getOrCreateInstance(document.getElementById('reportModal')).show();
}

window.addEventListener('load', () => {
    const t = today();
    if (!document.getElementById('sale-start').value) document.getElementById('sale-start').value = t;
    if (!document.getElementById('sale-end').value) document.getElementById('sale-end').value = t;
    if (token && user) {
        showApp();
        firstPage();
    } else {
        showLogin();
    }
});
