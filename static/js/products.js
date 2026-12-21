/* 商品管理、批次、改密与库存调整 */
/* 商品管理 */
async function getProducts() {
    goods = await req('GET', '/products');
    drawProducts();
}

function drawProducts() {
    const kw = (document.getElementById('product-search').value || '').trim().toLowerCase();
    const list = goods.filter(p => {
        if (!kw) return true;
        return [p.ProductName, p.Category, p.Pinyin, p.PinyinInitials]
            .some(v => String(v || '').toLowerCase().includes(kw));
    });
    const admin = user && user.role === '管理员';
    document.getElementById('products-table-body').innerHTML = list.map(p => {
        const badge = p.Stock <= 10
            ? `<span class="badge badge-stock-low">${p.Stock} ${esc(p.Unit)}</span>`
            : `<span class="badge badge-stock-ok">${p.Stock} ${esc(p.Unit)}</span>`;
        const ops = admin ? `<button class="btn btn-sm btn-outline-primary me-1" onclick="editProduct(${p.ProductID})">编辑</button>
            <button class="btn btn-sm btn-outline-warning me-1" onclick="openAdjust(${p.ProductID})">库存调整</button>
            <button class="btn btn-sm btn-outline-danger" onclick="delProduct(${p.ProductID})">删除</button>` : '';
        return `<tr>
            <td>${p.ProductID}</td>
            <td>${esc(p.ProductName)}</td>
            <td>${esc(p.Category || '-')}</td>
            <td>¥${Number(p.PurchasePrice).toFixed(2)}</td>
            <td>¥${Number(p.SalePrice).toFixed(2)}</td>
            <td>${badge}</td>
            <td>${esc(p.Unit)}</td>
            <td><button class="btn btn-sm btn-outline-secondary" onclick="showBatches(${p.ProductID})">查看批次</button></td>
            <td>${ops}</td>
        </tr>`;
    }).join('');
    document.getElementById('products-empty').style.display = list.length ? 'none' : '';
}

function batchBadge(b) {
    if (b.Status === 'expired') return `<span class="badge badge-soft-danger">已过期 ${Math.abs(b.DaysToExpire)} 天</span>`;
    if (b.Status === 'expiring') return `<span class="badge badge-soft-warning">${b.DaysToExpire === 0 ? '今日到期' : b.DaysToExpire + ' 天后到期'}</span>`;
    if (b.Status === 'normal') return `<span class="badge badge-soft-ok">正常 · 余 ${b.DaysToExpire} 天</span>`;
    return '<span class="badge badge-soft-muted">未设保质期</span>';
}

async function showBatches(id) {
    const p = goods.find(x => Number(x.ProductID) === Number(id)) || {};
    document.getElementById('batch-modal-title').textContent = `进货批次 · ${p.ProductName || ('商品 #' + id)}`;
    document.getElementById('batch-modal-sub').textContent = p.ProductName
        ? `${p.Category || '未分类'} · 当前库存 ${p.Stock} ${p.Unit || ''}` : '';
    document.getElementById('batch-summary').innerHTML = '';
    document.getElementById('batch-table-wrap').classList.remove('d-none');
    document.getElementById('batch-empty').classList.add('d-none');
    document.getElementById('batch-table-body').innerHTML =
        '<tr><td colspan="10" class="text-center text-muted py-3">正在加载批次信息...</td></tr>';
    bootstrap.Modal.getOrCreateInstance(document.getElementById('batchModal')).show();
    try {
        drawBatches(await req('GET', `/products/${id}/batches`));
    } catch (e) {
        document.getElementById('batch-table-body').innerHTML = '';
        setEmpty('batch-table-wrap', 'batch-empty', false);
        document.getElementById('batch-empty').textContent = '批次信息加载失败：' + e.message;
    }
}

