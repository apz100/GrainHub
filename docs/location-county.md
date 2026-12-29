# County collection (Adam, Dec 29)

- `locations.county` (migration 0033): forward Nominatim geocode
  captures address-details county; backfill job reverse-geocodes
  existing exact/town-centre coordinates:
  `python -m app.jobs.backfill_location_coords --counties-only --apply --limit 500`
  (~1,600 resolved rows at 1 req/s ≈ 30 min one-time, batch it).
  Single-tier cities (London/Windsor/Hamilton) stay null honestly.
  Verified sample: Delhi ON -> Norfolk County, Russell ON ->
  Prescott and Russell Counties, Kokomo IN -> Howard County.
- Registration: newsletter signup and website account signup both
  capture town + county, at least one required (client + server).
  Newsletter county falls back to the county embedded in a
  confirmed town label. Stored on `newsletter_subscribers.county`
  and `users.town`/`users.county` for regional curation
  (Eastern/Central/Southwestern Ontario, U.S. counties).
