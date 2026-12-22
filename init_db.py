"""
init_db.py — สร้างตารางทั้ง 9 ตาราง, อัปเดตคอลัมน์อัตโนมัติ (migration) และเติมข้อมูลตัวอย่าง
รันซ้ำได้อย่างปลอดภัย (Idempotent)

วิธีรันเอง:
    python init_db.py
"""
from __future__ import annotations

from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash

import db


def make_isbn13(prefix12: str) -> str:
    """คำนวณ Check Digit มาตรฐาน EAN-13 เพื่อให้รหัส ISBN-13 ถูกต้องตามหลักสากล"""
    digits = [int(ch) for ch in prefix12 if ch.isdigit()]
    assert len(digits) == 12
    total = sum(d if idx % 2 == 0 else d * 3 for idx, d in enumerate(digits))
    check = (10 - (total % 10)) % 10
    raw = "".join(str(d) for d in digits) + str(check)
    return f"{raw[:3]}-{raw[3:6]}-{raw[6:10]}-{raw[10:12]}-{raw[12]}"


DDL_STATEMENTS_MYSQL = [
    """CREATE TABLE IF NOT EXISTS Category (
        category_id INT AUTO_INCREMENT PRIMARY KEY,
        category_name VARCHAR(100) NOT NULL UNIQUE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""",
    """CREATE TABLE IF NOT EXISTS Publisher (
        pub_id INT AUTO_INCREMENT PRIMARY KEY,
        pub_name VARCHAR(150) NOT NULL UNIQUE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""",
    """CREATE TABLE IF NOT EXISTS Author (
        author_id INT AUTO_INCREMENT PRIMARY KEY,
        author_name VARCHAR(150) NOT NULL UNIQUE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""",
    """CREATE TABLE IF NOT EXISTS Book (
        book_id INT AUTO_INCREMENT PRIMARY KEY,
        category_id INT NOT NULL,
        pub_id INT NOT NULL,
        title VARCHAR(255) NOT NULL,
        isbn VARCHAR(32) NOT NULL UNIQUE,
        price DECIMAL(10, 2) NOT NULL,
        stock_qty INT NOT NULL DEFAULT 0,
        min_stock INT NOT NULL DEFAULT 5,
        description TEXT NULL,
        cover_accent VARCHAR(20) NOT NULL DEFAULT 'pink',
        CONSTRAINT fk_book_category FOREIGN KEY (category_id) REFERENCES Category(category_id),
        CONSTRAINT fk_book_publisher FOREIGN KEY (pub_id) REFERENCES Publisher(pub_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""",
    """CREATE TABLE IF NOT EXISTS Book_Author (
        book_id INT NOT NULL,
        author_id INT NOT NULL,
        PRIMARY KEY (book_id, author_id),
        CONSTRAINT fk_ba_book FOREIGN KEY (book_id) REFERENCES Book(book_id) ON DELETE CASCADE,
        CONSTRAINT fk_ba_author FOREIGN KEY (author_id) REFERENCES Author(author_id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""",
    """CREATE TABLE IF NOT EXISTS Customer (
        customer_id INT AUTO_INCREMENT PRIMARY KEY,
        name VARCHAR(150) NOT NULL,
        phone VARCHAR(30) NOT NULL UNIQUE,
        points INT NOT NULL DEFAULT 0,
        student_code VARCHAR(30) NULL UNIQUE,
        password_hash VARCHAR(255) NULL,
        role VARCHAR(20) NOT NULL DEFAULT 'student',
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""",
    """CREATE TABLE IF NOT EXISTS Orders (
        order_id INT AUTO_INCREMENT PRIMARY KEY,
        customer_id INT NULL,
        order_date DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        subtotal DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
        points_used INT NOT NULL DEFAULT 0,
        discount_amount DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
        total_price DECIMAL(10, 2) NOT NULL,
        points_earned INT NOT NULL DEFAULT 0,
        order_channel VARCHAR(20) NOT NULL DEFAULT 'POS',
        cash_received DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
        staff_id INT NULL,
        status VARCHAR(20) NOT NULL DEFAULT 'COMPLETED',
        void_reason VARCHAR(255) NULL,
        voided_at DATETIME NULL,
        voided_by INT NULL,
        CONSTRAINT fk_orders_customer FOREIGN KEY (customer_id) REFERENCES Customer(customer_id) ON DELETE SET NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""",
    """CREATE TABLE IF NOT EXISTS Order_Detail (
        detail_id INT AUTO_INCREMENT PRIMARY KEY,
        order_id INT NOT NULL,
        book_id INT NOT NULL,
        quantity INT NOT NULL,
        unit_price DECIMAL(10, 2) NOT NULL,
        CONSTRAINT fk_od_order FOREIGN KEY (order_id) REFERENCES Orders(order_id) ON DELETE CASCADE,
        CONSTRAINT fk_od_book FOREIGN KEY (book_id) REFERENCES Book(book_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""",
    """CREATE TABLE IF NOT EXISTS Reservation (
        reservation_id INT AUTO_INCREMENT PRIMARY KEY,
        customer_id INT NOT NULL,
        book_id INT NOT NULL,
        quantity INT NOT NULL DEFAULT 1,
        reserve_date DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        pickup_code VARCHAR(20) NOT NULL UNIQUE,
        status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
        note VARCHAR(255) NULL,
        order_id INT NULL,
        CONSTRAINT fk_res_customer FOREIGN KEY (customer_id) REFERENCES Customer(customer_id),
        CONSTRAINT fk_res_book FOREIGN KEY (book_id) REFERENCES Book(book_id),
        CONSTRAINT fk_res_order FOREIGN KEY (order_id) REFERENCES Orders(order_id) ON DELETE SET NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""",
]

