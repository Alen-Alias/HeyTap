import { api } from "./api.js";
import { state } from "./modules/state.js";

const $ = (sel) => document.querySelector(sel);

function escapeHtml(str) {
  return String(str ?? "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }[ch]));
}

function formatMoney(cents) {
  return `$${(cents / 100).toFixed(2)}`;
}

function showToast(msg, type = "info") {
  const container = $("#toast-container");
  if (!container) return;
  const toast = document.createElement("div");
  toast.className = `toast ${type === "error" ? "toast-error" : type === "success" ? "toast-success" : ""}`;
  toast.textContent = msg;
  container.appendChild(toast);
  setTimeout(() => toast.remove(), 4500);
}

function switchView(viewName) {
  document.querySelectorAll(".view-panel").forEach((p) => {
    p.hidden = p.id !== `view-${viewName}`;
  });
  document.querySelectorAll(".nav-btn").forEach((b) => {
    b.setAttribute("aria-selected", String(b.dataset.view === viewName));
  });
}

function updatePaxSummary() {
  const { adults, children, infants } = state.pax;
  const total = adults + children + infants;
  const cabinLabel = $("#cabin-select").selectedOptions[0]?.textContent || "Economy";
  $("#count-adults").textContent = adults;
  $("#count-children").textContent = children;
  $("#count-infants").textContent = infants;
  $("#pax-summary-text").textContent = `${total} Traveler${total > 1 ? "s" : ""} · ${cabinLabel}`;
}

async function init() {
  const dep = new Date(Date.now() + 2 * 86400000).toISOString().split("T")[0];
  const ret = new Date(Date.now() + 7 * 86400000).toISOString().split("T")[0];
  $("#dep-date").value = dep;
  $("#ret-date").value = ret;

  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });

  document.querySelectorAll('input[name="trip_type"]').forEach((radio) => {
    radio.addEventListener("change", (e) => {
      $("#return-date-wrap").hidden = e.target.value !== "ROUND_TRIP";
    });
  });

  // Swap airports
  $("#swap-airports-btn").addEventListener("click", () => {
    const orig = $("#origin-input").value;
    $("#origin-input").value = $("#dest-input").value;
    $("#dest-input").value = orig;
  });

  // Quick route chips
  document.querySelectorAll(".route-chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      $("#origin-input").value = chip.dataset.orig;
      $("#dest-input").value = chip.dataset.dest;
      runSearch();
    });
  });

  // Travelers & Cabin popover
  const popBtn = $("#pax-popover-btn");
  const popPanel = $("#pax-popover");
  popBtn.addEventListener("click", () => {
    const open = !popPanel.hidden;
    popPanel.hidden = open;
    popBtn.setAttribute("aria-expanded", String(!open));
  });
  $("#pax-done-btn").addEventListener("click", () => {
    popPanel.hidden = true;
    popBtn.setAttribute("aria-expanded", "false");
  });
  document.querySelectorAll(".stepper-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const key = btn.dataset.pax;
      const delta = Number(btn.dataset.delta);
      const min = key === "adults" ? 1 : 0;
      const next = Math.min(9, Math.max(min, state.pax[key] + delta));
      state.pax[key] = next;
      updatePaxSummary();
    });
  });
  $("#cabin-select").addEventListener("change", updatePaxSummary);

  // Sort tabs
  document.querySelectorAll(".sort-tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      document.querySelectorAll(".sort-tab").forEach((t) => t.classList.remove("is-active"));
      tab.classList.add("is-active");
      state.sortBy = tab.dataset.sort;
      if (state.lastSearchPayload) runSearch();
    });
  });

  $("#back-to-search-btn").addEventListener("click", () => switchView("search"));

  try {
    const airports = await api.getAirports();
    $("#airport-list").innerHTML = airports
      .map((a) => `<option value="${a.iata_code}">${a.city} (${a.iata_code})</option>`)
      .join("");
  } catch {
    // Non-fatal if backend is offline
  }

  if (localStorage.getItem("heytap_token")) {
    try {
      state.user = await api.getMe();
      renderAuthState();
    } catch {
      localStorage.removeItem("heytap_token");
    }
  }
}

