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

// Hidden for now (Adam, Dec 28 21:08-21:11 EST): Lafayette local
// radius card, Western Corn Belt homepage regional table, and the
// homepage podcast card. Definitions/data stay in code; flip to
// true to restore each surface.
export const SHOW_LAFAYETTE_LOCAL_AREA = false;
export const SHOW_WESTERN_CORN_BELT_HOMEPAGE = false;
export const SHOW_HOMEPAGE_PODCAST = false;
