-- ============================================================================
-- queries_demo.sql — รวมคำสั่ง SQL สำหรับการประมวลผลและนำเสนอ (ตรงตามสไลด์)
-- ============================================================================

-- 1) สรุปหนังสือขายดีและยอดขายแยกตามหมวดหมู่ (Order_Detail, Book, Category, Orders)
SELECT
    c.category_name,
    b.title,
    b.isbn,
    SUM(od.quantity) AS total_sold_qty,
    SUM(od.quantity * od.unit_price) AS total_revenue
FROM Order_Detail od
JOIN Orders o    ON o.order_id = od.order_id
JOIN Book b      ON b.book_id = od.book_id
JOIN Category c  ON c.category_id = b.category_id
WHERE o.status = 'COMPLETED'
GROUP BY c.category_id, c.category_name, b.book_id, b.title, b.isbn
ORDER BY total_sold_qty DESC, total_revenue DESC;

-- 1.1) สรุปยอดขายแยกตามหมวดหมู่
SELECT
    c.category_name,
    SUM(od.quantity) AS total_sold_qty,
    SUM(od.quantity * od.unit_price) AS category_revenue
FROM Order_Detail od
JOIN Orders o    ON o.order_id = od.order_id
JOIN Book b      ON b.book_id = od.book_id
JOIN Category c  ON c.category_id = b.category_id
WHERE o.status = 'COMPLETED'
GROUP BY c.category_id, c.category_name
ORDER BY category_revenue DESC;

-- 2) ตรวจสอบหนังสือใกล้หมดสต็อกเทียบเกณฑ์ขั้นต่ำ (Book, Publisher)
SELECT
    b.book_id,
    b.isbn,
    b.title,
    p.pub_name,
    b.stock_qty,
    b.min_stock,
    (b.min_stock - b.stock_qty) AS shortage_qty
FROM Book b
JOIN Publisher p ON p.pub_id = b.pub_id
WHERE b.stock_qty <= b.min_stock
ORDER BY b.stock_qty ASC, b.title ASC;

-- 3) จัดอันดับลูกค้าประจำตามยอดซื้อรวมและแต้มสะสม (Customer, Orders)
SELECT
    c.customer_id,
    c.student_code,
    c.name,
    c.phone,
    c.points,
    COUNT(o.order_id) AS bill_count,
    COALESCE(SUM(o.total_price), 0) AS lifetime_spent
FROM Customer c
LEFT JOIN Orders o
    ON o.customer_id = c.customer_id
   AND o.status = 'COMPLETED'
WHERE c.role = 'student'
GROUP BY c.customer_id, c.student_code, c.name, c.phone, c.points
ORDER BY lifetime_spent DESC, c.points DESC;
