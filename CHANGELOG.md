# 项目修改总结

本文档汇总本项目从初始 SQL Server 版本到当前版本的完整改造，按主题归类，便于后续维护和答辩说明。

- 总结时间：2026-12-29
- 当前提交：`4e0cf83`
- 技术栈：Flask 3.1.3 + SQLite（WAL）+ waitress 3.0.2 + Caddy/Nginx + 原生 JavaScript
- 测试状态：`24 passed`（pytest）

## 提交记录

| 提交 | 内容 |
| --- | --- |
| `21f1e82` | 数据库迁移到 SQLite，修复并发与登录安全问题 |
| `6d7f8c5` | 将演示数据库 `supermarket.db` 纳入版本管理 |
| `9e27f0b` | waitress、会话持久化、金额整数分与数据库快照 |
| `99b5a2c` | 上线安全、数据库运维、可靠性、业务功能完善 |
| `ab92061` | 报告完善并转换为 `.docx` |
| `4e0cf83` | 前后端结构重构，补充接口与数据库运维测试 |

## 1. 数据库迁移：SQL Server → SQLite

- 用 Python 标准库 `sqlite3` 替换 `pyodbc` 和 SQL Server/ODBC Driver。
- 默认数据库文件为 `supermarket.db`，可通过环境变量 `DB_PATH` 指定其他路径。
- 删除原先硬编码的 SQL Server `sa` 密码。
- 完成 T-SQL 到 SQLite 的方言替换：
  - `OUTPUT INSERTED.*` → `cur.lastrowid`
  - `TOP (?)`、`OFFSET ... FETCH NEXT` → `LIMIT ?`、`LIMIT ? OFFSET ?`
  - `ISNULL` → `IFNULL`
  - `GETDATE`、`DATEADD`、`YEAR`、`MONTH`、`CAST AS DATE` → SQLite 日期函数
  - `OUTER APPLY + TOP 1` → 相关子查询 + `LIMIT 1`
  - `IDENTITY`、`DECIMAL`、`NVARCHAR`、`BIT` → `INTEGER PRIMARY KEY AUTOINCREMENT`、整数分、`TEXT`、`INTEGER`
  - SQL Server 计算列 → SQLite 生成列
- 原 `sql/build.sql`、`sql/data.sql` 替换为：
  - `sql/schema.sql`：建表、约束、生成列、索引
  - `sql/seed.py`：Python 生成一年期演示数据
  - `sql/seed_data.py`：商品、供应商、销量权重常量
  - `sql/snapshot.py`：数据库 checkpoint 与可提交快照
- 演示数据规模：
  - 246 个商品、15 个分类
  - 78,271 笔销售单、237,423 条销售明细
  - 988 张进货单、16,120 条进货明细
  - 2,397 笔退款、1,288 笔库存调整
  - 全部商品账实勾稽差异为 0

## 2. 金额精度与并发一致性

### 金额改为整数分

- 所有金额字段由 `REAL/DECIMAL` 改为 `INTEGER`，单位统一为“分”。
- 接口层使用 `Decimal` + `ROUND_HALF_UP` 将元转换为分，查询时统一把分转换为元返回前端。
- 收银、进货、退款、货款审核、看板、趋势、进货推荐和 CSV 导出全部改为整数分运算。
- 消除了 `2872.7599999999998` 这类浮点累计误差。

### 并发控制

- 收银、退款、库存调整统一使用 `BEGIN IMMEDIATE` 事务。
- 库存扣减使用条件 UPDATE：

```sql
UPDATE Products SET Stock = Stock - ? WHERE ProductID = ? AND Stock >= ?
```

- 收银校验和扣减在同一事务内完成，影响行数不为 1 时回滚。
- 退款可退数量在原事务内重新计算，避免并发重复退款。
- 8 线程并发测试：库存为 4 时恰好 4 个请求成功、4 个失败，库存归零且无负数。

## 3. 登录安全与生产部署

- 密码由明文改为 **PBKDF2-SHA256** 哈希存储。
- 兼容旧库明文密码：首次登录成功后自动升级为哈希。
- 登录会话从进程内存迁移到 `Sessions` 表：
  - 只保存令牌的 SHA-256
  - 默认 12 小时过期（`TOKEN_TTL_HOURS`）
  - 服务重启后仍然有效
  - 修改密码后注销其它设备会话
- 登录失败限流：
  - 按“客户端 IP + 用户名”计数
  - 默认 5 次 / 300 秒
  - 超限返回 `429` 与 `Retry-After`
- 新增修改密码接口与前端弹窗。
- 演示账号改为：
  - `admin / Admin@123`
  - `cashier / Cashier@123`
- 生产服务由 Flask 开发服务器改为 **waitress**：
  - 单进程多线程
  - 默认只监听 `127.0.0.1:8000`
  - 支持 `HOST`、`PORT`、`THREADS` 配置
