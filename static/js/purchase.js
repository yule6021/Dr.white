/* 进货管理 */
/* 进货管理 */
let purTimer;
function searchPur() { clearTimeout(purTimer); purTimer = setTimeout(() => getPurchase(1), 250); }
async function getPurchase(page = 1) {
    try {
        const q = (document.getElementById('purchase-search').value || '').trim();
        const data = await req('GET', `/purchase?page=${page}&page_size=50${q ? '&q=' + encodeURIComponent(q) : ''}`);
        pPage = data.page;
        document.getElementById('purchase-table-body').innerHTML = data.items.map(p => `<tr>
            <td>${p.OrderID}</td>
            <td>${esc(p.Supplier)}</td>
            <td>${esc(p.ProductName)}</td>
            <td>${p.Quantity}</td>
            <td>¥${Number(p.UnitPrice).toFixed(2)}</td>
            <td>¥${(p.Quantity * p.UnitPrice).toFixed(2)}</td>
            <td>${p.ProduceDate ? String(p.ProduceDate).slice(0, 10) : '-'}</td>
            <td>${p.ShelfLifeDays != null ? p.ShelfLifeDays + '天' : '-'}</td>
            <td>${p.ExpireDate ? String(p.ExpireDate).slice(0, 10) : '-'}</td>
            <td>${String(p.OrderTime).slice(0, 16)}</td>
        </tr>`).join('');
        setEmpty('purchase-table-wrap', 'purchase-empty', data.items.length > 0);
        document.getElementById('purchase-empty').textContent = q ? '没有找到匹配的进货记录' : '暂无进货记录';
        document.getElementById('purchase-summary').textContent = data.total
            ? `共 ${num(data.total)} 条进货明细（${num(data.order_count)} 张进货单）· 合计 ${yuan(data.total_amount)}`
            : (q ? '没有找到匹配的进货记录' : '暂无进货记录');
        pager('purchase-pager', data.page, data.total_pages, data.total, 'goPur');
    } catch (e) {
        tip(e.message, 'error');
    }
}
function goPur(step) { getPurchase(pPage + step); }

async function newPurchase() {
    clearErr('purchase-error');
    goods = await req('GET', '/products');
    document.getElementById('purchase-supplier').value = '';
    document.getElementById('purchase-operator').value = user.username;
    document.getElementById('purchase-rows').innerHTML = '';
    addRow();
    sumPur();
}

function prodOpts(selectedId) {
    return goods.map(p =>
        `<option value="${p.ProductID}" data-price="${p.PurchasePrice}" ${String(p.ProductID) === String(selectedId) ? 'selected' : ''}>${esc(p.ProductName)}（库存 ${p.Stock}）</option>`
    ).join('');
}

function addRow(row) {
    const el = document.createElement('div');
    el.className = 'row-item';
    el.innerHTML = `
        <div class="row g-2 align-items-end">
            <div class="col-md-3">
                <label class="form-label">商品</label>
                <select class="form-select pur-product" onchange="fillPrice(this)">
                    <option value="">请选择商品</option>
                    ${prodOpts(row ? row.ProductID : '')}
                </select>
            </div>
            <div class="col-md-2">
                <label class="form-label">数量</label>
                <input type="number" class="form-control pur-qty" min="1" step="1" value="${row ? row.Quantity : 1}" oninput="sumPur()">
            </div>
            <div class="col-md-2">
                <label class="form-label">进货单价</label>
                <input type="number" class="form-control pur-price" min="0" step="0.01" value="${row ? row.UnitPrice : ''}" oninput="sumPur()">
            </div>
            <div class="col-md-2">
                <label class="form-label">生产日期</label>
                <input type="date" class="form-control pur-produce" value="${row && row.ProduceDate ? row.ProduceDate : ''}">
            </div>
            <div class="col-md-2">
                <label class="form-label">保质期(天)</label>
                <input type="number" class="form-control pur-shelf" min="0" step="1" value="${row ? row.ShelfLifeDays : 0}">
            </div>
            <div class="col-md-1">
                <button class="btn btn-outline-danger btn-sm w-100" onclick="this.closest('.row-item').remove(); sumPur()">删</button>
            </div>
        </div>`;
    document.getElementById('purchase-rows').appendChild(el);
    sumPur();
}

function fillPrice(sel) {
    const option = sel.options[sel.selectedIndex];
    const price = sel.closest('.row-item').querySelector('.pur-price');
    if (option && option.dataset.price) price.value = option.dataset.price;
    sumPur();
}

function sumPur() {
    let total = 0;
    document.querySelectorAll('#purchase-rows .row-item').forEach(row => {
        const qty = parseFloat(row.querySelector('.pur-qty').value) || 0;
        const price = parseFloat(row.querySelector('.pur-price').value) || 0;
        total += qty * price;
    });
    document.getElementById('purchase-total').textContent = money(total);
}

async function savePurchase() {
    clearErr('purchase-error');
    const supplier = document.getElementById('purchase-supplier').value.trim();
    if (!supplier) return err('purchase-error', '供应商不能为空');
    const rows = [...document.querySelectorAll('#purchase-rows .row-item')];
    if (!rows.length) return err('purchase-error', '请至少添加一条进货明细');
    const items = [];
    for (let i = 0; i < rows.length; i++) {
        const row = rows[i];
        const pid = row.querySelector('.pur-product').value;
        const qty = parseInt(row.querySelector('.pur-qty').value, 10);
        const price = parseFloat(row.querySelector('.pur-price').value);
        const produce = row.querySelector('.pur-produce').value;
        const shelf = parseInt(row.querySelector('.pur-shelf').value, 10);
        if (!pid) return err('purchase-error', `第 ${i + 1} 行请选择商品`);
        if (!Number.isInteger(qty) || qty < 1) return err('purchase-error', `第 ${i + 1} 行数量必须为正整数`);
        if (isNaN(price) || price < 0) return err('purchase-error', `第 ${i + 1} 行单价必须为非负数字`);
        if (produce && produce > today()) return err('purchase-error', `第 ${i + 1} 行生产日期不能晚于今天`);
        if (!Number.isInteger(shelf) || shelf < 0) return err('purchase-error', `第 ${i + 1} 行保质期必须为非负整数`);
        items.push({ ProductID: pid, Quantity: qty, UnitPrice: price, ProduceDate: produce || null, ShelfLifeDays: shelf });
    }
    try {
        const data = await req('POST', '/purchase', { Supplier: supplier, Items: items });
        showReceipt({
            title: '进货成功 · 进货单',
            meta: [
                ['进货单号', '#' + data.report.OrderID], ['供应商', data.report.Supplier],
                ['操作员', data.report.Operator], ['时间', data.report.OrderTime]
            ],
            items: data.report.Items, total: data.report.TotalAmount, totalLabel: '进货总额'
        });
        bootstrap.Modal.getInstance(document.getElementById('purchaseModal')).hide();
        getPurchase(1);
        getProducts();
        tip('进货单创建成功');
    } catch (e) {
        err('purchase-error', e.message);
    }
}

