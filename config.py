"""
config.py — จุดแก้ไขข้อมูลร้าน รายชื่อทีม และกติกาแต้มสะสม
แก้ไฟล์นี้ไฟล์เดียว อัปเดตทั้งเว็บอัตโนมัติ (รองรับทั้งค่าตายตัวและ Environment Variables)
"""
import os
from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------------------
# 1) ข้อมูลร้านหนังสือ (แก้ไขชื่อร้าน สโลแกน ที่อยู่ และเบอร์โทรได้ที่นี่)
# ---------------------------------------------------------------------------
SHOP_NAME = os.getenv("SHOP_NAME", "Campus Pastel Bookstore")
SHOP_SUBTITLE = os.getenv("SHOP_SUBTITLE", "ระบบจัดการร้านหนังสือและคลังสินค้า")
SHOP_ADDRESS = os.getenv("SHOP_ADDRESS", "52/347 เมืองเอก ถ.พหลโยธิน ปทุมธานี 12000 (แก้ไขได้ที่ config.py)")
SHOP_PHONE = os.getenv("SHOP_PHONE", "02-000-0000")
SHOP_EMAIL = os.getenv("SHOP_EMAIL", "bookstore@example.com")
SHOP_TAX_ID = os.getenv("SHOP_TAX_ID", "0-0000-00000-00-0")

# ---------------------------------------------------------------------------
# 2) ข้อมูลทีมผู้จัดทำ (แสดงที่ท้ายเว็บ Footer และหน้ารายงาน)
# ---------------------------------------------------------------------------
TEAM_MEMBERS = [
    {"name": "สมาชิกคนที่ 1 (แก้ไขได้ที่ config.py)", "role": "Project Lead / Backend & DB"},
    {"name": "สมาชิกคนที่ 2 (แก้ไขได้ที่ config.py)", "role": "Frontend / UX-UI"},
    {"name": "สมาชิกคนที่ 3 (แก้ไขได้ที่ config.py)", "role": "System Analyst / QA"},
]
COURSE_LABEL = os.getenv("COURSE_LABEL", "โครงงานระบบสารสนเทศ — แก้ไขชื่อรายวิชาได้ที่ config.py")

# ---------------------------------------------------------------------------
# 3) กฎแต้มสะสมสมาชิก (ตรงตามข้อกำหนดทางธุรกิจ)
#    - ซื้อครบ 100 บาท ได้รับ 1 แต้ม (คิดจากยอดสุทธิหลังหักส่วนลด)
#    - ใช้ 20 แต้ม แลกส่วนลด 50 บาท (แลกได้ทีละ 20 แต้ม)
# ---------------------------------------------------------------------------
POINTS_BAHT_PER_POINT = 100
POINTS_REDEEM_STEP = 20
POINTS_DISCOUNT_PER_STEP = 50

# ค่าเริ่มต้นแจ้งเตือนสต็อกใกล้หมด (เมื่อ stock_qty <= min_stock)
DEFAULT_MIN_STOCK = 5

# ---------------------------------------------------------------------------
# 4) การตั้งค่า Flask & ความปลอดภัย
# ---------------------------------------------------------------------------
SECRET_KEY = os.getenv("SECRET_KEY", "dev-change-this-secret-key-in-vercel-env")
# เปิด/ปิด กล่องกดกรอกบัญชีทดสอบอัตโนมัติบนหน้า Login (ต้องเปิดใช้อย่างชัดเจน)
SHOW_DEMO_ACCOUNTS = os.getenv("SHOW_DEMO_ACCOUNTS", "false").lower() == "true"

# ---------------------------------------------------------------------------
# 5) การเชื่อมต่อฐานข้อมูล TiDB Cloud (MySQL)
#    ถ้าไม่ตั้งค่าจะสลับไปใช้ SQLite อัตโนมัติเพื่อให้รันทดสอบในเครื่องได้ทันที
# ---------------------------------------------------------------------------
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
TIDB_HOST = os.getenv("TIDB_HOST", "").strip()
TIDB_PORT = int(os.getenv("TIDB_PORT", "4000") or "4000")
TIDB_USER = os.getenv("TIDB_USER", "").strip()
TIDB_PASSWORD = os.getenv("TIDB_PASSWORD", "")
TIDB_DB = os.getenv("TIDB_DB", "test").strip()
TIDB_SSL_CA = os.getenv("TIDB_SSL_CA", "").strip()

SQLITE_PATH = os.getenv(
    "SQLITE_PATH",
    "/tmp/bookstore_demo.db"
    if os.getenv("VERCEL")
    else os.path.join(os.path.dirname(os.path.abspath(__file__)), "bookstore_demo.db"),
)

# สถานะการจองหนังสือออนไลน์
RESERVATION_STATUSES = {
    "PENDING": "รอตรวจสอบ / จัดเตรียม",
    "READY": "พร้อมรับที่ร้าน",
    "COMPLETED": "รับหนังสือแล้ว",
    "CANCELLED": "ยกเลิกแล้ว",
}

# บทบาทผู้ใช้งาน (ตรงตามผังสิทธิ์ในสไลด์ + พอร์ทัลนักศึกษา)
ROLE_LABELS = {
    "manager": "ผู้จัดการร้าน",
    "staff": "พนักงานขายหน้าร้าน",
    "student": "นักศึกษา / สมาชิก",
}