async function runSearch(e) {
  if (e) e.preventDefault();
  const tripType = document.querySelector('input[name="trip_type"]:checked').value;
  const origin = $("#origin-input").value.trim().toUpperCase();
  const destination = $("#dest-input").value.trim().toUpperCase();
  const depDate = $("#dep-date").value;
  const retDate = $("#ret-date").value;
  const cabin = $("#cabin-select").value;

  const legs = [{ origin, destination, departure_date: depDate }];
  if (tripType === "ROUND_TRIP" && retDate) {
    legs.push({ origin: destination, destination: origin, departure_date: retDate });
  }

  const maxPriceRaw = $("#max-price-input").value;
  const payload = {
    trip_type: tripType,
    legs,
    adults: state.pax.adults,
    children: state.pax.children,
    infants: state.pax.infants,
    cabin_class: cabin,
    max_price_cents: maxPriceRaw ? Number(maxPriceRaw) * 100 : null,
    refundable_only: $("#refundable-only").checked,
    sort_by: state.sortBy,
  };

  state.lastSearchPayload = payload;
  state.passengersCount = state.pax.adults + state.pax.children;

  $("#results-shell").hidden = false;
  $("#landing-highlights").hidden = true;
  const resultsBox = $("#search-results");
  resultsBox.innerHTML = `<div class="skeleton"></div><div class="skeleton" style="margin-top: var(--space-4);"></div>`;

  try {
    const data = await api.searchFlights(payload);
    renderSearchResults(data);
  } catch (err) {
    showToast(err.message, "error");
    resultsBox.innerHTML = `<div class="card"><p style="margin:0; color: var(--color-muted-grey);">${escapeHtml(err.message)}</p></div>`;
  }
}

function renderSearchResults(data) {
  const box = $("#search-results");
  const leg = data.results_by_leg[0];
  if (!leg || leg.flights.length === 0) {
    box.innerHTML = `<div class="card"><h3 style="margin-bottom: var(--space-1);">No flights found</h3><p style="margin:0; color: var(--color-muted-grey);">Try another date or relax your price/refundable filters.</p></div>`;
    return;
  }

  box.innerHTML = leg.flights
    .map((f, idx) => {
      const hours = Math.floor(f.duration_minutes / 60);
      const mins = f.duration_minutes % 60;
      const minPrice = Math.min(...f.fares.map((fr) => fr.base_price_cents));
      const faresHtml = f.fares
        .map(
          (fare) => `
          <div class="fare-tier">
            <div>
              <strong>${fare.fare_name}</strong>
              <div style="font-size: var(--font-size-caption); color: var(--color-muted-grey); margin-top: 4px;">
                Checked: ${fare.checked_bag_kg}kg &middot; Cabin: ${fare.cabin_bag_kg}kg<br/>
                ${fare.is_refundable ? '<span class="badge badge-success" style="margin-top: 4px;">Refundable</span>' : '<span class="badge badge-warning" style="margin-top: 4px;">Non-refundable</span>'}
              </div>
            </div>
            <div style="display: flex; justify-content: space-between; align-items: center; margin-top: var(--space-2);">
              <span class="fare-price tabular-nums">${formatMoney(fare.base_price_cents)}</span>
              <button class="btn btn-primary select-fare-btn" data-flight='${JSON.stringify(f).replace(/'/g, "&apos;")}' data-fare='${JSON.stringify(fare).replace(/'/g, "&apos;")}'>Select</button>
            </div>
          </div>`
        )
        .join("");

      return `
        <article class="card card-interactive">
          <div class="flight-main">
            <div class="airline-pill">
              <div class="airline-avatar">${f.airline_code}</div>
              <div>
                <strong>${f.airline_name}</strong>
                <div style="font-size: var(--font-size-caption); color: var(--color-muted-grey);">${f.flight_number} &middot; ${f.aircraft_type}</div>
              </div>
            </div>
            <div class="flight-route">
              <div class="airport-time tabular-nums">
                <strong>${f.origin_code}</strong>
                <span>${f.departure_local}</span>
              </div>
              <div class="duration-bar tabular-nums">
                ${hours}h ${mins}m &middot; Non-stop
                <div class="duration-line"></div>
              </div>
              <div class="airport-time tabular-nums" style="text-align: right;">
                <strong>${f.dest_code}</strong>
                <span>${f.arrival_local}</span>
              </div>
            </div>
            <div style="text-align: right; display: flex; flex-direction: column; align-items: flex-end; gap: var(--space-2);">
              <div class="fare-price tabular-nums">From ${formatMoney(minPrice)}</div>
              <button type="button" class="btn btn-primary toggle-fares-btn" data-target="fares-${idx}" aria-expanded="false">Choose Fare</button>
            </div>
          </div>
          <div id="fares-${idx}" class="fare-tiers" hidden>${faresHtml}</div>
        </article>`;
    })
    .join("");

  box.querySelectorAll(".toggle-fares-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const panel = document.getElementById(btn.dataset.target);
      const isHidden = panel.hidden;
      panel.hidden = !isHidden;
      btn.setAttribute("aria-expanded", String(isHidden));
      btn.textContent = isHidden ? "Hide Fares" : "Choose Fare";
    });
  });

  box.querySelectorAll(".select-fare-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      openCheckout(JSON.parse(btn.dataset.flight), JSON.parse(btn.dataset.fare));
    });
  });
}

