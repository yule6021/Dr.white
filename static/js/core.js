/* 常量、状态、通用工具、登录与页面切换 */
const API = (/^https?:/.test(location.origin) ? location.origin : 'http://localhost:8000') + '/api';
const ADMIN = ['purchase', 'refund', 'audit', 'recommend'];
let token = sessionStorage.getItem('token') || '';
let user = JSON.parse(sessionStorage.getItem('user') || 'null');
let goods = [], cart = [], charts = {}, dash = null;
let range = '30d', metric = 'sales', cat = '全部';
let reasons = null, picked = { tag: '', custom: false };
let sPage = 1, pPage = 1, rPage = 1, editingProduct = 0;

function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({
        '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
    }[c]));
}
const money = n => '¥' + Number(n || 0).toFixed(2);
const yuan = n => '¥' + Number(n || 0).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const num = n => Number(n || 0).toLocaleString('zh-CN');

function setEmpty(wrapId, emptyId, has) {
    const wrap = document.getElementById(wrapId);
    const empty = document.getElementById(emptyId);
    if (wrap) wrap.classList.toggle('d-none', !has);
    if (empty) empty.classList.toggle('d-none', has);
}

function pager(id, page, pages, total, fn) {
    const el = document.getElementById(id);
    if (!el) return;
    if (!total) { el.innerHTML = ''; return; }
    el.innerHTML = `<span class="pager-info">第 ${page} / ${pages} 页 · 共 ${num(total)} 条</span>
        <div class="pager-btns">
            <button type="button" class="btn btn-sm btn-outline-secondary" ${page <= 1 ? 'disabled' : ''} onclick="${fn}(-1)">上一页</button>
            <button type="button" class="btn btn-sm btn-outline-secondary" ${page >= pages ? 'disabled' : ''} onclick="${fn}(1)">下一页</button>
        </div>`;
}

function delta(el, cur, prev, invert, note) {
    if (!el) return;
    cur = Number(cur || 0); prev = Number(prev || 0);
    let html;
    if (prev === 0) {
        html = `<span class="delta delta-flat">${cur === 0 ? '与昨日持平' : '昨日为 0'}</span>`;
    } else {
        const pct = (cur - prev) / prev * 100;
        if (Math.abs(pct) < 0.05) {
            html = '<span class="delta delta-flat">与昨日持平</span>';
        } else {
            const up = pct > 0;
            const good = invert ? !up : up;
            html = `<span class="delta ${good ? 'delta-up' : 'delta-down'}">${up ? '↑' : '↓'} ${Math.abs(pct).toFixed(1)}%</span><span>较昨日</span>`;
        }
    }
    el.innerHTML = html + `<span>· ${esc(note)}</span>`;
}

function today() {
    const d = new Date(), pad = n => String(n).padStart(2, '0');
    return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate());
}
function err(id, msg) {
    const box = document.getElementById(id);
    box.textContent = msg;
    box.classList.remove('d-none');
}
function clearErr(id) {
    document.getElementById(id).classList.add('d-none');
}
function tip(msg, type = 'success') {
    const item = document.createElement('div');
    item.className = 'toast-item toast-' + type;
    item.textContent = msg;
    document.getElementById('toast-container').appendChild(item);
    setTimeout(() => item.remove(), 3000);
}

async function req(method, path, data) {
    const headers = { 'Content-Type': 'application/json' };
    if (token) headers.Authorization = 'Bearer ' + token;
    const opt = { method, headers };
    if (data !== undefined) opt.body = JSON.stringify(data);
    let res;
    try {
        res = await fetch(API + path, opt);
    } catch (e) {
        throw new Error('无法连接服务器，请确认后端服务已启动');
    }
    let out;
    try { out = await res.json(); } catch (e) { out = { status: 'error', message: '服务器响应解析失败' }; }
    if (res.status === 401) { expire(); throw new Error(out.message || '登录已过期'); }
    if (!res.ok || out.status === 'error') throw new Error(out.message || '请求失败');
    return out;
}

/* 登录 */
async function login(event) {
    event.preventDefault();
    clearErr('login-error');
    const username = document.getElementById('login-username').value.trim();
    const password = document.getElementById('login-password').value;
    if (!username || !password) { err('login-error', '请输入用户名和密码'); return false; }
    const btn = document.getElementById('login-btn');
    btn.disabled = true;
    try {
        const data = await req('POST', '/login', { Username: username, Password: password });
        token = data.token;
        user = { username: data.username, role: data.role };
        sessionStorage.setItem('token', token);
        sessionStorage.setItem('user', JSON.stringify(user));
        showApp();
        firstPage();
        tip('欢迎回来，' + user.username);
    } catch (e) {
        err('login-error', e.message);
    } finally {
        btn.disabled = false;
    }
    return false;
}

function expire() {
    token = ''; user = null;
    sessionStorage.clear();
    showLogin();
}

async function logout() {
    try { await req('POST', '/logout'); } catch (e) { /* 忽略 */ }
    expire();
    tip('已退出登录', 'info');
}

function showLogin() {
    document.getElementById('login-overlay').classList.remove('d-none');
    document.getElementById('app-shell').classList.add('d-none');
}

function showApp() {
    document.getElementById('login-overlay').classList.add('d-none');
    document.getElementById('app-shell').classList.remove('d-none');
    document.getElementById('sidebar-username').textContent = user.username;
    document.getElementById('sidebar-role').textContent = user.role;
    const admin = user.role === '管理员';
    document.querySelectorAll('[data-admin]').forEach(el => { el.style.display = admin ? '' : 'none'; });
}

/* 页面切换 */
function firstPage() {
    go('dashboard', document.querySelector('.sidebar .nav-link[data-page="dashboard"]'));
}

function go(page, el) {
    if (ADMIN.includes(page) && !(user && user.role === '管理员')) {
        tip('该功能仅管理员可用', 'error');
        page = 'dashboard';
        el = document.querySelector('.sidebar .nav-link[data-page="dashboard"]');
    }
    document.querySelectorAll('.page').forEach(p => p.classList.add('d-none'));
    document.getElementById('page-' + page).classList.remove('d-none');
    document.querySelectorAll('.sidebar .nav-link').forEach(l => l.classList.remove('active'));
    if (el) el.classList.add('active');
    const loaders = {
        dashboard: getDash, cashier: getCashier, products: getProducts,
        purchase: getPurchase, sales: getSales, refund: getRefunds,
        audit: getAudit, recommend: getRec
    };
    if (loaders[page]) loaders[page]();
}

