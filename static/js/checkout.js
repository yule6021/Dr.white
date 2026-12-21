/* 收银台商品卡片、购物车与结算 */
/* 收银台 */
function pinyinSort(list) {
    const norm = s => String(s || '').toLowerCase().replace(/^[^a-z]+/, '');
    return list.slice().sort((a, b) => {
        const pa = norm(a.Pinyin), pb = norm(b.Pinyin);
        if (pa && pb && pa !== pb) return pa < pb ? -1 : 1;
        if (pa && !pb) return -1;
        if (!pa && pb) return 1;
        const c = String(a.ProductName || '').localeCompare(String(b.ProductName || ''), 'zh-Hans-CN');
        return c !== 0 ? c : Number(a.ProductID) - Number(b.ProductID);
    });
}

async function getCashier() {
    try {
        goods = pinyinSort(await req('GET', '/products') || []);
        cart = cart.map(item => {
            const fresh = goods.find(p => String(p.ProductID) === String(item.ProductID));
            if (!fresh) return null;
            const stock = parseInt(fresh.Stock, 10) || 0;
            if (stock <= 0) return null;
            return Object.assign({}, item, {
                ProductName: fresh.ProductName, UnitPrice: parseFloat(fresh.SalePrice),
                Stock: stock, Quantity: Math.min(item.Quantity, stock), Unit: fresh.Unit || '件'
            });
        }).filter(Boolean);
        drawCats();
        drawCatalog();
        drawCart();
    } catch (e) {
        tip(e.message, 'error');
    }
}

function drawCats() {
    const box = document.getElementById('cashier-categories');
    if (!box) return;
    const cats = Array.from(new Set(goods.map(p => p.Category || '未分类')))
        .sort((a, b) => a.localeCompare(b, 'zh-Hans-CN'));
    if (cat !== '全部' && !cats.includes(cat)) cat = '全部';
    const counts = {};
    goods.forEach(p => { const c = p.Category || '未分类'; counts[c] = (counts[c] || 0) + 1; });
    const html = [`<button type="button" class="cat-chip ${cat === '全部' ? 'active' : ''}" data-cat="全部" onclick="pickCat(this.dataset.cat)">全部 ${goods.length}</button>`];
    cats.forEach(c => {
        html.push(`<button type="button" class="cat-chip ${cat === c ? 'active' : ''}" data-cat="${esc(c)}" onclick="pickCat(this.dataset.cat)">${esc(c)} ${counts[c]}</button>`);
    });
    box.innerHTML = html.join('');
}

function pickCat(c) {
    cat = c;
    drawCats();
    drawCatalog();
}

function filterGoods() {
    const kw = (document.getElementById('cashier-search').value || '').trim().toLowerCase();
    return goods.filter(p => {
        if (cat !== '全部' && (p.Category || '未分类') !== cat) return false;
        if (!kw) return true;
        return [p.ProductName, p.Category, p.Pinyin, p.PinyinInitials]
            .some(v => String(v || '').toLowerCase().includes(kw));
    });
}

function drawCatalog() {
    const grid = document.getElementById('cashier-grid');
    const empty = document.getElementById('cashier-empty');
    if (!grid) return;
    const list = filterGoods();
    document.getElementById('cashier-count').textContent = `共 ${goods.length} 个商品 · 当前显示 ${list.length} 个`;
    if (!list.length) {
        grid.innerHTML = '';
        empty.classList.remove('d-none');
        return;
    }
    empty.classList.add('d-none');
    grid.innerHTML = list.map(p => {
        const stock = parseInt(p.Stock, 10) || 0;
        const inCart = cart.find(i => String(i.ProductID) === String(p.ProductID));
        const cls = ['product-card'];
        if (stock <= 0) cls.push('is-out');
        else if (inCart) cls.push('in-cart');
        const stockCls = stock <= 0 ? 'out' : (stock <= 10 ? 'low' : '');
        const stockText = stock <= 0 ? '售罄' : `库存 ${stock} ${esc(p.Unit || '')}`;
        return `<button type="button" class="${cls.join(' ')}" ${stock <= 0 ? 'disabled' : ''} onclick="addCart(${p.ProductID})" title="${esc(p.ProductName)}">
            ${inCart && stock > 0 ? `<span class="pc-badge">${inCart.Quantity}</span>` : ''}
            <span class="pc-top"><span class="pc-cat">${esc(p.Category || '未分类')}</span></span>
            <span class="pc-name">${esc(p.ProductName)}</span>
            <span class="pc-bottom">
                <span class="pc-price">¥${Number(p.SalePrice).toFixed(2)}</span>
                <span class="pc-stock ${stockCls}">${stockText}</span>
            </span>
        </button>`;
    }).join('');
}

