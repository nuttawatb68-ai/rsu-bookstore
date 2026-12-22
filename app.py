"""
app.py — ระบบจัดการร้านหนังสือครบวงจร (Python Flask)
รองรับ 3 บทบาทตามผังสิทธิ์ในสไลด์ + พอร์ทัลนักศึกษา:
  - manager : ผู้จัดการร้าน (เข้าถึงได้ทุกเมนู เพิ่ม/แก้/ลบหนังสือ เติมสต็อก จัดการข้อมูลหลัก ปรับแต้ม ยกเลิกบิลขาย)
  - staff   : พนักงานขายหน้าร้าน (POS, ดูสต็อกหนังสืออย่างเดียว, จัดการการจอง, จัดการสมาชิกพื้นฐาน, ดูรายงาน)
  - student : นักศึกษา/สมาชิก (ค้นหาหนังสือ, ดูแต้มสะสม, ประวัติซื้อ/ใบเสร็จ, จองออนไลน์, แก้ข้อมูลส่วนตัว)
"""
from __future__ import annotations

import csv
import io
import os
import re
import secrets
from datetime import datetime, timedelta
from functools import wraps

from flask import (
    Flask,
    Response,
    abort,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

import config
import db
import init_db

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
app = Flask(
    __name__,
    template_folder=os.path.join(ROOT_DIR, "templates"),
    static_folder=os.path.join(ROOT_DIR, "static"),
)
app.secret_key = config.SECRET_KEY
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=bool(os.getenv("VERCEL")),
)

_DB_BOOTSTRAPPED = False
_LAST_BOOT_ERROR = ""
STAFF_ROLES = ("staff", "manager")


def _ensure_bootstrapped():
    """สร้างตาราง + migration + seed อัตโนมัติครั้งแรกต่อโปรเซส"""
    global _DB_BOOTSTRAPPED, _LAST_BOOT_ERROR
    if _DB_BOOTSTRAPPED and (db.is_tidb() or os.path.exists(config.SQLITE_PATH)):
        return
    try:
        init_db.ensure_schema_and_seed()
        _DB_BOOTSTRAPPED = True
        _LAST_BOOT_ERROR = ""
    except Exception as exc:
        _LAST_BOOT_ERROR = str(exc)
        app.logger.error("Database bootstrap error: %s", exc)


app.teardown_appcontext(db.close_db)


@app.before_request
def before_each_request():
    if request.endpoint == "static":
        return
    _ensure_bootstrapped()
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(24)

    g.user = None
    uid = session.get("user_id")
    if uid:
        try:
            g.user = db.query_one(
                "SELECT customer_id, name, phone, points, student_code, role FROM Customer WHERE customer_id = ?",
                (uid,),
            )
        except Exception:
            g.user = None


# ---------------------------------------------------------------------------
# Error Handlers (หน้าแสดงข้อผิดพลาดดีไซน์เดียวกับทั้งเว็บ)
# ---------------------------------------------------------------------------
@app.errorhandler(400)
@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(500)
def handle_error(err):
    code = getattr(err, "code", 500)
    titles = {
        400: "คำขอไม่ถูกต้อง",
        403: "ไม่มีสิทธิ์เข้าถึงหน้านี้",
        404: "ไม่พบหน้าที่ต้องการ",
        500: "เกิดข้อผิดพลาดภายในระบบ",
    }
    desc = getattr(err, "description", "")
    if code == 500 and _LAST_BOOT_ERROR:
        desc = f"ตรวจสอบการตั้งค่าฐานข้อมูล: {_LAST_BOOT_ERROR}"
    if request.path.startswith("/api/"):
        return jsonify({"ok": False, "error": desc or titles.get(code, "Error")}), code
    return render_template("error.html", code=code, title=titles.get(code, "Error"), message=desc), code


# ---------------------------------------------------------------------------
# Template Context Globals & Security Helpers
# ---------------------------------------------------------------------------
@app.context_processor
def inject_globals():
    low_stock_count = 0
    pending_res_count = 0
    if _DB_BOOTSTRAPPED:
        try:
            r1 = db.query_one("SELECT COUNT(*) AS cnt FROM Book WHERE stock_qty <= min_stock")
            low_stock_count = int(r1["cnt"]) if r1 else 0
            r2 = db.query_one("SELECT COUNT(*) AS cnt FROM Reservation WHERE status IN ('PENDING', 'READY')")
            pending_res_count = int(r2["cnt"]) if r2 else 0
        except Exception:
            pass
    user = g.get("user")
    return {
        "shop_name": config.SHOP_NAME,
        "shop_subtitle": config.SHOP_SUBTITLE,
        "shop_address": config.SHOP_ADDRESS,
        "shop_phone": config.SHOP_PHONE,
        "shop_email": config.SHOP_EMAIL,
        "shop_tax_id": config.SHOP_TAX_ID,
        "team_members": config.TEAM_MEMBERS,
        "course_label": config.COURSE_LABEL,
        "pts_baht": config.POINTS_BAHT_PER_POINT,
        "pts_step": config.POINTS_REDEEM_STEP,
        "pts_discount": config.POINTS_DISCOUNT_PER_STEP,
        "status_labels": config.RESERVATION_STATUSES,
        "role_labels": config.ROLE_LABELS,
        "db_engine": db.get_db_engine(),
        "show_demo": config.SHOW_DEMO_ACCOUNTS,
        "csrf_token": session.get("csrf_token", ""),
        "current_user": user,
        "is_backoffice": bool(user and user["role"] in STAFF_ROLES),
        "is_manager": bool(user and user["role"] == "manager"),
        "nav_low_stock": low_stock_count,
        "nav_pending_res": pending_res_count,
        "current_year": datetime.now().year,
    }


def verify_csrf():
    token = (
        request.form.get("csrf_token")
        or request.headers.get("X-CSRF-Token")
        or (request.get_json(silent=True) or {}).get("csrf_token")
    )
    if not token or not secrets.compare_digest(str(token), str(session.get("csrf_token", ""))):
        abort(400, description="CSRF token ไม่ถูกต้อง กรุณารีเฟรชหน้าเว็บแล้วลองใหม่อีกครั้ง")


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not g.user:
            flash("กรุณาเข้าสู่ระบบก่อนใช้งานหน้านี้", "warning")
            return redirect(url_for("login", next=request.path))
        return fn(*args, **kwargs)
    return wrapper


def staff_required(fn):
    """อนุญาตทั้งพนักงานขาย (staff) และผู้จัดการร้าน (manager)"""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not g.user:
            flash("หน้านี้สำหรับพนักงานและผู้จัดการร้าน กรุณาเข้าสู่ระบบ", "warning")
            return redirect(url_for("login", next=request.path))
        if g.user["role"] not in STAFF_ROLES:
            flash("คุณไม่มีสิทธิ์เข้าถึงส่วนจัดการหน้าร้าน", "danger")
            return redirect(url_for("student_portal"))
        return fn(*args, **kwargs)
    return wrapper


def manager_required(fn):
    """อนุญาตเฉพาะผู้จัดการร้าน (manager) เท่านั้น"""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not g.user:
            flash("กรุณาเข้าสู่ระบบด้วยบัญชีผู้จัดการร้าน", "warning")
            return redirect(url_for("login", next=request.path))
        if g.user["role"] != "manager":
            flash("คำสั่งนี้สงวนสิทธิ์เฉพาะผู้จัดการร้านเท่านั้น", "danger")
            return redirect(request.referrer or url_for("dashboard"))
        return fn(*args, **kwargs)
    return wrapper


def _now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _normalize_isbn(raw: str) -> str:
    return re.sub(r"[^0-9Xx]", "", raw or "").upper()


