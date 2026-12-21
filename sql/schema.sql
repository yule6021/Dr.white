-- 超市货物管理与销售系统 SQLite 建表脚本
-- 数据库文件由 app.py / seed.py 创建，本脚本只负责表结构。

CREATE TABLE IF NOT EXISTS Products (
    ProductID INTEGER PRIMARY KEY AUTOINCREMENT,
    ProductName TEXT NOT NULL,
    Category TEXT,
    PurchasePrice INTEGER NOT NULL,              -- 进货参考单价（分）
    SalePrice INTEGER NOT NULL,                  -- 销售单价（分）
    Stock INTEGER NOT NULL DEFAULT 0,            -- 当前库存
    InitialStock INTEGER NOT NULL DEFAULT 0,     -- 期初库存（建账时）
    Unit TEXT NOT NULL DEFAULT '件',
    Pinyin TEXT,                                 -- 商品名全拼（收银台拼音排序/搜索）
    PinyinInitials TEXT,                         -- 商品名拼音首字母（快捷搜索）
    CreateTime TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    CONSTRAINT CK_Products_PurchasePrice CHECK (PurchasePrice >= 0),
    CONSTRAINT CK_Products_SalePrice CHECK (SalePrice >= 0),
    CONSTRAINT CK_Products_Price CHECK (SalePrice >= PurchasePrice),
    CONSTRAINT CK_Products_Stock CHECK (Stock >= 0),
    CONSTRAINT CK_Products_InitialStock CHECK (InitialStock >= 0)
);

-- 进货单主表
CREATE TABLE IF NOT EXISTS PurchaseOrders (
    OrderID INTEGER PRIMARY KEY AUTOINCREMENT,
    Supplier TEXT NOT NULL,
    TotalAmount INTEGER NOT NULL CHECK (TotalAmount >= 0),
    Operator TEXT NOT NULL,
    OrderTime TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- 进货明细表（过期日期为 SQLite 生成列）
CREATE TABLE IF NOT EXISTS PurchaseItems (
    ItemID INTEGER PRIMARY KEY AUTOINCREMENT,
    OrderID INTEGER NOT NULL REFERENCES PurchaseOrders(OrderID),
    ProductID INTEGER NOT NULL REFERENCES Products(ProductID),
    Quantity INTEGER NOT NULL CHECK (Quantity > 0),
    UnitPrice INTEGER NOT NULL CHECK (UnitPrice >= 0),
    ProduceDate TEXT,
    ShelfLifeDays INTEGER CHECK (ShelfLifeDays IS NULL OR ShelfLifeDays >= 0),
    ExpireDate TEXT GENERATED ALWAYS AS (
        date(ProduceDate, '+' || ShelfLifeDays || ' days')
    ) VIRTUAL
);

-- 销售单主表
CREATE TABLE IF NOT EXISTS SalesOrders (
    SaleID INTEGER PRIMARY KEY AUTOINCREMENT,
    TotalAmount INTEGER NOT NULL CHECK (TotalAmount >= 0),
    PayMethod TEXT NOT NULL DEFAULT '现金',
    CustomerCount INTEGER NOT NULL DEFAULT 1 CHECK (CustomerCount >= 1),
    SaleTime TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    Operator TEXT NOT NULL
);

-- 销售明细表
CREATE TABLE IF NOT EXISTS SaleItems (
    ItemID INTEGER PRIMARY KEY AUTOINCREMENT,
    SaleID INTEGER NOT NULL REFERENCES SalesOrders(SaleID),
    ProductID INTEGER NOT NULL REFERENCES Products(ProductID),
    Quantity INTEGER NOT NULL CHECK (Quantity > 0),
    UnitPrice INTEGER NOT NULL CHECK (UnitPrice >= 0),
    SubTotal INTEGER NOT NULL CHECK (SubTotal >= 0)
);

-- 退款表
CREATE TABLE IF NOT EXISTS Refunds (
    RefundID INTEGER PRIMARY KEY AUTOINCREMENT,
    SaleID INTEGER NOT NULL REFERENCES SalesOrders(SaleID),
    ProductID INTEGER NOT NULL REFERENCES Products(ProductID),
    Quantity INTEGER NOT NULL CHECK (Quantity > 0),
    RefundAmount INTEGER NOT NULL CHECK (RefundAmount >= 0),
    Reason TEXT NOT NULL,                        -- 预设标签，或无标签时的手动备注
    ReasonCategory TEXT NOT NULL DEFAULT '其他', -- 质量问题 / 超市差错 / 顾客原因 / 其他
    Restock INTEGER NOT NULL DEFAULT 1 CHECK (Restock IN (0, 1)),
    RefundTime TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    Operator TEXT NOT NULL
);

-- 库存调整表（盘点盈亏 / 报损，正数盘盈、负数盘亏）
CREATE TABLE IF NOT EXISTS StockAdjustments (
    AdjustID INTEGER PRIMARY KEY AUTOINCREMENT,
    ProductID INTEGER NOT NULL REFERENCES Products(ProductID),
    Quantity INTEGER NOT NULL CHECK (Quantity <> 0),
    Reason TEXT NOT NULL,
    Operator TEXT NOT NULL,
    AdjustTime TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- 用户表（Password 保存 werkzeug 生成的密码哈希）
CREATE TABLE IF NOT EXISTS Users (
    UserID INTEGER PRIMARY KEY AUTOINCREMENT,
    Username TEXT NOT NULL UNIQUE,
    Password TEXT NOT NULL,
    Role TEXT NOT NULL DEFAULT '收银员'
);

-- 登录会话表（只保存令牌的 SHA-256，服务重启或多进程部署后仍然有效）
CREATE TABLE IF NOT EXISTS Sessions (
    TokenHash TEXT PRIMARY KEY,
    Username TEXT NOT NULL,
    Role TEXT NOT NULL,
    ExpiresAt TEXT NOT NULL
);

-- 常用查询索引
CREATE INDEX IF NOT EXISTS IX_Products_Category ON Products(Category);
CREATE INDEX IF NOT EXISTS IX_Products_Pinyin ON Products(Pinyin);
CREATE INDEX IF NOT EXISTS IX_PurchaseItems_OrderID ON PurchaseItems(OrderID);
CREATE INDEX IF NOT EXISTS IX_PurchaseItems_ProductID ON PurchaseItems(ProductID);
CREATE INDEX IF NOT EXISTS IX_SalesOrders_SaleTime ON SalesOrders(SaleTime);
CREATE INDEX IF NOT EXISTS IX_SaleItems_SaleID ON SaleItems(SaleID);
CREATE INDEX IF NOT EXISTS IX_SaleItems_ProductID ON SaleItems(ProductID);
CREATE INDEX IF NOT EXISTS IX_Refunds_SaleID_ProductID ON Refunds(SaleID, ProductID);
CREATE INDEX IF NOT EXISTS IX_Refunds_ProductID ON Refunds(ProductID);
CREATE INDEX IF NOT EXISTS IX_Refunds_RefundTime ON Refunds(RefundTime);
CREATE INDEX IF NOT EXISTS IX_StockAdjustments_ProductID ON StockAdjustments(ProductID);
CREATE INDEX IF NOT EXISTS IX_StockAdjustments_AdjustTime ON StockAdjustments(AdjustTime);
CREATE INDEX IF NOT EXISTS IX_Sessions_ExpiresAt ON Sessions(ExpiresAt);
