// Public feature switches.
//
// SHOW_FUTURES=false (Adam, 2026-12-28: "Maybe hide futures for now").
// Context: CME public futures-display rules change Jan 1, 2027, and the
// display/licensing check is still open, so futures quotes/settlements
// are hidden from the public UI until that is settled. This only hides
// display: ingestion, the API, and stored data are untouched, and
// flipping this back to true restores every surface below.
//
// The futures *contract month* shown beside a cash bid/basis (e.g.
// "Futures: July 2027") is not a quote and stays — it is the contract
// reference the basis is quoted against.
export const SHOW_FUTURES = false;