def _safe_csv_cell(val) -> str:
    text = "" if val is None else str(val)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def _csv_response(filename: str, headers: list[str], rows: list[list]):
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    for r in rows:
        writer.writerow([_safe_csv_cell(c) for c in r])
    csv_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")
    return Response(
        csv_bytes,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _attach_authors(books: list[dict]) -> list[dict]:
    if not books:
        return books
    ids = [b["book_id"] for b in books]
    placeholders = ",".join("?" for _ in ids)
    rows = db.query_all(
        f"""SELECT ba.book_id, a.author_id, a.author_name
            FROM Book_Author ba
            JOIN Author a ON a.author_id = ba.author_id
            WHERE ba.book_id IN ({placeholders})
            ORDER BY a.author_name""",
        ids,
    )
    grouped: dict[int, list[str]] = {}
    grouped_ids: dict[int, list[int]] = {}
    for r in rows:
        grouped.setdefault(r["book_id"], []).append(r["author_name"])
        grouped_ids.setdefault(r["book_id"], []).append(r["author_id"])
    for b in books:
        names = grouped.get(b["book_id"], [])
        b["authors"] = ", ".join(names) if names else "-"
        b["author_ids"] = grouped_ids.get(b["book_id"], [])
    return books


def _search_books(q: str = "", category_id: str = "", author_id: str = "", low_only: bool = False) -> list[dict]:
    clauses = []
    params: list = []
    if q:
        q_clean = q.strip()
        like = f"%{q_clean}%"
        digits = _normalize_isbn(q_clean)
        isbn_cond = "OR REPLACE(b.isbn, '-', '') LIKE ?" if len(digits) >= 4 else ""
        clauses.append(
            f"""(b.title LIKE ? OR b.isbn LIKE ? {isbn_cond} OR c.category_name LIKE ? OR p.pub_name LIKE ?
                OR EXISTS (SELECT 1 FROM Book_Author ba
                           JOIN Author a ON a.author_id = ba.author_id
                           WHERE ba.book_id = b.book_id AND a.author_name LIKE ?))"""
        )
        params.extend([like, like])
        if len(digits) >= 4:
            params.append(f"%{digits}%")
        params.extend([like, like, like])
    if category_id and category_id.isdigit():
        clauses.append("b.category_id = ?")
        params.append(int(category_id))
    if author_id and author_id.isdigit():
        clauses.append(
            "EXISTS (SELECT 1 FROM Book_Author ba WHERE ba.book_id = b.book_id AND ba.author_id = ?)"
        )
        params.append(int(author_id))
    if low_only:
        clauses.append("b.stock_qty <= b.min_stock")

    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    books = db.query_all(
        f"""SELECT b.*, c.category_name, p.pub_name
            FROM Book b
            JOIN Category c ON c.category_id = b.category_id
            JOIN Publisher p ON p.pub_id = b.pub_id
            {where_sql}
            ORDER BY b.book_id DESC""",
        params,
    )
    return _attach_authors(books)


def _calc_points(subtotal: float, member_points: int, requested_redeem_points: int) -> dict:
    """คำนวณแต้มตามกฎธุรกิจ: ซื้อครบ 100 = 1 แต้ม, 20 แต้ม = ส่วนลด 50 บาท"""
    step = config.POINTS_REDEEM_STEP
    disc_per_step = config.POINTS_DISCOUNT_PER_STEP
    baht_per_pt = config.POINTS_BAHT_PER_POINT

    max_steps_by_points = max(0, member_points // step)
    max_steps_by_price = max(0, int(subtotal // disc_per_step))
    max_steps = min(max_steps_by_points, max_steps_by_price)

    req_steps = max(0, requested_redeem_points // step)
    used_steps = min(req_steps, max_steps)

    points_used = used_steps * step
    discount_amount = float(used_steps * disc_per_step)
    net_total = max(0.0, round(subtotal - discount_amount, 2))
    points_earned = int(net_total // baht_per_pt)
    return {
        "subtotal": round(subtotal, 2),
        "points_used": points_used,
        "discount_amount": discount_amount,
        "total_price": net_total,
        "points_earned": points_earned,
        "new_points": member_points - points_used + points_earned,
    }


# ---------------------------------------------------------------------------
# Public Routes (Catalog & Auth)
# ---------------------------------------------------------------------------
@app.route("/")
def index():
    q = request.args.get("q", "").strip()
    cat_id = request.args.get("category_id", "").strip()
    author_id = request.args.get("author_id", "").strip()
    books = _search_books(q=q, category_id=cat_id, author_id=author_id)
    categories = db.query_all("SELECT * FROM Category ORDER BY category_name")
    authors = db.query_all("SELECT * FROM Author ORDER BY author_name")
    total_row = db.query_one("SELECT COUNT(*) AS cnt FROM Book")
    total_books = int(total_row["cnt"]) if total_row else 0
    return render_template(
        "index.html",
        books=books,
        categories=categories,
        authors=authors,
        q=q,
        cat_id=cat_id,
        author_id=author_id,
        total_books=total_books,
    )


@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user and request.method == "GET":
        return redirect(url_for("dashboard" if g.user["role"] in STAFF_ROLES else "student_portal"))

    mode = request.args.get("mode", "login")
    if request.method == "POST":
        verify_csrf()
        action = request.form.get("action", "login")

        if action == "register":
            name = request.form.get("name", "").strip()
            student_code = request.form.get("student_code", "").strip()
            phone = request.form.get("phone", "").strip()
            password = request.form.get("password", "")
            if not name or not phone or len(password) < 4:
                flash("กรุณากรอกชื่อ เบอร์โทร และรหัสผ่านอย่างน้อย 4 ตัวอักษร", "danger")
                return render_template("login.html", mode="register")

            dup = db.query_one(
                "SELECT customer_id FROM Customer WHERE phone = ? OR (student_code IS NOT NULL AND student_code = ? AND ? != '')",
                (phone, student_code, student_code),
            )
            if dup:
                flash("เบอร์โทรหรือรหัสนักศึกษานี้ถูกใช้งานแล้ว", "danger")
                return render_template("login.html", mode="register")

            pw_hash = generate_password_hash(password, method="pbkdf2:sha256")
            new_id = db.execute(
                """INSERT INTO Customer (name, phone, points, student_code, password_hash, role, created_at)
                   VALUES (?, ?, 0, ?, ?, 'student', ?)""",
                (name, phone, student_code or None, pw_hash, _now_str()),
                commit=True,
            )
            session.clear()
            session["user_id"] = new_id
            session["csrf_token"] = secrets.token_urlsafe(24)
            flash(f"สมัครสมาชิกเรียบร้อย ยินดีต้อนรับคุณ {name}!", "success")
            return redirect(url_for("student_portal"))

        identifier = request.form.get("identifier", "").strip()
        password = request.form.get("password", "")
        user = db.query_one(
            "SELECT * FROM Customer WHERE student_code = ? OR phone = ?",
            (identifier, identifier),
        )
        if not user or not user.get("password_hash") or not check_password_hash(user["password_hash"], password):
            flash("รหัสผู้ใช้/รหัสนักศึกษา/เบอร์โทร หรือรหัสผ่านไม่ถูกต้อง", "danger")
            return render_template("login.html", mode="login")

        session.clear()
        session["user_id"] = user["customer_id"]
        session["csrf_token"] = secrets.token_urlsafe(24)
        role_label = config.ROLE_LABELS.get(user["role"], user["role"])
        flash(f"เข้าสู่ระบบสำเร็จ ยินดีต้อนรับ {user['name']} ({role_label})", "success")
        next_url = request.args.get("next", "")
        if next_url and next_url.startswith("/") and not next_url.startswith("//"):
            return redirect(next_url)
        return redirect(url_for("dashboard" if user["role"] in STAFF_ROLES else "student_portal"))

    return render_template("login.html", mode=mode)


@app.route("/logout")
def logout():
    session.clear()
    flash("ออกจากระบบเรียบร้อยแล้ว", "info")
    return redirect(url_for("index"))


# ---------------------------------------------------------------------------
# Student Portal (Login, Points, History, Reservations, Profile)
# ---------------------------------------------------------------------------
@app.route("/student")
@login_required
def student_portal():
    uid = g.user["customer_id"]
    orders = db.query_all(
        """SELECT o.*, (SELECT COUNT(*) FROM Order_Detail od WHERE od.order_id = o.order_id) AS item_count
           FROM Orders o
           WHERE o.customer_id = ?
           ORDER BY o.order_id DESC""",
        (uid,),
    )
    reservations = db.query_all(
        """SELECT r.*, b.title, b.isbn, b.price, c.category_name
           FROM Reservation r
           JOIN Book b ON b.book_id = r.book_id
           JOIN Category c ON c.category_id = b.category_id
           WHERE r.customer_id = ?
           ORDER BY r.reservation_id DESC""",
        (uid,),
    )
    available_books = _attach_authors(
        db.query_all(
            """SELECT b.*, c.category_name, p.pub_name
               FROM Book b
               JOIN Category c ON c.category_id = b.category_id
               JOIN Publisher p ON p.pub_id = b.pub_id
               WHERE b.stock_qty > 0
               ORDER BY b.title"""
        )
    )
    pts = int(g.user["points"])
    step = config.POINTS_REDEEM_STEP
    next_discount_progress = min(100, int(((pts % step) / step) * 100))
    pts_to_next = step - (pts % step) if pts % step != 0 else step
    redeemable_baht = (pts // step) * config.POINTS_DISCOUNT_PER_STEP
    return render_template(
        "student.html",
        orders=orders,
        reservations=reservations,
        available_books=available_books,
        next_discount_progress=next_discount_progress,
        pts_to_next=pts_to_next,
        redeemable_baht=redeemable_baht,
    )


@app.route("/student/profile", methods=["POST"])
@login_required
def student_profile_update():
    verify_csrf()
    name = request.form.get("name", "").strip()
    phone = request.form.get("phone", "").strip()
    new_password = request.form.get("new_password", "").strip()
    if not name or not phone:
        flash("กรุณากรอกชื่อและเบอร์โทรศัพท์ให้ครบถ้วน", "danger")
        return redirect(url_for("student_portal"))
    if new_password and len(new_password) < 4:
        flash("รหัสผ่านใหม่ต้องมีอย่างน้อย 4 ตัวอักษร", "danger")
        return redirect(url_for("student_portal"))
    try:
        if new_password:
            db.execute(
                "UPDATE Customer SET name = ?, phone = ?, password_hash = ? WHERE customer_id = ?",
                (name, phone, generate_password_hash(new_password, method="pbkdf2:sha256"), g.user["customer_id"]),
                commit=True,
            )
        else:
            db.execute(
                "UPDATE Customer SET name = ?, phone = ? WHERE customer_id = ?",
                (name, phone, g.user["customer_id"]),
                commit=True,
            )
        flash("อัปเดตข้อมูลส่วนตัวเรียบร้อยแล้ว", "success")
    except Exception as exc:
        db.rollback()
        msg = "เบอร์โทรศัพท์นี้มีผู้ใช้งานอื่นใช้อยู่แล้ว" if db.is_duplicate_error(exc) else f"บันทึกไม่สำเร็จ: {exc}"
        flash(msg, "danger")
    return redirect(url_for("student_portal"))


@app.route("/student/reserve", methods=["POST"])
@login_required
def student_reserve():
    verify_csrf()
    book_id = request.form.get("book_id", type=int)
    qty = request.form.get("quantity", default=1, type=int)
    note = request.form.get("note", "").strip()[:200]
    if not book_id or qty < 1 or qty > 10:
        flash("จำนวนจองต้องอยู่ระหว่าง 1–10 เล่ม", "danger")
        return redirect(request.referrer or url_for("index"))

    try:
        updated = db.execute_rowcount(
            "UPDATE Book SET stock_qty = stock_qty - ? WHERE book_id = ? AND stock_qty >= ?",
            (qty, book_id, qty),
        )
        if updated == 0:
            db.rollback()
            flash("หนังสือเล่มนี้มีสต็อกไม่พอสำหรับการจองในขณะนี้", "danger")
            return redirect(request.referrer or url_for("index"))

        book = db.query_one("SELECT title FROM Book WHERE book_id = ?", (book_id,))
        pickup_code = f"RSV-{secrets.randbelow(9000) + 1000}"
        while db.query_one("SELECT reservation_id FROM Reservation WHERE pickup_code = ?", (pickup_code,)):
            pickup_code = f"RSV-{secrets.randbelow(90000) + 10000}"

        db.execute(
            """INSERT INTO Reservation (customer_id, book_id, quantity, reserve_date, pickup_code, status, note)
               VALUES (?, ?, ?, ?, ?, 'PENDING', ?)""",
            (g.user["customer_id"], book_id, qty, _now_str(), pickup_code, note or None),
        )
        db.commit()
        flash(f"จองหนังสือ '{book['title']}' สำเร็จ! รหัสรับหนังสือของคุณคือ {pickup_code}", "success")
    except Exception as exc:
        db.rollback()
        flash(f"เกิดข้อผิดพลาดในการจอง: {exc}", "danger")
    return redirect(url_for("student_portal"))


@app.route("/student/reservation/<int:res_id>/cancel", methods=["POST"])
@login_required
def student_cancel_reservation(res_id: int):
    verify_csrf()
    res = db.query_one(
        "SELECT * FROM Reservation WHERE reservation_id = ? AND customer_id = ?",
        (res_id, g.user["customer_id"]),
    )
    if not res or res["status"] not in ("PENDING", "READY"):
        flash("ไม่สามารถยกเลิกรายการจองนี้ได้", "danger")
        return redirect(url_for("student_portal"))

    try:
        updated = db.execute_rowcount(
            "UPDATE Reservation SET status = 'CANCELLED' WHERE reservation_id = ? AND status IN ('PENDING','READY')",
            (res_id,),
        )
        if updated > 0:
            db.execute("UPDATE Book SET stock_qty = stock_qty + ? WHERE book_id = ?", (res["quantity"], res["book_id"]))
        db.commit()
        flash("ยกเลิกการจองและคืนสต็อกหนังสือเรียบร้อยแล้ว", "info")
    except Exception as exc:
        db.rollback()
        flash(f"ยกเลิกไม่สำเร็จ: {exc}", "danger")
    return redirect(url_for("student_portal"))


# ---------------------------------------------------------------------------
# Back-office Dashboard & POS
# ---------------------------------------------------------------------------
@app.route("/dashboard")
@staff_required
def dashboard():
    now = datetime.now()
    today_start = now.strftime("%Y-%m-%d 00:00:00")
    today_end = now.strftime("%Y-%m-%d 23:59:59")

    # ใช้ช่วงวันที่ (>= AND <=) แทน LIKE เพื่อให้ TiDB/MySQL ใช้ Index ได้เต็มประสิทธิภาพ
    sales_today = db.query_one(
        """SELECT COALESCE(SUM(total_price), 0) AS total, COUNT(*) AS cnt
           FROM Orders WHERE status = 'COMPLETED' AND order_date >= ? AND order_date <= ?""",
        (today_start, today_end),
    )
    sales_all = db.query_one(
        "SELECT COALESCE(SUM(total_price), 0) AS total, COUNT(*) AS cnt FROM Orders WHERE status = 'COMPLETED'"
    )
    total_books = db.query_one("SELECT COUNT(*) AS cnt, COALESCE(SUM(stock_qty), 0) AS qty FROM Book")
    total_members = db.query_one("SELECT COUNT(*) AS cnt FROM Customer WHERE role = 'student'")
    low_stock_books = _search_books(low_only=True)
    pending_res = db.query_all(
        """SELECT r.*, b.title, c.name AS customer_name, c.phone
           FROM Reservation r
           JOIN Book b ON b.book_id = r.book_id
           JOIN Customer c ON c.customer_id = r.customer_id
           WHERE r.status IN ('PENDING', 'READY')
           ORDER BY r.reservation_id DESC LIMIT 6"""
    )
    recent_orders = db.query_all(
        """SELECT o.*, c.name AS customer_name
           FROM Orders o
           LEFT JOIN Customer c ON c.customer_id = o.customer_id
           ORDER BY o.order_id DESC LIMIT 6"""
    )
    # ยอดขาย 7 วันล่าสุดสำหรับกราฟแท่ง
    daily_sales = []
    for i in range(6, -1, -1):
        day = now - timedelta(days=i)
        d_start = day.strftime("%Y-%m-%d 00:00:00")
        d_end = day.strftime("%Y-%m-%d 23:59:59")
        row = db.query_one(
            """SELECT COALESCE(SUM(total_price), 0) AS total
               FROM Orders WHERE status = 'COMPLETED' AND order_date >= ? AND order_date <= ?""",
            (d_start, d_end),
        )
        daily_sales.append({"date": day.strftime("%m-%d"), "total": float(row["total"] if row else 0)})

    # ยอดขายแยกตามหมวดหมู่ (Slide 7)
    category_sales = db.query_all(
        """SELECT c.category_name, COALESCE(SUM(od.quantity), 0) AS sold_qty,
                  COALESCE(SUM(od.quantity * od.unit_price), 0) AS revenue
           FROM Order_Detail od
           JOIN Orders o ON o.order_id = od.order_id
           JOIN Book b ON b.book_id = od.book_id
           JOIN Category c ON c.category_id = b.category_id
           WHERE o.status = 'COMPLETED'
           GROUP BY c.category_id, c.category_name
           ORDER BY revenue DESC"""
    )

    return render_template(
        "dashboard.html",
        sales_today=sales_today,
        sales_all=sales_all,
        total_books=total_books,
        total_members=total_members,
        low_stock_books=low_stock_books,
        pending_res=pending_res,
        recent_orders=recent_orders,
        daily_sales=daily_sales,
        category_sales=category_sales,
    )


@app.route("/pos")
@staff_required
def pos():
    q = request.args.get("q", "").strip()
    books = _search_books(q=q)
    members = db.query_all(
        "SELECT customer_id, name, phone, student_code, points FROM Customer WHERE role = 'student' ORDER BY name"
    )
    return render_template("pos.html", books=books, members=members, q=q)


@app.route("/api/books/lookup")
@staff_required
def api_books_lookup():
    """ค้นหาหนังสือเร็วจากบาร์โค้ด / ISBN (รองรับทั้งมีและไม่มีขีด)"""
    code = request.args.get("isbn", "").strip()
    norm = _normalize_isbn(code)
    if not norm:
        return jsonify({"ok": False, "error": "กรุณาระบุรหัส ISBN"}), 400
    book = db.query_one(
        """SELECT b.book_id, b.title, b.isbn, b.price, b.stock_qty, c.category_name
           FROM Book b
           JOIN Category c ON c.category_id = b.category_id
           WHERE REPLACE(b.isbn, '-', '') = ? OR b.isbn = ?""",
        (norm, code),
    )
    if not book:
        return jsonify({"ok": False, "error": f"ไม่พบหนังสือรหัส ISBN: {code}"}), 404
    book["price"] = float(book["price"])
    return jsonify({"ok": True, "book": book})


@app.route("/api/customers/lookup")
@staff_required
def api_customers_lookup():
    """ค้นหาสมาชิกเร็วจากเบอร์โทร / รหัสนักศึกษา / ชื่อ (ตรงตาม Slide 2 & Slide 6)"""
    q = request.args.get("q", "").strip()
    if not q:
        return jsonify({"ok": True, "customers": []})
    like = f"%{q}%"
    rows = db.query_all(
        """SELECT customer_id, name, phone, student_code, points
           FROM Customer
           WHERE role = 'student' AND (phone LIKE ? OR COALESCE(student_code, '') LIKE ? OR name LIKE ?)
           ORDER BY name LIMIT 10""",
        (like, like, like),
    )
    return jsonify({"ok": True, "customers": rows})


@app.route("/api/pos/checkout", methods=["POST"])
@staff_required
def api_pos_checkout():
    verify_csrf()
    data = request.get_json(silent=True) or {}
    raw_items = data.get("items") or []
    customer_id = data.get("customer_id") or None
    requested_redeem = max(0, int(data.get("redeem_points") or 0))
    raw_cash = data.get("cash_received")

    if not raw_items:
        return jsonify({"ok": False, "error": "กรุณาเลือกหนังสืออย่างน้อย 1 เล่ม"}), 400

    # รวมรายการ book_id ที่ซ้ำกันให้เป็นแถวเดียว
    merged_qty: dict[int, int] = {}
    for it in raw_items:
        try:
            bid = int(it.get("book_id", 0))
            qty = int(it.get("quantity", 0))
        except (TypeError, ValueError):
            continue
        if bid > 0 and qty > 0:
            merged_qty[bid] = merged_qty.get(bid, 0) + qty

    if not merged_qty:
        return jsonify({"ok": False, "error": "รายการสินค้าในตะกร้าไม่ถูกต้อง"}), 400

    try:
        resolved_items = []
        subtotal = 0.0
        for bid, qty in merged_qty.items():
            book = db.query_one("SELECT book_id, title, price, stock_qty FROM Book WHERE book_id = ?", (bid,))
            if not book:
                db.rollback()
                return jsonify({"ok": False, "error": f"ไม่พบหนังสือรหัส {bid}"}), 404
            updated = db.execute_rowcount(
                "UPDATE Book SET stock_qty = stock_qty - ? WHERE book_id = ? AND stock_qty >= ?",
                (qty, bid, qty),
            )
            if updated == 0:
                db.rollback()
                return jsonify(
                    {"ok": False, "error": f"สต็อกไม่พอสำหรับ '{book['title']}' (คงเหลือ {book['stock_qty']} เล่ม)"}
                ), 400
            line_price = float(book["price"])
            subtotal += line_price * qty
            resolved_items.append((bid, qty, line_price))

        member = None
        if customer_id:
            customer_id = int(customer_id)
            member = db.query_one(
                "SELECT customer_id, name, points FROM Customer WHERE customer_id = ? AND role = 'student'",
                (customer_id,),
            )
            if not member:
                db.rollback()
                return jsonify({"ok": False, "error": "ไม่พบข้อมูลสมาชิกที่เลือก"}), 404

        calc = _calc_points(subtotal, int(member["points"]) if member else 0, requested_redeem if member else 0)
        if not member:
            calc["points_earned"] = 0
            calc["points_used"] = 0
            calc["discount_amount"] = 0.0
            calc["total_price"] = round(subtotal, 2)
            calc["new_points"] = 0

        if raw_cash is None or raw_cash == "":
            cash_received = calc["total_price"]
        else:
            cash_received = round(float(raw_cash), 2)
            if cash_received < calc["total_price"]:
                db.rollback()
                return jsonify(
                    {
                        "ok": False,
                        "error": f"จำนวนเงินที่รับ ({cash_received:,.2f} ฿) น้อยกว่ายอดสุทธิ ({calc['total_price']:,.2f} ฿)",
                    }
                ), 400

        change_amount = round(cash_received - calc["total_price"], 2)

        # ตัด/เพิ่มแต้มแบบ Atomic กันการกดแลกแต้มซ้อนพร้อมกัน
        if member:
            updated_pts = db.execute_rowcount(
                "UPDATE Customer SET points = points - ? + ? WHERE customer_id = ? AND points >= ?",
                (calc["points_used"], calc["points_earned"], customer_id, calc["points_used"]),
            )
            if updated_pts == 0:
                db.rollback()
                return jsonify({"ok": False, "error": "แต้มสะสมของสมาชิกเปลี่ยนแปลง กรุณาลองใหม่อีกครั้ง"}), 409

        oid = db.execute(
            """INSERT INTO Orders (customer_id, order_date, subtotal, points_used, discount_amount,
                                   total_price, points_earned, order_channel, cash_received, staff_id, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'POS', ?, ?, 'COMPLETED')""",
            (
                customer_id,
                _now_str(),
                calc["subtotal"],
                calc["points_used"],
                calc["discount_amount"],
                calc["total_price"],
                calc["points_earned"],
                cash_received,
                g.user["customer_id"],
            ),
        )
        for bid, qty, unit_price in resolved_items:
            db.execute(
                "INSERT INTO Order_Detail (order_id, book_id, quantity, unit_price) VALUES (?, ?, ?, ?)",
                (oid, bid, qty, unit_price),
            )

        db.commit()
        return jsonify({
            "ok": True,
            "order_id": oid,
            "cash_received": cash_received,
            "change_amount": change_amount,
            "receipt_url": url_for("receipt", order_id=oid),
            **calc,
        })
    except Exception as exc:
        db.rollback()
        return jsonify({"ok": False, "error": f"บันทึกรายการไม่สำเร็จ: {exc}"}), 500


# ---------------------------------------------------------------------------
# Orders History & Void Order (Audit-safe Delete from Slide 6)
# ---------------------------------------------------------------------------
@app.route("/orders")
@staff_required
def orders():
    q = request.args.get("q", "").strip()
    status_filter = request.args.get("status", "").strip().upper()
    clauses = []
    params = []
    if status_filter in ("COMPLETED", "VOIDED"):
        clauses.append("o.status = ?")
        params.append(status_filter)
    if q:
        if q.isdigit():
            clauses.append("(o.order_id = ? OR COALESCE(c.phone, '') LIKE ? OR COALESCE(c.student_code, '') LIKE ?)")
            params.extend([int(q), f"%{q}%", f"%{q}%"])
        else:
            clauses.append("(COALESCE(c.name, '') LIKE ? OR COALESCE(c.phone, '') LIKE ?)")
            params.extend([f"%{q}%", f"%{q}%"])
    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    rows = db.query_all(
        f"""SELECT o.*, c.name AS customer_name, c.phone AS customer_phone, c.student_code,
                   (SELECT COALESCE(SUM(od.quantity), 0) FROM Order_Detail od WHERE od.order_id = o.order_id) AS qty_total
            FROM Orders o
            LEFT JOIN Customer c ON c.customer_id = o.customer_id
            {where_sql}
            ORDER BY o.order_id DESC LIMIT 100""",
        params,
    )
    return render_template("orders.html", orders=rows, q=q, status_filter=status_filter)


@app.route("/orders/<int:order_id>/void", methods=["POST"])
@manager_required
def order_void(order_id: int):
    """ยกเลิกบิลขาย (เฉพาะผู้จัดการ): คืนสต็อก + ปรับคืนแต้ม โดยคงประวัติบิลสถานะ VOIDED"""
    verify_csrf()
    reason = request.form.get("reason", "").strip()[:200] or "ยกเลิกโดยผู้จัดการร้าน"
    order = db.query_one("SELECT * FROM Orders WHERE order_id = ?", (order_id,))
    if not order:
        flash("ไม่พบเลขที่ใบเสร็จนี้", "danger")
        return redirect(url_for("orders"))
    if order["status"] == "VOIDED":
        flash(f"ใบเสร็จ #{order_id} ถูกยกเลิกไปแล้ว", "warning")
        return redirect(url_for("orders"))

    try:
        updated = db.execute_rowcount(
            """UPDATE Orders SET status = 'VOIDED', void_reason = ?, voided_at = ?, voided_by = ?
               WHERE order_id = ? AND status = 'COMPLETED'""",
            (reason, _now_str(), g.user["customer_id"], order_id),
        )
        if updated == 0:
            db.rollback()
            flash("ไม่สามารถยกเลิกบิลนี้ได้ (อาจถูกยกเลิกไปแล้ว)", "warning")
            return redirect(url_for("orders"))

        details = db.query_all("SELECT book_id, quantity FROM Order_Detail WHERE order_id = ?", (order_id,))
        for d in details:
            db.execute("UPDATE Book SET stock_qty = stock_qty + ? WHERE book_id = ?", (d["quantity"], d["book_id"]))

        if order["customer_id"]:
            cust = db.query_one("SELECT points FROM Customer WHERE customer_id = ?", (order["customer_id"],))
            if cust:
                # คืนแต้มที่ใช้ไป และหักแต้มที่เคยได้รับ (ไม่ให้ติดลบ)
                new_pts = max(0, int(cust["points"]) + int(order["points_used"]) - int(order["points_earned"]))
                db.execute("UPDATE Customer SET points = ? WHERE customer_id = ?", (new_pts, order["customer_id"]))

        db.commit()
        flash(f"ยกเลิกใบเสร็จ #{order_id} คืนสต็อกหนังสือ และปรับยอดแต้มสะสมเรียบร้อยแล้ว", "info")
    except Exception as exc:
        db.rollback()
        flash(f"ยกเลิกบิลไม่สำเร็จ: {exc}", "danger")
    return redirect(request.referrer or url_for("orders"))


@app.route("/receipt/<int:order_id>")
@login_required
def receipt(order_id: int):
    order = db.query_one(
        """SELECT o.*, c.name AS customer_name, c.phone AS customer_phone,
                  c.student_code, c.points AS current_points,
                  s.name AS staff_name
           FROM Orders o
           LEFT JOIN Customer c ON c.customer_id = o.customer_id
           LEFT JOIN Customer s ON s.customer_id = o.staff_id
           WHERE o.order_id = ?""",
        (order_id,),
    )
    if not order:
        abort(404)
    if g.user["role"] not in STAFF_ROLES and order["customer_id"] != g.user["customer_id"]:
        abort(403, description="คุณดูได้เฉพาะใบเสร็จของบัญชีตนเองเท่านั้น")
    items = db.query_all(
        """SELECT od.*, b.title, b.isbn
           FROM Order_Detail od
           JOIN Book b ON b.book_id = od.book_id
           WHERE od.order_id = ?""",
        (order_id,),
    )
    return render_template("receipt.html", order=order, items=items)


# ---------------------------------------------------------------------------
# Inventory & Books CRUD (Manager edits; Staff views read-only per Slide 5)
# ---------------------------------------------------------------------------
@app.route("/books")
@staff_required
def books():
    q = request.args.get("q", "").strip()
    cat_id = request.args.get("category_id", "").strip()
    low_only = request.args.get("low") == "1"
    book_list = _search_books(q=q, category_id=cat_id, low_only=low_only)
    categories = db.query_all("SELECT * FROM Category ORDER BY category_name")
    publishers = db.query_all("SELECT * FROM Publisher ORDER BY pub_name")
    authors = db.query_all("SELECT * FROM Author ORDER BY author_name")
    return render_template(
        "books.html",
        books=book_list,
        categories=categories,
        publishers=publishers,
        authors=authors,
        q=q,
        cat_id=cat_id,
        low_only=low_only,
    )


def _get_or_create_category(name: str) -> int:
    name = name.strip()
    row = db.query_one("SELECT category_id FROM Category WHERE category_name = ?", (name,))
    return row["category_id"] if row else db.execute("INSERT INTO Category (category_name) VALUES (?)", (name,))


def _get_or_create_publisher(name: str) -> int:
    name = name.strip()
    row = db.query_one("SELECT pub_id FROM Publisher WHERE pub_name = ?", (name,))
    return row["pub_id"] if row else db.execute("INSERT INTO Publisher (pub_name) VALUES (?)", (name,))


def _sync_book_authors(book_id: int, author_names_raw: str):
    db.execute("DELETE FROM Book_Author WHERE book_id = ?", (book_id,))
    names = [n.strip() for n in author_names_raw.split(",") if n.strip()]
    for name in dict.fromkeys(names):
        row = db.query_one("SELECT author_id FROM Author WHERE author_name = ?", (name,))
        aid = row["author_id"] if row else db.execute("INSERT INTO Author (author_name) VALUES (?)", (name,))
        db.execute("INSERT INTO Book_Author (book_id, author_id) VALUES (?, ?)", (book_id, aid))


@app.route("/books/save", methods=["POST"])
@manager_required
def books_save():
    verify_csrf()
    book_id = request.form.get("book_id", type=int)
    title = request.form.get("title", "").strip()
    isbn = request.form.get("isbn", "").strip()
    price = request.form.get("price", type=float)
    stock_qty = request.form.get("stock_qty", default=0, type=int)
    min_stock = request.form.get("min_stock", default=config.DEFAULT_MIN_STOCK, type=int)
    category_name = request.form.get("category_name", "").strip()
    pub_name = request.form.get("pub_name", "").strip()
    authors_raw = request.form.get("authors_raw", "").strip()
    description = request.form.get("description", "").strip()
    cover_accent = request.form.get("cover_accent", "pink")
    if cover_accent not in ("pink", "blue"):
        cover_accent = "pink"

    if not title or not isbn or price is None or price < 0 or not category_name or not pub_name:
        flash("กรุณากรอกข้อมูลหนังสือ (ชื่อ, ISBN, ราคา, หมวดหมู่, สำนักพิมพ์) ให้ครบถ้วน", "danger")
        return redirect(url_for("books"))
    if len(_normalize_isbn(isbn)) < 10:
        flash("รูปแบบรหัส ISBN ไม่ถูกต้อง (ควรมีตัวเลขอย่างน้อย 10–13 หลัก)", "danger")
        return redirect(url_for("books"))

    try:
        cat_id = _get_or_create_category(category_name)
        pub_id = _get_or_create_publisher(pub_name)
        if book_id:
            db.execute(
                """UPDATE Book SET category_id=?, pub_id=?, title=?, isbn=?, price=?,
                                   stock_qty=?, min_stock=?, description=?, cover_accent=?
                   WHERE book_id=?""",
                (cat_id, pub_id, title, isbn, round(price, 2), max(0, stock_qty), max(0, min_stock), description, cover_accent, book_id),
            )
            _sync_book_authors(book_id, authors_raw)
            flash(f"อัปเดตข้อมูลหนังสือ '{title}' เรียบร้อย", "success")
        else:
            new_id = db.execute(
                """INSERT INTO Book (category_id, pub_id, title, isbn, price, stock_qty, min_stock, description, cover_accent)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (cat_id, pub_id, title, isbn, round(price, 2), max(0, stock_qty), max(0, min_stock), description, cover_accent),
            )
            _sync_book_authors(new_id, authors_raw)
            flash(f"เพิ่มหนังสือ '{title}' เข้าระบบเรียบร้อย", "success")
        db.commit()
    except Exception as exc:
        db.rollback()
        msg = "รหัส ISBN นี้มีอยู่ในระบบแล้ว" if db.is_duplicate_error(exc) else f"ไม่สามารถบันทึกหนังสือได้: {exc}"
        flash(msg, "danger")
    return redirect(url_for("books"))


@app.route("/books/<int:book_id>/restock", methods=["POST"])
@manager_required
def books_restock(book_id: int):
    verify_csrf()
    add_qty = request.form.get("add_qty", default=0, type=int)
    if add_qty <= 0 or add_qty > 10000:
        flash("กรุณาระบุจำนวนเติมสต็อกระหว่าง 1–10,000 เล่ม", "warning")
        return redirect(url_for("books"))
    db.execute("UPDATE Book SET stock_qty = stock_qty + ? WHERE book_id = ?", (add_qty, book_id), commit=True)
    flash(f"เติมสต็อกเพิ่ม {add_qty} เล่มเรียบร้อย", "success")
    return redirect(url_for("books"))


@app.route("/books/<int:book_id>/delete", methods=["POST"])
@manager_required
def books_delete(book_id: int):
    verify_csrf()
    used_order = db.query_one("SELECT COUNT(*) AS cnt FROM Order_Detail WHERE book_id = ?", (book_id,))
    used_res = db.query_one("SELECT COUNT(*) AS cnt FROM Reservation WHERE book_id = ?", (book_id,))
    if (used_order and used_order["cnt"] > 0) or (used_res and used_res["cnt"] > 0):
        flash("ไม่สามารถลบหนังสือที่มีประวัติการขายหรือการจองแล้วได้ (แนะนำปรับสต็อกเป็น 0 แทน)", "warning")
        return redirect(url_for("books"))
    db.execute("DELETE FROM Book WHERE book_id = ?", (book_id,), commit=True)
    flash("ลบหนังสือเรียบร้อยแล้ว", "info")
    return redirect(url_for("books"))


# ---------------------------------------------------------------------------
# Master Data Management (Category / Publisher / Author — Manager only)
# ---------------------------------------------------------------------------
@app.route("/master")
@manager_required
def master_data():
    categories = db.query_all(
        """SELECT c.*, COUNT(b.book_id) AS book_count
           FROM Category c LEFT JOIN Book b ON b.category_id = c.category_id
           GROUP BY c.category_id, c.category_name ORDER BY c.category_name"""
    )
    publishers = db.query_all(
        """SELECT p.*, COUNT(b.book_id) AS book_count
           FROM Publisher p LEFT JOIN Book b ON b.pub_id = p.pub_id
           GROUP BY p.pub_id, p.pub_name ORDER BY p.pub_name"""
    )
    authors = db.query_all(
        """SELECT a.*, COUNT(ba.book_id) AS book_count
           FROM Author a LEFT JOIN Book_Author ba ON ba.author_id = a.author_id
           GROUP BY a.author_id, a.author_name ORDER BY a.author_name"""
    )
    return render_template("master.html", categories=categories, publishers=publishers, authors=authors)


@app.route("/master/<entity>/save", methods=["POST"])
@manager_required
def master_save(entity: str):
    verify_csrf()
    mapping = {
        "category": ("Category", "category_id", "category_name", "หมวดหมู่"),
        "publisher": ("Publisher", "pub_id", "pub_name", "สำนักพิมพ์"),
        "author": ("Author", "author_id", "author_name", "ผู้แต่ง"),
    }
    if entity not in mapping:
        abort(404)
    table, pk, col, label = mapping[entity]
    item_id = request.form.get("id", type=int)
    name = request.form.get("name", "").strip()
    if not name:
        flash(f"กรุณากรอกชื่อ{label}", "danger")
        return redirect(url_for("master_data"))
    try:
        if item_id:
            db.execute(f"UPDATE {table} SET {col} = ? WHERE {pk} = ?", (name, item_id), commit=True)
            flash(f"อัปเดต{label} '{name}' เรียบร้อย", "success")
        else:
            db.execute(f"INSERT INTO {table} ({col}) VALUES (?)", (name,), commit=True)
            flash(f"เพิ่ม{label} '{name}' เรียบร้อย", "success")
    except Exception as exc:
        db.rollback()
        msg = f"มี{label}ชื่อนี้อยู่แล้ว" if db.is_duplicate_error(exc) else f"บันทึกไม่สำเร็จ: {exc}"
        flash(msg, "danger")
    return redirect(url_for("master_data"))


@app.route("/master/<entity>/<int:item_id>/delete", methods=["POST"])
@manager_required
def master_delete(entity: str, item_id: int):
    verify_csrf()
    mapping = {
        "category": ("Category", "category_id", "Book", "category_id", "หมวดหมู่"),
        "publisher": ("Publisher", "pub_id", "Book", "pub_id", "สำนักพิมพ์"),
        "author": ("Author", "author_id", "Book_Author", "author_id", "ผู้แต่ง"),
    }
    if entity not in mapping:
        abort(404)
    table, pk, ref_table, ref_col, label = mapping[entity]
    used = db.query_one(f"SELECT COUNT(*) AS cnt FROM {ref_table} WHERE {ref_col} = ?", (item_id,))
    if used and int(used["cnt"]) > 0:
        flash(f"ไม่สามารถลบ{label}นี้ได้ เนื่องจากมีหนังสือผูกอยู่ {used['cnt']} รายการ", "warning")
        return redirect(url_for("master_data"))
    db.execute(f"DELETE FROM {table} WHERE {pk} = ?", (item_id,), commit=True)
    flash(f"ลบ{label}เรียบร้อยแล้ว", "info")
    return redirect(url_for("master_data"))


# ---------------------------------------------------------------------------
# Reservations Management (Staff & Manager)
# ---------------------------------------------------------------------------
@app.route("/reservations")
@staff_required
def reservations():
    status_filter = request.args.get("status", "").strip().upper()
    params = []
    where_sql = ""
    if status_filter in config.RESERVATION_STATUSES:
        where_sql = "WHERE r.status = ?"
        params.append(status_filter)

    rows = db.query_all(
        f"""SELECT r.*, b.title, b.isbn, b.price, c.name AS customer_name, c.phone, c.student_code, c.points
            FROM Reservation r
            JOIN Book b ON b.book_id = r.book_id
            JOIN Customer c ON c.customer_id = r.customer_id
            {where_sql}
            ORDER BY CASE r.status WHEN 'READY' THEN 1 WHEN 'PENDING' THEN 2 WHEN 'COMPLETED' THEN 3 ELSE 4 END,
                     r.reservation_id DESC""",
        params,
    )
    return render_template("reservations.html", reservations=rows, status_filter=status_filter)


@app.route("/reservations/<int:res_id>/action", methods=["POST"])
@staff_required
def reservation_action(res_id: int):
    verify_csrf()
    action = request.form.get("action", "")
    res = db.query_one(
        """SELECT r.*, b.price, b.title, c.points
           FROM Reservation r
           JOIN Book b ON b.book_id = r.book_id
           JOIN Customer c ON c.customer_id = r.customer_id
           WHERE r.reservation_id = ?""",
        (res_id,),
    )
    if not res:
        flash("ไม่พบรายการจอง", "danger")
        return redirect(url_for("reservations"))

    try:
        if action == "ready" and res["status"] == "PENDING":
            db.execute("UPDATE Reservation SET status = 'READY' WHERE reservation_id = ?", (res_id,), commit=True)
            flash(f"แจ้งสถานะ 'พร้อมรับที่ร้าน' สำหรับรหัส {res['pickup_code']} เรียบร้อย", "success")

        elif action == "cancel" and res["status"] in ("PENDING", "READY"):
            updated = db.execute_rowcount(
                "UPDATE Reservation SET status = 'CANCELLED' WHERE reservation_id = ? AND status IN ('PENDING','READY')",
                (res_id,),
            )
            if updated > 0:
                db.execute("UPDATE Book SET stock_qty = stock_qty + ? WHERE book_id = ?", (res["quantity"], res["book_id"]))
            db.commit()
            flash("ยกเลิกรายการจองและคืนสต็อกเรียบร้อย", "info")

        elif action == "complete" and res["status"] in ("PENDING", "READY"):
            redeem_pts = max(0, request.form.get("redeem_points", default=0, type=int))
            subtotal = float(res["price"]) * int(res["quantity"])
            calc = _calc_points(subtotal, int(res["points"]), redeem_pts)

            # Atomic point deduction & status transition
            updated_res = db.execute_rowcount(
                "UPDATE Reservation SET status = 'COMPLETED' WHERE reservation_id = ? AND status IN ('PENDING','READY')",
                (res_id,),
            )
            if updated_res == 0:
                db.rollback()
                flash("รายการจองนี้ถูกดำเนินการไปแล้ว", "warning")
                return redirect(url_for("reservations"))

            updated_pts = db.execute_rowcount(
                "UPDATE Customer SET points = points - ? + ? WHERE customer_id = ? AND points >= ?",
                (calc["points_used"], calc["points_earned"], res["customer_id"], calc["points_used"]),
            )
            if updated_pts == 0:
                db.rollback()
                flash("แต้มสะสมของสมาชิกไม่เพียงพอสำหรับการแลกส่วนลด", "danger")
                return redirect(url_for("reservations"))

            oid = db.execute(
                """INSERT INTO Orders (customer_id, order_date, subtotal, points_used, discount_amount,
                                       total_price, points_earned, order_channel, cash_received, staff_id, status)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 'ONLINE', ?, ?, 'COMPLETED')""",
                (
                    res["customer_id"],
                    _now_str(),
                    calc["subtotal"],
                    calc["points_used"],
                    calc["discount_amount"],
                    calc["total_price"],
                    calc["points_earned"],
                    calc["total_price"],
                    g.user["customer_id"],
                ),
            )
            db.execute(
                "INSERT INTO Order_Detail (order_id, book_id, quantity, unit_price) VALUES (?, ?, ?, ?)",
                (oid, res["book_id"], res["quantity"], float(res["price"])),
            )
            db.execute("UPDATE Reservation SET order_id = ? WHERE reservation_id = ?", (oid, res_id))
            db.commit()
            flash(f"ปิดรายการจอง {res['pickup_code']} และออกใบเสร็จ #{oid} เรียบร้อย (+{calc['points_earned']} แต้ม)", "success")
            return redirect(url_for("receipt", order_id=oid))
        else:
            flash("สถานะปัจจุบันไม่รองรับคำสั่งนี้", "warning")
    except Exception as exc:
        db.rollback()
        flash(f"ดำเนินการไม่สำเร็จ: {exc}", "danger")
    return redirect(url_for("reservations"))


# ---------------------------------------------------------------------------
# Customers Management (Staff can add/edit info; Manager can also adjust points)
# ---------------------------------------------------------------------------
@app.route("/customers")
@staff_required
def customers():
    q = request.args.get("q", "").strip()
    params = []
    where = "WHERE c.role = 'student'"
    if q:
        where += " AND (c.name LIKE ? OR c.phone LIKE ? OR COALESCE(c.student_code, '') LIKE ?)"
        like = f"%{q}%"
        params.extend([like, like, like])
    rows = db.query_all(
        f"""SELECT c.customer_id, c.name, c.phone, c.student_code, c.points, c.created_at,
                   COUNT(o.order_id) AS order_count,
                   COALESCE(SUM(o.total_price), 0) AS lifetime_spent
            FROM Customer c
            LEFT JOIN Orders o
                ON o.customer_id = c.customer_id
               AND o.status = 'COMPLETED'
            {where}
            GROUP BY c.customer_id, c.name, c.phone, c.student_code, c.points, c.created_at
            ORDER BY lifetime_spent DESC, c.points DESC, c.name""",
        params,
    )
    return render_template("customers.html", customers=rows, q=q)


@app.route("/customers/save", methods=["POST"])
@staff_required
def customers_save():
    verify_csrf()
    cid = request.form.get("customer_id", type=int)
    name = request.form.get("name", "").strip()
    phone = request.form.get("phone", "").strip()
    student_code = request.form.get("student_code", "").strip() or None
    points = request.form.get("points", default=0, type=int)
    password = request.form.get("password", "").strip()

    if not name or not phone:
        flash("กรุณากรอกชื่อและเบอร์โทร", "danger")
        return redirect(url_for("customers"))

    try:
        if cid:
            # เฉพาะผู้จัดการเท่านั้นที่ปรับแต้มสะสมโดยตรงได้
            can_edit_points = g.user["role"] == "manager"
            if can_edit_points and password:
                db.execute(
                    "UPDATE Customer SET name=?, phone=?, student_code=?, points=?, password_hash=? WHERE customer_id=?",
                    (name, phone, student_code, max(0, points), generate_password_hash(password, method="pbkdf2:sha256"), cid),
                    commit=True,
                )
            elif can_edit_points:
                db.execute(
                    "UPDATE Customer SET name=?, phone=?, student_code=?, points=? WHERE customer_id=?",
                    (name, phone, student_code, max(0, points), cid),
                    commit=True,
                )
            elif password:
                db.execute(
                    "UPDATE Customer SET name=?, phone=?, student_code=?, password_hash=? WHERE customer_id=?",
                    (name, phone, student_code, generate_password_hash(password, method="pbkdf2:sha256"), cid),
                    commit=True,
                )
            else:
                db.execute(
                    "UPDATE Customer SET name=?, phone=?, student_code=? WHERE customer_id=?",
                    (name, phone, student_code, cid),
                    commit=True,
                )
            flash(f"อัปเดตข้อมูลสมาชิก {name} เรียบร้อย", "success")
        else:
            init_pts = max(0, points) if g.user["role"] == "manager" else 0
            pw_hash = generate_password_hash(password or "student1234", method="pbkdf2:sha256")
            db.execute(
                """INSERT INTO Customer (name, phone, student_code, points, password_hash, role, created_at)
                   VALUES (?, ?, ?, ?, ?, 'student', ?)""",
                (name, phone, student_code, init_pts, pw_hash, _now_str()),
                commit=True,
            )
            flash(f"เพิ่มสมาชิก {name} เรียบร้อย (รหัสผ่านเริ่มต้น: {password or 'student1234'})", "success")
    except Exception as exc:
        db.rollback()
        msg = "เบอร์โทรหรือรหัสนักศึกษานี้มีในระบบแล้ว" if db.is_duplicate_error(exc) else f"ไม่สามารถบันทึกสมาชิกได้: {exc}"
        flash(msg, "danger")
    return redirect(url_for("customers"))


# ---------------------------------------------------------------------------
# SQL Reports & CSV Exports (All 3 queries from Slide 7!)
# ---------------------------------------------------------------------------
@app.route("/reports")
@staff_required
def reports():
    date_from = request.args.get("from", "").strip()
    date_to = request.args.get("to", "").strip()
    clauses = ["o.status = 'COMPLETED'"]
    params = []
    if date_from:
        clauses.append("o.order_date >= ?")
        params.append(date_from + " 00:00:00")
    if date_to:
        clauses.append("o.order_date <= ?")
        params.append(date_to + " 23:59:59")
    where_sql = "WHERE " + " AND ".join(clauses)

    orders = db.query_all(
        f"""SELECT o.*, c.name AS customer_name, c.student_code
            FROM Orders o
            LEFT JOIN Customer c ON c.customer_id = o.customer_id
            {where_sql}
            ORDER BY o.order_id DESC""",
        params,
    )
    summary = db.query_one(
        f"""SELECT COUNT(*) AS cnt,
                   COALESCE(SUM(o.subtotal), 0) AS gross,
                   COALESCE(SUM(o.discount_amount), 0) AS discount,
                   COALESCE(SUM(o.total_price), 0) AS net,
                   COALESCE(SUM(o.points_earned), 0) AS pts_earned
            FROM Orders o {where_sql}""",
        params,
    )
    # Query 1: หนังสือขายดี
    top_books = db.query_all(
        f"""SELECT b.title, b.isbn, c.category_name,
                   COALESCE(SUM(od.quantity), 0) AS sold_qty,
                   COALESCE(SUM(od.quantity * od.unit_price), 0) AS revenue
            FROM Order_Detail od
            JOIN Orders o ON o.order_id = od.order_id
            JOIN Book b ON b.book_id = od.book_id
            JOIN Category c ON c.category_id = b.category_id
            {where_sql}
            GROUP BY b.book_id, b.title, b.isbn, c.category_name
            ORDER BY sold_qty DESC, revenue DESC
            LIMIT 10""",
        params,
    )
    # Query 1.1: ยอดขายแยกตามหมวดหมู่ (Slide 7)
    category_sales = db.query_all(
        f"""SELECT c.category_name,
                   COALESCE(SUM(od.quantity), 0) AS sold_qty,
                   COALESCE(SUM(od.quantity * od.unit_price), 0) AS revenue
            FROM Order_Detail od
            JOIN Orders o ON o.order_id = od.order_id
            JOIN Book b ON b.book_id = od.book_id
            JOIN Category c ON c.category_id = b.category_id
            {where_sql}
            GROUP BY c.category_id, c.category_name
            ORDER BY revenue DESC""",
        params,
    )
    # Query 2: ตรวจสอบหนังสือใกล้หมดสต็อกเทียบเกณฑ์ขั้นต่ำ (Book, Publisher)
    low_stock = _search_books(low_only=True)
    # Query 3: จัดอันดับลูกค้าประจำตามยอดซื้อรวมและแต้มสะสม (Customer, Orders)
    top_customers = db.query_all(
        """SELECT c.customer_id, c.student_code, c.name, c.phone, c.points,
                  COUNT(o.order_id) AS bill_count,
                  COALESCE(SUM(o.total_price), 0) AS lifetime_spent
           FROM Customer c
           LEFT JOIN Orders o
               ON o.customer_id = c.customer_id
              AND o.status = 'COMPLETED'
           WHERE c.role = 'student'
           GROUP BY c.customer_id, c.student_code, c.name, c.phone, c.points
           ORDER BY lifetime_spent DESC, c.points DESC
           LIMIT 10"""
    )
    return render_template(
        "reports.html",
        orders=orders,
        summary=summary,
        top_books=top_books,
        category_sales=category_sales,
        low_stock=low_stock,
        top_customers=top_customers,
        date_from=date_from,
        date_to=date_to,
    )


@app.route("/export/<report_type>.csv")
@staff_required
def export_csv(report_type: str):
    stamp = datetime.now().strftime("%Y%m%d")
    if report_type == "sales":
        rows = db.query_all(
            """SELECT o.order_id, o.order_date, o.status, COALESCE(c.name, 'ลูกค้าทั่วไป') AS customer_name,
                      COALESCE(c.student_code, '-') AS student_code, o.order_channel,
                      o.subtotal, o.points_used, o.discount_amount, o.total_price, o.points_earned
               FROM Orders o LEFT JOIN Customer c ON c.customer_id = o.customer_id
               ORDER BY o.order_id DESC"""
        )
        return _csv_response(
            f"sales_report_{stamp}.csv",
            ["Order ID", "วันที่-เวลา", "สถานะบิล", "ชื่อลูกค้า", "รหัสนักศึกษา", "ช่องทาง", "ยอดรวมก่อนลด", "ใช้แต้ม", "ส่วนลด (บาท)", "ยอดสุทธิ (บาท)", "แต้มที่ได้รับ"],
            [[r["order_id"], r["order_date"], r["status"], r["customer_name"], r["student_code"], r["order_channel"],
              f"{float(r['subtotal']):.2f}", r["points_used"], f"{float(r['discount_amount']):.2f}",
              f"{float(r['total_price']):.2f}", r["points_earned"]] for r in rows],
        )

    if report_type == "category_sales":
        rows = db.query_all(
            """SELECT c.category_name, COALESCE(SUM(od.quantity), 0) AS sold_qty,
                      COALESCE(SUM(od.quantity * od.unit_price), 0) AS revenue
               FROM Order_Detail od
               JOIN Orders o ON o.order_id = od.order_id
               JOIN Book b ON b.book_id = od.book_id
               JOIN Category c ON c.category_id = b.category_id
               WHERE o.status = 'COMPLETED'
               GROUP BY c.category_id, c.category_name
               ORDER BY revenue DESC"""
        )
        return _csv_response(
            f"category_sales_{stamp}.csv",
            ["หมวดหมู่หนังสือ", "จำนวนที่ขาย (เล่ม)", "ยอดขายรวม (บาท)"],
            [[r["category_name"], r["sold_qty"], f"{float(r['revenue']):.2f}"] for r in rows],
        )

    if report_type == "inventory":
        books_all = _search_books()
        return _csv_response(
            f"inventory_report_{stamp}.csv",
            ["Book ID", "ISBN", "ชื่อหนังสือ", "หมวดหมู่", "สำนักพิมพ์", "ผู้แต่ง", "ราคา (บาท)", "สต็อกคงเหลือ", "จุดเตือนขั้นต่ำ", "สถานะสต็อก"],
            [[b["book_id"], b["isbn"], b["title"], b["category_name"], b["pub_name"], b["authors"],
              f"{float(b['price']):.2f}", b["stock_qty"], b["min_stock"],
              "ใกล้หมด" if b["stock_qty"] <= b["min_stock"] else "ปกติ"] for b in books_all],
        )

    if report_type == "customers":
        rows = db.query_all(
            """SELECT c.customer_id, c.student_code, c.name, c.phone, c.points,
                      COUNT(o.order_id) AS order_count, COALESCE(SUM(o.total_price), 0) AS spent
               FROM Customer c
               LEFT JOIN Orders o ON o.customer_id = c.customer_id AND o.status = 'COMPLETED'
               WHERE c.role = 'student'
               GROUP BY c.customer_id, c.student_code, c.name, c.phone, c.points
               ORDER BY spent DESC, c.points DESC"""
        )
        return _csv_response(
            f"customers_points_{stamp}.csv",
            ["Customer ID", "รหัสนักศึกษา", "ชื่อ-นามสกุล", "เบอร์โทร", "แต้มสะสมคงเหลือ", "จำนวนบิล", "ยอดซื้อสะสม (บาท)"],
            [[r["customer_id"], r["student_code"] or "-", r["name"], r["phone"], r["points"],
              r["order_count"], f"{float(r['spent']):.2f}"] for r in rows],
        )

    abort(404)


@app.route("/api/health")
def api_health():
    return jsonify({
        "ok": _DB_BOOTSTRAPPED,
        "engine": db.get_db_engine(),
        "bootstrapped": _DB_BOOTSTRAPPED,
    })


if __name__ == "__main__":
    with app.app_context():
        _ensure_bootstrapped()
    app.run(debug=True, host="0.0.0.0", port=int(os.getenv("PORT", "5000")))
