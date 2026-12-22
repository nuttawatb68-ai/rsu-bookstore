-- ============================================================================
-- schema_tidb.sql — โครงสร้างฐานข้อมูลร้านหนังสือสำหรับ TiDB Cloud (MySQL-compatible)
-- อิงจาก ERD 8 ตารางหลัก + 1 ตารางเสริมสำหรับระบบนักศึกษาจองออนไลน์ (รวม 9 ตาราง)
-- วิธีใช้: คัดลอกไฟล์นี้ไปวางใน TiDB Cloud Console > SQL Editor แล้วกด Run
-- ============================================================================

-- 1) Category — หมวดหมู่หนังสือ (1:N กับ Book)
CREATE TABLE IF NOT EXISTS Category (
    category_id   INT AUTO_INCREMENT PRIMARY KEY,
    category_name VARCHAR(100) NOT NULL UNIQUE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 2) Publisher — สำนักพิมพ์ (1:N กับ Book)
CREATE TABLE IF NOT EXISTS Publisher (
    pub_id   INT AUTO_INCREMENT PRIMARY KEY,
    pub_name VARCHAR(150) NOT NULL UNIQUE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 3) Author — ผู้แต่ง (M:N กับ Book ผ่าน Book_Author)
CREATE TABLE IF NOT EXISTS Author (
    author_id   INT AUTO_INCREMENT PRIMARY KEY,
    author_name VARCHAR(150) NOT NULL UNIQUE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 4) Book — หนังสือ
CREATE TABLE IF NOT EXISTS Book (
    book_id      INT AUTO_INCREMENT PRIMARY KEY,
    category_id  INT NOT NULL,
    pub_id       INT NOT NULL,
    title        VARCHAR(255) NOT NULL,
    isbn         VARCHAR(32) NOT NULL UNIQUE,
    price        DECIMAL(10, 2) NOT NULL,
    stock_qty    INT NOT NULL DEFAULT 0,
    min_stock    INT NOT NULL DEFAULT 5,
    description  TEXT NULL,
    cover_accent VARCHAR(20) NOT NULL DEFAULT 'pink',
    CONSTRAINT fk_book_category FOREIGN KEY (category_id) REFERENCES Category(category_id),
    CONSTRAINT fk_book_publisher FOREIGN KEY (pub_id) REFERENCES Publisher(pub_id),
    INDEX idx_book_title (title),
    INDEX idx_book_isbn (isbn)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 5) Book_Author — ตารางเชื่อมหนังสือกับผู้แต่งแบบ M:N
CREATE TABLE IF NOT EXISTS Book_Author (
    book_id   INT NOT NULL,
    author_id INT NOT NULL,
    PRIMARY KEY (book_id, author_id),
    CONSTRAINT fk_ba_book   FOREIGN KEY (book_id)   REFERENCES Book(book_id)     ON DELETE CASCADE,
    CONSTRAINT fk_ba_author FOREIGN KEY (author_id) REFERENCES Author(author_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 6) Customer — สมาชิก / นักศึกษา / พนักงาน / ผู้จัดการร้าน
--    role: 'manager' | 'staff' | 'student'
CREATE TABLE IF NOT EXISTS Customer (
    customer_id   INT AUTO_INCREMENT PRIMARY KEY,
    name          VARCHAR(150) NOT NULL,
    phone         VARCHAR(30)  NOT NULL UNIQUE,
    points        INT          NOT NULL DEFAULT 0,
    student_code  VARCHAR(30)  NULL UNIQUE,
    password_hash VARCHAR(255) NULL,
    role          VARCHAR(20)  NOT NULL DEFAULT 'student',
    created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 7) Orders — หัวบิลการขาย (status รองรับการยกเลิกบิลแบบคงประวัติ audit)
CREATE TABLE IF NOT EXISTS Orders (
    order_id        INT AUTO_INCREMENT PRIMARY KEY,
    customer_id     INT NULL,
    order_date      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    subtotal        DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    points_used     INT NOT NULL DEFAULT 0,
    discount_amount DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    total_price     DECIMAL(10, 2) NOT NULL,
    points_earned   INT NOT NULL DEFAULT 0,
    order_channel   VARCHAR(20) NOT NULL DEFAULT 'POS',
    cash_received   DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
    staff_id        INT NULL,
    status          VARCHAR(20) NOT NULL DEFAULT 'COMPLETED',
    void_reason     VARCHAR(255) NULL,
    voided_at       DATETIME NULL,
    voided_by       INT NULL,
    CONSTRAINT fk_orders_customer FOREIGN KEY (customer_id) REFERENCES Customer(customer_id) ON DELETE SET NULL,
    INDEX idx_orders_date (order_date),
    INDEX idx_orders_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 8) Order_Detail — รายละเอียดหนังสือในแต่ละบิล (M:N ระหว่าง Orders กับ Book)
CREATE TABLE IF NOT EXISTS Order_Detail (
    detail_id  INT AUTO_INCREMENT PRIMARY KEY,
    order_id   INT NOT NULL,
    book_id    INT NOT NULL,
    quantity   INT NOT NULL,
    unit_price DECIMAL(10, 2) NOT NULL,
    CONSTRAINT fk_od_order FOREIGN KEY (order_id) REFERENCES Orders(order_id) ON DELETE CASCADE,
    CONSTRAINT fk_od_book  FOREIGN KEY (book_id)  REFERENCES Book(book_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 9) Reservation — ตารางเสริมสำหรับระบบจองหนังสือออนไลน์ของนักศึกษา
CREATE TABLE IF NOT EXISTS Reservation (
    reservation_id INT AUTO_INCREMENT PRIMARY KEY,
    customer_id    INT NOT NULL,
    book_id        INT NOT NULL,
    quantity       INT NOT NULL DEFAULT 1,
    reserve_date   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    pickup_code    VARCHAR(20) NOT NULL UNIQUE,
    status         VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    note           VARCHAR(255) NULL,
    order_id       INT NULL,
    CONSTRAINT fk_res_customer FOREIGN KEY (customer_id) REFERENCES Customer(customer_id),
    CONSTRAINT fk_res_book     FOREIGN KEY (book_id)     REFERENCES Book(book_id),
    CONSTRAINT fk_res_order    FOREIGN KEY (order_id)    REFERENCES Orders(order_id) ON DELETE SET NULL,
    INDEX idx_res_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
