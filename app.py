import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import mysql.connector
from mysql.connector import Error
import pandas as pd
import plotly.express as px
import streamlit as st

TW_TZ = timezone(timedelta(hours=8))


def now_tw():
    """取得台灣標準時間 (UTC+8)。"""
    return datetime.now(TW_TZ)


def today_tw():
    """取得台灣標準日期 (UTC+8)。"""
    return now_tw().date()

# ==========================================
# 1. 頁面設定與資料庫連線（支援雲端 st.secrets 與本機 XAMPP 自動切換）
# ==========================================
st.set_page_config(
    page_title="文具進銷存資料庫系統",
    page_icon="📦",
    layout="wide",
    initial_sidebar_state="collapsed",
)


def get_db_config():
    """優先讀取 Streamlit Cloud Secrets，其次環境變數，最後退回本機 XAMPP。"""
    try:
        if "mysql" in st.secrets:
            sec = st.secrets["mysql"]
            cfg = {
                "host": sec["host"],
                "port": int(sec.get("port", 3306)),
                "user": sec["user"],
                "password": sec["password"],
                "database": sec["database"],
                "connection_timeout": 10,
            }
            if "ssl_disabled" in sec:
                cfg["ssl_disabled"] = bool(sec["ssl_disabled"])
            return cfg, "☁️ 雲端 MySQL"
    except Exception:
        pass

    if os.getenv("DB_HOST"):
        return {
            "host": os.getenv("DB_HOST"),
            "port": int(os.getenv("DB_PORT", "3306")),
            "user": os.getenv("DB_USER", "root"),
            "password": os.getenv("DB_PASSWORD", ""),
            "database": os.getenv("DB_NAME", "stationery_inventory"),
            "connection_timeout": 10,
        }, "☁️ 雲端 MySQL (ENV)"

    return {
        "host": "127.0.0.1",
        "port": 3306,
        "user": "root",
        "password": "",
        "database": "stationery_inventory",
        "connection_timeout": 5,
    }, "💻 本機 XAMPP MySQL"


def get_connection():
    cfg, _ = get_db_config()
    conn = mysql.connector.connect(**cfg)
    cur = conn.cursor()
    try:
        cur.execute("SET time_zone = '+08:00'")
    finally:
        cur.close()
    return conn


def _convert_decimals(rows):
    converted = []
    for row in rows:
        converted.append(
            {k: float(v) if isinstance(v, Decimal) else v for k, v in row.items()}
        )
    return converted


def run_query(query, params=None):
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(query, params or ())
        rows = cur.fetchall()
        cols = [d[0] for d in cur.description] if cur.description else []
        if not rows:
            return pd.DataFrame(columns=cols)
        return pd.DataFrame(_convert_decimals(rows))
    finally:
        conn.close()


def generate_next_doc_no(prefix, table, col, target_date, cur=None):
    """
    統一單號編碼規則：{前綴}-{YYYYMM}-{3碼當月遞增流水號}
      • 進貨單：PO-YYYYMM-NNN（如 PO-202612-001）
      • 銷貨單：SO-YYYYMM-NNN（如 SO-202612-001）
      • 盤點單：CHK-YYYYMM-NNN（如 CHK-202612-001）
    系統自動取當月最大流水號 + 1，固定鎖定格式不可手動修改，
    並確保單據主表單號與 inventory_transactions.reference_no（關聯單號）100% 一致。
    """
    ym_prefix = f"{prefix}-{target_date.strftime('%Y%m')}-"
    own_conn = None
    if cur is None:
        own_conn = get_connection()
        cur = own_conn.cursor()
    try:
        cur.execute(f"SELECT {col} FROM {table} WHERE {col} LIKE %s", (f"{ym_prefix}%",))
        max_seq = 0
        for (doc_no,) in cur.fetchall():
            if not doc_no:
                continue
            suffix = str(doc_no)[len(ym_prefix):]
            if suffix.isdigit():
                max_seq = max(max_seq, int(suffix))
        return f"{ym_prefix}{max_seq + 1:03d}"
    finally:
        if own_conn is not None:
            cur.close()
            own_conn.close()


