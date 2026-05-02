import sqlite3
import os
from flask import Flask, render_template, request, redirect, url_for, flash
from datetime import date

app = Flask(__name__)
app.secret_key = 'campus_market_secret_2024'

# Use absolute path so it works both locally and on Render
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'market.db')


# ──────────────────────────────────────────────
# Database helpers
# ──────────────────────────────────────────────

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create tables, views, and seed initial data (only once)."""
    conn = get_db()
    c = conn.cursor()

    # ── Tables ──────────────────────────────────
    c.executescript("""
        CREATE TABLE IF NOT EXISTS user (
            user_id   TEXT PRIMARY KEY,
            user_name TEXT NOT NULL,
            phone     TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS item (
            item_id   TEXT PRIMARY KEY,
            item_name TEXT NOT NULL,
            category  TEXT NOT NULL,
            price     REAL NOT NULL,
            status    INTEGER NOT NULL DEFAULT 0,
            seller_id TEXT NOT NULL REFERENCES user(user_id)
        );

        CREATE TABLE IF NOT EXISTS orders (
            order_id   TEXT PRIMARY KEY,
            item_id    TEXT NOT NULL UNIQUE REFERENCES item(item_id),
            buyer_id   TEXT NOT NULL REFERENCES user(user_id),
            order_date TEXT NOT NULL
        );
    """)

    # ── Views (drop-and-recreate so they stay current) ──
    c.executescript("""
        DROP VIEW IF EXISTS sold_items_view;
        CREATE VIEW sold_items_view AS
            SELECT i.item_name, o.buyer_id
            FROM item i
            JOIN orders o ON i.item_id = o.item_id;

        DROP VIEW IF EXISTS unsold_items_view;
        CREATE VIEW unsold_items_view AS
            SELECT item_id, item_name, category, price
            FROM item
            WHERE status = 0;
    """)

    # ── Seed data (only if user table is empty) ──
    if c.execute("SELECT COUNT(*) FROM user").fetchone()[0] == 0:
        c.executemany("INSERT INTO user VALUES (?,?,?)", [
            ('u001', 'ZhangSan', '13800000001'),
            ('u002', 'LiSi',     '13800000002'),
            ('u003', 'WangWu',   '13800000003'),
            ('u004', 'ZhaoLiu',  '13800000004'),
        ])
        c.executemany("INSERT INTO item VALUES (?,?,?,?,?,?)", [
            ('i001', 'CalculusBook',    'Book',        20,  0, 'u001'),
            ('i002', 'DeskLamp',        'DailyGoods',  35,  1, 'u002'),
            ('i003', 'Microcontroller', 'Electronics', 80,  0, 'u001'),
            ('i004', 'Chair',           'Furniture',   50,  1, 'u003'),
            ('i005', 'WaterBottle',     'DailyGoods',  15,  0, 'u004'),
        ])
        # Initial orders from the assignment PDF
        c.executemany("INSERT INTO orders VALUES (?,?,?,?)", [
            ('o001', 'i002', 'u001', '2024-05-01'),
            ('o002', 'i004', 'u002', '2024-05-03'),
        ])
        conn.commit()

    conn.close()


# Initialise on startup
init_db()


# ──────────────────────────────────────────────
# Routes
# ──────────────────────────────────────────────

@app.route('/')
def index():
    conn = get_db()
    stats = {
        'total_items':  conn.execute("SELECT COUNT(*) FROM item").fetchone()[0],
        'total_users':  conn.execute("SELECT COUNT(*) FROM user").fetchone()[0],
        'total_orders': conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0],
        'unsold':       conn.execute("SELECT COUNT(*) FROM item WHERE status=0").fetchone()[0],
    }
    conn.close()
    return render_template('index.html', stats=stats)


# ── Users ──────────────────────────────────────
@app.route('/users')
def users():
    conn = get_db()
    rows = conn.execute("SELECT * FROM user ORDER BY user_id").fetchall()
    conn.close()
    return render_template('users.html', users=rows)


# ── Orders ─────────────────────────────────────
@app.route('/orders')
def orders():
    conn = get_db()
    rows = conn.execute("""
        SELECT o.order_id, o.item_id, i.item_name,
               o.buyer_id, u.user_name AS buyer_name, o.order_date
        FROM orders o
        JOIN item  i ON o.item_id  = i.item_id
        JOIN user  u ON o.buyer_id = u.user_id
        ORDER BY o.order_id
    """).fetchall()
    conn.close()
    return render_template('orders.html', orders=rows)


# ── Items (main feature page) ──────────────────
@app.route('/items')
def items():
    conn = get_db()

    # Full item list with seller name
    all_items = conn.execute("""
        SELECT i.*, u.user_name AS seller_name
        FROM item i
        LEFT JOIN user u ON i.seller_id = u.user_id
        ORDER BY i.item_id
    """).fetchall()

    # All users (for buy / add forms)
    all_users = conn.execute("SELECT * FROM user ORDER BY user_id").fetchall()

    # ── Query results ──
    query_type  = request.args.get('query', '')
    query_title   = ''
    query_results = None
    query_columns = []

    if query_type == 'unsold':
        query_results = conn.execute("SELECT * FROM unsold_items_view").fetchall()
        query_title   = '查询结果：所有未售出商品 (status = 0)'
        query_columns = ['item_id', 'item_name', 'category', 'price']

    elif query_type == 'price_gt30':
        query_results = conn.execute(
            "SELECT item_id, item_name, category, price, status FROM item WHERE price > 30"
        ).fetchall()
        query_title   = '查询结果：价格大于 30 的商品'
        query_columns = ['item_id', 'item_name', 'category', 'price', 'status']

    elif query_type == 'daily_goods':
        query_results = conn.execute(
            "SELECT item_id, item_name, category, price, status FROM item WHERE category = 'DailyGoods'"
        ).fetchall()
        query_title   = "查询结果：DailyGoods 类商品"
        query_columns = ['item_id', 'item_name', 'category', 'price', 'status']

    elif query_type == 'u001_items':
        query_results = conn.execute(
            "SELECT item_id, item_name, category, price, status FROM item WHERE seller_id = 'u001'"
        ).fetchall()
        query_title   = '查询结果：u001 (ZhangSan) 发布的所有商品'
        query_columns = ['item_id', 'item_name', 'category', 'price', 'status']

    elif query_type == 'sold_with_buyer':
        query_results = conn.execute("""
            SELECT i.item_id, i.item_name, o.buyer_id, u.user_name AS buyer_name, o.order_date
            FROM item  i
            JOIN orders o ON i.item_id  = o.item_id
            JOIN user   u ON o.buyer_id = u.user_id
        """).fetchall()
        query_title   = '连接查询：已售商品 + 买家姓名'
        query_columns = ['item_id', 'item_name', 'buyer_id', 'buyer_name', 'order_date']

    elif query_type == 'order_detail':
        query_results = conn.execute("""
            SELECT o.order_id, i.item_name, u.user_name AS buyer_name, o.order_date
            FROM orders o
            JOIN item  i ON o.item_id  = i.item_id
            JOIN user  u ON o.buyer_id = u.user_id
        """).fetchall()
        query_title   = '连接查询：每个订单详情（商品名 + 买家名 + 日期）'
        query_columns = ['order_id', 'item_name', 'buyer_name', 'order_date']

    elif query_type == 'u001_sold_check':
        query_results = conn.execute("""
            SELECT i.item_id, i.item_name,
                   CASE WHEN i.status = 1 THEN '已购买 ✓' ELSE '未购买' END AS purchase_status,
                   COALESCE(o.buyer_id, '-') AS buyer_id
            FROM item i
            LEFT JOIN orders o ON i.item_id = o.item_id
            WHERE i.seller_id = 'u001'
        """).fetchall()
        query_title   = '连接查询：u001 卖家商品是否被购买'
        query_columns = ['item_id', 'item_name', 'purchase_status', 'buyer_id']

    elif query_type == 'sold_view':
        query_results = conn.execute("SELECT * FROM sold_items_view").fetchall()
        query_title   = '视图查询：sold_items_view（已售商品名 + 买家ID）'
        query_columns = ['item_name', 'buyer_id']

    elif query_type == 'unsold_view':
        query_results = conn.execute("SELECT * FROM unsold_items_view").fetchall()
        query_title   = '视图查询：unsold_items_view（未售商品）'
        query_columns = ['item_id', 'item_name', 'category', 'price']

    # ── Aggregate stats (always shown) ──
    total_count = conn.execute("SELECT COUNT(*) AS cnt FROM item").fetchone()['cnt']
    avg_price   = conn.execute("SELECT ROUND(AVG(price), 2) AS avg FROM item").fetchone()['avg']
    by_category = conn.execute(
        "SELECT category, COUNT(*) AS cnt FROM item GROUP BY category ORDER BY cnt DESC"
    ).fetchall()
    top_seller  = conn.execute("""
        SELECT i.seller_id, u.user_name, COUNT(*) AS cnt
        FROM item i JOIN user u ON i.seller_id = u.user_id
        GROUP BY i.seller_id
        ORDER BY cnt DESC LIMIT 1
    """).fetchone()

    conn.close()

    return render_template('items.html',
        items         = all_items,
        all_users     = all_users,
        query_type    = query_type,
        query_title   = query_title,
        query_results = query_results,
        query_columns = query_columns,
        total_count   = total_count,
        avg_price     = avg_price,
        by_category   = by_category,
        top_seller    = top_seller,
    )


# ── Data operations ────────────────────────────

@app.route('/items/add', methods=['POST'])
def add_item():
    iid   = request.form.get('item_id',   '').strip()
    iname = request.form.get('item_name', '').strip()
    cat   = request.form.get('category',  '').strip()
    price = request.form.get('price',     '').strip()
    sid   = request.form.get('seller_id', '').strip()

    if not all([iid, iname, cat, price, sid]):
        flash('所有字段均为必填项！', 'danger')
        return redirect(url_for('items'))

    try:
        price = float(price)
        if price < 0:
            raise ValueError
    except ValueError:
        flash('价格必须为非负数字！', 'danger')
        return redirect(url_for('items'))

    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO item (item_id, item_name, category, price, status, seller_id) VALUES (?,?,?,?,0,?)",
            (iid, iname, cat, price, sid)
        )
        conn.commit()
        flash(f'✅ 商品 [{iid}] {iname} 添加成功！', 'success')
    except sqlite3.IntegrityError as e:
        flash(f'❌ 添加失败：{e}', 'danger')
    finally:
        conn.close()
    return redirect(url_for('items'))


@app.route('/items/update_price', methods=['POST'])
def update_price():
    iid       = request.form.get('item_id',   '').strip()
    new_price = request.form.get('new_price', '').strip()

    try:
        new_price = float(new_price)
        if new_price < 0:
            raise ValueError
    except ValueError:
        flash('价格必须为非负数字！', 'danger')
        return redirect(url_for('items'))

    conn = get_db()
    result = conn.execute("UPDATE item SET price=? WHERE item_id=?", (new_price, iid))
    conn.commit()
    if result.rowcount:
        flash(f'✅ 商品 [{iid}] 价格已更新为 {new_price} 元', 'success')
    else:
        flash(f'❌ 未找到商品 ID：{iid}', 'warning')
    conn.close()
    return redirect(url_for('items'))


@app.route('/items/delete/<item_id>', methods=['POST'])
def delete_item(item_id):
    conn = get_db()
    row = conn.execute("SELECT * FROM item WHERE item_id=?", (item_id,)).fetchone()
    if not row:
        flash(f'❌ 商品 [{item_id}] 不存在', 'danger')
    elif row['status'] == 1:
        flash(f'❌ 商品 [{item_id}] 已售出，不允许删除！', 'danger')
    else:
        conn.execute("DELETE FROM item WHERE item_id=?", (item_id,))
        conn.commit()
        flash(f'✅ 商品 [{item_id}] 已成功删除', 'success')
    conn.close()
    return redirect(url_for('items'))


@app.route('/items/buy/<item_id>', methods=['POST'])
def buy_item(item_id):
    buyer_id = request.form.get('buyer_id', '').strip()
    if not buyer_id:
        flash('❌ 请提供买家 ID', 'danger')
        return redirect(url_for('items'))

    conn = get_db()
    # Use BEGIN IMMEDIATE for write-lock: prevents race conditions
    conn.isolation_level = None   # switch to manual-commit mode
    try:
        conn.execute("BEGIN IMMEDIATE")

        item = conn.execute(
            "SELECT * FROM item WHERE item_id=?", (item_id,)
        ).fetchone()
        if not item:
            conn.execute("ROLLBACK")
            flash(f'❌ 商品 [{item_id}] 不存在', 'danger')
            return redirect(url_for('items'))

        if item['status'] == 1:
            conn.execute("ROLLBACK")
            flash('⚠️ 该商品已售出，无法购买！', 'warning')
            return redirect(url_for('items'))

        buyer = conn.execute(
            "SELECT * FROM user WHERE user_id=?", (buyer_id,)
        ).fetchone()
        if not buyer:
            conn.execute("ROLLBACK")
            flash(f'❌ 买家 ID [{buyer_id}] 不存在，请使用已注册用户', 'danger')
            return redirect(url_for('items'))

        if buyer_id == item['seller_id']:
            conn.execute("ROLLBACK")
            flash('⚠️ 不能购买自己发布的商品！', 'warning')
            return redirect(url_for('items'))

        # Generate a unique order_id
        max_row = conn.execute(
            "SELECT order_id FROM orders ORDER BY order_id DESC LIMIT 1"
        ).fetchone()
        if max_row:
            last_num = int(max_row['order_id'][1:])
        else:
            last_num = 0
        order_id = f'o{last_num + 1:03d}'

        today = date.today().strftime('%Y-%m-%d')

        conn.execute(
            "INSERT INTO orders (order_id, item_id, buyer_id, order_date) VALUES (?,?,?,?)",
            (order_id, item_id, buyer_id, today)
        )
        conn.execute("UPDATE item SET status=1 WHERE item_id=?", (item_id,))
        conn.execute("COMMIT")

        flash(f'✅ 购买成功！订单号：{order_id}，买家：{buyer["user_name"]}，商品：{item["item_name"]}', 'success')

    except sqlite3.Error as e:
        try:
            conn.execute("ROLLBACK")
        except Exception:
            pass
        flash(f'❌ 购买失败（数据库错误）：{e}', 'danger')
    finally:
        conn.close()

    return redirect(url_for('items'))


if __name__ == '__main__':
    app.run(debug=True)