async function openCheckout(flight, fare) {
  state.selectedFlight = flight;
  state.selectedFare = fare;
  state.selectedSeatIds = [];
  state.appliedPromo = null;
  state.idempotencyKey = crypto.randomUUID();

  $("#nav-checkout").disabled = false;
  switchView("checkout");
  renderPassengerForms();
  renderSummary();

  if (state.user && !$("#contact-email").value) {
    $("#contact-email").value = state.user.email;
  }

  try {
    const map = await api.getSeatMap(flight.flight_id, state.holderId);
    state.seatMap = map.seats.filter((s) => s.cabin_class === fare.cabin_class);
    renderSeatMap();
  } catch (err) {
    showToast(err.message, "error");
  }
}

function renderSeatMap() {
  const grid = $("#seat-map-container");
  grid.innerHTML = "";
  let colIdx = 0;

  state.seatMap.forEach((seat) => {
    if (colIdx === 3) {
      const aisle = document.createElement("div");
      aisle.className = "seat-aisle";
      aisle.textContent = seat.seat_number.replace(/[A-F]/g, "");
      grid.appendChild(aisle);
    }

    const isSelected = state.selectedSeatIds.includes(seat.id);
    const status = isSelected ? "SELECTED" : seat.effective_status;

    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "seat-btn tabular-nums";
    btn.dataset.status = status;
    btn.disabled = status === "BOOKED" || status === "BLOCKED" || (status === "HELD" && !seat.held_by_me);
    btn.title = `${seat.seat_number} · ${seat.seat_position}${seat.is_extra_legroom ? " · Extra Legroom" : ""}`;
    btn.setAttribute("aria-label", `Seat ${seat.seat_number} ${seat.seat_position} ${status}`);
    btn.innerHTML = `<span>${seat.seat_number}</span>${seat.surcharge_cents ? `<small>+$${seat.surcharge_cents / 100}</small>` : ""}`;
    btn.addEventListener("click", () => toggleSeat(seat));
    grid.appendChild(btn);

    colIdx = (colIdx + 1) % 6;
  });
}

async function toggleSeat(seat) {
  const idx = state.selectedSeatIds.indexOf(seat.id);
  if (idx >= 0) {
    try {
      await api.releaseHold(state.selectedFlight.flight_id, seat.id, state.holderId);
      state.selectedSeatIds.splice(idx, 1);
      if (state.selectedSeatIds.length === 0) stopHoldTimer();
      renderSeatMap();
      renderSummary();
    } catch (err) {
      showToast(err.message, "error");
    }
    return;
  }

  if (state.selectedSeatIds.length >= state.passengersCount) {
    showToast(`You can select up to ${state.passengersCount} seat(s).`, "error");
    return;
  }

  try {
    const res = await api.holdSeats({
      flight_id: state.selectedFlight.flight_id,
      seat_ids: [seat.id],
      holder_id: state.holderId,
    });
    state.selectedSeatIds.push(seat.id);
    startHoldTimer(res.expires_in_seconds);
    showToast(`Seat ${seat.seat_number} held for 10 minutes.`, "success");
    renderSeatMap();
    renderSummary();
  } catch (err) {
    showToast(err.message, "error");
  }
}