# ==========================================
# 2. 頂部標題、連線檢查與分頁選單
# ==========================================
_, db_mode_label = get_db_config()

st.title("📦 文具進銷存資料庫系統")
st.caption(f"3NF 關聯式架構・複合主鍵防重複・自動化 Trigger 與 CHECK 約束 ｜ 連線模式：{db_mode_label} ｜ 時區：台灣時間 (UTC+8)")

# 啟動時驗證連線，若失敗提供清楚指引
try:
    _ping = get_connection()
    _ping.close()
except Error as conn_err:
    st.error(f"無法連線至資料庫（{db_mode_label}）。")
    st.code(str(conn_err))
    st.info(
        "• 若在本機執行：請確認 XAMPP 的 MySQL 已啟動，且已匯入 `schema_and_seed.sql`。\n"
        "• 若在 Streamlit Cloud 執行：請在 App Settings → Secrets 填入 `[mysql]` 連線資訊。"
    )
    st.stop()

tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "📊 總覽儀表板",
    "📚 商品與庫存",
    "🚚 進貨入庫",
    "🛒 銷貨出庫",
    "🧾 庫存異動流水帳",
])

# ==========================================
# 分頁 1：總覽儀表板
# ==========================================
with tab1:
    try:
        df_prod = run_query("""
            SELECT p.*, c.category_name
            FROM products p
            JOIN categories c ON p.category_id = c.category_id
        """)
        df_sales_sum = run_query("SELECT * FROM v_product_sales_summary")
        df_alert = run_query("SELECT * FROM v_stock_alert")
        df_monthly = run_query("SELECT * FROM v_monthly_summary")
        df_so_count = run_query("SELECT COUNT(*) AS cnt FROM sales_orders WHERE status = '已出貨'")

        # 4 張 KPI 指標卡
        c1, c2, c3, c4 = st.columns(4)
        total_sku = len(df_prod)
        active_sku = int((df_prod["is_active"] == 1).sum()) if not df_prod.empty else 0
        total_cats = df_prod["category_name"].nunique() if not df_prod.empty else 0
        total_stock = int(df_prod["current_stock"].sum()) if not df_prod.empty else 0
        total_cost = float((df_prod["current_stock"] * df_prod["cost_price"]).sum()) if not df_prod.empty else 0.0
        total_sales = float(df_sales_sum["累計銷售額"].sum()) if not df_sales_sum.empty else 0.0
        so_cnt = int(df_so_count["cnt"].iloc[0]) if not df_so_count.empty else 0
        alert_cnt = len(df_alert)

        c1.metric("文具品項數 (SKU)", f"{total_sku} 項", f"上架 {active_sku} 項・{total_cats} 分類", delta_color="off")
        c2.metric("目前總庫存量", f"{total_stock:,} 件", f"總庫存成本 ${total_cost:,.0f}", delta_color="off")
        c3.metric("累計銷貨總額", f"${total_sales:,.0f}", f"共 {so_cnt} 筆已出貨訂單", delta_color="off")
        c4.metric("低庫存預警項目", f"{alert_cnt} 項", "目前庫存 ≤ 安全庫存", delta_color="inverse")

        st.divider()

        # 左右雙圖表
        col_left, col_right = st.columns(2)
        with col_left:
            st.subheader("各文具分類庫存成本佔比")
            if not df_prod.empty:
                df_prod["stock_cost"] = df_prod["current_stock"] * df_prod["cost_price"]
                df_cat_cost = df_prod.groupby("category_name", as_index=False)["stock_cost"].sum()
                fig_pie = px.pie(
                    df_cat_cost,
                    values="stock_cost",
                    names="category_name",
                    hole=0.5,
                    color_discrete_sequence=px.colors.qualitative.Set2,
                )
                fig_pie.update_layout(margin=dict(t=20, b=20, l=10, r=10))
                st.plotly_chart(fig_pie, use_container_width=True)

        with col_right:
            st.subheader("熱銷文具 Top 10（銷售額與預估毛利）")
            if not df_sales_sum.empty:
                df_chart = (
                    df_sales_sum[df_sales_sum["累計銷售額"] > 0]
                    .sort_values("累計銷售額", ascending=False)
                    .head(10)
                )
                df_melt = df_chart.melt(
                    id_vars="品名",
                    value_vars=["累計銷售額", "預估毛利"],
                    var_name="指標",
                    value_name="金額",
                )
                fig_bar = px.bar(
                    df_melt,
                    x="品名",
                    y="金額",
                    color="指標",
                    barmode="group",
                    color_discrete_map={"累計銷售額": "#5B5CE6", "預估毛利": "#10B981"},
                )
                fig_bar.update_layout(margin=dict(t=20, b=20, l=10, r=10), xaxis_tickangle=-30)
                st.plotly_chart(fig_bar, use_container_width=True)

        # 月度進銷貨摘要 (v_monthly_summary)
        if not df_monthly.empty:
            st.subheader("📅 月度進銷貨與現金流摘要 (v_monthly_summary)")
            st.dataframe(df_monthly, use_container_width=True, hide_index=True)

        # 低庫存預警清單
        st.subheader("🟠 低庫存預警清單 (v_stock_alert)")
        if df_alert.empty:
            st.success("目前所有上架商品庫存皆高於安全庫存！")
        else:
            st.dataframe(df_alert, use_container_width=True, hide_index=True)

    except Error as e:
        st.error(f"讀取儀表板資料失敗：{e}")

