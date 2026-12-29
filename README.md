# 超市货物管理与销售系统

基于 Flask 与 SQLite 的超市进销存系统。前端为单页应用，包含商品管理、进货管理、收银台、销售账单、退款管理、库存调整、货款审核、进货推荐和数据看板。

SQLite 数据库文件由 Python 内置驱动直接访问，不需要安装 SQL Server 或 ODBC 驱动。单机部署一个服务进程，多台收银机通过浏览器访问同一个服务即可。

## 环境

- Python 3.10+
- 无数据库服务依赖（Python 内置 `sqlite3`）

## 本地运行

1. 安装依赖：

```bash
python -m pip install -r requirements.txt
```

2. 启动服务（仓库自带演示数据库，可直接启动）：

```bash
python app.py
```

浏览器访问 http://127.0.0.1:8000

如果需要当前日期的演示流水（仓库中的数据库是固定日期的快照，隔天看板「今日」会为空），先停止服务并重建数据库：

```bash
python sql/seed.py
```

演示账号（密码以哈希形式保存）：

- 管理员：`admin / Admin@123`
- 收银员：`cashier / Cashier@123`

登录后可在侧边栏「修改密码」。重建数据时可用环境变量覆盖密码：`ADMIN_PASSWORD`、`CASHIER_PASSWORD`。

## 演示数据自动补齐

默认关闭；演示环境可用以下方式启用：

```bash
DEMO_AUTO_DATA=1 python app.py
```

启用后：

- 数据库为空时，启动阶段自动生成完整的一年期演示数据。
- 数据库已有数据但最新销售日期早于今天时，启动时只补齐缺失日期的销售、进货、退款和库存调整，不删除已有商品、单据和密码。
- 服务运行期间后台线程每 5 分钟检查一次，跨天后自动补齐当天数据。
- 增量生成在事务内完成，保持库存非负且账实勾稽差异为 0；重复执行不会重复生成同一天数据。
- 生产环境不要开启；自动补齐会让受版本控制的 `supermarket.db` 产生变更，提交前仍需停服执行 `python sql/snapshot.py`。

## 环境变量

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `DB_PATH` | `./supermarket.db` | 数据库文件路径 |
| `HOST` | `127.0.0.1` | 监听地址；反向代理同机部署保持默认即可 |
| `PORT` | `8000` | 监听端口 |
| `THREADS` | `8` | waitress 工作线程数 |
| `TRUST_PROXY` | `0` | 位于 Caddy/Nginx 后设为 `1`，启用 X-Forwarded-* |
| `TOKEN_TTL_HOURS` | `12` | 登录令牌有效期 |
| `DEMO_AUTO_DATA` | `0` | 设为 `1` 时启用演示数据自动补齐（启动时及每天） |
| `LOGIN_MAX_FAILURES` | `5` | 同一 IP + 用户名窗口内允许的失败次数 |
| `LOGIN_WINDOW_SECONDS` | `300` | 登录失败计数窗口 |

`/api/health` 返回数据库连接状态和最新销售时间，可用于检查数据库是否为空或过期。

## 生产部署（Ubuntu + Caddy/Nginx）

服务使用 waitress 单进程多线程运行。固定使用一个进程，不要用多进程方式启动多个 app 实例；SQLite 写操作会串行化，多进程只会增加锁竞争。

### 1. 启动应用

```bash
export HOST=127.0.0.1
export PORT=8000
export TRUST_PROXY=1
python app.py
```

建议用 systemd 托管：

```ini
[Unit]
Description=Dr.white supermarket
After=network.target

[Service]
WorkingDirectory=/opt/drwhite
Environment=HOST=127.0.0.1
Environment=PORT=8000
Environment=TRUST_PROXY=1
ExecStart=/opt/drwhite/.venv/bin/python app.py
Restart=always
User=www-data

[Install]
WantedBy=multi-user.target
```

### 2. 反向代理与 HTTPS

Caddy（自动申请证书）：

```caddyfile
cashier.example.com {
    encode zstd gzip
    reverse_proxy 127.0.0.1:8000
}
```

Nginx：