function startHoldTimer(seconds) {
  stopHoldTimer();
  state.holdExpiresAt = Date.now() + seconds * 1000;
  $("#hold-timer-box").hidden = false;

  const tick = () => {
    const remaining = Math.max(0, Math.floor((state.holdExpiresAt - Date.now()) / 1000));
    const mm = String(Math.floor(remaining / 60)).padStart(2, "0");
    const ss = String(remaining % 60).padStart(2, "0");
    $("#hold-countdown").textContent = `${mm}:${ss}`;
    if (remaining <= 0) {
      stopHoldTimer();
      state.selectedSeatIds = [];
      showToast("Your seat hold expired. Please re-select your seats.", "error");
      renderSeatMap();
      renderSummary();
    }
  };
  tick();
  state.holdTimerInterval = setInterval(tick, 1000);
}

function stopHoldTimer() {
  if (state.holdTimerInterval) {
    clearInterval(state.holdTimerInterval);
    state.holdTimerInterval = null;
  }
  $("#hold-timer-box").hidden = true;
}

function renderPassengerForms() {
  const container = $("#passenger-forms");
  container.innerHTML = Array.from({ length: state.passengersCount }, (_, i) => `
    <fieldset style="border: 1px solid var(--color-border-subtle); border-radius: var(--radius-md); padding: var(--space-4); margin-bottom: var(--space-3);">
      <legend style="font-weight: 600; font-size: var(--font-size-body-sm);">Traveler ${i + 1}</legend>
      <div class="form-grid">
        <div class="field"><label>First Name</label><input name="pax_first_${i}" required /></div>
        <div class="field"><label>Last Name</label><input name="pax_last_${i}" required /></div>
        <div class="field"><label>Date of Birth</label><input name="pax_dob_${i}" type="date" value="1992-05-14" required /></div>
        <div class="field"><label>Passport Number</label><input name="pax_passport_${i}" placeholder="Optional" /></div>
        <div class="field">
          <label>Meal</label>
          <select name="pax_meal_${i}">
            <option value="STANDARD">Standard</option>
            <option value="VEGETARIAN">Vegetarian</option>
            <option value="HALAL">Halal</option>
            <option value="GLUTEN_FREE">Gluten Free</option>
          </select>
        </div>
      </div>
    </fieldset>
  `).join("");
}

function computeTotals() {
  const fareCents = (state.selectedFare?.base_price_cents || 0) * state.passengersCount;
  const seatCents = state.selectedSeatIds.reduce((sum, id) => {
    const s = state.seatMap.find((x) => x.id === id);
    return sum + (s ? s.surcharge_cents : 0);
  }, 0);
  const subtotal = fareCents + seatCents;
  const discount = state.appliedPromo ? state.appliedPromo.discount_cents : 0;
  return { fareCents, seatCents, subtotal, discount, total: Math.max(0, subtotal - discount) };
}

function renderSummary() {
  if (!state.selectedFlight || !state.selectedFare) return;
  const { fareCents, seatCents, discount, total } = computeTotals();
  $("#summary-lines").innerHTML = `
    <div class="summary-row tabular-nums"><span>${state.selectedFlight.flight_number} (${state.selectedFare.fare_name}) x${state.passengersCount}</span><span>${formatMoney(fareCents)}</span></div>
    <div class="summary-row tabular-nums"><span>Seat Selection (${state.selectedSeatIds.length}/${state.passengersCount})</span><span>${formatMoney(seatCents)}</span></div>
    ${discount > 0 ? `<div class="summary-row tabular-nums" style="color: var(--color-status-success-text);"><span>Promo (${state.appliedPromo.code})</span><span>-${formatMoney(discount)}</span></div>` : ""}
    <div class="summary-row summary-total tabular-nums"><span>Total</span><span>${formatMoney(total)}</span></div>
  `;
}

