-- ============================================================
-- 文具進銷存資料庫系統 (3NF 關聯式架構)
-- 相容環境：XAMPP MariaDB 10.4+ / 雲端 MySQL 8.0+ (無 DEFINER 限制)
-- 更新內容：
--   1. purchase_order_items 改採複合主鍵 PRIMARY KEY (po_id, product_id)
--   2. sales_order_items 改採複合主鍵 PRIMARY KEY (so_id, product_id)
--   3. 商品擴充至 30 項（5 大分類 × 6 項），搭配完整 2 個月進銷貨測試資料
-- ============================================================

-- 若在本機 XAMPP 第一次建立，請先手動建立 stationery_inventory 資料庫並選取後再匯入
-- 雲端資料庫（如 Alwaysdata / FreeDB.tech）請直接選取平台配發的資料庫後匯入本檔

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

DROP VIEW IF EXISTS v_monthly_summary;
DROP VIEW IF EXISTS v_product_sales_summary;
DROP VIEW IF EXISTS v_stock_alert;

DROP TABLE IF EXISTS inventory_transactions;
DROP TABLE IF EXISTS sales_order_items;
DROP TABLE IF EXISTS sales_orders;
DROP TABLE IF EXISTS purchase_order_items;
DROP TABLE IF EXISTS purchase_orders;
DROP TABLE IF EXISTS products;
DROP TABLE IF EXISTS customers;
DROP TABLE IF EXISTS suppliers;
DROP TABLE IF EXISTS categories;

SET FOREIGN_KEY_CHECKS = 1;

-- ============================================================
-- 1. 建立資料表 (9 張 3NF 資料表)
-- ============================================================