function addCart(pid) {
    const p = goods.find(x => Number(x.ProductID) === Number(pid));
    if (!p) { tip('商品信息已更新，请重试', 'error'); return; }
    const stock = parseInt(p.Stock, 10) || 0;
    if (stock <= 0) { tip('该商品已售罄', 'error'); return; }
    const hit = cart.find(i => String(i.ProductID) === String(pid));
    const qty = hit ? hit.Quantity + 1 : 1;
    if (qty > stock) { tip(`库存不足：${p.ProductName} 仅剩 ${stock} ${p.Unit || '件'}`, 'error'); return; }
    if (hit) {
        hit.Quantity = qty;
    } else {
        cart.push({
            ProductID: p.ProductID, ProductName: p.ProductName, UnitPrice: parseFloat(p.SalePrice),
            Quantity: 1, Stock: stock, Unit: p.Unit || '件'
        });
    }
    drawCart();
    drawCatalog();
}

function changeQty(i, step) {
    const item = cart[i];
    if (!item) return;
    const next = item.Quantity + step;
    if (next <= 0) {
        cart.splice(i, 1);
    } else {
        if (next > item.Stock) { tip(`库存不足：${item.ProductName} 仅剩 ${item.Stock} ${item.Unit || '件'}`, 'error'); return; }
        item.Quantity = next;
    }
    drawCart();
    drawCatalog();
}

function delCart(i) {
    cart.splice(i, 1);
    drawCart();
    drawCatalog();
}

function clearCart() {
    if (!cart.length) return;
    cart = [];
    drawCart();
    drawCatalog();
}

function drawCart() {
    const listEl = document.getElementById('cart-list');
    if (!listEl) return;
    let total = 0, count = 0;
    listEl.innerHTML = cart.map((item, i) => {
        const sub = item.UnitPrice * item.Quantity;
        total += sub; count += item.Quantity;
        return `<div class="cart-item">
            <div class="cart-item-top">
                <span class="cart-item-name">${esc(item.ProductName)}</span>
                <button type="button" class="cart-item-remove" title="移除该商品" onclick="delCart(${i})">×</button>
            </div>
            <div class="cart-item-bottom">
                <span class="cart-item-price">¥${item.UnitPrice.toFixed(2)} / ${esc(item.Unit || '件')}</span>
                <span class="cart-stepper">
                    <button type="button" onclick="changeQty(${i}, -1)" aria-label="减少数量">−</button>
                    <span>${item.Quantity}</span>
                    <button type="button" onclick="changeQty(${i}, 1)" aria-label="增加数量">+</button>
                </span>
                <span class="cart-item-sub">¥${sub.toFixed(2)}</span>
            </div>
        </div>`;
    }).join('');
    document.getElementById('cart-empty').classList.toggle('d-none', cart.length > 0);
    document.getElementById('cart-clear-btn').classList.toggle('d-none', cart.length === 0);
    document.getElementById('cart-count-text').textContent = cart.length
        ? `已选 ${cart.length} 种商品 · 共 ${count} 件` : '已选 0 件商品';
    document.getElementById('cart-total').textContent = total.toFixed(2);
}

async function pay() {
    if (cart.length === 0) { tip('购物车为空', 'error'); return; }
    const customers = parseInt(document.getElementById('customer-count').value, 10);
    if (!Number.isInteger(customers) || customers < 1) { tip('客流人数必须是不小于1的整数', 'error'); return; }
    const payload = {
        TotalAmount: cart.reduce((s, i) => s + i.UnitPrice * i.Quantity, 0),
        PayMethod: document.getElementById('pay-method').value,
        CustomerCount: customers,
        Items: cart.map(i => ({ ProductID: i.ProductID, Quantity: i.Quantity, UnitPrice: i.UnitPrice }))
    };
    try {
        const data = await req('POST', '/sale', payload);
        showReceipt({
            title: '收款成功 · 销售小票',
            meta: [
                ['销售单号', '#' + data.report.SaleID], ['支付方式', data.report.PayMethod],
                ['客流人数', data.report.CustomerCount + ' 人'], ['操作员', data.report.Operator],
                ['时间', data.report.SaleTime]
            ],
            items: data.report.Items, total: data.report.TotalAmount, totalLabel: '应收合计'
        });
        cart = [];
        drawCart();
        await getCashier();
        tip('收款成功，单号：' + data.report.SaleID);
    } catch (e) {
        tip(e.message, 'error');
    }
}

