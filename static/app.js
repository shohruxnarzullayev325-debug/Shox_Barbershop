const state = {
  config: null,
  services: [],
  barbers: [],
  selectedTime: "",
};

const STATUS_UZ = {
  pending: { text: "⏳ Tasdiqlanishini kutmoqda", cls: "status-pending" },
  confirmed: { text: "✅ Tasdiqlangan", cls: "status-confirmed" },
  completed: { text: "✔️ Bajarilgan", cls: "status-completed" },
  cancelled: { text: "❌ Bekor qilingan", cls: "status-cancelled" },
};

function formatPrice(num) {
  return Number(num || 0).toLocaleString("ru-RU") + " so'm";
}

function getTodayISO() {
  const now = new Date();
  const offset = now.getTimezoneOffset();
  const local = new Date(now.getTime() - offset * 60000);
  return local.toISOString().split("T")[0];
}

async function fetchJSON(url, options = {}) {
  const res = await fetch(url, options);
  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.detail || "Xatolik yuz berdi");
  }
  return data;
}

function applyConfig(cfg) {
  state.config = cfg;
  document.title = `${cfg.shop_name} — Onlayn Navbat va Telegram Bot`;
  document.getElementById("navShopName").textContent = cfg.shop_name;
  document.getElementById("footerShopName").textContent = cfg.shop_name;
  document.getElementById("copyrightName").textContent = cfg.shop_name;
  document.getElementById("heroTagline").textContent =
    `${cfg.shop_tagline}. Onlayn navbat oling va Telegram bot orqali real vaqtda tasdiq hamda eslatmalarni qabul qiling.`;
  document.getElementById("footerTagline").textContent = cfg.shop_tagline;
  document.getElementById("heroWorkHours").textContent = cfg.work_hours;
  document.getElementById("footerHours").textContent = `Har kuni: ${cfg.work_hours}`;
  document.getElementById("heroPhone").textContent = cfg.shop_phone;
  document.getElementById("footerPhone").textContent = cfg.shop_phone;
  document.getElementById("footerAddress").textContent = cfg.shop_address;

  if (cfg.bot_username) {
    const botUrl = `https://t.me/${cfg.bot_username}`;
    const footerBot = document.getElementById("footerBotLink");
    footerBot.href = botUrl;
    footerBot.hidden = false;

    const heroBotBtn = document.getElementById("heroBotBtn");
    heroBotBtn.href = botUrl;
    heroBotBtn.target = "_blank";
    heroBotBtn.rel = "noopener";
    heroBotBtn.textContent = `✈️ @${cfg.bot_username} botiga o'tish`;
  }
}

function renderServices() {
  const grid = document.getElementById("servicesGrid");
  const select = document.getElementById("serviceSelect");
  grid.innerHTML = "";
  select.innerHTML = "";

  state.services.forEach((s) => {
    const card = document.createElement("div");
    card.className = "service-card";
    card.innerHTML = `
      <div>
        <div class="service-top">
          <h3>${s.name}</h3>
          <span class="service-price">${formatPrice(s.price)}</span>
        </div>
        <p class="service-desc">${s.description}</p>
      </div>
      <div class="service-foot">
        <span class="duration-tag">⏱ ${s.duration_min} daqiqa</span>
        <button class="btn btn-outline btn-sm" type="button" data-service-id="${s.id}">Tanlash</button>
      </div>
    `;
    card.querySelector("button").addEventListener("click", () => {
      select.value = String(s.id);
      updateSummary();
      document.getElementById("booking").scrollIntoView({ behavior: "smooth" });
    });
    grid.appendChild(card);

    const opt = document.createElement("option");
    opt.value = String(s.id);
    opt.textContent = `${s.name} — ${formatPrice(s.price)}`;
    select.appendChild(opt);
  });
}