DDL_STATEMENTS_SQLITE = [
    """CREATE TABLE IF NOT EXISTS Category (
        category_id INTEGER PRIMARY KEY AUTOINCREMENT,
        category_name TEXT NOT NULL UNIQUE
    )""",
    """CREATE TABLE IF NOT EXISTS Publisher (
        pub_id INTEGER PRIMARY KEY AUTOINCREMENT,
        pub_name TEXT NOT NULL UNIQUE
    )""",
    """CREATE TABLE IF NOT EXISTS Author (
        author_id INTEGER PRIMARY KEY AUTOINCREMENT,
        author_name TEXT NOT NULL UNIQUE
    )""",
    """CREATE TABLE IF NOT EXISTS Book (
        book_id INTEGER PRIMARY KEY AUTOINCREMENT,
        category_id INTEGER NOT NULL,
        pub_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        isbn TEXT NOT NULL UNIQUE,
        price REAL NOT NULL,
        stock_qty INTEGER NOT NULL DEFAULT 0,
        min_stock INTEGER NOT NULL DEFAULT 5,
        description TEXT,
        cover_accent TEXT NOT NULL DEFAULT 'pink',
        FOREIGN KEY (category_id) REFERENCES Category(category_id),
        FOREIGN KEY (pub_id) REFERENCES Publisher(pub_id)
    )""",
    """CREATE TABLE IF NOT EXISTS Book_Author (
        book_id INTEGER NOT NULL,
        author_id INTEGER NOT NULL,
        PRIMARY KEY (book_id, author_id),
        FOREIGN KEY (book_id) REFERENCES Book(book_id) ON DELETE CASCADE,
        FOREIGN KEY (author_id) REFERENCES Author(author_id) ON DELETE CASCADE
    )""",
    """CREATE TABLE IF NOT EXISTS Customer (
        customer_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        phone TEXT NOT NULL UNIQUE,
        points INTEGER NOT NULL DEFAULT 0,
        student_code TEXT UNIQUE,
        password_hash TEXT,
        role TEXT NOT NULL DEFAULT 'student',
        created_at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS Orders (
        order_id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_id INTEGER,
        order_date TEXT NOT NULL,
        subtotal REAL NOT NULL DEFAULT 0,
        points_used INTEGER NOT NULL DEFAULT 0,
        discount_amount REAL NOT NULL DEFAULT 0,
        total_price REAL NOT NULL,
        points_earned INTEGER NOT NULL DEFAULT 0,
        order_channel TEXT NOT NULL DEFAULT 'POS',
        cash_received REAL NOT NULL DEFAULT 0,
        staff_id INTEGER,
        status TEXT NOT NULL DEFAULT 'COMPLETED',
        void_reason TEXT,
        voided_at TEXT,
        voided_by INTEGER,
        FOREIGN KEY (customer_id) REFERENCES Customer(customer_id) ON DELETE SET NULL
    )""",
    """CREATE TABLE IF NOT EXISTS Order_Detail (
        detail_id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER NOT NULL,
        book_id INTEGER NOT NULL,
        quantity INTEGER NOT NULL,
        unit_price REAL NOT NULL,
        FOREIGN KEY (order_id) REFERENCES Orders(order_id) ON DELETE CASCADE,
        FOREIGN KEY (book_id) REFERENCES Book(book_id)
    )""",
    """CREATE TABLE IF NOT EXISTS Reservation (
        reservation_id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_id INTEGER NOT NULL,
        book_id INTEGER NOT NULL,
        quantity INTEGER NOT NULL DEFAULT 1,
        reserve_date TEXT NOT NULL,
        pickup_code TEXT NOT NULL UNIQUE,
        status TEXT NOT NULL DEFAULT 'PENDING',
        note TEXT,
        order_id INTEGER,
        FOREIGN KEY (customer_id) REFERENCES Customer(customer_id),
        FOREIGN KEY (book_id) REFERENCES Book(book_id),
        FOREIGN KEY (order_id) REFERENCES Orders(order_id) ON DELETE SET NULL
    )""",
]


