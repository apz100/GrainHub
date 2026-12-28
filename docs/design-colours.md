# GrainBids colour standard

Decided Dec 28, 2026 (Adam: "too much white and black", "we need colour
standardization"). One palette, fixed roles, every page. Tokens live in
`GrainBids/grainbids/apps/web/tailwind.config.ts` and as CSS vars in
`app/globals.css`. **No new colours** — if a role below doesn't fit, ask
before inventing a hex.

## Rules

1. **Never pure white, never pure black.** No `bg-white`, `text-white`,
   `bg-black`, `text-black`, `border-black`, `#fff`, `#000`, `rgba(0,0,0,…)`
   in app code. Lightest surface is `cream`; darkest is `field-900`/`ink`.
2. **No off-palette Tailwind families** (amber, emerald, gray, slate, blue…)
   for UI. Exceptions: `red-*` for errors only, and chart series colours
   (data-viz, see below).
3. **Opacity tints of palette tokens** (`text-field-900/55`,
   `border-field-900/10`, `bg-wheat/15`) instead of new greys.

## Palette (existing tokens only)

| Token | Hex | Role |
|---|---|---|
| `paper` | `#f4f6f4` | Page background |
| `cream` | `#fbf7ef` | Card / panel / input surface; text on dark green. Warm cream — was `#ffffff`, changed Dec 28 |
| `field-50` | `#f2f6ef` | Pale green tint: hover fills, notice/secondary panels |
| `field-100` | `#e2ecdc` | Stronger tint: tiles, toggle tracks, selected rows |
| `field-200` | `#c6d9ba` | Tint borders/dividers on tinted panels; success text on dark |
| `field-600` | `#2e7d46` | Card top border, positive accents, status dot |
| `field-700` | `#256b3a` | Eyebrow labels, links, focus borders |
| `field-800` | `#1d5c33` | Secondary headings/buttons on light, gradient end |
| `field-900` | `#123524` | Dark band (header, hero/search card, footer), primary text, button fills that were black |
| `ink` | `#16211a` | Body text (set once in `globals.css`) |
| `wheat` | `#f5c518` | Primary accent: primary button fill, eyebrow on dark, price highlights, notice tint base (`bg-wheat/15`) |
| `brass` | `#c79a00` | Secondary accent: checkmarks, notice borders (`border-brass/50`), focus outline |

`slate` (`#4a5568`) remains defined for compatibility but is **deprecated** —
use `text-field-900/60` for muted text.

## Roles

- **Page bg:** `bg-paper` (body default). Sections alternate `paper` /
  `field-50` tints, never white bands.
- **Card:** `bg-cream border-field-900/10 shadow-card`, top border
  `border-t-field-600` (`.gb-card`) or `border-t-wheat` (`.gb-band`).
  Highlighted/next-action row: `bg-field-800` with `text-cream` and wheat
  price; plain tinted tiles `bg-field-100`.
- **Dark band:** `bg-field-900` (homepage search card, header, footer,
  advisor panel header). Text `text-cream`, secondary `text-cream/75`,
  eyebrow `text-wheat`, inner panels `bg-cream/10 ring-cream/15`.
- **Accent:** wheat for the one primary action/highlight per view; brass
  for small marks (checks, borders, focus). Not both at full strength.
- **Button primary:** `.gb-btn-primary` — `bg-wheat text-field-900`,
  hover `bg-wheat/80`. On light pages a dark alternative is
  `bg-field-900 text-wheat` (pricing). Never black buttons.
- **Button secondary:** `.gb-btn-secondary` — `bg-cream
  border-field-800/25 text-field-900`, hover `bg-field-50`.
  `.gb-btn-brass` is a legacy duplicate of primary; don't use in new code.
- **Text:** body `ink`; headings `field-900`; muted `text-field-900/55`
  to `/65`; eyebrow `.gb-eyebrow` (`text-field-700`, wheat on dark).
- **Border/divider:** `border-field-900/10` default, `/15`–`/20` inputs
  and stronger rules, `divide-field-900/5`. On dark: `border-cream/15`.
- **Inputs:** `bg-cream border-field-900/15`, focus `border-field-700`
  + `ring-field-100`. On a cream card the border defines the field; on
  `field-100` panels (auth) cream inputs pop against the tint.
- **Notices (stale/missing data):** `bg-wheat/15 border-brass/50
  text-field-900` — replaces the old amber boxes.
- **Errors:** `red-*` only (`bg-red-50 border-red-200 text-red-800`).
  The one semantic exception; don't use red for decoration.
- **Charts:** series colours may use distinct hues for legibility, but
  axes/labels/gridlines use `field-900` at alpha (`#1235248c`,
  `rgba(18,53,36,…)`), and palette hexes are written as tokens in
  classNames (`bg-field-800`, not `bg-[#1d5c33]`).

## What changed Dec 28, 2026 (`feature/colour-standard-dec28`)

Audit of homepage/pricing/advisor/auth/markets + whole web app found
512 `text-black`, 470 `border-black`, 368 `bg-white`, 137 `text-white`,
51 `bg-black`, plus amber/emerald/slate outliers — and the root cause:
`cream` was defined as pure white `#ffffff`.

Mechanical mapping, existing palette only, 70 files:

- `cream` token `#ffffff` → `#fbf7ef` (already used in the codebase)
- `*-white` → `*-cream`; `*-black` → `*-field-900` (opacity kept)
- amber notices → wheat/brass; emerald → field; `text-slate` →
  `text-field-900/60`; palette hex arbitrary values → tokens;
  chart black-alpha → field-900 alpha
- `app/prototypes/*` excluded (throwaway mockups)

Conflict note: pricing (`feature/free-tier-pricing-dec28`, Free card
lighter), advisor (`feature/advisor-signals-dec28`) and auth
(`feature/auth-theme-dec28`) branches edit some of the same files from
the same base. Merge this branch first or rebase those onto it; the
mapping is mechanical, so conflicts resolve by keeping palette classes.