function drawBatches(data) {
    const s = data.summary || {};
    document.getElementById('batch-summary').innerHTML = `
        <div class="batch-stat"><span>当前库存</span><strong>${num(data.product.Stock)} ${esc(data.product.Unit || '')}</strong></div>
        <div class="batch-stat"><span>进货批次</span><strong>${num(s.batch_count)} 批</strong></div>
        <div class="batch-stat"><span>累计进货数量</span><strong>${num(s.total_purchase_qty)}</strong></div>
        <div class="batch-stat"><span>累计进货金额</span><strong>${money(s.total_purchase_amount)}</strong></div>`;
    const rows = data.batches || [];
    document.getElementById('batch-table-body').innerHTML = rows.map(b => `<tr>
        <td>第 ${b.BatchNo} 批</td>
        <td>#${b.OrderID}</td>
        <td>${esc(b.Supplier || '-')}</td>
        <td>${String(b.OrderTime || '').slice(0, 16)}</td>
        <td>${num(b.Quantity)}</td>
        <td>¥${Number(b.UnitPrice).toFixed(2)}</td>
        <td>${b.ProduceDate ? String(b.ProduceDate).slice(0, 10) : '-'}</td>
        <td>${b.ShelfLifeDays != null ? b.ShelfLifeDays + ' 天' : '-'}</td>
        <td>${b.ExpireDate ? String(b.ExpireDate).slice(0, 10) : '-'}</td>
        <td>${batchBadge(b)}</td>
    </tr>`).join('');
    setEmpty('batch-table-wrap', 'batch-empty', rows.length > 0);
    if (!rows.length) document.getElementById('batch-empty').textContent = '该商品暂无进货批次记录';
}

function newProduct() {
    editingProduct = 0;
    clearErr('product-error');
    document.getElementById('product-modal-title').textContent = '新增商品';
    document.getElementById('product-name').value = '';
    document.getElementById('product-category').value = '';
    document.getElementById('product-purchase').value = '';
    document.getElementById('product-sale').value = '';
    document.getElementById('product-stock').value = 0;
    document.getElementById('product-stock').disabled = false;
    document.getElementById('product-stock-note').textContent = '初始库存将以「期初建账」调整流水记录，参与账面核对。';
    document.getElementById('product-unit').value = '件';
    getCats();
}

function editProduct(id) {
    const p = goods.find(x => x.ProductID === id);
    if (!p) { tip('商品数据已刷新，请重试', 'error'); return; }
    editingProduct = id;
    clearErr('product-error');
    document.getElementById('product-modal-title').textContent = '编辑商品';
    document.getElementById('product-name').value = p.ProductName || '';
    document.getElementById('product-category').value = p.Category || '';
    document.getElementById('product-purchase').value = Number(p.PurchasePrice).toFixed(2);
    document.getElementById('product-sale').value = Number(p.SalePrice).toFixed(2);
    document.getElementById('product-stock').value = p.Stock;
    document.getElementById('product-stock').disabled = true;
    document.getElementById('product-stock-note').textContent = '库存只能通过进货、销售、退款和库存调整变动。';
    document.getElementById('product-unit').value = p.Unit || '件';
    getCats();
    bootstrap.Modal.getOrCreateInstance(document.getElementById('productModal')).show();
}

async function getCats() {
    try {
        const cats = await req('GET', '/categories');
        document.getElementById('category-list').innerHTML = (cats || [])
            .map(c => `<option value="${esc(c)}"></option>`).join('');
    } catch (e) { /* 分类联想失败不影响主流程 */ }
}

async function saveProduct() {
    clearErr('product-error');
    const name = document.getElementById('product-name').value.trim();
    const category = document.getElementById('product-category').value.trim();
    const purchase = parseFloat(document.getElementById('product-purchase').value);
    const sale = parseFloat(document.getElementById('product-sale').value);
    const unit = document.getElementById('product-unit').value.trim() || '件';
    const stock = parseInt(document.getElementById('product-stock').value, 10);
    if (!name) return err('product-error', '商品名称不能为空');
    if (isNaN(purchase) || purchase < 0) return err('product-error', '进货单价必须为非负数字');
    if (isNaN(sale) || sale < 0) return err('product-error', '销售单价必须为非负数字');
    if (!editingProduct && (!Number.isInteger(stock) || stock < 0)) {
        return err('product-error', '库存必须为非负整数');
    }
    const payload = {
        ProductName: name, Category: category, PurchasePrice: purchase,
        SalePrice: sale, Unit: unit
    };
    if (!editingProduct) payload.Stock = stock;
    try {
        await req(editingProduct ? 'PUT' : 'POST',
            editingProduct ? '/products/' + editingProduct : '/products', payload);
        tip(editingProduct ? '商品信息已更新' : '商品新增成功');
        bootstrap.Modal.getInstance(document.getElementById('productModal')).hide();
        editingProduct = 0;
        getProducts();
    } catch (e) {
        err('product-error', e.message);
    }
}