async function applyPromo() {
  const code = $("#promo-input").value.trim();
  if (!code) return;
  const { subtotal } = computeTotals();
  try {
    const res = await api.validatePromo(code, subtotal);
    const fb = $("#promo-feedback");
    if (res.valid) {
      state.appliedPromo = res;
      fb.textContent = res.message;
      fb.style.color = "var(--color-status-success-text)";
      showToast(res.message, "success");
    } else {
      state.appliedPromo = null;
      fb.textContent = res.message;
      fb.style.color = "var(--color-status-error-text)";
    }
    renderSummary();
  } catch (err) {
    showToast(err.message, "error");
  }
}

async function confirmAndPay() {
  const form = $("#checkout-form");
  if (!form.reportValidity()) return;
  if (state.selectedSeatIds.length !== state.passengersCount) {
    showToast(`Please select ${state.passengersCount} seat(s) before confirming.`, "error");
    return;
  }

  const passengers = Array.from({ length: state.passengersCount }, (_, i) => ({
    first_name: form.querySelector(`[name="pax_first_${i}"]`).value.trim(),
    last_name: form.querySelector(`[name="pax_last_${i}"]`).value.trim(),
    passenger_type: "ADULT",
    date_of_birth: form.querySelector(`[name="pax_dob_${i}"]`).value,
    passport_number: form.querySelector(`[name="pax_passport_${i}"]`).value.trim() || null,
    meal_preference: form.querySelector(`[name="pax_meal_${i}"]`).value,
  }));

  const segments = passengers.map((_, i) => ({
    flight_id: state.selectedFlight.flight_id,
    fare_id: state.selectedFare.id,
    passenger_index: i,
    seat_id: state.selectedSeatIds[i],
  }));

  const btn = $("#confirm-pay-btn");
  btn.disabled = true;
  btn.textContent = "Confirming...";

  try {
    const booking = await api.confirmBooking(
      {
        holder_id: state.holderId,
        contact_email: $("#contact-email").value.trim(),
        contact_phone: $("#contact-phone").value.trim(),
        passengers,
        segments,
        promo_code: state.appliedPromo ? state.appliedPromo.code : null,
        payment_provider: "MOCK",
      },
      state.idempotencyKey
    );
    stopHoldTimer();
    state.currentBooking = booking;
    showToast(`Booking confirmed! PNR: ${booking.pnr}`, "success");
    switchView("trips");
    renderETicket(booking);
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    btn.disabled = false;
    btn.textContent = "Confirm & Pay";
  }
}