SAMPLE_CATEGORIES = [
    "วิทยาการคอมพิวเตอร์และ AI",
    "ฐานข้อมูลและวิศวกรรมซอฟต์แวร์",
    "พัฒนาตนเองและจิตวิทยา",
    "ธุรกิจและการตลาดยุคใหม่",
    "นิยายและวรรณกรรม",
    "ภาษาและเตรียมสอบ",
]

SAMPLE_PUBLISHERS = [
    "สำนักพิมพ์ซีเอ็ดยูเคชั่น (ตัวอย่าง)",
    "สำนักพิมพ์อินโฟเพรส (ตัวอย่าง)",
    "สำนักพิมพ์วีเลิร์น (ตัวอย่าง)",
    "สำนักพิมพ์นานมีบุ๊คส์ (ตัวอย่าง)",
    "Campus Academic Press (ตัวอย่าง)",
    "O'Reilly Sample Edition (ตัวอย่าง)",
]

SAMPLE_AUTHORS = [
    "ดร.กิตติศักดิ์ วัฒนากูล",
    "อ.พิมพ์ชนก ศรีสุวรรณ",
    "รศ.ดร.สมชาย เจริญวิทย์",
    "ปิยะวัฒน์ อินทรสุข",
    "ณัฐริกา แสงจันทร์",
    "อภิวัฒน์ เกียรติขจร",
    "สุภาวดี มณีรัตน์",
    "เจมส์ เคลียร์ (แปล)",
    "มอร์แกน เฮาเซิล (แปล)",
    "เคย์โกะ ฮิงาชิโนะ (แปล)",
    "ชนาธิป ภักดี",
    "พิมพ์ลดา ทองคำ",
    "Dr. Alex Mercer",
]