- 适配 Ubuntu + Caddy/Nginx：
  - `TRUST_PROXY=1` 时启用 `ProxyFix`
  - 正确获取 HTTPS 协议、真实客户端 IP 和 Host
  - 文档提供 Caddy、Nginx、systemd 配置示例
- 安全响应头：
  - CSP
  - `X-Frame-Options: DENY`
  - `X-Content-Type-Options: nosniff`
  - `Referrer-Policy`
  - `Permissions-Policy`
  - HTTPS 请求附加 HSTS
- 默认演示账号密码已哈希，但正式部署仍应修改。

## 4. 数据库运维

- `app.py`、`sql/seed.py`、`sql/snapshot.py` 共用 `supermarket.db.lock`：
  - 应用启动时持有排他锁
  - 服务运行时执行 seed/snapshot 会被拒绝
  - 防止运行中的进程继续写入被替换的旧 inode
- 使用 `PRAGMA user_version = 3` 做 schema 版本校验：
  - 旧库或半成品库启动直接报错
  - 提示运行 `python sql/seed.py` 重建
  - 避免旧 REAL 金额被误当作整数分
- `seed.py` 仅在全部数据写入成功后写入版本号，失败不会留下“看似可用”的半成品库。
- `snapshot.py` 流程：
  1. 获取文件锁
  2. `PRAGMA wal_checkpoint(TRUNCATE)`
  3. `VACUUM INTO` 生成独立快照
  4. 替换主库
  5. 恢复 WAL 模式
  6. 清理空 `-wal/-shm`
- 快照后首次启动不再改写受版本控制的数据库文件，文件哈希保持稳定。
- SQLite 使用 WAL + `busy_timeout=5000` + `wal_autocheckpoint=256`。
- 运行数据库相关文件：
  - `supermarket.db`：主数据库，随仓库提交
  - `supermarket.db-wal`：预写日志，运行时文件，已忽略
  - `supermarket.db-shm`：WAL 共享内存索引，运行时文件，已忽略
  - `supermarket.db.lock`：进程锁文件，已忽略

## 5. 可靠性与错误处理

- `sqlite3.OperationalError` 映射为 `503` + `Retry-After`，不再返回笼统 500。
- `sqlite3.IntegrityError` 映射为 `400`，提示库存或金额约束不满足。
- 销售、进货、退款列表移除无分页全表分支，强制分页：
  - 默认每页 50 条
  - 最大 100 条
  - 防止一次拉取 23 万条销售明细
- 应用启动时自动清理过期会话。
- 健康检查 `/api/health` 返回数据库连接状态与最新销售时间，便于判断演示数据是否过期。

## 6. 业务功能完善

- 新增商品编辑接口与前端入口：
  - 可修改名称、分类、进价、售价、单位
  - 库存仍不可直接改写
- 进货后同步更新 `Products.PurchasePrice` 为最新进货价。
- 移除“售价不得低于进价”的数据库约束，允许临期清仓等亏损销售。
- 新增商品时的初始库存改为生成一条「期初建账」库存调整流水：
  - `InitialStock = 0`
  - 库存变动有独立流水可追溯
  - 账实勾稽仍为 0
- 删除商品逻辑：
  - 有进货/销售/退款记录时禁止删除
  - 库存不为 0 时要求先调整为 0
  - 无业务流水、库存为 0 时允许删除，并清理剩余库存调整流水
- 保留原有业务规则：
  - 质量问题退款不回补库存，自动生成 `-N` 报损
  - 可重新上架退款回补 `+N`
  - 货款审核公式不变

## 7. 前后端结构重构

### 后端

`app.py` 从 1441 行缩减为 28 行启动入口：

```text
app.py                         启动入口（create_app + waitress）
supermarket/
├─ __init__.py                 应用工厂、安全头、统一错误处理
├─ config.py                   环境变量、schema 版本、常量
├─ db.py                       连接、查询、事务、schema、文件锁
├─ security.py                 密码/会话/权限/登录限流
├─ validators.py               参数与金额校验
├─ errors.py                   ApiError
└─ routes/
   ├─ auth.py                  登录、登出、改密
   ├─ products.py              商品、批次
   ├─ purchases.py             进货
   ├─ sales.py                 收银、账单、导出
   ├─ refunds.py               退款
   ├─ inventory.py             库存调整
   ├─ stats.py                 看板、审核、推荐、操作员统计
   └─ misc.py                  健康检查、首页
```

- `app.py` 保留 `app`、`DB_PATH`、`q_one`、`LOGIN_FAILURES` 等兼容导出。
- 8 个 Blueprint 按业务注册，接口路径和响应结构保持不变。

### 前端

`static/index.html` 从 2601 行缩减为 759 行页面结构：

