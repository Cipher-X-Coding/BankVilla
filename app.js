const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const appRoot = $("#app-root");
const bookingDialog = $("#booking-dialog");
const galleryDialog = $("#gallery-dialog");
const toast = $("#toast");
let activeProperty = null;
let selectedTime = "";
let appointmentType = "visit";
let galleryIndex = 0;
let toastTimer;
let revealObserver;
let calendarMonthStart = null;
let minBookingDate = "";
let maxBookingDate = "";
const jalaliDateFormatter = new Intl.DateTimeFormat("en-US-u-ca-persian-nu-latn", { year: "numeric", month: "numeric", day: "numeric", timeZone: "UTC" });
const jalaliMonthFormatter = new Intl.DateTimeFormat("fa-IR-u-ca-persian", { year: "numeric", month: "long", timeZone: "UTC" });
const persianFullDateFormatter = new Intl.DateTimeFormat("fa-IR-u-ca-persian", { weekday: "long", year: "numeric", month: "long", day: "numeric", timeZone: "UTC" });
const persianDigits = new Intl.NumberFormat("fa-IR");

const escapeHTML = value => String(value ?? "").replace(/[&<>"']/g, char => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
const showToast = message => {
  toast.textContent = message;
  toast.classList.add("visible");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove("visible"), 2600);
};
const localDateString = date => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
const isoToUTCDate = value => {
  const [year, month, day] = value.split("-").map(Number);
  return new Date(Date.UTC(year, month - 1, day, 12));
};
const utcDateToISO = date => `${date.getUTCFullYear()}-${String(date.getUTCMonth() + 1).padStart(2, "0")}-${String(date.getUTCDate()).padStart(2, "0")}`;
const addUTCDays = (date, days) => new Date(Date.UTC(date.getUTCFullYear(), date.getUTCMonth(), date.getUTCDate() + days, 12));
function getJalaliParts(date) {
  const parts = Object.fromEntries(jalaliDateFormatter.formatToParts(date).map(part => [part.type, part.value]));
  return { year: Number(parts.year), month: Number(parts.month), day: Number(parts.day) };
}
function startOfJalaliMonth(date) {
  return addUTCDays(date, 1 - getJalaliParts(date).day);
}
function jalaliMonthLength(monthStart) {
  const month = getJalaliParts(monthStart);
  for (let day = 1; day <= 31; day++) {
    const next = getJalaliParts(addUTCDays(monthStart, day));
    if (next.month !== month.month || next.year !== month.year) return day;
  }
  return 30;
}
function shiftJalaliMonth(monthStart, direction) {
  return startOfJalaliMonth(addUTCDays(monthStart, direction > 0 ? jalaliMonthLength(monthStart) : -1));
}
function formatJalaliDate(value) {
  const parts = Object.fromEntries(persianFullDateFormatter.formatToParts(isoToUTCDate(value)).map(part => [part.type, part.value]));
  return `${parts.weekday}، ${parts.day} ${parts.month} ${parts.year}`;
}
function renderJalaliCalendar() {
  if (!calendarMonthStart) return;
  const start = calendarMonthStart;
  const month = getJalaliParts(start);
  const selectedISO = $("#booking-date").value;
  const offset = (start.getUTCDay() + 1) % 7;
  $("#calendar-month-title").textContent = jalaliMonthFormatter.format(start);
  $("#calendar-selection").textContent = selectedISO ? formatJalaliDate(selectedISO) : "";
  const previousMonthEnd = addUTCDays(start, -1);
  const nextMonthStart = shiftJalaliMonth(start, 1);
  $("#calendar-prev").disabled = utcDateToISO(previousMonthEnd) < minBookingDate;
  $("#calendar-next").disabled = utcDateToISO(nextMonthStart) > maxBookingDate;
  const todayISO = localDateString(new Date());
  const days = [];
  const cellCount = Math.ceil((offset + jalaliMonthLength(start)) / 7) * 7;
  for (let index = 0; index < cellCount; index++) {
    const date = addUTCDays(start, index - offset);
    const iso = utcDateToISO(date);
    const parts = getJalaliParts(date);
    const inMonth = parts.year === month.year && parts.month === month.month;
    const disabled = !inMonth || iso < minBookingDate || iso > maxBookingDate;
    const classes = ["calendar-day", !inMonth ? "outside-month" : "", iso === selectedISO ? "selected" : "", iso === todayISO ? "today" : ""].filter(Boolean).join(" ");
    days.push(`<button class="${classes}" type="button" role="gridcell" data-calendar-date="${iso}" aria-label="${escapeHTML(formatJalaliDate(iso))}" aria-selected="${String(iso === selectedISO)}" ${disabled ? "disabled" : ""}>${persianDigits.format(parts.day)}</button>`);
  }
  $("#jalali-calendar-grid").innerHTML = days.join("");
}
function closeJalaliCalendar({ restoreFocus = false } = {}) {
  $("#jalali-picker").hidden = true;
  $(".date-picker-field").classList.remove("calendar-open");
  $("#booking-date-trigger").setAttribute("aria-expanded", "false");
  if (restoreFocus) $("#booking-date-trigger").focus();
}
function openJalaliCalendar() {
  const picker = $("#jalali-picker");
  if (!picker.hidden) { closeJalaliCalendar(); return; }
  calendarMonthStart = startOfJalaliMonth(isoToUTCDate($("#booking-date").value));
  renderJalaliCalendar();
  picker.hidden = false;
  $(".date-picker-field").classList.add("calendar-open");
  $("#booking-date-trigger").setAttribute("aria-expanded", "true");
}
function selectBookingDate(value) {
  if (value < minBookingDate || value > maxBookingDate) return;
  $("#booking-date").value = value;
  $("#booking-date-label").textContent = formatJalaliDate(value);
  renderJalaliCalendar();
  closeJalaliCalendar({ restoreFocus: true });
  $("#booking-date").dispatchEvent(new Event("change", { bubbles: true }));
}
const currentSlug = () => {
  const fromPath = location.pathname.match(/^\/villa\/([^/]+)\/?$/)?.[1];
  return decodeURIComponent(fromPath || new URLSearchParams(location.search).get("villa") || "forest-house");
};

async function requestJSON(url, options = {}) {
  const response = await fetch(url, { credentials: "same-origin", ...options });
  let payload;
  try { payload = await response.json(); }
  catch { payload = {}; }
  if (!response.ok) throw new Error(payload.error || "ارتباط با سامانه برقرار نشد؛ دوباره تلاش کنید.");
  return payload;
}

function renderError(message) {
  appRoot.innerHTML = `<section class="load-error"><span class="error-mark">!</span><h1>این ملک در دسترس نیست.</h1><p>${escapeHTML(message)}</p><a href="/villa/forest-house">بازگشت به صفحه‌ی نمونه‌ی بانک ویلا <span class="icon-glyph">↙</span></a></section>`;
  document.title = "ملک پیدا نشد — بانک ویلا";
}

function revealPropertyContent() {
  const targets = $$(".property-topline, .property-gallery, .property-intro, .spec-strip, .booking-card, .content-section, .location-section, .preview-disclaimer", appRoot);
  if (!targets.length) return;
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches || !("IntersectionObserver" in window)) {
    targets.forEach(target => target.classList.add("is-visible"));
    return;
  }
  revealObserver?.disconnect();
  const observer = new IntersectionObserver(entries => {
    entries.forEach(entry => {
      if (!entry.isIntersecting) return;
      entry.target.classList.add("is-visible");
      observer.unobserve(entry.target);
    });
  }, { threshold: 0.08, rootMargin: "0px 0px -36px 0px" });
  revealObserver = observer;
  targets.forEach(target => {
    target.classList.add("reveal");
    observer.observe(target);
  });
}