SAMPLE_BOOKS = [
    ("คู่มือเขียน Python & Flask สร้างเว็บแอปครบวงจร", "978616204101", "วิทยาการคอมพิวเตอร์และ AI",
     "สำนักพิมพ์ซีเอ็ดยูเคชั่น (ตัวอย่าง)", ["ดร.กิตติศักดิ์ วัฒนากูล", "อ.พิมพ์ชนก ศรีสุวรรณ"], 390.00, 18, 5, "blue",
     "ปูพื้นฐานการสร้างเว็บแอปด้วย Python Flask เชื่อมฐานข้อมูล MySQL/TiDB Cloud และ Deploy ขึ้น Vercel"),
    ("AI & Machine Learning สำหรับนักศึกษายุคใหม่", "978616204102", "วิทยาการคอมพิวเตอร์และ AI",
     "Campus Academic Press (ตัวอย่าง)", ["รศ.ดร.สมชาย เจริญวิทย์", "Dr. Alex Mercer"], 480.00, 4, 6, "pink",
     "รวมแนวคิด Deep Learning, Prompt Engineering และตัวอย่างการประยุกต์ใช้งานจริงในระดับมหาวิทยาลัย"),
    ("ออกแบบฐานข้อมูล SQL & Relational Model", "978616204103", "ฐานข้อมูลและวิศวกรรมซอฟต์แวร์",
     "Campus Academic Press (ตัวอย่าง)", ["ดร.กิตติศักดิ์ วัฒนากูล"], 350.00, 14, 5, "blue",
     "อธิบายการทำ Normalization, ERD Diagram, Primary/Foreign Key และการเขียน Query ขั้นสูง"),
    ("Clean Code ฉบับเข้าใจง่ายสำหรับทีมเดฟ", "978616204104", "ฐานข้อมูลและวิศวกรรมซอฟต์แวร์",
     "O'Reilly Sample Edition (ตัวอย่าง)", ["Dr. Alex Mercer", "ชนาธิป ภักดี"], 520.00, 3, 5, "blue",
     "เทคนิคการตั้งชื่อตัวแปร แยกโมดูล HTML/CSS/JS และเขียนโค้ดให้อ่านง่ายพร้อมทำงานเป็นทีม"),
    ("System Analysis & Design ฉบับใช้งานจริง", "978616204105", "ฐานข้อมูลและวิศวกรรมซอฟต์แวร์",
     "สำนักพิมพ์อินโฟเพรส (ตัวอย่าง)", ["อ.พิมพ์ชนก ศรีสุวรรณ"], 410.00, 12, 4, "pink",
     "ครอบคลุมการวิเคราะห์ระบบ Use Case, DFD, ER Diagram และการส่งมอบโปรเจกต์ซอฟต์แวร์"),
    ("Atomic Habits: เพราะชีวิตดีได้กว่าที่เป็น", "978616287106", "พัฒนาตนเองและจิตวิทยา",
     "สำนักพิมพ์วีเลิร์น (ตัวอย่าง)", ["เจมส์ เคลียร์ (แปล)"], 320.00, 22, 6, "pink",
     "วิธีสร้างนิสัยเล็ก ๆ ที่เปลี่ยนผลลัพธ์ชีวิตและการเรียนในระยะยาวด้วยหลักวิทยาศาสตร์พฤติกรรม"),
    ("จิตวิทยาว่าด้วยเงิน (The Psychology of Money)", "978616287107", "พัฒนาตนเองและจิตวิทยา",
     "สำนักพิมพ์วีเลิร์น (ตัวอย่าง)", ["มอร์แกน เฮาเซิล (แปล)"], 295.00, 5, 5, "blue",
     "19 บทเรียนเรื่องความคิดและพฤติกรรมที่ส่งผลต่อการจัดการการเงินของคนรุ่นใหม่"),
    ("พักใจบ้างก็ได้ในวันที่เรียนหนัก", "978616287108", "พัฒนาตนเองและจิตวิทยา",
     "สำนักพิมพ์นานมีบุ๊คส์ (ตัวอย่าง)", ["ณัฐริกา แสงจันทร์"], 240.00, 15, 5, "pink",
     "รวมข้อคิดอบอุ่นและการจัดสมดุลชีวิตระหว่างการเรียน โปรเจกต์ และสุขภาพใจ"),
    ("การตลาดดิจิทัลสำหรับแบรนด์เล็กให้ปัง", "978616204109", "ธุรกิจและการตลาดยุคใหม่",
     "สำนักพิมพ์อินโฟเพรส (ตัวอย่าง)", ["ปิยะวัฒน์ อินทรสุข", "สุภาวดี มณีรัตน์"], 340.00, 9, 4, "blue",
     "เจาะลึกกลยุทธ์คอนเทนต์สั้น UX ของหน้าเว็บ และการสร้างความภักดีของลูกค้าด้วยระบบแต้มสะสม"),
    ("Startup Playbook: เปลี่ยนไอเดียในรั้วมหาลัยเป็นธุรกิจ", "978616204110", "ธุรกิจและการตลาดยุคใหม่",
     "สำนักพิมพ์ซีเอ็ดยูเคชั่น (ตัวอย่าง)", ["อภิวัฒน์ เกียรติขจร"], 310.00, 11, 4, "pink",
     "แนวทางสร้าง MVP, ทดสอบตลาด, ตั้งราคา และเตรียม Pitch Deck ให้โดนใจ"),
    ("ปาฏิหาริย์ร้านชำของคุณนามิยะ", "978616182111", "นิยายและวรรณกรรม",
     "สำนักพิมพ์นานมีบุ๊คส์ (ตัวอย่าง)", ["เคย์โกะ ฮิงาชิโนะ (แปล)"], 295.00, 2, 5, "pink",
     "นวนิยายอบอุ่นหัวใจเกี่ยวกับตู้รับจดหมายลึกลับที่เชื่อมโยงอดีตและปัจจุบัน"),
    ("ห้องสมุดเที่ยงคืนกับกาแฟแก้วโปรด", "978616182112", "นิยายและวรรณกรรม",
     "สำนักพิมพ์นานมีบุ๊คส์ (ตัวอย่าง)", ["พิมพ์ลดา ทองคำ"], 265.00, 16, 4, "blue",
     "เรื่องสั้นละมุนละไมของนักอ่านและผู้คนที่ได้พบคำตอบของชีวิตระหว่างชั้นหนังสือ"),
    ("เตรียมสอบ TOEIC ครบ 4 ทักษะ ฉบับเร่งรัด", "978616204113", "ภาษาและเตรียมสอบ",
     "สำนักพิมพ์ซีเอ็ดยูเคชั่น (ตัวอย่าง)", ["สุภาวดี มณีรัตน์"], 380.00, 20, 5, "blue",
     "สรุปไวยากรณ์ คำศัพท์เจอบ่อย และแนวข้อสอบพร้อมเฉลยละเอียดสำหรับนักศึกษา"),
    ("ภาษาอังกฤษเพื่อการนำเสนอโปรเจกต์ไอที", "978616204114", "ภาษาและเตรียมสอบ",
     "Campus Academic Press (ตัวอย่าง)", ["Dr. Alex Mercer", "พิมพ์ลดา ทองคำ"], 270.00, 10, 4, "pink",
     "คลังประโยคและการฝึกออกเสียงสำหรับพรีเซนต์งานเทคและการสัมภาษณ์งานสายซอฟต์แวร์"),
    ("HTML, CSS & JavaScript สำหรับมือใหม่ถึงมือโปร", "978616204115", "วิทยาการคอมพิวเตอร์และ AI",
     "สำนักพิมพ์อินโฟเพรส (ตัวอย่าง)", ["อ.พิมพ์ชนก ศรีสุวรรณ", "ชนาธิป ภักดี"], 360.00, 13, 5, "pink",
     "สร้าง UI สวยทันสมัย รองรับ Responsive, Light/Dark Mode และเชื่อม REST API"),
    ("Data Visualization & Dashboard Design", "978616204116", "ฐานข้อมูลและวิศวกรรมซอฟต์แวร์",
     "O'Reilly Sample Edition (ตัวอย่าง)", ["ดร.กิตติศักดิ์ วัฒนากูล", "ณัฐริกา แสงจันทร์"], 450.00, 7, 4, "blue",
     "หลักการออกแบบรายงานและแดชบอร์ดให้อ่านง่าย สื่อสารข้อมูลได้แม่นยำและน่าเชื่อถือ"),
]