function renderBarbers() {
  const grid = document.getElementById("barbersGrid");
  const select = document.getElementById("barberSelect");
  grid.innerHTML = "";
  select.innerHTML = "";

  state.barbers.forEach((b) => {
    const card = document.createElement("div");
    card.className = "barber-card";
    card.innerHTML = `
      <div class="barber-head">
        <div class="barber-avatar">${b.initials}</div>
        <div>
          <h3>${b.name}</h3>
          <div class="barber-role">${b.role}</div>
        </div>
      </div>
      <p class="service-desc">${b.specialty}</p>
      <div class="barber-meta">
        <span>Tajriba: ${b.experience_years} yil</span>
        <span>⭐ ${b.rating}</span>
      </div>
      <button class="btn btn-outline btn-sm btn-full" type="button" data-barber-id="${b.id}">
        Shu ustaga yozilish
      </button>
    `;
    card.querySelector("button").addEventListener("click", () => {
      select.value = String(b.id);
      loadSlots();
      updateSummary();
      document.getElementById("booking").scrollIntoView({ behavior: "smooth" });
    });
    grid.appendChild(card);

    const opt = document.createElement("option");
    opt.value = String(b.id);
    opt.textContent = `${b.name} (${b.role})`;
    select.appendChild(opt);
  });
}

async function loadSlots() {
  const barberId = document.getElementById("barberSelect").value;
  const dateVal = document.getElementById("dateInput").value;
  const grid = document.getElementById("slotsGrid");
  const timeInput = document.getElementById("timeInput");

  state.selectedTime = "";
  timeInput.value = "";
  updateSummary();

  if (!barberId || !dateVal) {
    grid.innerHTML = '<span class="muted">Usta va sanani tanlang</span>';
    return;
  }

  grid.innerHTML = '<span class="muted">Tekshirilmoqda...</span>';
  try {
    const data = await fetchJSON(`/api/slots?barber_id=${barberId}&date=${dateVal}`);
    grid.innerHTML = "";
    data.slots.forEach((slot) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "slot-btn";
      btn.textContent = slot.time;
      btn.disabled = !slot.available;
      if (slot.available) {
        btn.addEventListener("click", () => {
          grid.querySelectorAll(".slot-btn").forEach((el) => el.classList.remove("selected"));
          btn.classList.add("selected");
          state.selectedTime = slot.time;
          timeInput.value = slot.time;
          updateSummary();
        });
      }
      grid.appendChild(btn);
    });
  } catch (err) {
    grid.innerHTML = `<span class="muted">${err.message}</span>`;
  }
}

function updateSummary() {
  const serviceId = Number(document.getElementById("serviceSelect").value);
  const barberId = Number(document.getElementById("barberSelect").value);
  const dateVal = document.getElementById("dateInput").value;

  const service = state.services.find((s) => s.id === serviceId);
  const barber = state.barbers.find((b) => b.id === barberId);

  document.getElementById("sumService").textContent = service ? service.name : "Tanlanmagan";
  document.getElementById("sumBarber").textContent = barber ? barber.name : "Tanlanmagan";
  document.getElementById("sumDateTime").textContent =
    dateVal && state.selectedTime ? `${dateVal} | ${state.selectedTime}` : "Tanlanmagan";
  document.getElementById("sumPrice").textContent = service ? formatPrice(service.price) : "0 so'm";
}

function showAlert(msg) {
  const el = document.getElementById("formAlert");
  if (!msg) {
    el.hidden = true;
    el.textContent = "";
  } else {
    el.hidden = false;
    el.textContent = msg;
  }
}

function openSuccessModal(booking, telegramDeepLink) {
  document.getElementById("modalCode").textContent = booking.booking_code;
  document.getElementById("modalDetails").innerHTML = `
    <div><strong>Mijoz:</strong> ${booking.customer_name}</div>
    <div><strong>Xizmat:</strong> ${booking.service_name} (${formatPrice(booking.service_price)})</div>
    <div><strong>Usta:</strong> ${booking.barber_name}</div>
    <div><strong>Sana va vaqt:</strong> ${booking.booking_date} | ${booking.booking_time}</div>
  `;
  const tgBtn = document.getElementById("modalTgLink");
  if (telegramDeepLink) {
    tgBtn.href = telegramDeepLink;
    tgBtn.hidden = false;
  } else {
    tgBtn.hidden = true;
  }
  document.getElementById("successModal").hidden = false;
}

