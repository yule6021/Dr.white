/* 退款管理 */
/* 退款管理 */
const TONE = { '质量问题': 'badge-soft-danger', '超市差错': 'badge-soft-warning', '顾客原因': 'badge-soft-info' };

let refTimer;
function searchRef() { clearTimeout(refTimer); refTimer = setTimeout(() => getRefunds(1), 250); }

async function getRefunds(page = 1) {
    try {
        const q = (document.getElementById('refund-search').value || '').trim();
        const data = await req('GET', `/refunds?page=${page}&page_size=50${q ? '&q=' + encodeURIComponent(q) : ''}`);
        rPage = data.page;
        document.getElementById('refund-table-body').innerHTML = data.items.map(r => `<tr>
            <td>${r.RefundID}</td>
            <td>${r.SaleID}</td>
            <td>${esc(r.ProductName)}</td>
            <td>${r.Quantity}</td>
            <td>¥${Number(r.RefundAmount).toFixed(2)}</td>
            <td><span class="badge ${TONE[r.ReasonCategory] || 'badge-soft-muted'}">${esc(r.ReasonCategory || '其他')}</span></td>
            <td>${esc(r.Reason || '-')}</td>
            <td>${r.Restock
                ? '<span class="badge badge-soft-ok">可重新上架</span>'
                : '<span class="badge badge-soft-danger">不可上架 · 已报损</span>'}</td>
            <td>${esc(r.Operator || '-')}</td>
            <td>${String(r.RefundTime).slice(0, 16)}</td>
        </tr>`).join('');
        setEmpty('refund-table-wrap', 'refund-empty', data.items.length > 0);
        document.getElementById('refund-empty').textContent = q ? '没有找到匹配的退款记录' : '暂无退款记录';
        document.getElementById('refund-summary').textContent = data.total
            ? `共 ${num(data.total)} 条退款记录 · 合计退款 ${yuan(data.total_amount)}`
              + ` · 可上架 ${num(data.restock_count)} 笔 / 不可上架已报损 ${num(data.writeoff_count)} 笔`
            : (q ? '没有找到匹配的退款记录' : '暂无退款记录');
        pager('refund-pager', data.page, data.total_pages, data.total, 'goRefund');
    } catch (e) {
        tip(e.message, 'error');
    }
}
function goRefund(step) { getRefunds(rPage + step); }

async function getReasons() {
    if (!reasons) reasons = (await req('GET', '/refund-reasons')).groups || [];
    return reasons;
}

function drawReasons() {
    document.getElementById('refund-reason-tags').innerHTML = (reasons || []).map(g => `
        <div class="reason-group">
            <div class="reason-group-head">${esc(g.label)}
                <span class="reason-owner">${esc(g.owner)} · ${g.restock ? '可重新上架' : '不可上架（自动报损）'}</span>
            </div>
            <div class="reason-chips">
                ${g.tags.map(t => `<button type="button" class="reason-chip" data-tag="${esc(t.tag)}" data-restock="${g.restock ? '1' : '0'}" data-policy="${esc(g.policy)}" onclick="pickTag(this)">
                    ${esc(t.tag)}<small>${esc(t.desc || '')}</small>
                </button>`).join('')}
            </div>
        </div>`).join('') + `
        <div class="reason-group">
            <div class="reason-group-head">其他<span class="reason-owner">无对应标签时手动备注</span></div>
            <div class="reason-chips">
                <button type="button" class="reason-chip reason-custom" data-tag="" onclick="pickOther(this)">
                    其他情况<small>手动填写备注并选择是否可上架</small>
                </button>
            </div>
        </div>`;
}

function clearPick() {
    document.querySelectorAll('#refund-reason-tags .reason-chip').forEach(c => c.classList.remove('active'));
}

function policy(html) {
    const el = document.getElementById('refund-reason-policy');
    if (!html) { el.classList.add('d-none'); el.innerHTML = ''; return; }
    el.innerHTML = html;
    el.classList.remove('d-none');
}

function pickTag(btn) {
    clearPick();
    btn.classList.add('active');
    picked = { tag: btn.dataset.tag, custom: false };
    document.getElementById('refund-note-wrap').classList.add('d-none');
    document.getElementById('refund-note').value = '';
    policy(`<strong>退回处理：</strong>${esc(btn.dataset.policy)}`);
}

function pickOther(btn) {
    clearPick();
    btn.classList.add('active');
    picked = { tag: '', custom: true };
    document.getElementById('refund-note-wrap').classList.remove('d-none');
    policy('<strong>退回处理：</strong>请填写备注并勾选是否可重新上架；不勾选则直接退款并自动报损。');
    document.getElementById('refund-note').focus();
}

