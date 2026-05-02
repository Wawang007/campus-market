# 校园二手交易平台 — 数据库课程大作业

## 在线访问网址

> **部署后填入：** `https://your-app-name.onrender.com`

---

## 一、项目结构

```
campus_market/
├── app.py                  # Flask 主程序（路由 + DB 操作）
├── market.db               # SQLite 数据库（首次运行自动生成）
├── requirements.txt        # 依赖：flask, gunicorn
└── templates/
    ├── base.html           # 基础模板（Bootstrap 5 导航）
    ├── index.html          # 首页（统计概览 + 导航卡片）
    ├── items.html          # 商品页（增删改查 + 所有查询）
    ├── users.html          # 用户列表
    └── orders.html         # 订单列表
```

---

## 二、本地运行步骤

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 启动开发服务器
python app.py

# 3. 浏览器访问
http://127.0.0.1:5000
```

首次启动时，`app.py` 会自动调用 `init_db()` 创建 `market.db` 并插入初始数据。

---

## 三、部署到 Render（免费）获得公网地址

### 步骤 1：上传代码到 GitHub

```bash
git init
git add .
git commit -m "initial commit"
# 在 GitHub 创建新仓库，然后：
git remote add origin https://github.com/<你的用户名>/<仓库名>.git
git push -u origin main
```

### 步骤 2：在 Render 创建 Web Service

1. 登录 [render.com](https://render.com)，点击 **New → Web Service**
2. 连接你的 GitHub 仓库
3. 填写配置：

| 字段 | 值 |
|------|----|
| **Name** | campus-market（自定义） |
| **Runtime** | Python 3 |
| **Build Command** | `pip install -r requirements.txt` |
| **Start Command** | `gunicorn app:app` |
| **Instance Type** | Free |

4. 点击 **Create Web Service**，等待部署完成（约 2 分钟）
5. 部署成功后，Render 会提供形如 `https://campus-market-xxxx.onrender.com` 的网址

### 步骤 3：SQLite 数据持久化说明

- Render 免费实例的文件系统是**临时的**（重启后数据重置）
- 但 `init_db()` 会在每次启动时自动重建表和初始数据，演示功能不受影响
- 如需持久化：在 Render 后台添加 **Disk**（$0.25/GB/月），挂载路径设为 `/data`，修改 `DB_PATH = '/data/market.db'`

---

## 四、功能清单

### 数据库表

| 表名 | 主键 | 说明 |
|------|------|------|
| `user` | user_id (TEXT) | 用户信息 |
| `item` | item_id (TEXT) | 商品信息，含外键 seller_id |
| `orders` | order_id (TEXT) | 订单，item_id UNIQUE，双外键 |

### 视图

| 视图名 | 内容 |
|--------|------|
| `sold_items_view` | 已售商品名 + 买家ID |
| `unsold_items_view` | 未售商品 item_id/name/category/price |

### 数据操作（均通过页面真实修改 DB）

- 插入新商品（默认示例：i006 Wireless Mouse）
- 修改商品价格（如将 i001 改为 180）
- 删除未售出商品（status=0 才允许删除）

### 查询功能

**基本查询：**
1. 所有未售出商品（status=0）
2. 价格大于 30 的商品
3. DailyGoods 类商品
4. u001 发布的商品

**连接查询：**
1. 已售商品 + 买家姓名（JOIN user）
2. 订单详情：商品名 + 买家名 + 日期
3. u001 卖家商品购买情况（LEFT JOIN）

**聚合统计：**
1. 商品总数
2. 各类别商品数量（GROUP BY category）
3. 商品平均价格
4. 发布最多商品的用户

---

## 五、安全性简答（作业第八部分）

### 1. 如何防止普通用户删除数据？

本项目采用**状态约束 + 业务逻辑双重防护**：
- "删除"按钮仅对 `status=0`（未售出）商品显示；已售商品无删除入口
- 后端路由 `/items/delete/<id>` 会再次检查 `status`，即使绕过前端也无法删除已售商品
- 生产环境可在此路由前加 `session` 验证（如管理员密码登录），将删除功能移至专属管理页，限制普通访客无法访问

### 2. 如何限制用户只能查询数据？

- 视图（`sold_items_view`、`unsold_items_view`）封装了查询逻辑，用户只能通过视图查询，无法直接修改底层表
- 普通查询接口均为 GET 请求，无写权限；所有 INSERT/UPDATE/DELETE 操作均在独立的 POST 路由中，可单独加权限校验
- Flask 路由可配合 `Flask-Login` 实现角色区分（管理员 vs 普通用户），普通用户只允许访问 GET 路由

---

## 六、并发与恢复简答（作业第九部分）

### 1. 两个用户同时购买同一商品会出现什么问题？

若不加锁：用户 A 和用户 B 同时读取商品状态均为 `status=0`（未售出），
都通过检查，先后向 `orders` 表插入记录，导致同一商品被卖出两次（**超卖**）。
由于 `orders.item_id` 有 `UNIQUE` 约束，第二次插入会抛出 IntegrityError，
但仍可能造成数据不一致（状态已被第一次更新为 1）。

### 2. 如何解决（加锁/事务）？

本项目在 `buy_item` 函数中使用了：
```python
conn.execute("BEGIN IMMEDIATE")
```
`BEGIN IMMEDIATE` 会在事务开始时获得**写锁**，确保同一时刻只有一个购买操作可以进行。
完整流程：
1. `BEGIN IMMEDIATE` → 获取写锁
2. 重新读取 `status`（而不依赖事务外读取的结果）
3. `status != 0` → `ROLLBACK` + 提示已售出
4. `status == 0` → `INSERT orders` + `UPDATE item status=1` → `COMMIT`

此机制在 SQLite 单文件数据库上能有效防止超卖。

### 3. 系统崩溃如何恢复订单数据？

SQLite 支持**原子提交（WAL 模式）**：
- 默认启用 Write-Ahead Log，崩溃前未提交的事务会自动回滚，已提交的数据不丢失
- 可开启 `PRAGMA journal_mode=WAL;` 提升并发读写性能
- 定期备份：`cp market.db market_backup_$(date +%F).db`
- 部署在 Render 时，可使用 Render Disk + 定时脚本将数据库文件异地备份到对象存储（如 AWS S3）

---

## 七、截图（部署后替换）

| 页面 | 截图 |
|------|------|
| 首页 | [首页截图占位] |
| 商品列表 | [商品列表截图占位] |
| 购买商品 | [购买弹窗截图占位] |
| 查询结果 | [查询结果截图占位] |
| 订单列表 | [订单列表截图占位] |
| 用户列表 | [用户列表截图占位] |