function renderProperty(property) {
  activeProperty = property;
  document.title = `${property.title} در ${property.city} — بانک ویلا`;
  $("meta[name=description]").content = `${property.title} در ${property.city}؛ عکس‌ها، جزئیات ملک و امکان درخواست بازدید از بانک ویلا.`;
  $("#booking-property-name").textContent = `${property.title} · ${property.city}، ${property.province}`;
  const isLand = property.type === "land";
  const facts = isLand
    ? [[property.land, "مترمربع زمین"], ["رسمی", "وضعیت سند"], ["قابل استعلام", "کاربری"], ["آماده", "بازدید"]]
    : [[property.area, "مترمربع بنا"], [property.land, "مترمربع زمین"], [property.rooms, "اتاق خواب"], [property.year, "سال ساخت"]];
  const images = Array.isArray(property.images) && property.images.length ? property.images : [property.cover];
  const gallery = images.map((src, index) => `<button class="gallery-tile tile-${index + 1}" type="button" data-gallery-index="${index}" aria-label="نمایش تصویر ${index + 1} از ${images.length}"><img src="${escapeHTML(src)}" alt="${escapeHTML(property.title)}، تصویر ${index + 1}" ${index === 0 ? 'fetchpriority="high" decoding="async"' : 'loading="lazy" decoding="async"'} /><span>${String(index + 1).padStart(2, "0")}</span></button>`).join("");
  const specifications = facts.map(([value, title], index) => `<div class="fact"><span class="fact-symbol">${["◫", "⌖", "⌂", "✳"][index]}</span><b>${escapeHTML(value)}</b><small>${escapeHTML(title)}</small></div>`).join("");
  const amenities = (property.amenities || []).map((item, index) => `<li><span class="amenity-check">${["✓", "✳", "↗"][index % 3]}</span>${escapeHTML(item)}</li>`).join("");
  const bookingLabel = isLand ? "رزرو بازدید از زمین" : "رزرو بازدید از ویلا";
  const latitude = Number(property.latitude);
  const longitude = Number(property.longitude);
  const hasCoordinates = property.latitude !== "" && property.longitude !== "" && Number.isFinite(latitude) && Number.isFinite(longitude) && Math.abs(latitude) <= 90 && Math.abs(longitude) <= 180;
  const mapLat = hasCoordinates ? String(latitude) : "";
  const mapLng = hasCoordinates ? String(longitude) : "";
  const googleMapsUrl = property.google_maps_url || (hasCoordinates ? `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${mapLat},${mapLng}`)}` : "");
  const neshanUrl = property.neshan_url || (hasCoordinates ? `https://neshan.org/maps/@${encodeURIComponent(mapLat)},${encodeURIComponent(mapLng)},16z,0p` : "");
  const hasLocation = Boolean(googleMapsUrl || neshanUrl);
  const locationNote = hasLocation && property.note === "موقعیت دقیق پس از هماهنگی بازدید ارسال می‌شود."
    ? "موقعیت را در یکی از نقشه‌ها باز کنید."
    : property.note;
  const mapLinks = [
    [googleMapsUrl, "Google Maps", "google-map", "G"],
    [neshanUrl, "نشان", "neshan-map", "ن"]
  ].filter(([url]) => url).map(([url, label, brand, icon]) => `<a class="map-link ${brand}" href="${escapeHTML(url)}" target="_blank" rel="noopener noreferrer" aria-label="بازکردن موقعیت در ${label}"><span class="map-icon" aria-hidden="true">${icon}</span><span>${label}</span><span class="map-external" aria-hidden="true">↗</span></a>`).join("");
  const mapActions = mapLinks ? `<div class="map-links" aria-label="مشاهده‌ی موقعیت روی نقشه">${mapLinks}</div>` : "";

  appRoot.innerHTML = `<article class="property-app" id="overview">
    <div class="property-topline"><span class="topline-left"><i></i> معرفی اختصاصی بانک ویلا</span><span class="listing-id">${escapeHTML(property.slug)}</span></div>
    <section class="property-gallery" aria-label="تصاویر ملک">${gallery}<span class="gallery-total">${images.length} عکس <b class="icon-glyph">↗</b></span><span class="gallery-caption">${escapeHTML(property.city)} · ${escapeHTML(property.province)}</span></section>
    <section class="property-intro"><div class="intro-copy"><div class="property-kicker"><span>${escapeHTML(property.tag)}</span><i></i><span>${escapeHTML(property.kind)}</span></div><h1>${escapeHTML(property.title)}</h1><p class="location-line"><span class="icon-glyph">⌖</span>${escapeHTML(property.city)}، ${escapeHTML(property.province)}</p></div><div class="price-block"><span>قیمت پیشنهادی</span><strong>${escapeHTML(property.price)}</strong><small>${escapeHTML(property.price_note)}</small></div></section>
    <div class="property-content"><div class="property-main-column">
      <section class="spec-strip" aria-label="مشخصات اصلی">${specifications}</section>
      <section class="content-section description-section"><div class="section-label"><span>01</span><h2>حس‌وحال این ${isLand ? "زمین" : "خانه"}</h2></div><p>${escapeHTML(property.description)}</p><span class="editorial-quote">«</span></section>
      <section class="content-section features-section" id="features"><div class="section-label"><span>02</span><h2>چیزهایی که باید بدانید</h2></div><ul class="amenity-list">${amenities}</ul></section>
      <section class="location-section"><div class="location-mark" aria-hidden="true">⌖</div><div class="location-copy"><span class="small-label">موقعیت ملک</span><h2>${escapeHTML(property.address)}</h2><p>${escapeHTML(locationNote)}</p></div>${mapActions}<span class="location-lock">${hasLocation ? "نمایش موقعیت روی نقشه" : "دسترسی پس از هماهنگی"}</span></section>
      <p class="preview-disclaimer">پیش‌نمایش پلتفرم · اطلاعات و تصاویر این ملک نمونه‌اند.</p>
    </div>
    <aside class="booking-card" id="visit"><div class="booking-card-top"><span class="booking-card-mark">✳</span><span>برای بازدید آماده‌اید؟</span></div><h2>اول از نزدیک<br /><em>حسش کنید.</em></h2><p>روز و ساعت دلخواه‌تان را بفرستید؛ هماهنگی نهایی با شما انجام می‌شود.</p><div class="booking-card-price"><span>قیمت پیشنهادی</span><b>${escapeHTML(property.price)}</b></div><button class="primary-cta" type="button" data-book-current>${bookingLabel}<span class="icon-glyph">↙</span></button><button class="secondary-cta" type="button" data-book-consult>رزرو وقت مشاوره<span class="icon-glyph">↙</span></button><button class="tertiary-cta" type="button" id="copy-link">کپی لینک همین ملک <span class="icon-glyph">↗</span></button><div class="booking-assurance"><span class="icon-glyph">◌</span>بدون تعهد؛ فقط یک گفت‌وگوی اولیه</div></aside></div>
  </article>`;
  $("#share-property").setAttribute("aria-label", `اشتراک‌گذاری لینک ${property.title}`);
  $(".app-dock [data-book-current]").setAttribute("aria-label", bookingLabel);
  const tomorrow = new Date();
  tomorrow.setDate(tomorrow.getDate() + 1);
  const latestDate = new Date();
  latestDate.setDate(latestDate.getDate() + 365);
  minBookingDate = localDateString(tomorrow);
  maxBookingDate = localDateString(latestDate);
  $("#booking-date").value = minBookingDate;
  $("#booking-date-label").textContent = formatJalaliDate(minBookingDate);
  calendarMonthStart = startOfJalaliMonth(isoToUTCDate(minBookingDate));
  renderJalaliCalendar();
  closeJalaliCalendar();
  revealPropertyContent();
  loadSlots();
}