# ==========================================
# 分頁 2：商品與庫存（查詢、新增、修改、盤點調整）
# ==========================================
with tab2:
    st.subheader("文具商品主檔與即時庫存")
    df_cats = run_query("SELECT category_id, category_name FROM categories ORDER BY category_id")
    cat_map = dict(zip(df_cats["category_name"], df_cats["category_id"]))
    cat_id_to_name = dict(zip(df_cats["category_id"], df_cats["category_name"]))

    # 搜尋與分類篩選
    f1, f2 = st.columns([2, 1])
    search_kw = f1.text_input("🔍 搜尋料號、品名或品牌", placeholder="例如：Pilot、筆記本、STN-PEN")
    filter_cat = f2.selectbox("依分類篩選", ["全部分類"] + list(cat_map.keys()))

    df_all_prod = run_query("""
        SELECT p.product_id, p.sku AS 料號, p.product_name AS 品名, c.category_name AS 分類,
               p.category_id, p.brand AS 品牌, p.unit AS 單位, p.cost_price AS 進貨成本,
               p.selling_price AS 標準售價, p.safety_stock AS 安全庫存,
               p.current_stock AS 目前庫存,
               CASE WHEN p.is_active = 1 THEN '上架中' ELSE '已停用' END AS 狀態,
               p.is_active
        FROM products p
        JOIN categories c ON p.category_id = c.category_id
        ORDER BY p.product_id
    """)

    df_view = df_all_prod.copy()
    if filter_cat != "全部分類":
        df_view = df_view[df_view["分類"] == filter_cat]
    if search_kw.strip():
        kw = search_kw.strip().lower()
        df_view = df_view[
            df_view["料號"].str.lower().str.contains(kw, na=False)
            | df_view["品名"].str.lower().str.contains(kw, na=False)
            | df_view["品牌"].fillna("").str.lower().str.contains(kw, na=False)
        ]

    st.caption(f"顯示 {len(df_view)} / {len(df_all_prod)} 項商品")
    st.dataframe(
        df_view.drop(columns=["product_id", "category_id", "is_active"]),
        use_container_width=True,
        hide_index=True,
    )

    # 新增文具商品
    with st.expander("➕ 新增文具商品"):
        with st.form("add_product_form"):
            col1, col2, col3 = st.columns(3)
            sku = col1.text_input("料號 (SKU)", placeholder="例如：STN-PEN-007")
            name = col2.text_input("品名", placeholder="例如：Uni Signo 0.38mm 藍")
            cat_name = col3.selectbox("分類", list(cat_map.keys()))
            brand = col1.text_input("品牌", placeholder="例如：Uni")
            unit = col2.text_input("單位", value="支")
            safety = col3.number_input("安全庫存", min_value=0, value=15, step=1)
            cost = col1.number_input("進貨成本", min_value=0.0, value=25.0, step=1.0)
            price = col2.number_input("標準售價", min_value=0.0, value=40.0, step=1.0)
            submitted = st.form_submit_button("✅ 新增商品")

            if submitted:
                if not sku.strip() or not name.strip():
                    st.warning("請填寫料號與品名。")
                else:
                    conn = get_connection()
                    try:
                        cur = conn.cursor()
                        cur.execute(
                            """
                            INSERT INTO products (sku, product_name, category_id, brand, unit, cost_price, selling_price, safety_stock)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                            """,
                            (sku.strip(), name.strip(), cat_map[cat_name], brand.strip(), unit.strip(), cost, price, safety),
                        )
                        conn.commit()
                        st.success(f"已成功新增商品：{name}！")
                        st.rerun()
                    except Error as e:
                        conn.rollback()
                        st.error(f"新增失敗：{e}")
                    finally:
                        conn.close()

    # 修改既有商品資料
    with st.expander("✏️ 修改商品資料（價格、安全庫存、上架狀態）"):
        if not df_all_prod.empty:
            edit_labels = [f"{r['料號']} - {r['品名']}" for _, r in df_all_prod.iterrows()]
            selected_edit_label = st.selectbox("選擇要修改的商品", edit_labels, key="edit_prod_select")
            row = df_all_prod.iloc[edit_labels.index(selected_edit_label)]

            with st.form("edit_product_form"):
                ec1, ec2, ec3 = st.columns(3)
                new_name = ec1.text_input("品名", value=str(row["品名"]))
                cat_names_list = list(cat_map.keys())
                default_cat_idx = cat_names_list.index(cat_id_to_name[int(row["category_id"])])
                new_cat = ec2.selectbox("分類", cat_names_list, index=default_cat_idx)
                new_brand = ec3.text_input("品牌", value=str(row["品牌"] or ""))

                ec4, ec5, ec6 = st.columns(3)
                new_unit = ec4.text_input("單位", value=str(row["單位"]))
                new_cost = ec5.number_input("進貨成本", min_value=0.0, value=float(row["進貨成本"]), step=1.0)
                new_price = ec6.number_input("標準售價", min_value=0.0, value=float(row["標準售價"]), step=1.0)

                ec7, ec8 = st.columns(2)
                new_safety = ec7.number_input("安全庫存", min_value=0, value=int(row["安全庫存"]), step=1)
                new_active = ec8.checkbox("上架販售（取消勾選即停用）", value=bool(row["is_active"]))

                save_edit = st.form_submit_button("💾 儲存修改")
                if save_edit:
                    if not new_name.strip():
                        st.warning("品名不可為空白。")
                    else:
                        conn = get_connection()
                        try:
                            cur = conn.cursor()
                            cur.execute(
                                """
                                UPDATE products
                                SET product_name = %s,
                                    category_id = %s,
                                    brand = %s,
                                    unit = %s,
                                    cost_price = %s,
                                    selling_price = %s,
                                    safety_stock = %s,
                                    is_active = %s
                                WHERE product_id = %s
                                """,
                                (
                                    new_name.strip(),
                                    cat_map[new_cat],
                                    new_brand.strip(),
                                    new_unit.strip(),
                                    new_cost,
                                    new_price,
                                    int(new_safety),
                                    1 if new_active else 0,
                                    int(row["product_id"]),
                                ),
                            )
                            conn.commit()
                            st.success(f"已更新商品「{new_name}」！")
                            st.rerun()
                        except Error as e:
                            conn.rollback()
                            st.error(f"修改失敗：{e}")
                        finally:
                            conn.close()

    # 盤點調整
    with st.expander("⚖️ 盤點庫存調整（同步寫入異動流水帳）"):
        if not df_all_prod.empty:
            adj_labels = [
                f"{r['料號']} - {r['品名']} (現有庫存: {int(r['目前庫存'])})"
                for _, r in df_all_prod.iterrows()
            ]
            preview_chk_no = generate_next_doc_no("CHK", "inventory_transactions", "reference_no", today_tw())
            with st.form("adjust_stock_form"):
                ac0, ac1, ac2, ac3 = st.columns([1.2, 2, 1.3, 1.5])
                ac0.text_input(
                    "盤點單號（系統固定）",
                    value=preview_chk_no,
                    disabled=True,
                    help="編碼規則：CHK-YYYYMM-NNN（當月自動流水編號，直接作為流水帳關聯單號）",
                )
                sel_adj = ac1.selectbox("盤點商品", adj_labels)
                adj_row = df_all_prod.iloc[adj_labels.index(sel_adj)]
                qty_delta = ac2.number_input("庫存異動量（正加負扣）", value=0, step=1)
                adj_remark = ac3.text_input("盤點備註", value="定期盤點人工校正")
                adj_submit = st.form_submit_button("✅ 確認盤點調整")

                if adj_submit:
                    if qty_delta == 0:
                        st.warning("異動數量不可為 0。")
                    else:
                        conn = get_connection()
                        try:
                            cur = conn.cursor()
                            ref_no = generate_next_doc_no("CHK", "inventory_transactions", "reference_no", today_tw(), cur=cur)
                            cur.execute(
                                "UPDATE products SET current_stock = current_stock + %s WHERE product_id = %s",
                                (int(qty_delta), int(adj_row["product_id"])),
                            )
                            cur.execute(
                                """
                                INSERT INTO inventory_transactions (product_id, tx_type, quantity_change, reference_no, remark)
                                VALUES (%s, '盤點調整', %s, %s, %s)
                                """,
                                (int(adj_row["product_id"]), int(qty_delta), ref_no, adj_remark.strip()),
                            )
                            conn.commit()
                            st.success(f"已完成盤點調整（關聯單號：{ref_no}），異動量 {qty_delta:+d}。")
                            st.rerun()
                        except Error as e:
                            conn.rollback()
                            if "CHECK" in str(e) or "3819" in str(e) or "4025" in str(e):
                                st.error("❌ 調整後庫存不可小於 0（已被 CHECK 約束阻擋）。")
                            else:
                                st.error(f"調整失敗：{e}")
                        finally:
                            conn.close()