async function newRefund() {
    clearErr('refund-error');
    picked = { tag: '', custom: false };
    document.getElementById('refund-note').value = '';
    document.getElementById('refund-restock').checked = true;
    document.getElementById('refund-note-wrap').classList.add('d-none');
    policy('');
    document.getElementById('refund-reason-tags').innerHTML = '<div class="text-muted small">正在加载原因标签...</div>';
    document.getElementById('refund-qty').value = 1;
    document.getElementById('refund-amount').value = '¥0.00';
    try {
        await getReasons();
        drawReasons();
    } catch (e) {
        err('refund-error', e.message);
    }
    try {
        const sales = await req('GET', '/sales/orders?limit=120');
        document.getElementById('refund-sale').innerHTML = '<option value="">请选择销售单</option>' + sales.map(s =>
            `<option value="${s.SaleID}">#${s.SaleID} · ${esc(s.PayMethod)} · ¥${Number(s.TotalAmount).toFixed(2)} · ${String(s.SaleTime).slice(5, 16)}</option>`
        ).join('');
        document.getElementById('refund-product').innerHTML = '<option value="">请先选择销售单</option>';
    } catch (e) {
        err('refund-error', e.message);
    }
}

async function pickSale() {
    const sid = document.getElementById('refund-sale').value;
    const sel = document.getElementById('refund-product');
    if (!sid) {
        sel.innerHTML = '<option value="">请先选择销售单</option>';
        return;
    }
    try {
        const data = await req('GET', '/sales/' + sid + '/items');
        sel.innerHTML = '<option value="">请选择商品</option>' + data.items.map(it => {
            const left = it.Quantity - it.RefundedQty;
            return `<option value="${it.ProductID}" data-price="${it.UnitPrice}" data-remain="${left}" ${left <= 0 ? 'disabled' : ''}>${esc(it.ProductName)}（剩余可退 ${left}）</option>`;
        }).join('');
        calcRefund();
    } catch (e) {
        tip(e.message, 'error');
    }
}

function calcRefund() {
    const sel = document.getElementById('refund-product');
    const option = sel.options[sel.selectedIndex];
    const qty = parseInt(document.getElementById('refund-qty').value, 10);
    if (!option || !option.value || isNaN(qty) || qty < 1) {
        document.getElementById('refund-amount').value = '¥0.00';
        return;
    }
    const left = parseInt(option.dataset.remain, 10);
    document.getElementById('refund-amount').value = qty > left ? '超出可退数量' : money(qty * parseFloat(option.dataset.price));
}

async function saveRefund() {
    clearErr('refund-error');
    const sid = parseInt(document.getElementById('refund-sale').value, 10);
    const sel = document.getElementById('refund-product');
    const pid = sel.value;
    const qty = parseInt(document.getElementById('refund-qty').value, 10);
    const note = document.getElementById('refund-note').value.trim();
    if (!sid) return err('refund-error', '请选择原销售单');
    if (!pid) return err('refund-error', '请选择退款商品');
    if (!Number.isInteger(qty) || qty < 1) return err('refund-error', '退款数量必须为正整数');
    const left = parseInt(sel.options[sel.selectedIndex].dataset.remain, 10);
    if (qty > left) return err('refund-error', `退款数量超出可退数量，剩余可退 ${left} 件`);
    if (!picked.custom && !picked.tag) {
        return err('refund-error', '请选择退款原因标签；如无对应情况请选择“其他情况”手动备注');
    }
    if (picked.custom && !note) return err('refund-error', '请填写退款原因备注');
    const data = { SaleID: sid, ProductID: pid, Quantity: qty };
    if (picked.custom) {
        data.ReasonNote = note;
        data.Restock = document.getElementById('refund-restock').checked;
    } else {
        data.ReasonTag = picked.tag;
    }
    try {
        const rep = (await req('POST', '/refund', data)).report;
        showReceipt({
            title: '退款成功',
            meta: [
                ['原销售单号', '#' + rep.SaleID], ['商品', rep.ProductName],
                ['退款数量', rep.Quantity + ' 件'], ['原因', `${rep.ReasonCategory} · ${rep.Reason}`],
                ['退回处理', rep.Restock ? `可重新上架（库存 +${rep.StockChange}）` : '不可上架，已自动报损（库存不变）'],
                ['操作员', rep.Operator], ['时间', rep.RefundTime]
            ],
            items: [{ ProductName: rep.ProductName, UnitPrice: rep.UnitPrice, Quantity: rep.Quantity, SubTotal: rep.RefundAmount }],
            total: rep.RefundAmount, totalLabel: '退款金额'
        });
        bootstrap.Modal.getInstance(document.getElementById('refundModal')).hide();
        getRefunds(1);
        getProducts();
        tip(rep.Restock ? '退款办理成功' : '退款办理成功，退回商品已自动报损');
    } catch (e) {
        err('refund-error', e.message);
    }
}