async function loadProperty(slug, { scroll = false } = {}) {
  appRoot.innerHTML = `<section class="load-state"><span class="loader"></span><p>جزئیات این ملک در حال بارگذاری است…</p></section>`;
  try {
    const property = await requestJSON(`/api/properties/${encodeURIComponent(slug)}`);
    renderProperty(property);
    if (scroll) window.scrollTo({ top: 0, behavior: "smooth" });
  } catch (error) {
    renderError(error.message);
  }
}

async function loadSlots() {
  const list = $(".time-options");
  if (!list || !activeProperty) return;
  selectedTime = "";
  list.innerHTML = `<span class="slot-state">در حال بررسی ساعت‌های آزاد…</span>`;
  try {
    const date = $("#booking-date").value;
    const data = await requestJSON(`/api/availability?slug=${encodeURIComponent(activeProperty.slug)}&date=${encodeURIComponent(date)}`);
    if (!data.slots.length) {
      list.innerHTML = `<span class="slot-state">برای این روز ساعتی ثبت نشده؛ یک روز دیگر را امتحان کنید.</span>`;
      return;
    }
    list.innerHTML = data.slots.map((time, index) => `<button type="button" class="time-option ${index === 0 ? "selected" : ""}" data-time="${escapeHTML(time)}">${escapeHTML(time)}</button>`).join("");
    selectedTime = data.slots[0];
  } catch (error) {
    list.innerHTML = `<span class="slot-state slot-error">${escapeHTML(error.message)}</span>`;
  }
}