# ==========================================
# 分頁 3：進貨入庫 (觸發 trg_after_purchase_insert)
# ==========================================
with tab3:
    st.subheader("開立進貨單（自動增加庫存與寫入流水帳）")
    df_sup = run_query("SELECT supplier_id, supplier_name FROM suppliers ORDER BY supplier_id")
    df_p = run_query("SELECT product_id, sku, product_name, cost_price FROM products WHERE is_active = 1 ORDER BY product_id")
    sup_map = dict(zip(df_sup["supplier_name"], df_sup["supplier_id"]))
    prod_labels = [f"{r['sku']} - {r['product_name']}" for _, r in df_p.iterrows()]
    prod_map = dict(zip(prod_labels, df_p["product_id"]))
    cost_map = dict(zip(prod_labels, df_p["cost_price"]))

    if df_sup.empty or df_p.empty:
        st.warning("請先確認已有供應商與上架商品資料。")
    else:
        preview_po_no = generate_next_doc_no("PO", "purchase_orders", "po_number", today_tw())
        st.caption("單號編碼規則：`PO-YYYYMM-NNN`（系統依進貨月份自動流水編號，並與流水帳「關聯單號」完全一致）")
        with st.form("po_form"):
            c1, c2, c3 = st.columns(3)
            c1.text_input(
                "進貨單號（系統固定）",
                value=preview_po_no,
                disabled=True,
                help="鎖定由系統依進貨日期自動配號（PO-YYYYMM-NNN），送出後自動同步至流水帳關聯單號",
            )
            sup_name = c2.selectbox("供應商", list(sup_map.keys()))
            po_date = c3.date_input("進貨日期", value=today_tw())

            c4, c5, c6 = st.columns(3)
            selected_prod = c4.selectbox("進貨商品", prod_labels)
            qty = c5.number_input("進貨數量", min_value=1, value=20, step=1)
            unit_cost = c6.number_input("進貨單價", min_value=0.0, value=float(cost_map[selected_prod]), step=1.0)
            notes = st.text_input("備註", value="網頁系統補貨入庫")
            po_submit = st.form_submit_button("✅ 確認進貨入庫")

            if po_submit:
                conn = get_connection()
                try:
                    cur = conn.cursor()
                    po_no = generate_next_doc_no("PO", "purchase_orders", "po_number", po_date, cur=cur)
                    cur.execute(
                        """
                        INSERT INTO purchase_orders (po_number, supplier_id, order_date, status, notes)
                        VALUES (%s, %s, %s, '已入庫', %s)
                        """,
                        (po_no, int(sup_map[sup_name]), po_date, notes.strip()),
                    )
                    po_id = cur.lastrowid
                    cur.execute(
                        """
                        INSERT INTO purchase_order_items (po_id, product_id, quantity, unit_cost)
                        VALUES (%s, %s, %s, %s)
                        """,
                        (po_id, int(prod_map[selected_prod]), int(qty), float(unit_cost)),
                    )
                    conn.commit()
                    st.success(f"進貨單 {po_no} 已入庫！MySQL Trigger 已自動增加庫存 {qty} 件，並寫入關聯單號 {po_no} 流水帳。")
                    st.rerun()
                except Error as e:
                    conn.rollback()
                    if e.errno == 1644 or "1644" in str(e):
                        st.error(f"❌ {e.msg}")
                    elif "Duplicate entry" in str(e) or "1062" in str(e):
                        st.error("❌ 單號重複，或違反複合主鍵 (po_id, product_id)（同一進貨單不可重複輸入相同商品）。")
                    else:
                        st.error(f"進貨失敗：{e}")
                finally:
                    conn.close()

    with st.expander("➕ 新增供應商"):
        with st.form("add_supplier_form"):
            sc1, sc2, sc3 = st.columns(3)
            s_name = sc1.text_input("供應商名稱")
            s_contact = sc2.text_input("聯絡人")
            s_phone = sc3.text_input("電話")
            sc4, sc5 = st.columns(2)
            s_email = sc4.text_input("Email")
            s_addr = sc5.text_input("地址")
            if st.form_submit_button("✅ 新增供應商"):
                if not s_name.strip():
                    st.warning("請填寫供應商名稱。")
                else:
                    conn = get_connection()
                    try:
                        cur = conn.cursor()
                        cur.execute(
                            """
                            INSERT INTO suppliers (supplier_name, contact_person, phone, email, address)
                            VALUES (%s, %s, %s, %s, %s)
                            """,
                            (s_name.strip(), s_contact.strip() or None, s_phone.strip() or None, s_email.strip() or None, s_addr.strip() or None),
                        )
                        conn.commit()
                        st.success(f"已新增供應商：{s_name}")
                        st.rerun()
                    except Error as e:
                        conn.rollback()
                        st.error(f"新增失敗：{e}")
                    finally:
                        conn.close()

    st.subheader("歷史進貨單紀錄")
    df_po_list = run_query("""
        SELECT po.po_number AS 進貨單號, s.supplier_name AS 供應商, po.order_date AS 日期,
               p.product_name AS 商品, poi.quantity AS 數量, poi.unit_cost AS 單價,
               (poi.quantity * poi.unit_cost) AS 小計, po.status AS 狀態
        FROM purchase_orders po
        JOIN suppliers s ON po.supplier_id = s.supplier_id
        JOIN purchase_order_items poi ON po.po_id = poi.po_id
        JOIN products p ON poi.product_id = p.product_id
        ORDER BY po.order_date DESC, po.po_id DESC
    """)
    st.dataframe(df_po_list, use_container_width=True, hide_index=True)