CREATE TABLE categories (
    category_id   INT          NOT NULL AUTO_INCREMENT,
    category_name VARCHAR(100) NOT NULL,
    description   TEXT         DEFAULT NULL,
    PRIMARY KEY (category_id),
    UNIQUE KEY uq_category_name (category_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE suppliers (
    supplier_id    INT          NOT NULL AUTO_INCREMENT,
    supplier_name  VARCHAR(150) NOT NULL,
    contact_person VARCHAR(100) DEFAULT NULL,
    phone          VARCHAR(30)  DEFAULT NULL,
    email          VARCHAR(150) DEFAULT NULL,
    address        VARCHAR(255) DEFAULT NULL,
    created_at     DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (supplier_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE customers (
    customer_id   INT          NOT NULL AUTO_INCREMENT,
    customer_name VARCHAR(150) NOT NULL,
    customer_type VARCHAR(20)  NOT NULL DEFAULT '個人散客',
    phone         VARCHAR(30)  DEFAULT NULL,
    email         VARCHAR(150) DEFAULT NULL,
    address       VARCHAR(255) DEFAULT NULL,
    created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (customer_id),
    CONSTRAINT chk_customer_type CHECK (customer_type IN ('個人散客', '企業客戶', '學校機關'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE products (
    product_id    INT            NOT NULL AUTO_INCREMENT,
    sku           VARCHAR(50)    NOT NULL,
    product_name  VARCHAR(150)   NOT NULL,
    category_id   INT            NOT NULL,
    brand         VARCHAR(100)   DEFAULT NULL,
    unit          VARCHAR(20)    NOT NULL DEFAULT '個',
    cost_price    DECIMAL(10, 2) NOT NULL,
    selling_price DECIMAL(10, 2) NOT NULL,
    safety_stock  INT            NOT NULL DEFAULT 10,
    current_stock INT            NOT NULL DEFAULT 0,
    is_active     TINYINT(1)     NOT NULL DEFAULT 1,
    PRIMARY KEY (product_id),
    UNIQUE KEY uq_products_sku (sku),
    KEY idx_products_category (category_id),
    CONSTRAINT fk_products_category FOREIGN KEY (category_id) REFERENCES categories (category_id) ON UPDATE CASCADE,
    CONSTRAINT chk_products_cost    CHECK (cost_price >= 0),
    CONSTRAINT chk_products_price   CHECK (selling_price >= 0),
    CONSTRAINT chk_products_safety  CHECK (safety_stock >= 0),
    CONSTRAINT chk_products_stock   CHECK (current_stock >= 0),
    CONSTRAINT chk_products_active  CHECK (is_active IN (0, 1))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE purchase_orders (
    po_id       INT         NOT NULL AUTO_INCREMENT,
    po_number   VARCHAR(50) NOT NULL,
    supplier_id INT         NOT NULL,
    order_date  DATE        NOT NULL,
    status      VARCHAR(20) NOT NULL DEFAULT '已入庫',
    notes       TEXT        DEFAULT NULL,
    created_at  DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (po_id),
    UNIQUE KEY uq_po_number (po_number),
    KEY idx_po_supplier_date (supplier_id, order_date),
    CONSTRAINT fk_po_supplier FOREIGN KEY (supplier_id) REFERENCES suppliers (supplier_id) ON UPDATE CASCADE,
    CONSTRAINT chk_po_status  CHECK (status IN ('草稿', '已入庫', '已取消'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 複合主鍵 (po_id, product_id)：從主鍵層級禁止同一進貨單重複輸入相同商品
CREATE TABLE purchase_order_items (
    po_id      INT            NOT NULL,
    product_id INT            NOT NULL,
    quantity   INT            NOT NULL,
    unit_cost  DECIMAL(10, 2) NOT NULL,
    PRIMARY KEY (po_id, product_id),
    KEY idx_poi_product (product_id),
    CONSTRAINT fk_poi_po      FOREIGN KEY (po_id)      REFERENCES purchase_orders (po_id) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_poi_product FOREIGN KEY (product_id) REFERENCES products (product_id)    ON UPDATE CASCADE,
    CONSTRAINT chk_poi_qty    CHECK (quantity > 0),
    CONSTRAINT chk_poi_cost   CHECK (unit_cost >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE sales_orders (
    so_id          INT         NOT NULL AUTO_INCREMENT,
    so_number      VARCHAR(50) NOT NULL,
    customer_id    INT         NOT NULL,
    order_date     DATE        NOT NULL,
    payment_method VARCHAR(20) NOT NULL DEFAULT '現金',
    status         VARCHAR(20) NOT NULL DEFAULT '已出貨',
    notes          TEXT        DEFAULT NULL,
    created_at     DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (so_id),
    UNIQUE KEY uq_so_number (so_number),
    KEY idx_so_customer_date (customer_id, order_date),
    CONSTRAINT fk_so_customer FOREIGN KEY (customer_id) REFERENCES customers (customer_id) ON UPDATE CASCADE,
    CONSTRAINT chk_so_payment CHECK (payment_method IN ('現金', '信用卡', '轉帳', '月結')),
    CONSTRAINT chk_so_status  CHECK (status IN ('待出貨', '已出貨', '已取消'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 複合主鍵 (so_id, product_id)：從主鍵層級禁止同一銷貨單重複輸入相同商品
CREATE TABLE sales_order_items (
    so_id      INT            NOT NULL,
    product_id INT            NOT NULL,
    quantity   INT            NOT NULL,
    unit_price DECIMAL(10, 2) NOT NULL,
    PRIMARY KEY (so_id, product_id),
    KEY idx_soi_product (product_id),
    CONSTRAINT fk_soi_so      FOREIGN KEY (so_id)      REFERENCES sales_orders (so_id) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_soi_product FOREIGN KEY (product_id) REFERENCES products (product_id) ON UPDATE CASCADE,
    CONSTRAINT chk_soi_qty    CHECK (quantity > 0),
    CONSTRAINT chk_soi_price  CHECK (unit_price >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE inventory_transactions (
    tx_id           INT         NOT NULL AUTO_INCREMENT,
    product_id      INT         NOT NULL,
    tx_type         VARCHAR(20) NOT NULL,
    quantity_change INT         NOT NULL,
    reference_no    VARCHAR(50) DEFAULT NULL,
    tx_date         DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    remark          TEXT        DEFAULT NULL,
    PRIMARY KEY (tx_id),
    KEY idx_inv_tx_product (product_id, tx_date),
    CONSTRAINT fk_inv_tx_product FOREIGN KEY (product_id) REFERENCES products (product_id) ON UPDATE CASCADE,
    CONSTRAINT chk_inv_tx_type   CHECK (tx_type IN ('進貨入庫', '銷貨出庫', '盤點調整', '退貨入庫'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ============================================================
-- 2. 建立自動化 Trigger（不使用 DEFINER 以相容雲端資料庫）
-- ============================================================

DELIMITER //

CREATE TRIGGER trg_after_purchase_insert
AFTER INSERT ON purchase_order_items
FOR EACH ROW
BEGIN
    DECLARE v_status VARCHAR(20);
    DECLARE v_po_number VARCHAR(50);

    SELECT status, po_number
    INTO v_status, v_po_number
    FROM purchase_orders
    WHERE po_id = NEW.po_id;

    IF v_status = '已入庫' THEN
        UPDATE products
        SET current_stock = current_stock + NEW.quantity
        WHERE product_id = NEW.product_id;

        INSERT INTO inventory_transactions (product_id, tx_type, quantity_change, reference_no, remark)
        VALUES (NEW.product_id, '進貨入庫', NEW.quantity, v_po_number, '進貨單自動入庫');
    END IF;
END //

CREATE TRIGGER trg_after_sale_insert
AFTER INSERT ON sales_order_items
FOR EACH ROW
BEGIN
    DECLARE v_status VARCHAR(20);
    DECLARE v_so_number VARCHAR(50);

    SELECT status, so_number
    INTO v_status, v_so_number
    FROM sales_orders
    WHERE so_id = NEW.so_id;

    IF v_status = '已出貨' THEN
        UPDATE products
        SET current_stock = current_stock - NEW.quantity
        WHERE product_id = NEW.product_id;

        INSERT INTO inventory_transactions (product_id, tx_type, quantity_change, reference_no, remark)
        VALUES (NEW.product_id, '銷貨出庫', -NEW.quantity, v_so_number, '銷貨單自動出庫');
    END IF;
END //

DELIMITER ;

-- ============================================================
-- 3. 建立分析檢視表 Views（無 DEFINER）
-- ============================================================

CREATE VIEW v_stock_alert AS
SELECT
    p.sku AS `料號`,
    p.product_name AS `品名`,
    c.category_name AS `分類`,
    p.brand AS `品牌`,
    p.current_stock AS `目前庫存`,
    p.safety_stock AS `安全庫存`,
    (p.safety_stock - p.current_stock) AS `缺口數量`,
    p.unit AS `單位`
FROM products p
JOIN categories c ON p.category_id = c.category_id
WHERE p.is_active = 1
  AND p.current_stock <= p.safety_stock
ORDER BY (p.safety_stock - p.current_stock) DESC;

CREATE VIEW v_product_sales_summary AS
SELECT
    p.sku AS `料號`,
    p.product_name AS `品名`,
    c.category_name AS `分類`,
    COALESCE(SUM(CASE WHEN so.so_id IS NOT NULL THEN soi.quantity ELSE 0 END), 0) AS `累計銷量`,
    COALESCE(SUM(CASE WHEN so.so_id IS NOT NULL THEN soi.quantity * soi.unit_price ELSE 0 END), 0) AS `累計銷售額`,
    COALESCE(SUM(CASE WHEN so.so_id IS NOT NULL THEN soi.quantity * p.cost_price ELSE 0 END), 0) AS `預估成本`,
    COALESCE(SUM(CASE WHEN so.so_id IS NOT NULL THEN soi.quantity * (soi.unit_price - p.cost_price) ELSE 0 END), 0) AS `預估毛利`
FROM products p
JOIN categories c ON p.category_id = c.category_id
LEFT JOIN sales_order_items soi ON p.product_id = soi.product_id
LEFT JOIN sales_orders so ON soi.so_id = so.so_id AND so.status = '已出貨'
GROUP BY p.product_id, p.sku, p.product_name, c.category_name;

CREATE VIEW v_monthly_summary AS
SELECT
    t.month AS `月份`,
    SUM(t.purchase_amount) AS `進貨總額`,
    SUM(t.sales_amount) AS `銷貨總額`,
    SUM(t.sales_amount) - SUM(t.purchase_amount) AS `淨現金流`
FROM (
    SELECT
        DATE_FORMAT(po.order_date, '%Y-%m') AS month,
        SUM(poi.quantity * poi.unit_cost) AS purchase_amount,
        0 AS sales_amount
    FROM purchase_orders po
    JOIN purchase_order_items poi ON po.po_id = poi.po_id
    WHERE po.status = '已入庫'
    GROUP BY DATE_FORMAT(po.order_date, '%Y-%m')
    UNION ALL
    SELECT
        DATE_FORMAT(so.order_date, '%Y-%m') AS month,
        0 AS purchase_amount,
        SUM(soi.quantity * soi.unit_price) AS sales_amount
    FROM sales_orders so
    JOIN sales_order_items soi ON so.so_id = soi.so_id
    WHERE so.status = '已出貨'
    GROUP BY DATE_FORMAT(so.order_date, '%Y-%m')
) t
GROUP BY t.month
ORDER BY t.month;

-- ============================================================
-- 4. 寫入測試資料（5 分類、5 供應商、5 客戶、30 項文具商品）
-- ============================================================

INSERT INTO categories (category_id, category_name, description) VALUES
(1, '書寫工具', '原子筆、中性筆、自動鉛筆、螢光筆等'),
(2, '筆記本與紙品', '筆記本、活頁紙、便條紙、影印紙'),
(3, '修正與黏貼', '修正帶、立可白、口紅膠、雙面膠、膠帶'),
(4, '辦公收納', '資料夾、長尾夾、迴紋針、釘書機'),
(5, '繪畫與美勞', '色鉛筆、麥克筆、美工刀、剪刀、切割墊');

INSERT INTO suppliers (supplier_id, supplier_name, contact_person, phone, email, address) VALUES
(1, '台灣百樂文具股份有限公司', '陳志明', '02-2501-1234', 'orders@pilot-tw.example.com', '台北市中山區松江路100號'),
(2, '利百代國際實業', '林淑芬', '02-2791-5678', 'sales@liberty-tw.example.com', '台北市內湖區新湖一路88號'),
(3, '國譽文具批發中心', '張家豪', '03-571-8899', 'supply@kokuyo-tw.example.com', '新竹市東區光復路二段250號'),
(4, '雄獅鉛筆廠股份有限公司', '王建國', '02-2963-1717', 'b2b@simbalion.example.com', '新北市板橋區中山路一段186號'),
(5, '日系文具聯合進口商', '佐藤美咲', '02-2311-9090', 'trade@jp-stationery.example.com', '台北市中正區忠孝西路一段66號');

INSERT INTO customers (customer_id, customer_name, customer_type, phone, email, address) VALUES
(1, '門市散客', '個人散客', NULL, NULL, NULL),
(2, '清華創意設計工作室', '企業客戶', '03-572-1100', 'admin@tsinghua-design.example.com', '新竹市東區建功一路50號'),
(3, '竹科實驗中學總務處', '學校機關', '03-577-7011', 'purchase@nehs.example.com', '新竹市東區介壽路300號'),
(4, '陽明交大電機系學會', '學校機關', '03-571-2121', 'ee-sa@nycu.example.com', '新竹市東區大學路1001號'),
(5, '星辰科技行政部', '企業客戶', '03-563-8820', 'ga@starlight-tech.example.com', '新竹科學園區力行二路18號');

INSERT INTO products (product_id, sku, product_name, category_id, brand, unit, cost_price, selling_price, safety_stock) VALUES
-- 分類 1：書寫工具 (6 項)
(1,  'STN-PEN-001', 'Juice Up 超級果汁筆 0.4mm 黑',        1, 'Pilot',   '支',  28.00,  45.00, 30),
(2,  'STN-PEN-002', 'Juice Up 超級果汁筆 0.4mm 藍',        1, 'Pilot',   '支',  28.00,  45.00, 30),
(3,  'STN-PEN-003', 'Pentel 飛龍自動鉛筆 0.5mm',           1, 'Pentel',  '支',  65.00, 110.00, 15),
(4,  'STN-PEN-004', 'SARASA CLIP 環保中性筆 0.5mm 紅',     1, 'Zebra',   '支',  22.00,  38.00, 25),
(5,  'STN-PEN-005', 'Mildliner 溫和色雙頭螢光筆 5色組',    1, 'Zebra',   '組', 115.00, 180.00, 15),
(6,  'STN-PEN-006', 'Uni Jetstream 溜溜筆 0.5mm 黑',       1, 'Uni',     '支',  30.00,  50.00, 25),
-- 分類 2：筆記本與紙品 (6 項)
(7,  'STN-PAP-001', 'Campus B5 方眼筆記本',                2, 'Kokuyo',  '本',  32.00,  55.00, 25),
(8,  'STN-PAP-002', 'Post-it 利貼可再貼便條紙 3x3吋',      2, '3M',      '本',  24.00,  42.00, 20),
(9,  'STN-PAP-003', 'B5 26孔橫線活頁紙 (100張入)',         2, 'Kokuyo',  '包',  45.00,  75.00, 20),
(10, 'STN-PAP-004', 'Double A 80磅 A4 影印紙 (500張)',     2, 'Double A','包', 110.00, 165.00, 15),
(11, 'STN-PAP-005', 'A5 空白線圈素描本',                   2, 'MUJI',    '本',  55.00,  95.00, 12),
(12, 'STN-PAP-006', '索引標籤貼紙 5色透明',                2, '3M',      '包',  30.00,  52.00, 20),
-- 分類 3：修正與黏貼 (6 項)
(13, 'STN-COR-001', 'MR2 智慧型滾輪修正帶 5mm',            3, 'PLUS',    '個',  35.00,  60.00, 20),
(14, 'STN-COR-002', '無痕膠台含透明膠帶 18mm',             3, '3M',      '組',  45.00,  75.00, 10),
(15, 'STN-COR-003', 'MR2 修正帶替換帶 5mm',                3, 'PLUS',    '個',  20.00,  35.00, 30),
(16, 'STN-COR-004', 'MONO 經典塑膠擦 標準型',              3, 'Tombow',  '塊',  12.00,  22.00, 35),
(17, 'STN-COR-005', '口紅膠 21g 強力黏著型',               3, '利百代',  '支',  18.00,  32.00, 20),
(18, 'STN-COR-006', '豆豆貼 雙面滾輪黏貼帶 8.4mm',         3, 'Kokuyo',  '個',  58.00,  95.00, 15),
-- 分類 4：辦公收納 (6 項)
(19, 'STN-ORG-001', 'A4 40頁透明資料簿',                   4, 'King Jim','本',  55.00,  95.00, 15),
(20, 'STN-ORG-002', '黑色烤漆長尾夾 19mm (12入)',          4, '利百代',  '盒',  18.00,  35.00, 20),
(21, 'STN-ORG-003', 'A4 透明 L 型資料夾 (10入)',           4, '利百代',  '包',  28.00,  50.00, 25),
(22, 'STN-ORG-004', 'B5 26孔霧面活頁夾',                   4, 'Kokuyo',  '本',  68.00, 115.00, 15),
(23, 'STN-ORG-005', '不鏽鋼迴紋針 28mm (100入)',           4, '利百代',  '盒',  15.00,  28.00, 20),
(24, 'STN-ORG-006', '省力平針釘書機 10號',                 4, 'MAX',     '個',  85.00, 140.00, 10),
-- 分類 5：繪畫與美勞 (6 項)
(25, 'STN-ART-001', '30度銳角美工刀',                      5, 'OLFA',    '支',  50.00,  85.00, 10),
(26, 'STN-ART-002', '鈦金屬不沾膠剪刀 175mm',              5, 'PLUS',    '把',  78.00, 130.00, 12),
(27, 'STN-ART-003', '雄獅 24色油性色鉛筆',                 5, '雄獅',    '盒', 120.00, 195.00, 10),
(28, 'STN-ART-004', '奇異筆 雙頭油性麥克筆 黑',            5, '雄獅',    '支',  14.00,  25.00, 30),
(29, 'STN-ART-005', '30cm 透明壓克力刻度尺',               5, '利百代',  '支',  16.00,  30.00, 20),
(30, 'STN-ART-006', 'A3 雙面自癒切割墊 綠',                5, 'OLFA',    '片', 135.00, 220.00,  8);

-- 進貨單（涵蓋 2026-10 與 2026-11，透過 Trigger 自動增加庫存並寫入流水帳）
INSERT INTO purchase_orders (po_id, po_number, supplier_id, order_date, status, notes) VALUES
(1, 'PO-202610-001', 1, '2026-10-05', '已入庫', '10月書寫工具首批備貨'),
(2, 'PO-202610-002', 3, '2026-10-08', '已入庫', '10月紙品與活頁夾補貨'),
(3, 'PO-202610-003', 2, '2026-10-12', '已入庫', '10月辦公收納與黏貼用品'),
(4, 'PO-202611-001', 5, '2026-11-01', '已入庫', '11月日系筆類與修正帶補貨'),
(5, 'PO-202611-002', 4, '2026-11-04', '已入庫', '11月繪畫美勞與切割工具入庫'),
(6, 'PO-202611-003', 3, '2026-11-06', '已入庫', '11月筆記本與影印紙追加進貨');

INSERT INTO purchase_order_items (po_id, product_id, quantity, unit_cost) VALUES
-- PO 1
(1,  1, 100,  28.00),
(1,  2,  80,  28.00),
(1,  3,  45,  65.00),
(1,  4,  70,  22.00),
-- PO 2
(2,  7,  60,  32.00),
(2,  8,  55,  24.00),
(2,  9,  50,  45.00),
(2, 11,  30,  55.00),
(2, 22,  35,  68.00),
-- PO 3
(3, 14,  30,  45.00),
(3, 17,  50,  18.00),
(3, 19,  35,  55.00),
(3, 20,  55,  18.00),
(3, 21,  70,  28.00),
(3, 23,  60,  15.00),
(3, 29,  45,  16.00),
-- PO 4
(4,  5,  40, 115.00),
(4,  6,  65,  30.00),
(4, 13,  55,  35.00),
(4, 15,  75,  20.00),
(4, 16,  90,  12.00),
(4, 18,  35,  58.00),
(4, 24,  28,  85.00),
-- PO 5
(5, 25,  25,  50.00),
(5, 26,  30,  78.00),
(5, 27,  25, 120.00),
(5, 28,  80,  14.00),
(5, 30,  18, 135.00),
-- PO 6
(6, 10,  40, 110.00),
(6, 12,  55,  30.00),
(6,  7,  25,  32.00);

-- 銷貨單（涵蓋 2026-10 與 2026-11，透過 Trigger 自動扣減庫存並寫入流水帳）
INSERT INTO sales_orders (so_id, so_number, customer_id, order_date, payment_method, status, notes) VALUES
(1, 'SO-202610-001', 2, '2026-10-18', '轉帳',   '已出貨', '設計工作室10月專案耗材'),
(2, 'SO-202610-002', 4, '2026-10-25', '轉帳',   '已出貨', '系學會活動文具採購'),
(3, 'SO-202611-001', 3, '2026-11-10', '月結',   '已出貨', '學校總務處期中教學用品'),
(4, 'SO-202611-002', 5, '2026-11-15', '月結',   '已出貨', '科技公司行政辦公補貨'),
(5, 'SO-202611-003', 1, '2026-11-20', '現金',   '已出貨', '門市週末零售'),
(6, 'SO-202611-004', 2, '2026-11-24', '信用卡', '已出貨', '設計部美工工具追加');

INSERT INTO sales_order_items (so_id, product_id, quantity, unit_price) VALUES
-- SO 1 (10月)
(1,  1, 30,  45.00),
(1,  7, 35,  55.00),
(1,  8, 35,  42.00),
(1, 11, 20,  95.00),
(1, 19, 22,  95.00),
-- SO 2 (10月)
(2,  4, 48,  38.00),
(2,  9, 30,  75.00),
(2, 20, 30,  35.00),
(2, 21, 40,  50.00),
(2, 22, 18, 115.00),
-- SO 3 (11月)
(3,  1, 50,  42.00),
(3,  2, 55,  42.00),
(3, 10, 28, 160.00),
(3, 13, 40,  58.00),
(3, 15, 50,  33.00),
(3, 16, 60,  20.00),
(3, 28, 55,  24.00),
-- SO 4 (11月)
(4,  6, 40,  48.00),
(4, 12, 30,  50.00),
(4, 14, 12,  75.00),
(4, 18, 22,  92.00),
(4, 23, 25,  28.00),
(4, 24, 15, 135.00),
-- SO 5 (11月)
(5,  3, 12, 110.00),
(5,  5, 18, 180.00),
(5,  7, 30,  55.00),
(5, 17, 20,  32.00),
(5, 29, 15,  30.00),
-- SO 6 (11月)
(6, 25, 18,  85.00),
(6, 26, 16, 130.00),
(6, 27, 14, 195.00),
(6, 30, 12, 220.00);