```nginx
server {
    listen 443 ssl http2;
    server_name cashier.example.com;

    ssl_certificate     /etc/letsencrypt/live/cashier.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/cashier.example.com/privkey.pem;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

- 应用只监听 `127.0.0.1`，由 Caddy/Nginx 终止 TLS；不要直接把 8000 端口暴露到公网。
- 设置 `TRUST_PROXY=1` 后，应用能获取真实协议和客户端 IP，从而正确返回 HSTS 并执行登录限流。
- 应用已设置 CSP、`X-Frame-Options: DENY`、`X-Content-Type-Options: nosniff`、`Referrer-Policy` 等安全头；HTTPS 请求会附加 HSTS。
- 登录失败达到阈值返回 429 与 `Retry-After`；登录会话保存在 `Sessions` 表，修改密码会让其它设备上的会话失效。

### 3. 其他注意事项

- 不要把 `supermarket.db` 放在 SMB/NFS 网络共享盘或 iCloud/Dropbox 等同步目录中，也不要让多台机器各自启动服务直接读写同一个数据库文件；需要多机部署时请改用 PostgreSQL/SQL Server。
- 演示账号要在上线前修改，不要继续使用默认密码。

## 数据库与提交

- 金额在数据库中统一以整数「分」存储，接口返回时转换为元，避免浮点累计误差。
- 数据库使用 `PRAGMA user_version` 记录 schema 版本；版本不匹配时启动会直接报错，要求先用 `python sql/seed.py` 重建，避免旧库被当成新结构使用。
- 应用启动时持有 `supermarket.db.lock` 文件锁；`seed.py` 和 `snapshot.py` 也会尝试获取同一把锁，服务运行时会被拒绝执行。
- 登录会话保存在 `Sessions` 表，只存储令牌的 SHA-256；服务重启后仍然有效。过期会话会在启动和登录时清理。
- WAL 模式下最新事务可能还在 `-wal` 文件中。**提交数据库前先停止服务**，再执行：

```bash
python sql/snapshot.py
git add supermarket.db
```

  脚本会先获取数据库锁，checkpoint + `VACUUM INTO` 生成独立快照，替换主库并恢复 WAL 模式，避免首次启动就改写受版本控制的文件。
- 备份同理：停服后复制 `supermarket.db`，或执行 `sqlite3 supermarket.db "VACUUM INTO 'backup.db'"`。
- `sql/seed.py` 会删除并重建 `supermarket.db`；重建后该文件在 git 中会显示为已修改，这是预期行为。

## 测试

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

测试会把仓库中的数据库复制到临时目录，不会修改 `supermarket.db`。GitHub Actions 在每次 push / PR 时运行同一套测试。

## 功能说明

- 商品管理：新增、编辑、删除商品，按名称、分类、拼音全拼和首字母搜索；可查看单个商品的进货批次。初始库存通过「期初建账」调整流水记录。
- 进货管理：一张进货单可录入多个商品，登记生产日期与保质期，支持按商品、供应商、单号搜索；进货后同步更新商品参考进价。
- 收银台：商品按拼音排序并以卡片展示，支持搜索、分类筛选、购物车和结算，金额与库存由后端校验。
- 销售账单：按日期分页查询销售明细，可导出 CSV。
- 退款管理：按原销售单退款，原因从预设标签选择或手动备注；质量问题类直接退款并自动报损，其余情况可选择是否重新上架。
- 库存调整：记录盘盈、报损等调整流水。
- 货款审核：按「期初 + 进货 − 销售 + 退款 + 调整 = 当前库存」核对每个商品，并统计各操作员的销售与退款。
- 进货推荐：按先进先出扣除已过期库存，以近 7 天日均销量的 15 天量作为安全库存，综合权重 = 效期权重 × 60% + 热销权重 × 40%。
- 数据看板：今日经营指标（含昨日环比）、近一年累计、近 30 天与近 12 个月趋势，以及低库存和临期/过期预警。
- 账号安全：登录限流、密码哈希、在线修改密码、会话持久化与旧会话失效。

## 目录

```
Dr.white/
├─ app.py                 启动入口（create_app + waitress）
├─ supermarket/           后端应用包
│  ├─ __init__.py         create_app、安全头、统一错误处理
│  ├─ config.py           环境变量与常量
│  ├─ db.py               SQLite 连接、查询、事务、schema 与文件锁
│  ├─ security.py         密码/会话/权限装饰器/登录限流
│  ├─ validators.py       请求参数与金额校验
│  └─ routes/             按业务拆分的 Blueprint
│     ├─ auth.py          登录、登出、改密
│     ├─ products.py      商品、批次
│     ├─ purchases.py     进货
│     ├─ sales.py         收银、账单、导出
│     ├─ refunds.py       退款
│     ├─ inventory.py     库存调整
│     ├─ stats.py         看板、审核、推荐、操作员统计
│     └─ misc.py          健康检查与首页
├─ supermarket.db         SQLite 数据库（seed.py 生成，随仓库提交）
├─ static/
│  ├─ index.html          页面结构
│  ├─ css/app.css         页面样式
│  ├─ js/core.js          状态、通用工具、登录与页面切换
│  ├─ js/checkout.js      收银台
│  ├─ js/dashboard.js     看板
│  ├─ js/products.js      商品/批次/密码/库存调整
│  ├─ js/purchase.js      进货
│  ├─ js/sales.js         销售账单
│  ├─ js/refunds.js       退款
│  ├─ js/audit.js         审核与推荐
│  ├─ js/main.js          小票与启动初始化
│  └─ *.min.js / *.min.css Bootstrap、ECharts 本地文件
├─ sql/
│  ├─ schema.sql          SQLite 建表脚本
│  ├─ seed.py             重建数据库并生成一年演示流水
│  ├─ seed_data.py        演示商品/供应商常量
│  └─ snapshot.py         生成可提交的数据库快照
├─ tests/                 pytest 接口与数据库运维测试
├─ .github/workflows/     CI
├─ requirements.txt
├─ requirements-dev.txt
└─ README.md
```

后端按“入口 → 应用工厂 → Blueprint → 共享基础设施”分层：`app.py` 只负责启动，`supermarket/__init__.py` 创建 Flask 应用并注册蓝图，路由按业务拆分，数据库、鉴权、校验集中在独立模块。前端按页面功能拆成多个经典脚本，保持无构建、离线可用的同时降低单文件体积。

## 说明

- 库存只能通过进货、销售、退款和库存调整变动；新增商品时的初始库存会生成一条「期初建账」调整流水。
- 演示账号密码为哈希存储；正式环境请修改密码。令牌默认 12 小时过期。
- 销售成本按商品当前参考进价估算；先进先出与临期分析是近似计算，尚未实现严格的批次剩余成本核算。
- 数据库文件随仓库提交，每次重建都会让仓库历史增加约 17MB；长期运行建议改为只在发布包中携带数据库。
