-- 建库建表脚本（SQL Server），会重建 SupermarketDB

IF DB_ID(N'SupermarketDB') IS NOT NULL
BEGIN
    ALTER DATABASE SupermarketDB SET SINGLE_USER WITH ROLLBACK IMMEDIATE;
    DROP DATABASE SupermarketDB;
END
GO

-- 使用实例默认数据目录，避免因 D:\SQLData 目录不存在导致建库失败
CREATE DATABASE SupermarketDB;
GO

USE SupermarketDB;
GO

-- 1. 商品表
CREATE TABLE Products (
    ProductID INT PRIMARY KEY IDENTITY(1,1),
    ProductName NVARCHAR(50) NOT NULL,
    Category NVARCHAR(30) NULL,
    PurchasePrice DECIMAL(10,2) NOT NULL,        -- 进货参考单价
    SalePrice DECIMAL(10,2) NOT NULL,            -- 销售单价
    Stock INT NOT NULL CONSTRAINT DF_Products_Stock DEFAULT 0,               -- 当前库存
    InitialStock INT NOT NULL CONSTRAINT DF_Products_InitialStock DEFAULT 0, -- 期初库存（建账时）
    Unit NVARCHAR(10) NOT NULL CONSTRAINT DF_Products_Unit DEFAULT N'件',
    Pinyin NVARCHAR(60) NULL,                                                -- 商品名全拼（收银台拼音排序/搜索）
    PinyinInitials NVARCHAR(20) NULL,                                        -- 商品名拼音首字母（快捷搜索）
    CreateTime DATETIME NOT NULL CONSTRAINT DF_Products_CreateTime DEFAULT GETDATE(),
    CONSTRAINT CK_Products_PurchasePrice CHECK (PurchasePrice >= 0),
    CONSTRAINT CK_Products_SalePrice CHECK (SalePrice >= 0),
    CONSTRAINT CK_Products_Price CHECK (SalePrice >= PurchasePrice),
    CONSTRAINT CK_Products_Stock CHECK (Stock >= 0),
    CONSTRAINT CK_Products_InitialStock CHECK (InitialStock >= 0)
);

-- 2. 进货单主表
CREATE TABLE PurchaseOrders (
    OrderID INT PRIMARY KEY IDENTITY(1,1),
    Supplier NVARCHAR(50) NOT NULL,
    TotalAmount DECIMAL(12,2) NOT NULL,
    Operator NVARCHAR(20) NOT NULL,
    OrderTime DATETIME NOT NULL CONSTRAINT DF_PurchaseOrders_OrderTime DEFAULT GETDATE(),
    CONSTRAINT CK_PurchaseOrders_TotalAmount CHECK (TotalAmount >= 0)
);

-- 3. 进货明细表（含生产日期、保质期，过期日期为计算列）
CREATE TABLE PurchaseItems (
    ItemID INT PRIMARY KEY IDENTITY(1,1),
    OrderID INT NOT NULL CONSTRAINT FK_PurchaseItems_Order FOREIGN KEY REFERENCES PurchaseOrders(OrderID),
    ProductID INT NOT NULL CONSTRAINT FK_PurchaseItems_Product FOREIGN KEY REFERENCES Products(ProductID),
    Quantity INT NOT NULL,
    UnitPrice DECIMAL(10,2) NOT NULL,
    ProduceDate DATE NULL,
    ShelfLifeDays INT NULL,
    ExpireDate AS (DATEADD(DAY, ShelfLifeDays, ProduceDate)),
    CONSTRAINT CK_PurchaseItems_Quantity CHECK (Quantity > 0),
    CONSTRAINT CK_PurchaseItems_UnitPrice CHECK (UnitPrice >= 0),
    CONSTRAINT CK_PurchaseItems_ShelfLife CHECK (ShelfLifeDays IS NULL OR ShelfLifeDays >= 0)
);

-- 4. 销售单主表
CREATE TABLE SalesOrders (
    SaleID INT PRIMARY KEY IDENTITY(1,1),
    TotalAmount DECIMAL(12,2) NOT NULL,
    PayMethod NVARCHAR(20) NOT NULL CONSTRAINT DF_SalesOrders_PayMethod DEFAULT N'现金',
    CustomerCount INT NOT NULL CONSTRAINT DF_SalesOrders_CustomerCount DEFAULT 1,
    SaleTime DATETIME NOT NULL CONSTRAINT DF_SalesOrders_SaleTime DEFAULT GETDATE(),
    Operator NVARCHAR(20) NOT NULL,
    CONSTRAINT CK_SalesOrders_TotalAmount CHECK (TotalAmount >= 0),
    CONSTRAINT CK_SalesOrders_CustomerCount CHECK (CustomerCount >= 1)
);