# ==========================================
# 分頁 4：銷貨出庫 (觸發 trg_after_sale_insert 與禁止超賣檢查)
# ==========================================
with tab4:
    st.subheader("開立銷貨單（自動扣減庫存，庫存不足將由資料庫阻擋）")
    df_cus = run_query("SELECT customer_id, customer_name FROM customers ORDER BY customer_id")
    df_p2 = run_query("SELECT product_id, sku, product_name, selling_price, current_stock FROM products WHERE is_active = 1 ORDER BY product_id")
    cus_map = dict(zip(df_cus["customer_name"], df_cus["customer_id"]))
    prod_labels2 = [
        f"{r['sku']} - {r['product_name']} (現有庫存: {int(r['current_stock'])})"
        for _, r in df_p2.iterrows()
    ]
    prod_map2 = dict(zip(prod_labels2, df_p2["product_id"]))
    price_map = dict(zip(prod_labels2, df_p2["selling_price"]))

    if df_cus.empty or df_p2.empty:
        st.warning("請先確認已有客戶與上架商品資料。")
    else:
        preview_so_no = generate_next_doc_no("SO", "sales_orders", "so_number", today_tw())
        st.caption("單號編碼規則：`SO-YYYYMM-NNN`（系統依銷貨月份自動流水編號，並與流水帳「關聯單號」完全一致）")
        with st.form("so_form"):
            c1, c2, c3, c4 = st.columns(4)
            c1.text_input(
                "銷貨單號（系統固定）",
                value=preview_so_no,
                disabled=True,
                help="鎖定由系統依銷貨日期自動配號（SO-YYYYMM-NNN），送出後自動同步至流水帳關聯單號",
            )
            cus_name = c2.selectbox("客戶", list(cus_map.keys()))
            pay_method = c3.selectbox("付款方式", ["現金", "信用卡", "轉帳", "月結"])
            so_date = c4.date_input("銷貨日期", value=today_tw())

            c5, c6, c7 = st.columns(3)
            selected_prod2 = c5.selectbox("銷售商品", prod_labels2)
            so_qty = c6.number_input("銷售數量", min_value=1, value=5, step=1)
            unit_price = c7.number_input("銷售單價", min_value=0.0, value=float(price_map[selected_prod2]), step=1.0)
            so_notes = st.text_input("備註", value="網頁系統銷貨出庫")
            so_submit = st.form_submit_button("✅ 確認銷貨出庫")

            if so_submit:
                conn = get_connection()
                try:
                    cur = conn.cursor()
                    so_no = generate_next_doc_no("SO", "sales_orders", "so_number", so_date, cur=cur)
                    cur.execute(
                        """
                        INSERT INTO sales_orders (so_number, customer_id, order_date, payment_method, status, notes)
                        VALUES (%s, %s, %s, %s, '已出貨', %s)
                        """,
                        (so_no, int(cus_map[cus_name]), so_date, pay_method, so_notes.strip()),
                    )
                    so_id = cur.lastrowid
                    cur.execute(
                        """
                        INSERT INTO sales_order_items (so_id, product_id, quantity, unit_price)
                        VALUES (%s, %s, %s, %s)
                        """,
                        (so_id, int(prod_map2[selected_prod2]), int(so_qty), float(unit_price)),
                    )
                    conn.commit()
                    st.success(f"銷貨單 {so_no} 已出貨！MySQL Trigger 已自動扣減庫存 {so_qty} 件，並寫入關聯單號 {so_no} 流水帳。")
                    st.rerun()
                except Error as e:
                    conn.rollback()
                    if e.errno == 1644 or "1644" in str(e):
                        st.error(f"❌ {e.msg}")
                    elif "CHECK" in str(e) or "3819" in str(e) or "4025" in str(e):
                        st.error("❌ 庫存不足！資料庫的 CHECK (current_stock >= 0) 約束已自動阻擋此筆超賣交易。")
                    elif "Duplicate entry" in str(e) or "1062" in str(e):
                        st.error("❌ 單號重複，或違反複合主鍵 (so_id, product_id)（同一銷貨單不可重複輸入相同商品）。")
                    else:
                        st.error(f"銷貨失敗：{e}")
                finally:
                    conn.close()

    with st.expander("➕ 新增客戶"):
        with st.form("add_customer_form"):
            cc1, cc2, cc3 = st.columns(3)
            c_name = cc1.text_input("客戶名稱")
            c_type = cc2.selectbox("客戶類型", ["個人散客", "企業客戶", "學校機關"])
            c_phone = cc3.text_input("電話")
            cc4, cc5 = st.columns(2)
            c_email = cc4.text_input("Email")
            c_addr = cc5.text_input("地址")
            if st.form_submit_button("✅ 新增客戶"):
                if not c_name.strip():
                    st.warning("請填寫客戶名稱。")
                else:
                    conn = get_connection()
                    try:
                        cur = conn.cursor()
                        cur.execute(
                            """
                            INSERT INTO customers (customer_name, customer_type, phone, email, address)
                            VALUES (%s, %s, %s, %s, %s)
                            """,
                            (c_name.strip(), c_type, c_phone.strip() or None, c_email.strip() or None, c_addr.strip() or None),
                        )
                        conn.commit()
                        st.success(f"已新增客戶：{c_name}")
                        st.rerun()
                    except Error as e:
                        conn.rollback()
                        st.error(f"新增失敗：{e}")
                    finally:
                        conn.close()

    st.subheader("歷史銷貨單紀錄")
    df_so_list = run_query("""
        SELECT so.so_number AS 銷貨單號, c.customer_name AS 客戶, so.order_date AS 日期,
               so.payment_method AS 付款方式, p.product_name AS 商品,
               soi.quantity AS 數量, soi.unit_price AS 單價,
               (soi.quantity * soi.unit_price) AS 小計, so.status AS 狀態
        FROM sales_orders so
        JOIN customers c ON so.customer_id = c.customer_id
        JOIN sales_order_items soi ON so.so_id = soi.so_id
        JOIN products p ON soi.product_id = p.product_id
        ORDER BY so.order_date DESC, so.so_id DESC
    """)
    st.dataframe(df_so_list, use_container_width=True, hide_index=True)

