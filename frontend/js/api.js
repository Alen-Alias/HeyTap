const API_BASE = window.HEYTAP_API_BASE || "http://localhost:8000/api/v1";

function getToken() {
  return localStorage.getItem("heytap_token");
}

async function request(path, options = {}) {
  const headers = {
    "Content-Type": "application/json",
    ...(options.headers || {}),
  };
  const token = getToken();
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `Request failed (${res.status})`);
  }
  return data;
}

export const api = {
  getAirports: () => request("/flights/airports"),
  searchFlights: (payload) =>
    request("/flights/search", { method: "POST", body: JSON.stringify(payload) }),
  getSeatMap: (flightId, holderId) =>
    request(`/flights/${flightId}/seats?holder_id=${encodeURIComponent(holderId)}`),
  holdSeats: (payload) =>
    request("/flights/holds", { method: "POST", body: JSON.stringify(payload) }),
  releaseHold: (flightId, seatId, holderId) =>
    request(`/flights/holds/${flightId}/${seatId}?holder_id=${encodeURIComponent(holderId)}`, {
      method: "DELETE",
    }),
  validatePromo: (code, subtotalCents) =>
    request("/bookings/promo/validate", {
      method: "POST",
      body: JSON.stringify({ code, subtotal_cents: subtotalCents }),
    }),
  confirmBooking: (payload, idempotencyKey) =>
    request("/bookings/confirm", {
      method: "POST",
      headers: { "Idempotency-Key": idempotencyKey },
      body: JSON.stringify(payload),
    }),
  lookupBooking: (pnr, lastName) =>
    request(`/bookings/lookup?pnr=${encodeURIComponent(pnr)}&last_name=${encodeURIComponent(lastName)}`),
  cancelBooking: (pnr, lastName) =>
    request(`/bookings/${encodeURIComponent(pnr)}/cancel?last_name=${encodeURIComponent(lastName)}`, {
      method: "POST",
    }),
  login: (email, password) =>
    request("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }),
  register: (payload) =>
    request("/auth/register", { method: "POST", body: JSON.stringify(payload) }),
  getMe: () => request("/auth/me"),
  getMyBookings: () => request("/bookings/my"),
  downloadBookingsCsv: async () => {
    const token = getToken();
    const res = await fetch(`${API_BASE}/exports/bookings.csv`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new Error("Failed to export CSV.");
    return res.blob();
  },
};

