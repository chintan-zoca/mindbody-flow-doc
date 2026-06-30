# Mindbody Booking Flow — Interactive Walkthrough

Single-file interactive HTML doc that walks through the Mindbody booking flow end-to-end, with live UI mocks that respond to a state panel at the top.

## Open

```bash
open index.html
```

Pick a persona (Maya / Jordan / Riley / Avery / Casey), service, and staff from the sticky state panel. The 5 booking-flow step sections (Lookup, Service catalog, Add-ons, Staff picker, Checkout) redraw to show what that customer sees, with side panels showing the exact Mindbody API endpoints + fields that fed each piece of the UI, and the active flags driving conditional rendering.

## Regenerate

The doc is built from cached Mindbody responses + synthetic personas.

```bash
python3 build.py
```

This reads:
- `/tmp/mb-readonly/*.json` — cached Mindbody API responses (real catalog from Deka Lash Green Tree, captured 2026-06-30)
- `./personas.json` — synthetic customer personas with their Mindbody response shapes

…and emits `index.html` with all data and the render engine embedded inline.

## Files

| File | Purpose |
|---|---|
| `index.html` | The deliverable. Open in any browser. ~75KB. |
| `build.py` | Regenerates `index.html` from sources. |
| `personas.json` | The 5 synthetic personas. Edit here to add/modify customer scenarios. |
| `README.md` | This file. |

## Personas

| Key | Display | Tier | Credits | Models |
|---|---|---|---|---|
| `maya` | Maya Chen | new | 0 | First-time visitor — Mindbody returns 0 clients |
| `jordan` | Jordan Patel | returning | 0 | Walk-in last year, no membership, paying retail |
| `riley` | Riley Thompson | member | 6 | Stacked TrueXpress membership ($115/mo × N) |
| `avery` | Avery Singh | member | 0 | TrueXpress member who used all credits this cycle |
| `casey` | Casey Morgan | member | 4 | Hybrid Membership tier (different MembershipId, 15% discount) |

All customer identifiers (name/email/phone/ClientId) are synthetic. Memberships, services, prices, programs all use the actual catalog values pulled from Mindbody.

## Adding a new persona

Edit `personas.json`. Each persona needs:
- `display_name`, `tier_label`, `tier_label_short`
- `lead_form` (name/email/phone)
- `mindbody_responses` — the exact JSON Mindbody would return for `/client/clients`, `/client/activeclientmemberships`, `/client/clientservices`
- `derived` — the post-identify-pass derived fields (`tier`, `credits_remaining`, `member_discount_pct`, `credit_redeems_for_token`, `credit_redeems_against_program_ids`)

Then re-run `python3 build.py`.

## Validation site

Deka Lash PA – Green Tree (Mindbody SiteId `5748465`, LocationId `1`).