async function handleBookingSubmit(e) {
  e.preventDefault();
  showAlert("");

  if (!state.selectedTime) {
    showAlert("Iltimos, bo'sh soatlardan birini tanlang.");
    return;
  }

  const submitBtn = document.getElementById("submitBtn");
  submitBtn.disabled = true;
  submitBtn.textContent = "Yuborilmoqda...";

  const payload = {
    service_id: Number(document.getElementById("serviceSelect").value),
    barber_id: Number(document.getElementById("barberSelect").value),
    booking_date: document.getElementById("dateInput").value,
    booking_time: state.selectedTime,
    customer_name: document.getElementById("nameInput").value.trim(),
    customer_phone: document.getElementById("phoneInput").value.trim(),
    telegram_username: document.getElementById("tgInput").value.trim(),
    notes: document.getElementById("notesInput").value.trim(),
  };

  try {
    const res = await fetchJSON("/api/bookings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    openSuccessModal(res.booking, res.telegram_deep_link);
    document.getElementById("nameInput").value = "";
    document.getElementById("phoneInput").value = "";
    document.getElementById("tgInput").value = "";
    document.getElementById("notesInput").value = "";
    await loadSlots();
  } catch (err) {
    showAlert(err.message);
  } finally {
    submitBtn.disabled = false;
    submitBtn.textContent = "✅ Navbatni band qilish";
  }
}

async function handleTrackerSubmit(e) {
  e.preventDefault();
  const query = document.getElementById("trackerInput").value.trim();
  const resultsEl = document.getElementById("trackerResults");
  if (!query) return;

  resultsEl.innerHTML = '<span class="muted">Qidirilmoqda...</span>';
  try {
    const data = await fetchJSON(`/api/bookings/lookup?query=${encodeURIComponent(query)}`);
    if (!data.bookings.length) {
      resultsEl.innerHTML = '<div class="booking-result-card"><span>Hech qanday bron topilmadi.</span></div>';
      return;
    }
    resultsEl.innerHTML = data.bookings
      .map((b) => {
        const st = STATUS_UZ[b.status] || { text: b.status, cls: "status-pending" };
        return `
          <div class="booking-result-card">
            <div>
              <strong>${b.booking_code} — ${b.service_name}</strong>
              <div class="muted">💈 ${b.barber_name} • 📅 ${b.booking_date} | ${b.booking_time} • ${formatPrice(b.service_price)}</div>
            </div>
            <span class="status-pill ${st.cls}">${st.text}</span>
          </div>
        `;
      })
      .join("");
  } catch (err) {
    resultsEl.innerHTML = `<div class="booking-result-card"><span>${err.message}</span></div>`;
  }
}

async function init() {
  const dateInput = document.getElementById("dateInput");
  const today = getTodayISO();
  dateInput.min = today;
  dateInput.value = today;

  // Mobil menyu
  document.getElementById("menuToggle").addEventListener("click", () => {
    document.getElementById("navLinks").classList.toggle("open");
  });

  // Modal yopish
  const closeModal = () => (document.getElementById("successModal").hidden = true);
  document.getElementById("closeModal").addEventListener("click", closeModal);
  document.getElementById("modalDoneBtn").addEventListener("click", closeModal);

  // Form hodisalari
  document.getElementById("serviceSelect").addEventListener("change", updateSummary);
  document.getElementById("barberSelect").addEventListener("change", () => {
    loadSlots();
    updateSummary();
  });
  dateInput.addEventListener("change", () => {
    loadSlots();
    updateSummary();
  });
  document.getElementById("bookingForm").addEventListener("submit", handleBookingSubmit);
  document.getElementById("trackerForm").addEventListener("submit", handleTrackerSubmit);

  // Boshlang'ich ma'lumotlarni yuklash
  const [cfg, srv, brb] = await Promise.all([
    fetchJSON("/api/config"),
    fetchJSON("/api/services"),
    fetchJSON("/api/barbers"),
  ]);

  applyConfig(cfg);
  state.services = srv.services;
  state.barbers = brb.barbers;
  renderServices();
  renderBarbers();
  await loadSlots();
  updateSummary();
}

init().catch((err) => console.error("Yuklash xatoligi:", err));