def _ensure_migrations() -> None:
    """เพิ่มคอลัมน์ใหม่ให้ตารางเดิมอัตโนมัติ (กรณีเปิดไฟล์ DB รุ่นเก่า)"""
    order_cols = db.table_columns("Orders")
    if "status" not in order_cols:
        db.execute("ALTER TABLE Orders ADD COLUMN status VARCHAR(20) NOT NULL DEFAULT 'COMPLETED'")
    if "void_reason" not in order_cols:
        db.execute("ALTER TABLE Orders ADD COLUMN void_reason VARCHAR(255) NULL")
    if "voided_at" not in order_cols:
        col_type = "DATETIME NULL" if db.is_tidb() else "TEXT"
        db.execute(f"ALTER TABLE Orders ADD COLUMN voided_at {col_type}")
    if "voided_by" not in order_cols:
        col_type = "INT NULL" if db.is_tidb() else "INTEGER"
        db.execute(f"ALTER TABLE Orders ADD COLUMN voided_by {col_type}")
    db.commit()


def ensure_schema_and_seed() -> None:
    statements = DDL_STATEMENTS_MYSQL if db.is_tidb() else DDL_STATEMENTS_SQLITE
    for stmt in statements:
        db.execute(stmt)
    db.commit()
    _ensure_migrations()

    row = db.query_one("SELECT COUNT(*) AS cnt FROM Book")
    if row and int(row["cnt"]) > 0:
        # เพิ่มบัญชี manager หากยังไม่มี (กรณีใช้ DB รุ่นเก่าที่มีแต่ staff)
        existing_mgr = db.query_one("SELECT customer_id FROM Customer WHERE student_code = 'manager'")
        if not existing_mgr:
            db.execute(
                """INSERT INTO Customer (name, phone, points, student_code, password_hash, role, created_at)
                   VALUES (?, ?, 0, 'manager', ?, 'manager', ?)""",
                (
                    "ผู้จัดการร้าน (Manager ตัวอย่าง)",
                    "0800000001",
                    generate_password_hash("manager1234", method="pbkdf2:sha256"),
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                ),
                commit=True,
            )
        return

    now = datetime.now()
    now_str = now.strftime("%Y-%m-%d %H:%M:%S")

    cat_map: dict[str, int] = {}
    for name in SAMPLE_CATEGORIES:
        ex = db.query_one("SELECT category_id FROM Category WHERE category_name = ?", (name,))
        cat_map[name] = ex["category_id"] if ex else db.execute(
            "INSERT INTO Category (category_name) VALUES (?)", (name,)
        )

    pub_map: dict[str, int] = {}
    for name in SAMPLE_PUBLISHERS:
        ex = db.query_one("SELECT pub_id FROM Publisher WHERE pub_name = ?", (name,))
        pub_map[name] = ex["pub_id"] if ex else db.execute(
            "INSERT INTO Publisher (pub_name) VALUES (?)", (name,)
        )

    author_map: dict[str, int] = {}
    for name in SAMPLE_AUTHORS:
        ex = db.query_one("SELECT author_id FROM Author WHERE author_name = ?", (name,))
        author_map[name] = ex["author_id"] if ex else db.execute(
            "INSERT INTO Author (author_name) VALUES (?)", (name,)
        )

    book_ids: list[tuple[int, float]] = []
    for title, isbn12, cat_name, pub_name, authors, price, stock_qty, min_stock, accent, desc in SAMPLE_BOOKS:
        isbn = make_isbn13(isbn12)
        ex = db.query_one("SELECT book_id FROM Book WHERE isbn = ?", (isbn,))
        if ex:
            bid = ex["book_id"]
        else:
            bid = db.execute(
                """INSERT INTO Book (category_id, pub_id, title, isbn, price, stock_qty, min_stock, description, cover_accent)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (cat_map[cat_name], pub_map[pub_name], title, isbn, price, stock_qty, min_stock, desc, accent),
            )
            for a_name in authors:
                db.execute("INSERT INTO Book_Author (book_id, author_id) VALUES (?, ?)", (bid, author_map[a_name]))
        book_ids.append((bid, price))

    mgr_pw = generate_password_hash("manager1234", method="pbkdf2:sha256")
    staff_pw = generate_password_hash("staff1234", method="pbkdf2:sha256")
    student_pw = generate_password_hash("student1234", method="pbkdf2:sha256")

    def upsert_customer(name, phone, points, student_code, pw_hash, role):
        ex = db.query_one("SELECT customer_id FROM Customer WHERE phone = ?", (phone,))
        if ex:
            return ex["customer_id"]
        return db.execute(
            """INSERT INTO Customer (name, phone, points, student_code, password_hash, role, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (name, phone, points, student_code, pw_hash, role, now_str),
        )

    mgr_id = upsert_customer("ผู้จัดการร้าน (Manager ตัวอย่าง)", "0800000001", 0, "manager", mgr_pw, "manager")
    staff_id = upsert_customer("พนักงานขาย (Staff ตัวอย่าง)", "0800000000", 0, "staff", staff_pw, "staff")
    # แต้มเริ่มต้นก่อนนับออเดอร์ตัวอย่าง: ให้ยอดคงเหลือสุดท้ายสอดคล้องกับประวัติซื้อจริง
    stu1_id = upsert_customer("ธนภัทร นักศึกษาตัวอย่าง", "0812345678", 24, "6701001", student_pw, "student")
    stu2_id = upsert_customer("พิมพ์มาดา นักศึกษาตัวอย่าง", "0898765432", 12, "6701002", student_pw, "student")
    stu3_id = upsert_customer("ภูมิภัทร สมาชิกทั่วไป", "0865554321", 45, "6701003", student_pw, "student")

    # ประวัติการขายตัวอย่างย้อนหลัง 6 วัน (เพื่อให้กราฟและรายงาน SQL สวยพร้อมนำเสนอทันที)
    sample_orders = [
        (stu1_id, 5, [(0, 1), (5, 1)], 0, "POS", staff_id),       # 710 (+7)
        (stu2_id, 4, [(2, 1), (6, 1)], 0, "POS", staff_id),       # 645 (+6)
        (stu3_id, 3, [(3, 1), (10, 1)], 20, "POS", mgr_id),       # 815 - 50 = 765 (+7)
        (None,    2, [(12, 2)], 0, "POS", staff_id),              # 760 walk-in
        (stu1_id, 1, [(1, 1), (7, 1)], 0, "ONLINE", staff_id),    # 720 (+7)
        (stu3_id, 0, [(8, 1), (14, 1)], 0, "POS", staff_id),      # 700 (+7) บิลวันนี้
    ]
    for cust_id, days_ago, items, pts_used, channel, actor_id in sample_orders:
        order_dt = (now - timedelta(days=days_ago, hours=1)).strftime("%Y-%m-%d %H:%M:%S")
        subtotal = sum(book_ids[idx][1] * qty for idx, qty in items)
        discount = (pts_used // 20) * 50.0
        total = max(0.0, subtotal - discount)
        pts_earned = int(total // 100) if cust_id else 0
        cash = total if channel == "ONLINE" else ((int(total // 100) + 1) * 100)
        oid = db.execute(
            """INSERT INTO Orders (customer_id, order_date, subtotal, points_used, discount_amount,
                                   total_price, points_earned, order_channel, cash_received, staff_id, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'COMPLETED')""",
            (cust_id, order_dt, subtotal, pts_used, discount, total, pts_earned, channel, cash, actor_id),
        )
        for idx, qty in items:
            bid, unit_price = book_ids[idx]
            db.execute(
                "INSERT INTO Order_Detail (order_id, book_id, quantity, unit_price) VALUES (?, ?, ?, ?)",
                (oid, bid, qty, unit_price),
            )

    # รายการจองออนไลน์ตัวอย่าง
    sample_res = [
        (stu1_id, book_ids[14][0], 1, "RSV-1001", "PENDING", "ขอรับช่วงพักเที่ยงพรุ่งนี้ครับ", 0),
        (stu2_id, book_ids[8][0],  1, "RSV-1002", "READY",   "จ่ายเงินหน้าร้าน", 0),
        (stu3_id, book_ids[11][0], 1, "RSV-1003", "PENDING", "จองไว้เตรียมอ่านสอบปลายภาค", 0),
    ]
    for cust_id, bid, qty, code, status, note, days_ago in sample_res:
        rdt = (now - timedelta(days=days_ago, hours=1)).strftime("%Y-%m-%d %H:%M:%S")
        db.execute(
            """INSERT INTO Reservation (customer_id, book_id, quantity, reserve_date, pickup_code, status, note)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (cust_id, bid, qty, rdt, code, status, note),
        )

    db.commit()


if __name__ == "__main__":
    from flask import Flask
    _app = Flask(__name__)
    with _app.app_context():
        ensure_schema_and_seed()
        print(f"[OK] เตรียมฐานข้อมูลเรียบร้อย (Engine: {db.get_db_engine().upper()})")
        db.close_db()
