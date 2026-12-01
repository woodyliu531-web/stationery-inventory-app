# 文具進銷存資料庫系統 — 修正版 ERD（供書面報告與簡報使用）

> [!NOTE]
> 依照組員建議，ERD 關聯圖不嵌入實際進銷存網頁介面中，獨立整理於此檔案方便放進報告與簡報。

## 一、本次 ERD 與資料表修正重點

1. **修正複合主鍵（解決同一單據重複輸入相同商品問題）**
   - `purchase_order_items`：移除原本的流水號主鍵 `po_item_id`，改以 **`PRIMARY KEY (po_id, product_id)`** 作為複合主鍵，從主鍵層級嚴格落實商業規則（同一張進貨單不可重複出現相同商品）。
   - `sales_order_items`：同步移除流水號主鍵 `so_item_id`，改以 **`PRIMARY KEY (so_id, product_id)`** 作為複合主鍵。
2. **修正強／弱關聯線條（識別關聯 vs. 非識別關聯）**
   - **實線（Identifying / 識別關聯）**：父表主鍵成為子表複合主鍵的一部分（`PK, FK`）：
     - `purchase_orders` ── `purchase_order_items`
     - `products` ── `purchase_order_items`
     - `sales_orders` ── `sales_order_items`
     - `products` ── `sales_order_items`
   - **虛線（Non-Identifying / 非識別關聯・弱連結）**：父表主鍵僅作為子表一般外來鍵（`FK`，非子表主鍵）：
     - `categories` ┄┄ `products`
     - `suppliers` ┄┄ `purchase_orders`
     - `customers` ┄┄ `sales_orders`
     - `products` ┄┄ `inventory_transactions`
3. **測試資料擴充**：由 10 項文具商品擴充至 **30 項（5 大分類 × 6 項）**，並補齊 5 家供應商、5 位客戶與 2 個月（10–11 月）完整進銷貨紀錄。

---

## 二、Mermaid Crow's Foot ERD

```mermaid
erDiagram
    categories {
        int category_id PK
        varchar category_name UK
        text description
    }

    products {
        int product_id PK
        varchar sku UK
        varchar product_name
        int category_id FK
        varchar brand
        varchar unit
        decimal cost_price
        decimal selling_price
        int safety_stock
        int current_stock
        tinyint is_active
    }

    suppliers {
        int supplier_id PK
        varchar supplier_name
        varchar contact_person
        varchar phone
        varchar email
        varchar address
        datetime created_at
    }

    customers {
        int customer_id PK
        varchar customer_name
        varchar customer_type
        varchar phone
        varchar email
        varchar address
        datetime created_at
    }

    purchase_orders {
        int po_id PK
        varchar po_number UK
        int supplier_id FK
        date order_date
        varchar status
        text notes
        datetime created_at
    }

    purchase_order_items {
        int po_id PK,FK
        int product_id PK,FK
        int quantity
        decimal unit_cost
    }

    sales_orders {
        int so_id PK
        varchar so_number UK
        int customer_id FK
        date order_date
        varchar payment_method
        varchar status
        text notes
        datetime created_at
    }

    sales_order_items {
        int so_id PK,FK
        int product_id PK,FK
        int quantity
        decimal unit_price
    }

    inventory_transactions {
        int tx_id PK
        int product_id FK
        varchar tx_type
        int quantity_change
        varchar reference_no
        datetime tx_date
        text remark
    }

    %% 非識別關聯（虛線 / 弱連結）：FK 不是子表 PK
    categories ||..o{ products : "分類"
    suppliers ||..o{ purchase_orders : "供貨"
    customers ||..o{ sales_orders : "下單"
    products ||..o{ inventory_transactions : "異動紀錄"

    %% 識別關聯（實線 / 強關聯）：FK 屬於子表複合 PK
    purchase_orders ||--|{ purchase_order_items : "進貨明細"
    products ||--o{ purchase_order_items : "進貨品項"
    sales_orders ||--|{ sales_order_items : "銷貨明細"
    products ||--o{ sales_order_items : "銷貨品項"
```

---

## 三、dbdiagram.io 專用 DBML 程式碼（可貼上匯出高解析 PNG / PDF）

若想用 [dbdiagram.io](https://dbdiagram.io/) 產生簡報用的高畫質圖檔，可直接貼上以下程式碼：

```dbml
Table categories {
  category_id int [pk, increment]
  category_name varchar(100) [not null, unique]
  description text
}

Table suppliers {
  supplier_id int [pk, increment]
  supplier_name varchar(150) [not null]
  contact_person varchar(100)
  phone varchar(30)
  email varchar(150)
  address varchar(255)
  created_at datetime [not null]
}

Table customers {
  customer_id int [pk, increment]
  customer_name varchar(150) [not null]
  customer_type varchar(20) [not null]
  phone varchar(30)
  email varchar(150)
  address varchar(255)
  created_at datetime [not null]
}

Table products {
  product_id int [pk, increment]
  sku varchar(50) [not null, unique]
  product_name varchar(150) [not null]
  category_id int [not null, ref: > categories.category_id]
  brand varchar(100)
  unit varchar(20) [not null]
  cost_price decimal(10,2) [not null]
  selling_price decimal(10,2) [not null]
  safety_stock int [not null]
  current_stock int [not null]
  is_active tinyint [not null]
}

Table purchase_orders {
  po_id int [pk, increment]
  po_number varchar(50) [not null, unique]
  supplier_id int [not null, ref: > suppliers.supplier_id]
  order_date date [not null]
  status varchar(20) [not null]
  notes text
  created_at datetime [not null]
}

Table purchase_order_items {
  po_id int [pk, ref: > purchase_orders.po_id]
  product_id int [pk, ref: > products.product_id]
  quantity int [not null]
  unit_cost decimal(10,2) [not null]
}

Table sales_orders {
  so_id int [pk, increment]
  so_number varchar(50) [not null, unique]
  customer_id int [not null, ref: > customers.customer_id]
  order_date date [not null]
  payment_method varchar(20) [not null]
  status varchar(20) [not null]
  notes text
  created_at datetime [not null]
}

Table sales_order_items {
  so_id int [pk, ref: > sales_orders.so_id]
  product_id int [pk, ref: > products.product_id]
  quantity int [not null]
  unit_price decimal(10,2) [not null]
}

Table inventory_transactions {
  tx_id int [pk, increment]
  product_id int [not null, ref: > products.product_id]
  tx_type varchar(20) [not null]
  quantity_change int [not null]
  reference_no varchar(50)
  tx_date datetime [not null]
  remark text
}
```

> 若使用 MySQL Workbench 直接透過 `Database → Reverse Engineer` 匯入 [schema_and_seed.sql](file:///c:/Users/DH1/Desktop/stationery_app/schema_and_seed.sql)，也會自動把 4 條複合主鍵線畫成**實線**、4 條一般外鍵線畫成**虛線**！