# ==========================================
# 分頁 5：庫存異動流水帳
# ==========================================
with tab5:
    st.subheader("庫存異動流水帳 (inventory_transactions)")
    tx_filter = st.selectbox("篩選異動類型", ["全部", "進貨入庫", "銷貨出庫", "盤點調整", "退貨入庫"])

    if tx_filter == "全部":
        df_tx = run_query("""
            SELECT t.tx_id AS 異動編號, t.tx_date AS 異動時間, p.sku AS 料號,
                   p.product_name AS 品名, t.tx_type AS 異動類型,
                   t.quantity_change AS 異動數量, t.reference_no AS 關聯單號, t.remark AS 備註
            FROM inventory_transactions t
            JOIN products p ON t.product_id = p.product_id
            ORDER BY t.tx_id DESC
        """)
    else:
        df_tx = run_query(
            """
            SELECT t.tx_id AS 異動編號, t.tx_date AS 異動時間, p.sku AS 料號,
                   p.product_name AS 品名, t.tx_type AS 異動類型,
                   t.quantity_change AS 異動數量, t.reference_no AS 關聯單號, t.remark AS 備註
            FROM inventory_transactions t
            JOIN products p ON t.product_id = p.product_id
            WHERE t.tx_type = %s
            ORDER BY t.tx_id DESC
            """,
            (tx_filter,),
        )
    st.caption(f"共 {len(df_tx)} 筆異動紀錄")
    st.dataframe(df_tx, use_container_width=True, hide_index=True)
