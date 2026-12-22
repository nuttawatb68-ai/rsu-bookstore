/* ==========================================================================
   app.js — ฝั่งหน้าบ้านสำหรับระบบร้านหนังสือ (Vanilla JavaScript, XSS-safe)
   ========================================================================== */
(function () {
  "use strict";

  function escapeHtml(str) {
    return String(str == null ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatBaht(n) {
    return Number(n || 0).toLocaleString("th-TH", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    });
  }

  function showToast(msg, type) {
    const box = document.getElementById("toast-container");
    if (!box) return;
    const el = document.createElement("div");
    el.className = "toast " + (type || "info");
    el.textContent = msg;
    box.appendChild(el);
    setTimeout(() => el.remove(), 3400);
  }
  window.showToast = showToast;

  // ---------- 1) Light / Dark Mode ----------
  const themeBtn = document.getElementById("theme-toggle");
  function syncThemeIcon() {
    if (!themeBtn) return;
    const dark = document.documentElement.getAttribute("data-theme") === "dark";
    themeBtn.textContent = dark ? "☀️" : "🌙";
    themeBtn.title = dark ? "สลับเป็นโหมดสว่าง (Light Mode)" : "สลับเป็นโหมดมืด (Dark Mode)";
  }
  syncThemeIcon();
  if (themeBtn) {
    themeBtn.addEventListener("click", () => {
      const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      localStorage.setItem("bookstore-theme", next);
      syncThemeIcon();
    });
  }

  document.querySelectorAll(".progress-fill[data-progress]").forEach((bar) => {
    const progress = Number(bar.dataset.progress);
    if (Number.isFinite(progress)) {
      bar.style.width = `${Math.max(0, Math.min(100, progress))}%`;
    }
  });

  // ---------- 2) Mobile Nav Drawer ----------
  const navToggle = document.getElementById("nav-toggle");
  const navLinks = document.getElementById("nav-links");
  if (navToggle && navLinks) {
    navToggle.addEventListener("click", () => navLinks.classList.toggle("open"));
    navToggle.addEventListener("click", () => {
      navToggle.setAttribute("aria-expanded", String(navLinks.classList.contains("open")));
    });
    navLinks.querySelectorAll("a").forEach((link) => {
      link.addEventListener("click", () => {
        navLinks.classList.remove("open");
        navToggle.setAttribute("aria-expanded", "false");
      });
    });
  }

  // ---------- 3) Dismiss Flash Alerts ----------
  document.querySelectorAll(".alert-close").forEach((btn) => {
    btn.addEventListener("click", () => btn.closest(".alert")?.remove());
  });

  // ---------- 4) Modal Helpers ----------
  window.openModal = function (id) {
    const m = document.getElementById(id);
    if (m) m.classList.add("open");
  };
  window.closeModal = function (id) {
    const m = document.getElementById(id);
    if (m) m.classList.remove("open");
  };
  document.querySelectorAll(".modal-backdrop").forEach((bd) => {
    bd.addEventListener("click", (e) => {
      if (e.target === bd) bd.classList.remove("open");
    });
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      document.querySelectorAll(".modal-backdrop.open").forEach((bd) => bd.classList.remove("open"));
    }
  });

  // ---------- 5) Login / Register Tabs & Demo Fill ----------
  window.switchAuthTab = function (mode) {
    const fLogin = document.getElementById("form-login");
    const fReg = document.getElementById("form-register");
    const tLogin = document.getElementById("tab-login");
    const tReg = document.getElementById("tab-register");
    if (!fLogin || !fReg) return;
    const isReg = mode === "register";
    fLogin.style.display = isReg ? "none" : "block";
    fReg.style.display = isReg ? "block" : "none";
    tLogin?.classList.toggle("active", !isReg);
    tReg?.classList.toggle("active", isReg);
  };
  window.fillDemo = function (id, pw) {
    switchAuthTab("login");
    const iEl = document.getElementById("login-identifier");
    const pEl = document.getElementById("login-password");
    if (iEl) iEl.value = id;
    if (pEl) pEl.value = pw;
    showToast("กรอกบัญชีทดสอบ " + id + " แล้ว กดเข้าสู่ระบบได้เลย", "info");
  };

  // ---------- 6) Student Reserve Modal ----------
  window.openReserveModal = function (btn) {
    const d = btn.dataset;
    const bid = document.getElementById("res-book-id");
    const title = document.getElementById("res-book-title");
    const qty = document.getElementById("res-book-qty");
    const stock = document.getElementById("res-book-stock");
    if (bid) bid.value = d.id || "";
    if (title) title.textContent = d.title || "";
    if (stock) stock.textContent = d.stock || "0";
    if (qty) {
      qty.value = "1";
      qty.max = Math.min(10, Number(d.stock || 1));
    }
    openModal("reserve-modal");
  };

  // ---------- 7) Book Add/Edit Modal (Manager) ----------
  window.openBookModal = function (btn) {
    const d = btn ? btn.dataset : {};
    const isEdit = Boolean(d.id);
    document.getElementById("book-modal-title").textContent = isEdit ? "แก้ไขข้อมูลหนังสือ" : "เพิ่มหนังสือใหม่";
    document.getElementById("bm-id").value = d.id || "";
    document.getElementById("bm-title").value = d.title || "";
    document.getElementById("bm-isbn").value = d.isbn || "";
    document.getElementById("bm-price").value = d.price || "";
    document.getElementById("bm-stock").value = d.stock != null ? d.stock : "10";
    document.getElementById("bm-min").value = d.min != null ? d.min : "5";
    document.getElementById("bm-cat").value = d.cat || "";
    document.getElementById("bm-pub").value = d.pub || "";
    document.getElementById("bm-authors").value = d.authors && d.authors !== "-" ? d.authors : "";
    document.getElementById("bm-desc").value = d.desc || "";
    document.getElementById("bm-accent").value = d.accent || "pink";
    openModal("book-modal");
  };

  // ---------- 8) Customer Add/Edit Modal ----------
  window.openCustomerModal = function (btn) {
    const d = btn ? btn.dataset : {};
    const isEdit = Boolean(d.id);
    document.getElementById("cust-modal-title").textContent = isEdit ? "แก้ไขข้อมูลสมาชิก" : "เพิ่มสมาชิกใหม่";
    document.getElementById("cm-id").value = d.id || "";
    document.getElementById("cm-name").value = d.name || "";
    document.getElementById("cm-phone").value = d.phone || "";
    document.getElementById("cm-code").value = d.code || "";
    const ptsEl = document.getElementById("cm-points");
    if (ptsEl) ptsEl.value = d.points != null ? d.points : "0";
    const pwEl = document.getElementById("cm-password");
    if (pwEl) pwEl.value = "";
    openModal("customer-modal");
  };

  // ---------- 9) Master Data Edit Modal ----------
  window.openMasterModal = function (entity, label, id, name) {
    const form = document.getElementById("master-form");
    if (!form) return;
    form.action = "/master/" + entity + "/save";
    document.getElementById("master-modal-title").textContent = (id ? "แก้ไข" : "เพิ่ม") + label;
    document.getElementById("mm-id").value = id || "";
    document.getElementById("mm-name").value = name || "";
    openModal("master-modal");
  };

  // ---------- 10) Void Order Modal (Manager) ----------
  window.openVoidModal = function (orderId) {
    const form = document.getElementById("void-form");
    const lbl = document.getElementById("void-order-id");
    if (!form) return;
    form.action = "/orders/" + orderId + "/void";
    if (lbl) lbl.textContent = "#" + orderId;
    openModal("void-modal");
  };

  // ---------- 11) Receipt Print Mode Switcher ----------
  window.setReceiptMode = function (mode) {
    const sheet = document.getElementById("receipt-sheet");
    if (!sheet) return;
    sheet.classList.toggle("thermal", mode === "thermal");
    document.getElementById("btn-mode-a4")?.classList.toggle("btn-pink", mode !== "thermal");
    document.getElementById("btn-mode-thermal")?.classList.toggle("btn-pink", mode === "thermal");
  };

  // ---------- 12) POS Controller ----------
  const posRoot = document.getElementById("pos-root");
  if (posRoot) {
    const csrf = posRoot.dataset.csrf;
    const ptsBaht = Number(posRoot.dataset.ptsBaht || 100);
    const ptsStep = Number(posRoot.dataset.ptsStep || 20);
    const ptsDisc = Number(posRoot.dataset.ptsDisc || 50);

    const cart = new Map(); // book_id -> { book_id, title, isbn, price, stock_qty, quantity }
    let selectedMember = null;
    let redeemPoints = 0;

    const cartLinesEl = document.getElementById("pos-cart-lines");
    const memberSelect = document.getElementById("pos-member-select");
    const memberBadge = document.getElementById("pos-member-badge");
    const memberSearch = document.getElementById("pos-member-search");
    const memberSuggest = document.getElementById("pos-member-suggest");
    const isbnInput = document.getElementById("pos-isbn-input");
    const isbnBtn = document.getElementById("pos-isbn-btn");
    const redeemText = document.getElementById("pos-redeem-text");
    const redeemMinus = document.getElementById("pos-redeem-minus");
    const redeemPlus = document.getElementById("pos-redeem-plus");
    const cashInput = document.getElementById("pos-cash-input");
    const checkoutBtn = document.getElementById("pos-checkout-btn");

    const sumSubtotal = document.getElementById("sum-subtotal");
    const sumDiscount = document.getElementById("sum-discount");
    const sumTotal = document.getElementById("sum-total");
    const sumEarn = document.getElementById("sum-earn");
    const sumChange = document.getElementById("sum-change");

    function calcTotals() {
      let subtotal = 0;
      cart.forEach((it) => { subtotal += it.price * it.quantity; });
      const memberPts = selectedMember ? Number(selectedMember.points) : 0;
      const maxSteps = selectedMember ? Math.min(Math.floor(memberPts / ptsStep), Math.floor(subtotal / ptsDisc)) : 0;
      const reqSteps = Math.floor(redeemPoints / ptsStep);
      const usedSteps = Math.max(0, Math.min(reqSteps, maxSteps));
      redeemPoints = usedSteps * ptsStep;

      const discount = usedSteps * ptsDisc;
      const total = Math.max(0, subtotal - discount);
      const earn = selectedMember ? Math.floor(total / ptsBaht) : 0;
      const rawCash = cashInput.value === "" ? total : Number(cashInput.value || 0);
      const change = rawCash - total;
      return { subtotal, discount, total, earn, usedSteps, maxSteps, rawCash, change };
    }

    function renderCart() {
      if (cart.size === 0) {
        cartLinesEl.innerHTML = '<div class="empty" style="padding:18px 8px;">ยังไม่มีหนังสือในตะกร้า<br><span class="text-xs">คลิกหนังสือฝั่งซ้าย หรือสแกนรหัส ISBN</span></div>';
      } else {
        const html = [];
        cart.forEach((it) => {
          html.push(
            '<div class="cart-line">' +
              '<div>' +
                '<div class="font-bold text-sm">' + escapeHtml(it.title) + '</div>' +
                '<div class="text-xs text-muted mono">' + formatBaht(it.price) + ' ฿ × ' + it.quantity + ' = ' + formatBaht(it.price * it.quantity) + ' ฿</div>' +
              '</div>' +
              '<div class="qty-box">' +
                '<button type="button" class="qty-btn" data-act="dec" data-id="' + it.book_id + '">−</button>' +
                '<span class="mono text-sm" style="min-width:18px;text-align:center;">' + it.quantity + '</span>' +
                '<button type="button" class="qty-btn" data-act="inc" data-id="' + it.book_id + '">+</button>' +
                '<button type="button" class="qty-btn" data-act="del" data-id="' + it.book_id + '" title="ลบ">×</button>' +
              '</div>' +
            '</div>'
          );
        });
        cartLinesEl.innerHTML = html.join("");
      }

      const t = calcTotals();
      sumSubtotal.textContent = formatBaht(t.subtotal) + " ฿";
      sumDiscount.textContent = "−" + formatBaht(t.discount) + " ฿";
      sumTotal.textContent = formatBaht(t.total) + " ฿";
      sumEarn.textContent = selectedMember ? ("+" + t.earn + " แต้ม") : "ลูกค้าทั่วไป";
      redeemText.textContent = redeemPoints + " แต้ม";
      redeemMinus.disabled = redeemPoints <= 0;
      redeemPlus.disabled = !selectedMember || t.usedSteps >= t.maxSteps;
      if (cashInput.value === "") {
        sumChange.textContent = "0.00 ฿";
        sumChange.style.color = "";
      } else {
        sumChange.textContent = (t.change >= 0 ? formatBaht(t.change) + " ฿" : "ขาด " + formatBaht(Math.abs(t.change)) + " ฿");
        sumChange.style.color = t.change >= 0 ? "var(--success)" : "var(--danger)";
      }
      checkoutBtn.disabled = cart.size === 0;
    }

    function addBookToCart(book) {
      if (book.stock_qty <= 0) {
        showToast("หนังสือเล่มนี้สินค้าหมดสต็อกแล้ว", "danger");
        return;
      }
      const existing = cart.get(book.book_id);
      if (existing) {
        if (existing.quantity >= book.stock_qty) {
          showToast("เลือกครบตามสต็อกที่มี (" + book.stock_qty + " เล่ม)", "danger");
          return;
        }
        existing.quantity += 1;
      } else {
        cart.set(book.book_id, {
          book_id: book.book_id,
          title: book.title,
          isbn: book.isbn,
          price: Number(book.price),
          stock_qty: Number(book.stock_qty),
          quantity: 1,
        });
      }
      renderCart();
      showToast("เพิ่ม \"" + book.title + "\" ลงตะกร้าแล้ว", "success");
    }

    // คลิกการ์ดหนังสือ
    document.querySelectorAll(".pos-item").forEach((btn) => {
      btn.addEventListener("click", () => {
        addBookToCart({
          book_id: Number(btn.dataset.id),
          title: btn.dataset.title,
          isbn: btn.dataset.isbn,
          price: Number(btn.dataset.price),
          stock_qty: Number(btn.dataset.stock),
        });
      });
    });

    // ปุ่มเพิ่ม/ลด/ลบในตะกร้า
    cartLinesEl.addEventListener("click", (e) => {
      const btn = e.target.closest("button[data-act]");
      if (!btn) return;
      const id = Number(btn.dataset.id);
      const it = cart.get(id);
      if (!it) return;
      if (btn.dataset.act === "inc") {
        if (it.quantity < it.stock_qty) it.quantity += 1;
        else showToast("ครบจำนวนสต็อกคงเหลือแล้ว", "danger");
      } else if (btn.dataset.act === "dec") {
        it.quantity -= 1;
        if (it.quantity <= 0) cart.delete(id);
      } else if (btn.dataset.act === "del") {
        cart.delete(id);
      }
      renderCart();
    });

    // สแกน / พิมพ์ ISBN + Enter
    async function lookupIsbn() {
      const val = (isbnInput.value || "").trim();
      if (!val) return;
      try {
        const res = await fetch("/api/books/lookup?isbn=" + encodeURIComponent(val));
        const data = await res.json();
        if (data.ok && data.book) {
          addBookToCart(data.book);
          isbnInput.value = "";
          isbnInput.focus();
        } else {
          showToast(data.error || "ไม่พบหนังสือรหัสนี้", "danger");
        }
      } catch (err) {
        showToast("ค้นหา ISBN ไม่สำเร็จ", "danger");
      }
    }
    if (isbnInput) {
      isbnInput.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          lookupIsbn();
        }
      });
    }
    isbnBtn?.addEventListener("click", lookupIsbn);

    // จัดการสมาชิก
    function setMember(m) {
      selectedMember = m;
      redeemPoints = 0;
      if (m) {
        memberSelect.value = String(m.customer_id);
        memberBadge.textContent = m.name + " • คงเหลือ " + m.points + " แต้ม";
        memberBadge.style.display = "inline-flex";
      } else {
        memberSelect.value = "";
        memberBadge.style.display = "none";
      }
      if (memberSuggest) memberSuggest.innerHTML = "";
      renderCart();
    }

    memberSelect?.addEventListener("change", () => {
      const opt = memberSelect.selectedOptions[0];
      if (!opt || !opt.value) { setMember(null); return; }
      setMember({
        customer_id: Number(opt.value),
        name: opt.dataset.name,
        phone: opt.dataset.phone,
        points: Number(opt.dataset.points || 0),
      });
    });

    let searchTimer = null;
    memberSearch?.addEventListener("input", () => {
      clearTimeout(searchTimer);
      const q = memberSearch.value.trim();
      if (!q) { memberSuggest.innerHTML = ""; return; }
      searchTimer = setTimeout(async () => {
        try {
          const res = await fetch("/api/customers/lookup?q=" + encodeURIComponent(q));
          const data = await res.json();
          if (!data.ok || !data.customers.length) {
            memberSuggest.innerHTML = '<div class="text-xs text-muted" style="padding:4px 2px;">ไม่พบสมาชิกที่ตรงกัน</div>';
            return;
          }
          memberSuggest.innerHTML = data.customers
            .map(
              (c) =>
                '<button type="button" class="suggest-btn" data-cid="' + c.customer_id + '" data-name="' + escapeHtml(c.name) + '" data-phone="' + escapeHtml(c.phone) + '" data-points="' + c.points + '">' +
                '<span>' + escapeHtml(c.name) + ' <span class="text-muted mono">(' + escapeHtml(c.phone) + ')</span></span>' +
                '<span class="badge badge-pink">' + c.points + ' แต้ม</span>' +
                '</button>'
            )
            .join("");
        } catch (err) {
          memberSuggest.innerHTML = "";
        }
      }, 220);
    });
    memberSuggest?.addEventListener("click", (e) => {
      const btn = e.target.closest(".suggest-btn");
      if (!btn) return;
      memberSearch.value = btn.dataset.phone;
      setMember({
        customer_id: Number(btn.dataset.cid),
        name: btn.dataset.name,
        phone: btn.dataset.phone,
        points: Number(btn.dataset.points || 0),
      });
    });

    redeemMinus?.addEventListener("click", () => { redeemPoints = Math.max(0, redeemPoints - ptsStep); renderCart(); });
    redeemPlus?.addEventListener("click", () => { redeemPoints += ptsStep; renderCart(); });
    cashInput?.addEventListener("input", renderCart);

    document.querySelectorAll(".quick-cash").forEach((btn) => {
      btn.addEventListener("click", () => {
        const t = calcTotals();
        cashInput.value = btn.dataset.mode === "exact" ? t.total.toFixed(2) : btn.dataset.val;
        renderCart();
      });
    });

    document.getElementById("pos-clear-btn")?.addEventListener("click", () => {
      cart.clear();
      cashInput.value = "";
      redeemPoints = 0;
      renderCart();
    });

    checkoutBtn?.addEventListener("click", async () => {
      if (cart.size === 0) return;
      const items = [];
      cart.forEach((it) => items.push({ book_id: it.book_id, quantity: it.quantity }));
      const payload = {
        csrf_token: csrf,
        items,
        customer_id: selectedMember ? selectedMember.customer_id : null,
        redeem_points: redeemPoints,
        cash_received: cashInput.value === "" ? null : Number(cashInput.value),
      };
      checkoutBtn.disabled = true;
      checkoutBtn.textContent = "กำลังบันทึกบิล...";
      try {
        const res = await fetch("/api/pos/checkout", {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
          body: JSON.stringify(payload),
        });
        const data = await res.json();
        if (!res.ok || !data.ok) {
          showToast(data.error || "บันทึกบิลไม่สำเร็จ", "danger");
          checkoutBtn.disabled = false;
          checkoutBtn.textContent = "✓ ยืนยันการขายและออกใบเสร็จ";
          return;
        }
        document.getElementById("done-order-id").textContent = "#" + data.order_id;
        document.getElementById("done-total").textContent = formatBaht(data.total_price) + " ฿";
        document.getElementById("done-change").textContent = formatBaht(data.change_amount) + " ฿";
        document.getElementById("done-points").textContent = data.points_earned + " แต้ม";
        document.getElementById("done-receipt-link").href = data.receipt_url;
        openModal("pos-done-modal");
      } catch (err) {
        showToast("เกิดข้อผิดพลาดในการเชื่อมต่อเซิร์ฟเวอร์", "danger");
        checkoutBtn.disabled = false;
        checkoutBtn.textContent = "✓ ยืนยันการขายและออกใบเสร็จ";
      }
    });

    renderCart();
  }
})();
