const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const loginPanel = $("#login-panel");
const adminApp = $("#admin-app");
const toast = $("#admin-toast");
let properties = [];
let photos = [];
let ogImage = "";
let toastTimer;

const esc = value => String(value ?? "").replace(/[&<>"']/g, char => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
function flash(message) {
  toast.textContent = message;
  toast.classList.add("visible");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove("visible"), 2500);
}
async function api(url, options = {}) {
  const response = await fetch(url, { credentials: "same-origin", ...options });
  let data = {};
  try { data = await response.json(); } catch { /* non-JSON failure */ }
  if (!response.ok) {
    if (response.status === 401 && url === "/api/admin/me") return { authenticated: false };
    if (response.status === 401 && !url.endsWith("/login")) showLogin();
    throw new Error(data.error || "درخواست انجام نشد؛ دوباره تلاش کنید.");
  }
  return data;
}
function showLogin(message = "") {
  loginPanel.hidden = false;
  adminApp.hidden = true;
  loginPanel.classList.remove("panel-enter");
  void loginPanel.offsetWidth;
  loginPanel.classList.add("panel-enter");
  $("#logout-button").hidden = true;
  $("#login-error").textContent = message;
}
function showAdmin() {
  loginPanel.hidden = true;
  adminApp.hidden = false;
  adminApp.classList.remove("panel-enter");
  void adminApp.offsetWidth;
  adminApp.classList.add("panel-enter");
  $("#logout-button").hidden = false;
}

$("#login-form").addEventListener("submit", async event => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = $("button[type=submit]", form);
  const password = new FormData(form).get("password");
  button.disabled = true;
  $("#login-error").textContent = "";
  try {
    await api("/api/admin/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ password }) });
    form.reset();
    await startAdmin();
  } catch (error) { $("#login-error").textContent = error.message; }
  finally { button.disabled = false; }
});

async function startAdmin() {
  try {
    const data = await api("/api/admin/me");
    if (!data.authenticated) { showLogin(); return; }
    showAdmin();
    await Promise.all([loadProperties(), loadBookings()]);
    setDateDefaults();
    await loadSlotsAdmin();
  } catch (error) {
    showLogin(error.message);
  }
}

$("#logout-button").addEventListener("click", async () => {
  try { await api("/api/admin/logout", { method: "POST" }); } catch { /* always clear local UI */ }
  showLogin("از پنل خارج شدید.");
});

$$(".admin-tab").forEach(tab => tab.addEventListener("click", () => {
  $$(".admin-tab").forEach(item => { item.classList.toggle("active", item === tab); item.setAttribute("aria-selected", String(item === tab)); });
  $$(".admin-view").forEach(view => {
    const active = view.id === `${tab.dataset.view}-view`;
    view.hidden = !active;
    if (active) {
      view.classList.remove("view-enter");
      void view.offsetWidth;
      view.classList.add("view-enter");
    }
  });
}));

async function loadProperties() {
  const data = await api("/api/admin/properties");
  properties = data.properties;
  $("#property-tab-count").textContent = fa(properties.length);
  renderPropertyList();
  fillAvailabilityProperties();
}
function fa(value) { return String(value).replace(/[0-9]/g, digit => "۰۱۲۳۴۵۶۷۸۹"[digit]); }
function renderPropertyList() {
  const container = $("#property-list");
  if (!properties.length) { container.innerHTML = `<div class="empty-admin">هنوز ملکی اضافه نشده است.</div>`; return; }
  container.innerHTML = properties.map(property => `<article class="property-row">
    <img src="${esc(property.cover || property.images[0] || "")}" alt="" loading="lazy" />
    <div><h3>${esc(property.title)}${property.active ? '<span class="status-chip">منتشر</span>' : '<span class="status-chip off">پیش‌نویس</span>'}</h3><p>${esc(property.city)} · ${esc(property.kind)} · ${esc(property.price)}</p><small>لینک: /villa/${esc(property.slug)}</small></div>
    <div class="property-row-actions"><button type="button" data-copy-slug="${esc(property.slug)}">کپی لینک</button><a href="/villa/${encodeURIComponent(property.slug)}" target="_blank" rel="noopener">نمایش ↗</a><button type="button" data-edit="${property.id}">ویرایش</button><button type="button" data-toggle="${property.id}">${property.active ? "پنهان‌کردن" : "انتشار"}</button></div>
  </article>`).join("");
}

$("#property-list").addEventListener("click", async event => {
  const edit = event.target.closest("[data-edit]");
  const toggle = event.target.closest("[data-toggle]");
  const copy = event.target.closest("[data-copy-slug]");
  if (edit) { openPropertyForm(properties.find(item => item.id === Number(edit.dataset.edit))); return; }
  if (copy) {
    try { await navigator.clipboard.writeText(new URL(`/villa/${encodeURIComponent(copy.dataset.copySlug)}`, location.origin).href); flash("لینک اختصاصی کپی شد."); }
    catch { flash("لینک نمایش‌داده‌شده را از فهرست کپی کنید."); }
    return;
  }
  if (toggle) {
    const property = properties.find(item => item.id === Number(toggle.dataset.toggle));
    if (!property) return;
    if (property.active && !confirm("این صفحه از دسترس لینک عمومی خارج شود؟ داده‌ها و درخواست‌های قبلی پاک نمی‌شوند.")) return;
    try {
      if (property.active) await api(`/api/admin/property/${property.id}`, { method: "DELETE" });
      else await api(`/api/admin/property/${property.id}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...property, active: true }) });
      await loadProperties(); flash(property.active ? "صفحه از انتشار خارج شد." : "صفحه دوباره منتشر شد.");
    } catch (error) { flash(error.message); }
  }
});

const propertyDialog = $("#property-dialog");
function openPropertyForm(property = null) {
  const form = $("#property-form");
  form.reset();
  photos = property ? [...property.images] : [];
  ogImage = property?.og_image || "";
  form.elements.id.value = property?.id || "";
  $("#property-form-title").textContent = property ? "ویرایش ملک" : "افزودن ملک تازه";
  for (const field of ["slug", "title", "city", "province", "kind", "tag", "price", "price_note", "area", "land", "rooms", "baths", "year", "description", "address", "note", "latitude", "longitude", "google_maps_url", "neshan_url"]) {
    if (property) form.elements[field].value = property[field] || "";
  }
  form.elements.slug.readOnly = Boolean(property);
  if (property) {
    form.elements.type.value = property.type;
    form.elements.active.checked = property.active;
    form.elements.amenities.value = (property.amenities || []).join("\n");
  }
  $("#property-error").textContent = "";
  $("#upload-status").textContent = "";
  renderPhotos();
  propertyDialog.showModal();
}
function renderPhotos() {
  $("#uploaded-images").innerHTML = photos.map((url, index) => `<div class="uploaded-thumb"><img src="${esc(url)}" alt="تصویر ${index + 1}" /><button type="button" data-remove-photo="${index}" aria-label="حذف تصویر">×</button></div>`).join("");
}
$("#uploaded-images").addEventListener("click", event => {
  const remove = event.target.closest("[data-remove-photo]");
  if (!remove) return;
  const index = Number(remove.dataset.removePhoto);
  const removed = photos.splice(index, 1)[0];
  if (removed === ogImage) ogImage = "";
  renderPhotos();
});
$("#add-property").addEventListener("click", () => openPropertyForm());
$("#close-property-dialog").addEventListener("click", () => propertyDialog.close());
$("#cancel-property").addEventListener("click", () => propertyDialog.close());

function canvasBlob(canvas, type, quality) {
  return new Promise((resolve, reject) => canvas.toBlob(blob => blob ? resolve(blob) : reject(new Error("تبدیل تصویر در این مرورگر انجام نشد.")), type, quality));
}
async function uploadBlob(blob, type) {
  const response = await api("/api/admin/upload", { method: "POST", headers: { "Content-Type": type }, body: blob });
  return response.url;
}
async function processPhoto(file) {
  const bitmap = await createImageBitmap(file);
  const max = 1800;
  const scale = Math.min(1, max / Math.max(bitmap.width, bitmap.height));
  const width = Math.round(bitmap.width * scale);
  const height = Math.round(bitmap.height * scale);
  const webpCanvas = document.createElement("canvas");
  webpCanvas.width = width; webpCanvas.height = height;
  webpCanvas.getContext("2d").drawImage(bitmap, 0, 0, width, height);
  const webp = await canvasBlob(webpCanvas, "image/webp", .78);
  const imageUrl = await uploadBlob(webp, "image/webp");
  let cardUrl = "";
  if (!photos.length) {
    const cardCanvas = document.createElement("canvas");
    cardCanvas.width = 1200; cardCanvas.height = 630;
    const context = cardCanvas.getContext("2d");
    const scaleCard = Math.max(1200 / bitmap.width, 630 / bitmap.height);
    const cropWidth = 1200 / scaleCard;
    const cropHeight = 630 / scaleCard;
    const sx = (bitmap.width - cropWidth) / 2;
    const sy = (bitmap.height - cropHeight) / 2;
    context.drawImage(bitmap, sx, sy, cropWidth, cropHeight, 0, 0, 1200, 630);
    const jpeg = await canvasBlob(cardCanvas, "image/jpeg", .78);
    cardUrl = await uploadBlob(jpeg, "image/jpeg");
  }
  bitmap.close?.();
  return { imageUrl, cardUrl, size: webp.size };
}
$("#photo-input").addEventListener("change", async event => {
  const files = [...event.target.files];
  if (photos.length + files.length > 12) { flash("هر ملک حداکثر ۱۲ تصویر دارد."); event.target.value = ""; return; }
  const status = $("#upload-status");
  try {
    for (let index = 0; index < files.length; index++) {
      status.textContent = `در حال سبک‌سازی و بارگذاری تصویر ${index + 1} از ${files.length}…`;
      const result = await processPhoto(files[index]);
      photos.push(result.imageUrl);
      if (result.cardUrl) ogImage = result.cardUrl;
      renderPhotos();
    }
    status.textContent = "تصویرها آماده‌اند؛ WebP برای صفحه و JPEG برای پیش‌نمایش لینک.";
  } catch (error) { status.textContent = ""; flash(error.message); }
  finally { event.target.value = ""; }
});

$("#property-form").addEventListener("submit", async event => {
  event.preventDefault();
  const form = event.currentTarget;
  if (!photos.length) { $("#property-error").textContent = "برای ملک حداقل یک عکس بارگذاری کنید."; return; }
  const fields = new FormData(form);
  const payload = {
    slug: fields.get("slug"), title: fields.get("title"), type: fields.get("type"), city: fields.get("city"), province: fields.get("province"),
    kind: fields.get("kind"), tag: fields.get("tag"), price: fields.get("price"), price_note: fields.get("price_note"), area: fields.get("area"),
    land: fields.get("land"), rooms: fields.get("rooms"), baths: fields.get("baths"), year: fields.get("year"), description: fields.get("description"),
    amenities: String(fields.get("amenities") || "").split("\n").map(item => item.trim()).filter(Boolean), address: fields.get("address"), note: fields.get("note"), latitude: fields.get("latitude"), longitude: fields.get("longitude"), google_maps_url: fields.get("google_maps_url"), neshan_url: fields.get("neshan_url"),
    images: photos, og_image: ogImage || photos[0], active: form.elements.active.checked
  };
  const submit = $("button[type=submit]", form);
  submit.disabled = true;
  $("#property-error").textContent = "";
  try {
    const id = form.elements.id.value;
    const result = await api(id ? `/api/admin/property/${id}` : "/api/admin/property", {
      method: id ? "PUT" : "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload)
    });
    propertyDialog.close();
    await loadProperties();
    flash(`ملک ذخیره شد؛ لینک اختصاصی: ${result.url}`);
  } catch (error) { $("#property-error").textContent = error.message; }
  finally { submit.disabled = false; }
});

function setDateDefaults() {
  const date = new Date(); date.setDate(date.getDate() + 1);
  const value = `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
  const maxDate = new Date(); maxDate.setDate(maxDate.getDate() + 365);
  const maxValue = `${maxDate.getFullYear()}-${String(maxDate.getMonth() + 1).padStart(2, "0")}-${String(maxDate.getDate()).padStart(2, "0")}`;
  $("#availability-date").min = value;
  $("#availability-date").max = maxValue;
  $("#availability-date").value ||= value;
}
function fillAvailabilityProperties() {
  const select = $("#availability-property");
  const old = select.value;
  const live = properties.filter(item => item.active);
  select.innerHTML = live.map(property => `<option value="${esc(property.slug)}">${esc(property.title)} — ${esc(property.city)}</option>`).join("");
  if (live.some(item => item.slug === old)) select.value = old;
}
async function loadSlotsAdmin() {
  const slug = $("#availability-property").value;
  const date = $("#availability-date").value;
  if (!slug || !date) { $("#slot-list").innerHTML = `<div class="empty-admin">یک ملک و روز انتخاب کنید.</div>`; return; }
  try {
    const data = await api(`/api/admin/availability?slug=${encodeURIComponent(slug)}&date=${encodeURIComponent(date)}`);
    if (!data.slots.length) { $("#slot-list").innerHTML = `<div class="empty-admin">برای این روز هنوز ساعتی تعریف نشده است.</div>`; return; }
    $("#slot-list").innerHTML = data.slots.map(slot => `<div class="slot-row"><span>${esc(slot.visit_time)}</span>${slot.booking_id ? '<span class="reserved">رزرو شده؛ از بخش درخواست‌ها پیگیری کنید.</span>' : slot.is_open ? '<button type="button" data-remove-slot="' + esc(slot.visit_time) + '">حذف ساعت آزاد</button>' : '<span class="reserved">غیرفعال</span>'}</div>`).join("");
  } catch (error) { $("#slot-list").innerHTML = `<div class="empty-admin">${esc(error.message)}</div>`; }
}
$("#availability-property").addEventListener("change", loadSlotsAdmin);
$("#availability-date").addEventListener("change", loadSlotsAdmin);
$("#add-slot").addEventListener("click", async () => {
  try {
    await api("/api/admin/availability", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ slug: $("#availability-property").value, date: $("#availability-date").value, time: $("#availability-time").value }) });
    await loadSlotsAdmin(); flash("ساعت به زمان‌های قابل رزرو اضافه شد.");
  } catch (error) { flash(error.message); }
});
$("#slot-list").addEventListener("click", async event => {
  const button = event.target.closest("[data-remove-slot]");
  if (!button) return;
  const query = new URLSearchParams({ slug: $("#availability-property").value, date: $("#availability-date").value, time: button.dataset.removeSlot });
  try { await api(`/api/admin/availability?${query}`, { method: "DELETE" }); await loadSlotsAdmin(); flash("این ساعت دیگر به مشتری نمایش داده نمی‌شود."); }
  catch (error) { flash(error.message); }
});

async function loadBookings() {
  const data = await api("/api/admin/bookings");
  const newCount = data.bookings.filter(item => item.status === "new").length;
  $("#new-booking-count").textContent = fa(newCount);
  const container = $("#bookings-list");
  if (!data.bookings.length) { container.innerHTML = `<div class="empty-admin">درخواستی ثبت نشده است.</div>`; return; }
  container.innerHTML = data.bookings.map(booking => {
    const label = booking.status === "new" ? "در انتظار" : booking.status === "confirmed" ? "تأییدشده" : "لغوشده";
    return `<article class="booking-row"><div><b>${esc(booking.name)}</b><small><a href="tel:${esc(booking.phone)}">${esc(booking.phone)} · تماس</a></small><span class="booking-state ${esc(booking.status)}">${label}</span></div><div><b>${esc(booking.property_title)}</b><small>${esc(booking.city || "")}</small></div><div><b>${esc(booking.visit_date)} · ${esc(booking.visit_time)}</b><small>${booking.appointment_type === "visit" ? "بازدید حضوری" : "مشاوره‌ی تلفنی"}</small></div><div class="booking-row-actions">${booking.status === "new" ? `<button class="confirm" type="button" data-booking-status="confirmed" data-booking-id="${booking.id}">تأیید</button><button type="button" data-booking-status="cancelled" data-booking-id="${booking.id}">لغو</button>` : booking.status === "confirmed" ? `<button type="button" data-booking-status="cancelled" data-booking-id="${booking.id}">لغو قرار</button>` : ""}</div></article>`;
  }).join("");
}
$(".refresh-bookings").addEventListener("click", loadBookings);
$("#bookings-list").addEventListener("click", async event => {
  const button = event.target.closest("[data-booking-id]");
  if (!button) return;
  try {
    await api(`/api/admin/booking/${button.dataset.bookingId}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status: button.dataset.bookingStatus }) });
    await Promise.all([loadBookings(), loadSlotsAdmin()]);
    flash(button.dataset.bookingStatus === "confirmed" ? "درخواست تأیید شد." : "درخواست لغو شد.");
  } catch (error) { flash(error.message); }
});

startAdmin();