function getLink() { return new URL(`/villa/${encodeURIComponent(activeProperty.slug)}`, location.origin).href; }
async function copyLink() {
  try {
    await navigator.clipboard.writeText(getLink());
    showToast("لینک اختصاصی این ملک کپی شد.");
  } catch { showToast("لینک همین صفحه را از نوار آدرس کپی کنید."); }
}
async function shareProperty() {
  try {
    if (navigator.share) await navigator.share({ title: `${activeProperty.title} — بانک ویلا`, text: `مشاهده‌ی عکس‌ها و جزئیات ${activeProperty.title}`, url: getLink() });
    else await copyLink();
  } catch (error) { if (error.name !== "AbortError") showToast("امکان اشتراک‌گذاری باز نشد؛ لینک را کپی کنید."); }
}

function setAppointmentType(type) {
  appointmentType = type === "consult" ? "consult" : "visit";
  $$(".type-option").forEach(button => {
    const selected = button.dataset.appointment === appointmentType;
    button.classList.toggle("selected", selected);
    button.setAttribute("aria-pressed", String(selected));
  });
  $("#booking-title").innerHTML = appointmentType === "visit" ? "برای دیدنِ <em>این ملک</em>" : "برای گفت‌وگویِ <em>اولیه</em>";
}
function openBooking(type = "visit") {
  if (!activeProperty) return;
  setAppointmentType(type);
  $("#booking-form").hidden = false;
  $("#booking-success").hidden = true;
  bookingDialog.showModal();
  document.body.classList.add("dialog-open");
}
function closeDialog(dialog) { dialog.close(); document.body.classList.remove("dialog-open"); }
function openGallery(index = 0) {
  if (!activeProperty?.images?.length) return;
  galleryIndex = index;
  updateGallery();
  galleryDialog.showModal();
  document.body.classList.add("dialog-open");
}
function updateGallery() {
  const src = activeProperty.images[galleryIndex];
  $("#gallery-full-image").src = src;
  $("#gallery-full-image").alt = `${activeProperty.title}، تصویر ${galleryIndex + 1}`;
  $("#gallery-counter").textContent = `${galleryIndex + 1} / ${activeProperty.images.length}`;
}
function moveGallery(direction) {
  galleryIndex = (galleryIndex + direction + activeProperty.images.length) % activeProperty.images.length;
  updateGallery();
}

