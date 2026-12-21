/* 货款审核与进货推荐 */
/* 审核与推荐 */
let auditData = [];
function drawAudit() {
    const kw = (document.getElementById('audit-search').value || '').trim().toLowerCase();
    const list = auditData.filter(a => {
        if (!kw) return true;
        return [a.ProductName, a.Pinyin, a.PinyinInitials].some(v => String(v || '').toLowerCase().includes(kw));
    });
    document.getElementById('audit-count').textContent = kw
        ? `匹配 ${list.length} / 共 ${auditData.length} 个商品`
        : `共 ${auditData.length} 个商品`;
    document.getElementById('audit-table-body').innerHTML = list.length ? list.map(a => {
        const should = (a.InitialStock || 0) + a.TotalPurchaseQty - a.TotalSaleQty + a.RefundQty + (a.AdjustQty || 0);
        const diff = a.CurrentStock - should;
        const badge = diff === 0
            ? '<span class="badge badge-stock-ok">账面一致</span>'
            : `<span class="badge badge-warn">差异 ${diff >= 0 ? '+' : ''}${diff}</span>`;
        const adj = Number(a.AdjustQty || 0);
        return `<tr>
            <td>${esc(a.ProductName)}</td>
            <td>${a.InitialStock || 0}</td>
            <td>${a.TotalPurchaseQty}</td>
            <td>¥${Number(a.TotalPurchaseCost).toFixed(2)}</td>
            <td>${a.TotalSaleQty}</td>
            <td>¥${Number(a.TotalSaleRevenue).toFixed(2)}</td>
            <td>${a.RefundQty}</td>
            <td>${adj > 0 ? '+' : ''}${adj}</td>
            <td>${a.CurrentStock}</td>
            <td>${badge}</td>
        </tr>`;
    }).join('') : '<tr><td colspan="10" class="text-center text-muted py-3">没有找到匹配的商品</td></tr>';
}

async function getAudit() {
    try {
        const [data, ops] = await Promise.all([
            req('GET', '/stats/purchase-vs-sale'),
            req('GET', '/stats/operator-stat')
        ]);
        auditData = data;
        drawAudit();
        document.getElementById('operator-table-body').innerHTML = ops.map(o => {
            const net = Number(o.SaleTotal) - Number(o.RefundTotal);
            return `<tr>
                <td>${esc(o.Username)}</td>
                <td>${o.SaleCount}</td>
                <td>¥${Number(o.SaleTotal).toFixed(2)}</td>
                <td>${o.RefundCount}</td>
                <td>¥${Number(o.RefundTotal).toFixed(2)}</td>
                <td>¥${net.toFixed(2)}</td>
            </tr>`;
        }).join('');
    } catch (e) {
        tip(e.message, 'error');
    }
}

async function getRec() {
    const data = await req('GET', '/recommend/restock');
    document.getElementById('recommend-table-body').innerHTML = data.map(r => {
        let badge;
        if (r.IsExpiringSoon) badge = `<span class="badge badge-warn">临期 ${r.DaysToExpire} 天</span>`;
        else if (r.DaysToExpire != null && r.DaysToExpire < 0) badge = '<span class="badge badge-stock-low">已过期</span>';
        else badge = `<span class="badge badge-stock-ok">${r.DaysToExpire != null ? r.DaysToExpire + ' 天' : '无保质期'}</span>`;
        const tone = r.Priority === '效期优先' ? 'badge-stock-low' : (r.Priority === '热销优先' ? 'badge-warn' : 'badge-soft-muted');
        return `<tr>
            <td>${esc(r.ProductName)}</td>
            <td>${r.CurrentStock}</td>
            <td>${r.ValidStock}</td>
            <td>${r.AvgDailySale}</td>
            <td><span class="badge ${tone}">${r.Weight} · ${esc(r.Priority)}</span>
                <div class="small text-muted">效期 ${r.ExpScore} / 热销 ${r.HotScore}</div></td>
            <td>${badge}</td>
        </tr>`;
    }).join('');
}