function renderETicket(b) {
  const box = $("#eticket-container");
  const segsHtml = b.segments
    .map(
      (s) => `
      <div class="summary-row">
        <div>
          <strong>${escapeHtml(s.flight_number)}</strong> (${escapeHtml(s.origin_code)} &rarr; ${escapeHtml(s.dest_code)})<br/>
          <small class="tabular-nums">${escapeHtml(s.departure_local)} &rarr; ${escapeHtml(s.arrival_local)}</small><br/>
          <small class="tabular-nums">Passenger: ${escapeHtml(s.passenger_name)} &middot; Seat: <strong>${escapeHtml(s.seat_number || "Unassigned")}</strong> &middot; Ticket: ${escapeHtml(s.ticket_number)}</small>
        </div>
        <div class="tabular-nums" style="text-align: right;">
          <strong>${formatMoney(s.segment_price_cents)}</strong><br/>
          <small>${s.cabin_class} (${s.fare_name})</small>
        </div>
      </div>`
    )
    .join("");

  box.innerHTML = `
    <div class="card eticket-card">
      <div class="eticket-header">
        <div>
          <span class="badge ${b.status === "CONFIRMED" ? "badge-success" : "badge-warning"}">${b.status}</span>
          <h2 style="margin: var(--space-1) 0 0;">HeyTap Electronic Ticket</h2>
        </div>
        <div style="text-align: right;">
          <div style="font-size: var(--font-size-caption); color: var(--color-muted-grey);">PNR REFERENCE</div>
          <div class="pnr-code tabular-nums">${b.pnr}</div>
        </div>
      </div>
      ${segsHtml}
      <div class="summary-row summary-total tabular-nums">
        <span>Total Paid (${b.currency})</span>
        <span>${formatMoney(b.total_amount_cents)}</span>
      </div>
      <div class="no-print" style="display: flex; gap: var(--space-3); margin-top: var(--space-4);">
        <button type="button" class="btn btn-secondary" onclick="window.print()">Print E-Ticket</button>
        ${b.status === "CONFIRMED" ? `<button type="button" class="btn btn-promo" id="cancel-pnr-btn">Cancel Booking</button>` : ""}
      </div>
    </div>`;

  const cancelBtn = $("#cancel-pnr-btn");
  if (cancelBtn) {
    cancelBtn.addEventListener("click", async () => {
      const lastName = b.segments[0]?.passenger_name.split(" ").slice(-1)[0] || $("#pnr-lastname").value.trim();
      try {
        const res = await api.cancelBooking(b.pnr, lastName);
        showToast(`${res.message} Refund: ${formatMoney(res.refund_amount_cents)}`, "success");
        const updated = await api.lookupBooking(b.pnr, lastName);
        renderETicket(updated);
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  }
}

async function renderAuthState() {
  if (!state.user) {
    $("#auth-card").hidden = false;
    $("#profile-card").hidden = true;
    $("#nav-account").textContent = "Sign In";
    return;
  }
  $("#auth-card").hidden = true;
  $("#profile-card").hidden = false;
  $("#nav-account").textContent = state.user.first_name;
  $("#profile-name").textContent = `${state.user.first_name} ${state.user.last_name}`;
  $("#profile-email").textContent = state.user.email;

  try {
    const list = await api.getMyBookings();
    $("#my-bookings-list").innerHTML =
      list.length === 0
        ? "<p>No bookings yet.</p>"
        : list
            .map(
              (b) => `
          <div class="summary-row tabular-nums">
            <span><strong>${escapeHtml(b.pnr)}</strong> &middot; ${escapeHtml(b.routes.join(", "))} &middot; <span class="badge badge-success">${escapeHtml(b.status)}</span></span>
            <span>${formatMoney(b.total_amount_cents)}</span>
          </div>`
            )
            .join("");
  } catch {
    // ignore
  }
}

$("#search-form").addEventListener("submit", runSearch);
$("#refundable-only").addEventListener("change", () => state.lastSearchPayload && runSearch());
$("#max-price-input").addEventListener("change", () => state.lastSearchPayload && runSearch());
$("#apply-promo-btn").addEventListener("click", applyPromo);
$("#confirm-pay-btn").addEventListener("click", confirmAndPay);

$("#pnr-lookup-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const b = await api.lookupBooking($("#pnr-input").value.trim(), $("#pnr-lastname").value.trim());
    renderETicket(b);
  } catch (err) {
    showToast(err.message, "error");
  }
});

$("#login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const res = await api.login($("#login-email").value.trim(), $("#login-password").value);
    localStorage.setItem("heytap_token", res.access_token);
    state.user = res.user;
    showToast(`Welcome back, ${res.user.first_name}!`, "success");
    renderAuthState();
  } catch (err) {
    showToast(err.message, "error");
  }
});

$("#register-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const res = await api.register({
      first_name: $("#reg-first").value.trim(),
      last_name: $("#reg-last").value.trim(),
      email: $("#reg-email").value.trim(),
      password: $("#reg-password").value,
    });
    localStorage.setItem("heytap_token", res.access_token);
    state.user = res.user;
    showToast("Account created!", "success");
    renderAuthState();
  } catch (err) {
    showToast(err.message, "error");
  }
});

$("#logout-btn").addEventListener("click", () => {
  localStorage.removeItem("heytap_token");
  state.user = null;
  renderAuthState();
});

$("#export-csv-btn").addEventListener("click", async () => {
  try {
    const blob = await api.downloadBookingsCsv();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "heytap_flight_bookings.csv";
    a.click();
    URL.revokeObjectURL(url);
  } catch (err) {
    showToast(err.message, "error");
  }
});

init();