appRoot.addEventListener("click", event => {
  const galleryButton = event.target.closest("[data-gallery-index]");
  if (galleryButton) { openGallery(Number(galleryButton.dataset.galleryIndex)); return; }
  if (event.target.closest("[data-book-current]")) { openBooking("visit"); return; }
  if (event.target.closest("[data-book-consult]")) { openBooking("consult"); return; }
  if (event.target.closest("#copy-link")) { copyLink(); return; }
});
$(".app-dock [data-book-current]").addEventListener("click", () => openBooking("visit"));
$("#share-property").addEventListener("click", shareProperty);
$("#booking-date").addEventListener("change", loadSlots);
$("#booking-date-trigger").addEventListener("click", openJalaliCalendar);
$("#calendar-prev").addEventListener("click", () => {
  if ($("#calendar-prev").disabled) return;
  calendarMonthStart = shiftJalaliMonth(calendarMonthStart, -1);
  renderJalaliCalendar();
});
$("#calendar-next").addEventListener("click", () => {
  if ($("#calendar-next").disabled) return;
  calendarMonthStart = shiftJalaliMonth(calendarMonthStart, 1);
  renderJalaliCalendar();
});
$("#jalali-calendar-grid").addEventListener("click", event => {
  const day = event.target.closest("[data-calendar-date]");
  if (day && !day.disabled) selectBookingDate(day.dataset.calendarDate);
});
document.addEventListener("click", event => {
  if (!event.target.closest(".date-picker-field") && !$("#jalali-picker").hidden) closeJalaliCalendar();
});
bookingDialog.addEventListener("cancel", event => {
  if (!$("#jalali-picker").hidden) { event.preventDefault(); closeJalaliCalendar(); }
});
$$(".app-dock a").forEach(link => link.addEventListener("click", event => {
  const target = $(link.getAttribute("href"));
  if (!target) return;
  event.preventDefault();
  target.scrollIntoView({ behavior: "smooth", block: "start" });
}));