-- 5. 销售明细表
CREATE TABLE SaleItems (
    ItemID INT PRIMARY KEY IDENTITY(1,1),
    SaleID INT NOT NULL CONSTRAINT FK_SaleItems_Sale FOREIGN KEY REFERENCES SalesOrders(SaleID),
    ProductID INT NOT NULL CONSTRAINT FK_SaleItems_Product FOREIGN KEY REFERENCES Products(ProductID),
    Quantity INT NOT NULL,
    UnitPrice DECIMAL(10,2) NOT NULL,
    SubTotal DECIMAL(12,2) NOT NULL,
    CONSTRAINT CK_SaleItems_Quantity CHECK (Quantity > 0),
    CONSTRAINT CK_SaleItems_UnitPrice CHECK (UnitPrice >= 0),
    CONSTRAINT CK_SaleItems_SubTotal CHECK (SubTotal >= 0)
);

-- 6. 退款表
CREATE TABLE Refunds (
    RefundID INT PRIMARY KEY IDENTITY(1,1),
    SaleID INT NOT NULL CONSTRAINT FK_Refunds_Sale FOREIGN KEY REFERENCES SalesOrders(SaleID),
    ProductID INT NOT NULL CONSTRAINT FK_Refunds_Product FOREIGN KEY REFERENCES Products(ProductID),
    Quantity INT NOT NULL,
    RefundAmount DECIMAL(12,2) NOT NULL,
    Reason NVARCHAR(100) NOT NULL,                                   -- 退款原因：预设标签，或无对应标签时的手动备注
    ReasonCategory NVARCHAR(20) NOT NULL CONSTRAINT DF_Refunds_ReasonCategory DEFAULT N'其他', -- 原因分类：质量问题 / 超市差错 / 顾客原因 / 其他
    Restock BIT NOT NULL CONSTRAINT DF_Refunds_Restock DEFAULT 1,    -- 退回商品是否可重新上架（0 表示不可上架，已自动报损）
    RefundTime DATETIME NOT NULL CONSTRAINT DF_Refunds_RefundTime DEFAULT GETDATE(),
    Operator NVARCHAR(20) NOT NULL,
    CONSTRAINT CK_Refunds_Quantity CHECK (Quantity > 0),
    CONSTRAINT CK_Refunds_RefundAmount CHECK (RefundAmount >= 0)
);

-- 7. 库存调整表（盘点盈亏 / 报损，正数盘盈、负数盘亏）
CREATE TABLE StockAdjustments (
    AdjustID INT PRIMARY KEY IDENTITY(1,1),
    ProductID INT NOT NULL CONSTRAINT FK_StockAdjustments_Product FOREIGN KEY REFERENCES Products(ProductID),
    Quantity INT NOT NULL,
    Reason NVARCHAR(100) NOT NULL,
    Operator NVARCHAR(20) NOT NULL,
    AdjustTime DATETIME NOT NULL CONSTRAINT DF_StockAdjustments_AdjustTime DEFAULT GETDATE(),
    CONSTRAINT CK_StockAdjustments_Quantity CHECK (Quantity <> 0)
);

-- 8. 用户表
CREATE TABLE Users (
    UserID INT PRIMARY KEY IDENTITY(1,1),
    Username NVARCHAR(20) UNIQUE NOT NULL,
    Password NVARCHAR(50) NOT NULL,
    Role NVARCHAR(20) NOT NULL CONSTRAINT DF_Users_Role DEFAULT N'收银员'
);
GO

-- 常用查询索引
CREATE INDEX IX_Products_Category ON Products(Category);
CREATE INDEX IX_Products_Pinyin ON Products(Pinyin);
CREATE INDEX IX_PurchaseItems_OrderID ON PurchaseItems(OrderID);
CREATE INDEX IX_PurchaseItems_ProductID ON PurchaseItems(ProductID);
CREATE INDEX IX_SalesOrders_SaleTime ON SalesOrders(SaleTime);
CREATE INDEX IX_SaleItems_SaleID ON SaleItems(SaleID);
CREATE INDEX IX_SaleItems_ProductID ON SaleItems(ProductID);
CREATE INDEX IX_Refunds_SaleID_ProductID ON Refunds(SaleID, ProductID);
CREATE INDEX IX_Refunds_ProductID ON Refunds(ProductID);
CREATE INDEX IX_StockAdjustments_ProductID ON StockAdjustments(ProductID);
GO