```text
static/
├─ index.html
├─ css/app.css
└─ js/
   ├─ core.js                  状态、工具、登录、页面切换
   ├─ checkout.js              收银台
   ├─ dashboard.js             看板
   ├─ products.js              商品/批次/改密/库存调整
   ├─ purchase.js              进货
   ├─ sales.js                 销售账单
   ├─ refunds.js               退款
   ├─ audit.js                 审核与推荐
   └─ main.js                  小票与启动初始化
```

- 保持经典脚本按序加载，无构建、可离线演示。
- 保留原有 `onclick` 调用方式。
- 已通过 Chrome 无头加载验证看板、趋势图、库存预警和静态资源。

## 8. 测试与 CI

- 测试文件：
  - `tests/conftest.py`
  - `tests/test_api.py`
  - `tests/test_api_extra.py`
  - `tests/test_db_ops.py`
- 测试总数：**24 个**
- 覆盖内容：
  - 登录、限流、权限、改密会话失效
  - 商品新增/编辑、期初库存与审核
  - 进货价同步、亏损销售
  - 收银、退款、超量退款
  - 8 线程并发防超卖
  - 强制分页
  - 批次与效期
  - 销售导出、销售明细
  - 库存调整
  - 全量商品账实勾稽
  - 进货推荐排序
  - 退款原因目录
  - 过期会话拒绝
  - 服务运行时 seed/snapshot 被文件锁拒绝
  - 快照一致性与 WAL 恢复
  - seed 重建与密码哈希
  - 旧 schema 版本拒绝启动
- CI：`.github/workflows/tests.yml`
  - push / PR 自动执行 `python -m pytest -q`
- 测试使用临时数据库，不修改 `supermarket.db`。

## 9. 文档与报告

- `README.md` 更新：
  - SQLite 运行方式
  - 环境变量
  - Ubuntu + Caddy/Nginx + systemd 部署
  - 安全与会话说明
  - 数据库提交/快照/备份
  - 测试与 CI
  - 前后端目录结构
- 报告由 `.doc` 改为 `.docx`：
  - `软件项目实战报告-超市货物管理与销售系统.docx`
  - 更新技术栈、架构图、数据库设计、迁移映射、安全、测试、部署和不足
  - 保留业务流程图、E-R 图和三张界面截图
- 报告中的目录和模块职责已与当前重构后的代码结构同步。

## 10. 运行与验证

本地运行：

```bash
python -m pip install -r requirements.txt
python sql/seed.py        # 可选：重建当前日期演示数据，需停服
python app.py             # http://127.0.0.1:8000
```

生产部署：

```bash
HOST=127.0.0.1 PORT=8000 TRUST_PROXY=1 python app.py
```

验证命令：

```bash
python -m pytest -q
python -m compileall app.py supermarket
```

当前实测结果：

- `24 passed`
- Python 编译通过
- 所有前端 JS 通过 `node --check`
- waitress 启动后 `/api/health`、首页、登录接口正常
- 账实勾稽差异为 0
- 并发收银无超卖
- 快照 `integrity_check=ok`

## 11. 演示数据自动补齐

- 新增 `supermarket/demo.py`，由 `DEMO_AUTO_DATA=1` 控制，默认关闭。
- 启动时：空库自动调用 `sql/seed.py` 的 `populate()` 生成完整演示数据；已有数据则只补齐缺失日期。
- 运行期间：后台 daemon 线程每 5 分钟检查一次，跨天后自动补齐当天数据。
- 增量生成内容：销售单、销售明细、缺货商品的进货单、按比例退款、自动报损与少量库存调整；全部在一个 `BEGIN IMMEDIATE` 事务中完成。
- 不删除已有商品、单据、用户密码和会话；重复执行同一天不会重复生成。
- 保持账实勾稽差异为 0；已通过多日补齐、幂等性、空库全量生成测试。
- `sql/seed.py` 拆出 `populate(conn)`，主流程仍保留全量重建能力；`sql/__init__.py` 使应用可复用 seed 生成函数。
- 测试新增 `tests/test_demo_refresh.py` 3 个用例，总数达到 24 个。

## 12. 已知限制与后续方向

- 销售成本按商品当前参考进价估算，先进先出与临期分析仍是近似计算，未实现严格的批次剩余成本核算。
- 新增商品时尚未自动生成拼音全拼和首字母。
- 登录限流为单进程内存实现，与 waitress 单进程部署匹配，不适合多进程/多实例。
- 数据库文件随仓库提交，每次重建会让仓库历史增加约 17MB，长期应改为只在发布包中携带。
- 系统面向单店场景，未实现多门店、多仓库和跨店调拨。
- 前端使用经典脚本而非 ES Module，后续功能继续增多时可再迁移到模块化或构建工具。