$$(".type-option").forEach(button => button.addEventListener("click", () => setAppointmentType(button.dataset.appointment)));
$(".time-options").addEventListener("click", event => {
  const button = event.target.closest("[data-time]");
  if (!button) return;
  selectedTime = button.dataset.time;
  $$(".time-option").forEach(item => item.classList.toggle("selected", item === button));
});

$("#booking-form").addEventListener("submit", async event => {
  event.preventDefault();
  const form = event.currentTarget;
  if (!form.reportValidity()) return;
  if (!selectedTime) { showToast("اول یکی از ساعت‌های آزاد را انتخاب کنید."); return; }
  const data = new FormData(form);
  const submit = $(".booking-submit", form);
  submit.disabled = true;
  submit.textContent = "در حال ثبت درخواست…";
  try {
    await requestJSON("/api/bookings", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ slug: activeProperty.slug, name: data.get("name"), phone: data.get("phone"), date: data.get("date"), time: selectedTime, appointment: appointmentType })
    });
    form.hidden = true;
    $("#booking-success").hidden = false;
    await loadSlots();
  } catch (error) {
    showToast(error.message);
    await loadSlots();
  } finally {
    submit.disabled = false;
    submit.innerHTML = "ثبت درخواست <span class=\"icon-glyph\">↙</span>";
  }
});

$(".dialog-close").addEventListener("click", () => closeDialog(bookingDialog));
$(".success-close").addEventListener("click", () => closeDialog(bookingDialog));
bookingDialog.addEventListener("click", event => { if (event.target === bookingDialog) closeDialog(bookingDialog); });
bookingDialog.addEventListener("close", () => document.body.classList.remove("dialog-open"));
$(".gallery-close").addEventListener("click", () => closeDialog(galleryDialog));
$(".gallery-arrow.previous").addEventListener("click", () => moveGallery(-1));
$(".gallery-arrow.next").addEventListener("click", () => moveGallery(1));
galleryDialog.addEventListener("click", event => { if (event.target === galleryDialog) closeDialog(galleryDialog); });
galleryDialog.addEventListener("close", () => document.body.classList.remove("dialog-open"));
let touchStartX = 0;
galleryDialog.addEventListener("touchstart", event => { touchStartX = event.changedTouches[0].screenX; }, { passive: true });
galleryDialog.addEventListener("touchend", event => {
  const delta = event.changedTouches[0].screenX - touchStartX;
  if (Math.abs(delta) > 45) moveGallery(delta < 0 ? 1 : -1);
}, { passive: true });
window.addEventListener("keydown", event => {
  if (!galleryDialog.open) return;
  if (event.key === "ArrowLeft") moveGallery(1);
  if (event.key === "ArrowRight") moveGallery(-1);
});
window.addEventListener("popstate", () => loadProperty(currentSlug(), { scroll: true }));

loadProperty(currentSlug());