function openPassword() {
    clearErr('pwd-error');
    document.getElementById('pwd-old').value = '';
    document.getElementById('pwd-new').value = '';
    document.getElementById('pwd-confirm').value = '';
    bootstrap.Modal.getOrCreateInstance(document.getElementById('passwordModal')).show();
}

async function savePassword() {
    clearErr('pwd-error');
    const oldPassword = document.getElementById('pwd-old').value;
    const newPassword = document.getElementById('pwd-new').value;
    const confirm = document.getElementById('pwd-confirm').value;
    if (newPassword.length < 8) return err('pwd-error', '新密码至少需要 8 个字符');
    if (newPassword !== confirm) return err('pwd-error', '两次输入的新密码不一致');
    try {
        await req('POST', '/password', { OldPassword: oldPassword, NewPassword: newPassword });
        bootstrap.Modal.getInstance(document.getElementById('passwordModal')).hide();
        tip('密码修改成功');
    } catch (e) {
        err('pwd-error', e.message);
    }
}

async function delProduct(id) {
    if (!confirm('确认删除该商品吗？已有进销存或库存调整记录的商品不允许删除。')) return;
    try {
        await req('DELETE', '/products/' + id);
        tip('商品已删除');
        getProducts();
    } catch (e) {
        tip(e.message, 'error');
    }
}

/* 库存调整 */
function openAdjust(id) {
    const p = goods.find(x => x.ProductID === id);
    if (!p) { tip('商品数据已刷新，请重试', 'error'); return; }
    clearErr('adjust-error');
    document.getElementById('adjust-product-id').value = p.ProductID;
    document.getElementById('adjust-product-name').value = `${p.ProductName}（当前库存 ${p.Stock} ${p.Unit}）`;
    document.getElementById('adjust-qty').value = '';
    document.getElementById('adjust-reason').value = '';
    document.getElementById('adjust-preview').value = String(p.Stock);
    bootstrap.Modal.getOrCreateInstance(document.getElementById('adjustModal')).show();
}

function preview() {
    const id = parseInt(document.getElementById('adjust-product-id').value, 10);
    const p = goods.find(x => x.ProductID === id);
    const qty = parseInt(document.getElementById('adjust-qty').value, 10);
    const el = document.getElementById('adjust-preview');
    if (!p) { el.value = '-'; return; }
    if (isNaN(qty)) { el.value = String(p.Stock); return; }
    const after = p.Stock + qty;
    el.value = after < 0 ? `${after}（调整后不能为负）` : String(after);
}

async function saveAdjust() {
    clearErr('adjust-error');
    const pid = parseInt(document.getElementById('adjust-product-id').value, 10);
    const qty = parseInt(document.getElementById('adjust-qty').value, 10);
    const reason = document.getElementById('adjust-reason').value.trim();
    if (!Number.isInteger(qty) || qty === 0) {
        return err('adjust-error', '调整数量必须为非零整数（盘盈填正数，报损/盘亏填负数）');
    }
    if (!reason) return err('adjust-error', '请填写调整原因');
    try {
        const data = await req('POST', '/stock-adjust', { ProductID: pid, Quantity: qty, Reason: reason });
        bootstrap.Modal.getOrCreateInstance(document.getElementById('adjustModal')).hide();
        tip(`库存调整成功：${data.report.ProductName} ${data.report.BeforeStock} → ${data.report.AfterStock}`);
        getProducts();
    } catch (e) {
        err('adjust-error', e.message);
    }
}

