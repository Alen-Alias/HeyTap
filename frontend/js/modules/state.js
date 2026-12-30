function getOrCreateHolderId() {
  let id = sessionStorage.getItem("heytap_holder_id");
  if (!id) {
    id = crypto.randomUUID();
    sessionStorage.setItem("heytap_holder_id", id);
  }
  return id;
}

export const state = {
  holderId: getOrCreateHolderId(),
  user: null,
  pax: { adults: 1, children: 0, infants: 0 },
  sortBy: "best",
  lastSearchPayload: null,
  selectedFlight: null,
  selectedFare: null,
  passengersCount: 1,
  seatMap: [],
  selectedSeatIds: [],
  holdExpiresAt: null,
  holdTimerInterval: null,
  appliedPromo: null,
  idempotencyKey: null,
  currentBooking: null,
};
