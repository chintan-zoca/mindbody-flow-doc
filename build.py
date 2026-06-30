#!/usr/bin/env python3
"""Build the interactive flow doc.

Reads cached Mindbody responses from /tmp/mb-readonly/, slices them to the
catalog rows we want to show, joins to the synthetic personas, and emits a
single self-contained index.html.
"""

import json
import re
from pathlib import Path

ROOT = Path(__file__).parent
CACHE = Path("/tmp/mb-readonly")
OUT = ROOT / "index.html"

# ── 1. Load source data ─────────────────────────────────────────────
def L(name):
    return json.load(open(CACHE / name))

all_session_types = L("sessiontypes.json")["SessionTypes"]
online_session_types = L("st_online_only.json")["SessionTypes"]
all_services = L("sale_services.json")["Services"] + L("sale_services_p2.json")["Services"]
memberships_raw = L("site_memberships.json")["Memberships"]
promocodes_raw = L("site_promocodes.json")["PromoCodes"]
programs_raw = L("programs.json")["Programs"]
staff_raw = L("staff_staff.json")["StaffMembers"]
staff_st_lauren = L("staff_sessiontypes_lauren.json")["StaffSessionTypes"]
staff_st_lisa = L("staff_sessiontypes_lisa.json")["StaffSessionTypes"]
location = L("locations.json")["Locations"][0]
personas = json.loads((ROOT / "personas.json").read_text())

online_ids = {st["Id"] for st in online_session_types}

# ── 2. Slice to representative subset ───────────────────────────────
FEATURED_SESSION_TYPES = [
    44,   # Classic | Full Set            — main worked example
    46,   # TrueXpress® | Full Set        — credit-covered for TrueXpress members
    51,   # Hybrid | Full Set             — credit-covered for Hybrid members
    52,   # MegaVolume | Full Set         — Member discount only, no Intro
    54,   # TrueXpress® | Refill          — credit-covered, 2-per-credit
    55,   # Classic | Refill              — Member-only
    5,    # Brow Lamination               — single price (no Intro/Member tier)
    19,   # Botox/Jeuveau Treatment       — toggle-ON but unpriced (consult)
    93,   # Hydrating Eye Mask Add-On     — universal add-on
    94,   # Nourishing Lip Mask Add-On    — toggle-OFF (filtered out)
    98,   # Colored Lashes Add-On         — eyelash-extensions subcategory
    116,  # MLA Add-On | Full Set         — invisible auto-applied at booking
    117,  # MLA Add-On | Refill           — same
]

featured_st = [st for st in all_session_types if st["Id"] in FEATURED_SESSION_TYPES]

# Find every Sale Service that backs these SessionTypes
def strip_tier(name):
    n = re.sub(r"\s*\((Intro|Member)\)\s*$", "", name).strip()
    return n

featured_st_names = {st["Name"]: st["Id"] for st in featured_st}

featured_services = []
for s in all_services:
    parent_name = strip_tier(s["Name"])
    if parent_name in featured_st_names:
        featured_services.append({
            "Id": s["Id"],
            "Name": s["Name"],
            "ParentSessionTypeId": featured_st_names[parent_name],
            "Price": s.get("Price"),
            "OnlinePrice": s.get("OnlinePrice"),
            "SellOnline": s.get("SellOnline"),
            "RestrictToMembershipIds": s.get("RestrictToMembershipIds"),
            "IntroOfferType": s.get("IntroOfferType"),
            "ProgramId": s.get("ProgramId"),
        })

# Staff capabilities (only the 2 staff we showcase)
LAUREN_ID = 100000004
LISA_ID = 100000006
staff_capabilities = {
    LAUREN_ID: sorted([c["Id"] for c in staff_st_lauren]),
    LISA_ID: sorted([c["Id"] for c in staff_st_lisa]),
}

staff_featured = []
for s in staff_raw:
    if s["Id"] in (LAUREN_ID, LISA_ID):
        raw = s.get("Name") or ""
        cleaned = re.sub(r"\s*\([^)]*Master Lash Artist[^)]*\)\s*$", "", raw).strip()
        staff_featured.append({
            "Id": s["Id"],
            "RawName": raw,
            "DisplayName": cleaned,
        })

# Memberships — keep MembershipId 12 (TrueXpress), 14 (Hybrid) for our worked
# examples; also keep the full set for the 7-membership-ID demo
memberships = [
    {
        "MembershipId": m["MembershipId"],
        "MembershipName": m["MembershipName"],
        "MemberServiceDiscount": m["MemberServiceDiscount"],
        "MemberRetailDiscount": m["MemberRetailDiscount"],
        "IsActive": m["IsActive"],
    }
    for m in memberships_raw
]

# Programs (just the ones our services use)
USED_PROGRAM_IDS = {st["ProgramId"] for st in featured_st if st.get("ProgramId") is not None}
USED_PROGRAM_IDS.update({2, 7, 10, 11, 13, 14})  # plus the major lash families
programs = [
    {
        "Id": p["Id"],
        "RawName": p["Name"],
        "CleanedName": re.sub(r"^\d+\.\s*", "", p["Name"]),
        "DisplayOrder": int((re.match(r"^(\d+)\.\s*", p["Name"]) or [None, "99"])[1]) if re.match(r"^\d+\.\s*", p["Name"]) else 99,
    }
    for p in programs_raw
    if p["Id"] in USED_PROGRAM_IDS
]

# Promo codes — sample 3
promocodes = [
    {
        "PromotionID": p.get("PromotionID"),
        "Code": p.get("Code"),
        "Name": p.get("Name"),
        "Discount": p.get("Discount"),
        "ActivationDate": p.get("ActivationDate"),
        "ExpirationDate": p.get("ExpirationDate"),
        "Active": p.get("Active"),
        "AllowOnline": p.get("AllowOnline"),
        "ApplicableItems": p.get("ApplicableItems"),
    }
    for p in promocodes_raw if p.get("Code") in {"TAKE20", "HAPPY", "summer25", "DMG25"}
]

# MLA add-on Sale Services (the 4 surcharge-bearing rows)
mla_addon_sale_services = {}
for s in all_services:
    if "Master Lash Artist Add-On" in s["Name"]:
        mla_addon_sale_services[s["Id"]] = {
            "Id": s["Id"],
            "Name": s["Name"],
            "Price": s.get("Price"),
            "SellOnline": s.get("SellOnline"),
        }

# Computed: the MLA surcharge map ( name-suffix → surcharge cents )
MLA_SURCHARGE_MAP = {
    "Full Set": {"addonStId": 116, "saleServiceId": "100103", "cents": 2000},
    "Refill": {"addonStId": 117, "saleServiceId": "100104", "cents": 1000},
    "Lash Lift": {"addonStId": 242, "saleServiceId": "100668", "cents": 1000},
    "Brow Lamination": {"addonStId": 243, "saleServiceId": "100669", "cents": 1000},
}

# Member-tier ID set (the 7)
MEMBER_TIER_IDS = sorted({mid for s in all_services
                          for mid in (s.get("RestrictToMembershipIds") or [])
                          if "(Member)" in s["Name"]})

# ── Build the MLA token → parent matrix for the Deka review section ──
import re as _re

def _matches_token(name, token):
    safe = _re.escape(token)
    return bool(_re.search(r"\b" + safe + r"\b", name, _re.I))

MLA_TOKENS_FOR_REVIEW = [
    ("Full Set",         116, 20),
    ("Refill",           117, 10),
    ("Lash Lift",        242, 10),
    ("Brow Lamination",  243, 10),
]

def is_parent_candidate(st):
    """A SessionType is a parent candidate (eligible to receive an MLA surcharge) if:
       - it is NOT itself an MLA twin / add-on
       - it is NOT marked AvailableForAddOn (add-ons aren't parents)
    """
    if "Master Lash Artist" in st["Name"]: return False
    if "| MLA" in st["Name"]: return False
    if st.get("AvailableForAddOn"): return False
    return True

mla_matrix = {}
for token, addon_st_id, surcharge in MLA_TOKENS_FOR_REVIEW:
    matches_on = []
    matches_off = []
    for st in all_session_types:
        if not is_parent_candidate(st): continue
        if not _matches_token(st["Name"], token): continue
        bucket = matches_on if st["Id"] in online_ids else matches_off
        bucket.append({
            "Id": st["Id"],
            "Name": st["Name"],
            "Subcategory": st.get("Subcategory"),
        })
    # Find multi-token cases — parents matching multiple tokens
    mla_matrix[token] = {
        "addonStId": addon_st_id,
        "surcharge": surcharge,
        "matches_online": matches_on,
        "matches_offline": matches_off,
    }

# Multi-token parents (those that match >1 token)
all_parent_st_for_multi = [st for st in all_session_types if is_parent_candidate(st) and st["Id"] in online_ids]
multi_token_parents = []
for st in all_parent_st_for_multi:
    hits = [tok for tok, _, _ in MLA_TOKENS_FOR_REVIEW if _matches_token(st["Name"], tok)]
    if len(hits) > 1:
        multi_token_parents.append({"Id": st["Id"], "Name": st["Name"], "tokens": hits})

# Services that should be eligible but the rule doesn't match — find Mini-Fill
mini_fill_parents = [
    {"Id": st["Id"], "Name": st["Name"], "online": st["Id"] in online_ids}
    for st in all_session_types
    if "Mini-Fill" in st["Name"] and is_parent_candidate(st)
]

# Services with leading/trailing whitespace among Lash Lift family (the "Lash Lift " bug)
whitespace_lash_lift = [
    {"Id": st["Id"], "Name": st["Name"]}
    for st in all_session_types
    if "Lash Lift" in st["Name"] and st["Name"] != st["Name"].strip() and is_parent_candidate(st) and st["Id"] in online_ids
]

# Strip session types
session_types = [
    {
        "Id": st["Id"],
        "Name": st["Name"],
        "ProgramId": st.get("ProgramId"),
        "Category": st.get("Category"),
        "CategoryId": st.get("CategoryId"),
        "Subcategory": st.get("Subcategory"),
        "SubcategoryId": st.get("SubcategoryId"),
        "AvailableForAddOn": st.get("AvailableForAddOn"),
        "DefaultTimeLength": st.get("DefaultTimeLength"),
        "BookableOnline": st["Id"] in online_ids,
    }
    for st in featured_st
]

# Render the Deka-review HTML section server-side (static — same regardless of state).
def render_deka_review_section():
    parts = []
    parts.append('<h2>§ 2 &nbsp; MLA mapping logic &mdash; <span style="font-weight:400;color:var(--text-muted);">for Deka Lash review &amp; sign-off</span></h2>')
    parts.append('<p class="lead">We propose this logic for auto-detecting which staff get a Master Lash Artist surcharge for which services. It reads only data Deka already maintains in Mindbody &mdash; no extra fields, no per-location config, no manual mapping table. Below is exactly what we&rsquo;d apply against the live Green Tree catalog. <strong>Please confirm the matches are correct and flag any edge cases we&rsquo;ve missed.</strong></p>')

    # ── Source signals
    parts.append('<h3>2.1 &nbsp; Source signals we read from Mindbody</h3>')
    parts.append('<p>Only three pieces of data drive this. Nothing else needs to be configured.</p>')
    parts.append('<table><thead><tr><th>Signal</th><th>Where it lives in Mindbody</th><th>What we use it for</th></tr></thead><tbody>')
    parts.append('<tr><td><code>SessionType.Name</code></td><td>Admin &gt; Setup &gt; Appointments &gt; (each service row)</td><td>Both the MLA add-on names (to derive the tokens) and the parent service names (to match against)</td></tr>')
    parts.append('<tr><td><code>SessionType.AvailableForAddOn</code></td><td>Admin &gt; Setup &gt; Appointments (the "Available as add-on" checkbox)</td><td>Identifies which SessionTypes are <em>add-ons</em> (vs parent services). Add-ons aren&rsquo;t eligible to receive MLA surcharges themselves.</td></tr>')
    parts.append('<tr><td>Staff &harr; SessionType assignments</td><td>Admin &gt; Staff &gt; (each staff) &gt; Services tab</td><td>Identifies which staff are MLA-capable. Lauren&rsquo;s assignment to ST 116 means she sells the MLA Full Set upgrade.</td></tr>')
    parts.append('</tbody></table>')

    # ── The 4 MLA add-on SessionTypes today
    parts.append('<h3>2.2 &nbsp; The 4 MLA add-on SessionTypes you have today</h3>')
    parts.append('<p>Auto-discovered at sync time by looking for any SessionType whose name starts with <code>"Master Lash Artist Add-On |"</code>. Today, your catalog has exactly these four:</p>')
    parts.append('<table><thead><tr><th>SessionType ID</th><th>Full name</th><th>Token (substring after the last <code>|</code>)</th><th>Linked Sale Service</th><th>Surcharge</th></tr></thead><tbody>')
    parts.append('<tr><td><code>116</code></td><td>Master Lash Artist Add-On | Full Set</td><td><b>Full Set</b></td><td><code>100103</code></td><td>$20</td></tr>')
    parts.append('<tr><td><code>117</code></td><td>Master Lash Artist Add-On | Refill</td><td><b>Refill</b></td><td><code>100104</code></td><td>$10</td></tr>')
    parts.append('<tr><td><code>242</code></td><td>Master Lash Artist Add-On | Lash Lift</td><td><b>Lash Lift</b></td><td><code>100668</code></td><td>$10</td></tr>')
    parts.append('<tr><td><code>243</code></td><td>Master Lash Artist Add-On | Brow Lamination</td><td><b>Brow Lamination</b></td><td><code>100669</code></td><td>$10</td></tr>')
    parts.append('</tbody></table>')
    parts.append('<div class="note"><b>Deka to confirm:</b> are the surcharge amounts above correct for Green Tree today? If they vary per location, we&rsquo;ll continue reading them from <code>/sale/services</code> at sync &mdash; never hardcoded.</div>')

    # ── The rule
    parts.append('<h3>2.3 &nbsp; The matching rule (pseudocode + plain English)</h3>')
    parts.append('<p>For every (staff, parent service) pair in your catalog, we attach an MLA surcharge if ALL three of these hold:</p>')
    parts.append('<pre style="font-size:12.5px;">'
                 '// 1. The staff is an MLA at all\n'
                 'isMLA(staff) = staff.assignedSessionTypes ∩ { 116, 117, 242, 243 } ≠ ∅\n\n'
                 '// 2. The staff specifically sells the add-on for THIS family\n'
                 '//    (e.g. Lauren must have ST 116 assigned to sell MLA on Full Sets)\n'
                 'staff.assignedSessionTypes.includes(addonStIdForToken)\n\n'
                 '// 3. The parent service name matches the token as a WHOLE WORD\n'
                 'function tokenMatches(parent, token) {\n'
                 '  const safe = token.replace(/[.*+?^${}()|[\\]\\\\]/g, "\\\\$&");\n'
                 '  return new RegExp("\\\\b" + safe + "\\\\b", "i").test(parent.Name);\n'
                 '}</pre>')
    parts.append('<p>In plain English: <em>"This staff member adds $X to this service if (a) they&rsquo;re flagged as an MLA, (b) they personally sell the MLA add-on for this service family, and (c) the parent service&rsquo;s name contains the family token as a whole word."</em></p>')

    parts.append('<h4>Why word-boundary instead of plain substring?</h4>')
    parts.append('<p>Substring match (<code>name.includes(token)</code>) works for everything we see today, but it&rsquo;s fragile. Word-boundary gives us a real guarantee:</p>')
    parts.append('<table><thead><tr><th>Test case</th><th>Substring</th><th>Word-boundary</th><th>Correct?</th></tr></thead><tbody>')
    parts.append('<tr><td><code>"Classic | Mini-Fill"</code> vs token <code>"Refill"</code></td><td>✗ (no match — coincidence)</td><td>✗ (no match — by design)</td><td>Mini-Fill ≠ Refill ✓</td></tr>')
    parts.append('<tr><td><code>"Lash Lift + Tint"</code> vs token <code>"Lash Lift"</code></td><td>✓ match</td><td>✓ match</td><td>Should match ✓</td></tr>')
    parts.append('<tr><td><code>"Brow Lamination with Tint"</code> vs <code>"Brow Lamination"</code></td><td>✓ match</td><td>✓ match</td><td>Should match ✓</td></tr>')
    parts.append('<tr><td>hypothetical future: <code>"Refillable Set"</code> vs <code>"Refill"</code></td><td>✓ <b>wrongly matches</b></td><td>✓ <b>wrongly matches</b> (Refill is still a whole word)</td><td>Both fail &mdash; would need explicit blocklist</td></tr>')
    parts.append('<tr><td>hypothetical future: <code>"Premium Refill+"</code> vs <code>"Refill"</code></td><td>✓ match</td><td>✓ match</td><td>Probably should match</td></tr>')
    parts.append('</tbody></table>')

    # ── Complete matrix
    parts.append('<h3>2.4 &nbsp; Complete matrix &mdash; every parent service in your catalog</h3>')
    parts.append('<p>For each of the 4 tokens, here is every parent SessionType in your live catalog that the rule matches. <b>This is the full audit list &mdash; please scan each table and confirm the matches are correct.</b> "Toggle ON" services are customer-bookable through our widget; "Toggle OFF" services are excluded from the customer flow but flagged here for completeness in case any of them should be made bookable.</p>')

    for token, info, _ in MLA_TOKENS_FOR_REVIEW:
        m = mla_matrix[token]
        parts.append(f'<h4>Token "<span style="color:var(--accent);font-weight:600;">{token}</span>" &nbsp; (+${m["surcharge"]} surcharge, via Sale Service {("100103" if token == "Full Set" else "100104" if token == "Refill" else "100668" if token == "Lash Lift" else "100669")})</h4>')
        parts.append(f'<p style="font-size:13px;color:var(--text-muted);">{len(m["matches_online"])} customer-bookable parents match this token. {len(m["matches_offline"])} non-bookable (toggle OFF) parents also match &mdash; included for audit.</p>')

        parts.append('<table><thead><tr><th>ST Id</th><th>Service name</th><th>Subcategory</th><th>Toggle</th><th>Customer impact</th></tr></thead><tbody>')
        for s in m["matches_online"]:
            parts.append(f'<tr><td><code>{s["Id"]}</code></td><td>{escape_html(s["Name"])}</td><td>{s.get("Subcategory") or "(none)"}</td><td><span class="flag-val t">ON</span></td><td>Lauren / Emily → +${m["surcharge"]} surcharge auto-applied</td></tr>')
        for s in m["matches_offline"]:
            parts.append(f'<tr style="opacity:0.7;"><td><code>{s["Id"]}</code></td><td>{escape_html(s["Name"])}</td><td>{s.get("Subcategory") or "(none)"}</td><td><span class="flag-val f">off</span></td><td>not exposed online &mdash; in-studio only</td></tr>')
        parts.append('</tbody></table>')

    # ── Edge cases
    parts.append('<h3>2.5 &nbsp; Edge cases &mdash; please confirm each</h3>')

    # Edge 1: Multi-token
    parts.append('<h4>Edge case A &mdash; services that match MULTIPLE tokens</h4>')
    if multi_token_parents:
        parts.append('<p>These services contain more than one MLA token. Our current rule would charge the FIRST matching surcharge only. Deka to confirm: is that right, or should multi-family services accumulate both surcharges?</p>')
        parts.append('<table><thead><tr><th>ST Id</th><th>Service name</th><th>Tokens matched</th><th>Naïve sum if we stacked</th><th>Current (first match only)</th></tr></thead><tbody>')
        for st in multi_token_parents:
            sum_surcharges = sum(s for tok, _, s in MLA_TOKENS_FOR_REVIEW if tok in st["tokens"])
            first_surcharge = next(s for tok, _, s in MLA_TOKENS_FOR_REVIEW if tok in st["tokens"])
            parts.append(f'<tr><td><code>{st["Id"]}</code></td><td>{escape_html(st["Name"])}</td><td>{", ".join(st["tokens"])}</td><td>+${sum_surcharges}</td><td>+${first_surcharge}</td></tr>')
        parts.append('</tbody></table>')
    else:
        parts.append('<p>No customer-bookable parent services match multiple tokens today.</p>')

    # Edge 2: Mini-Fill
    parts.append('<h4>Edge case B &mdash; Mini-Fill is unmapped today</h4>')
    parts.append('<p>Your catalog has Sale Service <code>100105</code> <code>"Master Lash Artist Add-On | Mini-Fill"</code> ($10), but there is <b>no matching SessionType</b> (we&rsquo;d expect e.g. <code>"Master Lash Artist Add-On | Mini-Fill"</code> as an add-on SessionType). All 4 Mini-Fill parent services in your catalog are also currently toggle-OFF (not bookable online):</p>')
    parts.append('<table><thead><tr><th>ST Id</th><th>Service name</th><th>Toggle</th></tr></thead><tbody>')
    for s in mini_fill_parents[:8]:
        parts.append(f'<tr><td><code>{s["Id"]}</code></td><td>{escape_html(s["Name"])}</td><td>{"<span class=\"flag-val t\">ON</span>" if s["online"] else "<span class=\"flag-val f\">off</span>"}</td></tr>')
    parts.append('</tbody></table>')
    parts.append('<div class="note note-warn"><b>Deka to confirm one of:</b><br>1. Mini-Fill should not be offered online with MLA &mdash; we should drop the orphan Sale Service 100105, OR<br>2. Mini-Fill should be MLA-eligible &mdash; please create a <code>"Master Lash Artist Add-On | Mini-Fill"</code> SessionType, assign it to Lauren+Emily, and turn the Mini-Fill parent SessionTypes Bookable Online ON. Our rule will pick it up automatically at next sync.</div>')

    # Edge 3: Whitespace bug
    if whitespace_lash_lift:
        parts.append('<h4>Edge case C &mdash; whitespace in service names</h4>')
        parts.append('<p>Some service names have trailing or leading whitespace that we&rsquo;ve identified. Our matching is whitespace-tolerant (we strip names before matching), but Mindbody&rsquo;s own widget and our admin UI will look cleaner if these are fixed at source:</p>')
        parts.append('<ul>')
        for s in whitespace_lash_lift:
            parts.append(f'<li><code>ST {s["Id"]}</code>: <code>"{escape_html(s["Name"])}"</code> (note the trailing space &mdash; should be <code>"{escape_html(s["Name"].strip())}"</code>)</li>')
        parts.append('</ul>')

    # Edge 4: services that don't match (sanity check)
    non_matching = [
        st for st in all_session_types
        if is_parent_candidate(st)
        and st["Id"] in online_ids
        and not any(_matches_token(st["Name"], t) for t, _, _ in MLA_TOKENS_FOR_REVIEW)
    ]
    parts.append('<h4>Edge case D &mdash; services that the rule does NOT match (sanity check)</h4>')
    parts.append(f'<p>{len(non_matching)} customer-bookable services do not match any MLA token, so they would not receive an MLA surcharge. Sample below &mdash; please confirm none of these should be MLA-eligible:</p>')
    parts.append('<details style="margin:8px 0 16px;"><summary style="cursor:pointer;font-weight:500;color:var(--accent);">Show all ' + str(len(non_matching)) + ' non-matching services</summary>')
    parts.append('<table style="margin-top:8px;"><thead><tr><th>ST Id</th><th>Name</th><th>Subcategory</th></tr></thead><tbody>')
    for st in non_matching:
        parts.append(f'<tr><td><code>{st["Id"]}</code></td><td>{escape_html(st["Name"])}</td><td>{st.get("Subcategory") or "(none)"}</td></tr>')
    parts.append('</tbody></table></details>')

    # ── Open questions
    parts.append('<h3>2.6 &nbsp; Open questions for Deka</h3>')
    parts.append('<ol style="line-height:1.8;">')
    parts.append('<li>Are the 4 MLA tokens and surcharges in §&nbsp;2.2 correct for Green Tree today? Do other locations (Wexford, Hampton) use the same set?</li>')
    parts.append('<li>For the multi-token edge case (§&nbsp;2.5 A) &mdash; should "Lash Lift + Brow Lamination" charge $10 (single Lash Lift surcharge), $10 (single Brow Lam surcharge), or $20 (both stacked)? If both, in what order?</li>')
    parts.append('<li>Mini-Fill (§&nbsp;2.5 B) &mdash; intentional gap or oversight?</li>')
    parts.append('<li>Whitespace fixes (§&nbsp;2.5 C) &mdash; will Deka fix the source names, or should our sync continue to auto-strip?</li>')
    parts.append('<li>For the 41 non-matching services (§&nbsp;2.5 D) &mdash; please review the dropdown to confirm none of them should be MLA-eligible.</li>')
    parts.append('<li>If Deka launches a new lash family with its own MLA upgrade (e.g. "Volume Lift"), what is the operational workflow? See §&nbsp;2.7.</li>')
    parts.append('<li>Are there any staff who are MLA for ONE family but not others (e.g. MLA for refills only)? Today Lauren &amp; Emily have all 4 assigned, Lisa &amp; Kiana have none &mdash; binary. Our rule supports partial assignments, but confirms this isn&rsquo;t needed today.</li>')
    parts.append('</ol>')

    # ── Adding a new family
    parts.append('<h3>2.7 &nbsp; Adding a new MLA family in the future</h3>')
    parts.append('<p>The rule is purely data-driven. If Deka adds a new lash family with its own MLA upgrade (e.g. "Volume Lift"), here is the workflow on Deka&rsquo;s side &mdash; <b>no code change needed on ours</b>:</p>')
    parts.append('<ol>')
    parts.append('<li>In Mindbody admin, create a new add-on SessionType named exactly <code>"Master Lash Artist Add-On | Volume Lift"</code> (the suffix after the last <code>|</code> becomes the new token).</li>')
    parts.append('<li>Create the matching Sale Service with the surcharge amount.</li>')
    parts.append('<li>Assign the new SessionType to your MLA staff (Lauren, Emily, &hellip;).</li>')
    parts.append('<li>Ensure every parent service in the "Volume Lift" family contains the words "Volume Lift" in its name (e.g. <code>"Volume Lift | Full Refresh"</code>).</li>')
    parts.append('</ol>')
    parts.append('<p>Our next sync (nightly or on-demand) auto-discovers the new token from step 1, and the matching rule applies it to every parent in step 4. Zero config on our side.</p>')

    # ── Safety net
    parts.append('<h3>2.8 &nbsp; Defense-in-depth &mdash; the safety net</h3>')
    parts.append('<p>If our string match is wrong &mdash; say we wrongly match "Refresher Set" to the "Refill" token &mdash; the booking system still won&rsquo;t actually sell an incorrect upgrade because:</p>')
    parts.append('<ol>')
    parts.append('<li>The staff capability check (rule #2 in §&nbsp;2.3) requires the staff to actually be assigned the MLA add-on SessionType. Mindbody is authoritative.</li>')
    parts.append('<li>At in-studio checkout, the front desk reviews the booking note and would catch any misapplied surcharge.</li>')
    parts.append('<li>In dev/staging, <code>assertMindbodyWriteAllowed()</code> blocks all writes. We can validate this section&rsquo;s rule end-to-end without touching production data.</li>')
    parts.append('</ol>')
    parts.append('<p>That said, the string match is the user-facing layer &mdash; if it&rsquo;s wrong, customers see wrong prices in the widget. So getting Deka&rsquo;s sign-off on the matrix in §&nbsp;2.4 matters.</p>')

    return "\n".join(parts)

def escape_html(s):
    if s is None: return ""
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")

DEKA_REVIEW_HTML = render_deka_review_section()

CATALOG = {
    "location": {
        "Id": location["Id"],
        "Name": location["Name"],
        "Tax1": location.get("Tax1"),
    },
    "sessionTypes": session_types,
    "saleServices": featured_services,
    "memberships": memberships,
    "memberTierIds": MEMBER_TIER_IDS,
    "promoCodes": promocodes,
    "programs": programs,
    "staff": staff_featured,
    "staffCapabilities": {str(k): v for k, v in staff_capabilities.items()},
    "mlaAddonSaleServices": mla_addon_sale_services,
    "mlaSurchargeMap": MLA_SURCHARGE_MAP,
    "onlineBookableIds": sorted(online_ids),
    "_meta": {
        "siteId": 5748465,
        "totalSessionTypes": len(all_session_types),
        "onlineBookableCount": len(online_ids),
        "totalSaleServices": len(all_services),
        "fetchedAt": "2026-06-30",
    },
}

# ── 3. Render HTML ──────────────────────────────────────────────────
HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Mindbody Booking Flow — Interactive Walkthrough</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>
:root {
  --bg: #fafaf7;
  --surface: #ffffff;
  --surface-alt: #f6f4ee;
  --text: #1a1a1a;
  --text-muted: #6b6b6b;
  --text-subtle: #9a9a9a;
  --accent: #0f766e;
  --accent-hover: #0d5d56;
  --accent-soft: #f0fdfa;
  --accent-border: #99f6e4;
  --warn: #b45309;
  --warn-soft: #fef3c7;
  --no: #b91c1c;
  --no-soft: #fee2e2;
  --ok: #15803d;
  --ok-soft: #dcfce7;
  --code-bg: #f1efe9;
  --code-block-bg: #1a1a1a;
  --border: #e7e4dc;
  --border-soft: #f0ede5;
  --shadow: 0 1px 2px rgba(0,0,0,0.04);
  --shadow-lift: 0 4px 12px rgba(0,0,0,0.06);
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; scroll-padding-top: 140px; }
body {
  margin: 0;
  font-family: 'Inter', -apple-system, BlinkMacSystemFont, system-ui, sans-serif;
  font-size: 15px;
  line-height: 1.6;
  color: var(--text);
  background: var(--bg);
  -webkit-font-smoothing: antialiased;
}

/* ── Header ───────────────────────────────────────────────────── */
header.site {
  position: sticky; top: 0; z-index: 100;
  background: rgba(250, 250, 247, 0.92);
  backdrop-filter: saturate(180%) blur(10px);
  border-bottom: 1px solid var(--border-soft);
}
.header-inner {
  max-width: 1400px; margin: 0 auto;
  padding: 12px 28px;
  display: flex; align-items: center; justify-content: space-between; gap: 24px;
}
.brand { display: flex; align-items: center; gap: 10px; font-weight: 600; font-size: 14px; }
.brand-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--accent); box-shadow: 0 0 0 4px var(--accent-soft); }
.brand-meta { color: var(--text-muted); font-weight: 400; font-size: 12px; margin-left: 8px; }

/* ── State Panel ──────────────────────────────────────────────── */
.state-panel {
  position: sticky; top: 47px; z-index: 90;
  background: var(--surface);
  border-bottom: 1px solid var(--border);
  box-shadow: var(--shadow);
}
.state-panel-inner {
  max-width: 1400px; margin: 0 auto;
  padding: 12px 28px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.state-row {
  display: grid;
  grid-template-columns: auto 1fr auto 1fr auto 1fr;
  gap: 10px 18px;
  align-items: center;
}
.state-row.row-2 {
  grid-template-columns: auto minmax(0, 1fr) auto 260px;
}
.state-panel label { font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.06em; color: var(--text-subtle); }
.state-panel select {
  appearance: none;
  background: var(--surface-alt);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 6px 28px 6px 10px;
  font-family: inherit;
  font-size: 13.5px;
  font-weight: 500;
  color: var(--text);
  cursor: pointer;
  background-image: url("data:image/svg+xml;charset=utf-8,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6' viewBox='0 0 10 6'%3E%3Cpath fill='%236b6b6b' d='M5 6L0 0h10z'/%3E%3C/svg%3E");
  background-repeat: no-repeat;
  background-position: right 10px center;
}
.state-panel select:focus { outline: 2px solid var(--accent); outline-offset: 1px; }
.addon-toggles { display: flex; gap: 8px; flex-wrap: wrap; }
.addon-toggle {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 5px 10px;
  border: 1px solid var(--border);
  border-radius: 999px;
  background: var(--surface-alt);
  font-size: 12.5px;
  cursor: pointer;
  user-select: none;
  transition: all 0.12s;
  white-space: nowrap;
}
.addon-toggle.on { background: var(--accent-soft); border-color: var(--accent-border); color: var(--accent-hover); }
.addon-toggle.disabled { opacity: 0.4; cursor: not-allowed; }

/* ── Layout ───────────────────────────────────────────────────── */
.container { max-width: 1400px; margin: 0 auto; padding: 36px 28px 96px; }

main h1 {
  font-size: 32px; font-weight: 700; line-height: 1.2; margin: 0 0 6px;
  letter-spacing: -0.02em;
}
main h2 {
  font-size: 22px; font-weight: 600; margin: 56px 0 8px;
  letter-spacing: -0.01em;
  padding-top: 24px; border-top: 1px solid var(--border-soft);
}
main h2:first-of-type { border-top: none; padding-top: 0; margin-top: 16px; }
main h3 {
  font-size: 17px; font-weight: 600; margin: 32px 0 12px;
}
main h4 {
  font-size: 13px; font-weight: 600; text-transform: uppercase;
  letter-spacing: 0.05em; color: var(--text-muted);
  margin: 18px 0 8px;
}
.lead { color: var(--text-muted); font-size: 16px; max-width: 760px; }

/* ── Sync Flow Cards (Section 1) ──────────────────────────────── */
.sync-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(420px, 1fr));
  gap: 18px;
  margin: 24px 0 12px;
}
.sync-card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 18px 20px;
  box-shadow: var(--shadow);
}
.sync-card h3 { margin: 0 0 6px; font-size: 15.5px; }
.sync-card .sync-summary { font-size: 13.5px; color: var(--text-muted); margin: 4px 0 14px; }
.sync-card .sync-apis {
  background: var(--code-block-bg);
  color: #e4e4e7;
  padding: 10px 14px;
  border-radius: 6px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 12px;
  line-height: 1.55;
  margin: 12px 0;
  overflow-x: auto;
}
.sync-card .sync-example {
  background: var(--surface-alt);
  border-left: 3px solid var(--accent);
  padding: 10px 12px;
  border-radius: 4px;
  font-size: 13px;
  margin: 12px 0;
}
.sync-card .sync-example strong { color: var(--accent-hover); }
.sync-card .sync-validate {
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px dashed var(--border);
  font-size: 12px;
  color: var(--text-muted);
}
.sync-card .sync-validate code { font-size: 11.5px; }

/* ── Booking Flow Steps (Section 2) ───────────────────────────── */
.step {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 22px 24px;
  margin: 18px 0;
  box-shadow: var(--shadow);
}
.step-header {
  display: flex; align-items: center; gap: 12px;
  margin-bottom: 14px;
}
.step-num {
  width: 28px; height: 28px;
  background: var(--accent); color: white;
  border-radius: 50%;
  display: inline-flex; align-items: center; justify-content: center;
  font-size: 13px; font-weight: 600;
}
.step-title { font-size: 17px; font-weight: 600; margin: 0; }
.step-subtitle { color: var(--text-muted); font-size: 13.5px; margin-top: 2px; }

.step-body {
  display: grid;
  grid-template-columns: 1.6fr 1fr 1fr;
  gap: 18px;
}
.panel {
  background: var(--surface-alt);
  border-radius: 8px;
  padding: 14px 16px;
  font-size: 13px;
}
.panel h4 {
  margin: 0 0 10px;
  font-size: 11px; font-weight: 600;
  text-transform: uppercase; letter-spacing: 0.06em;
  color: var(--text-subtle);
}
.panel.ui-mock { background: white; border: 1px solid var(--border); }
.panel.flags { background: #fffbe6; border: 1px solid #fde68a; }

/* ── Mock UI Components ──────────────────────────────────────── */
.lead-form { display: grid; gap: 8px; }
.lead-form input {
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 8px 10px;
  font-family: inherit;
  font-size: 13px;
  background: var(--surface-alt);
}
.lead-form .form-row { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.consent { display: flex; align-items: center; gap: 6px; font-size: 12.5px; color: var(--text-muted); }
.tier-badge {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 6px 12px;
  border-radius: 999px;
  font-size: 12.5px; font-weight: 600;
  margin: 10px 0 4px;
}
.tier-badge.new      { background: var(--accent-soft); color: var(--accent-hover); border: 1px solid var(--accent-border); }
.tier-badge.returning{ background: #e0e7ff; color: #3730a3; border: 1px solid #c7d2fe; }
.tier-badge.member   { background: #fef3c7; color: #92400e; border: 1px solid #fcd34d; }
.tier-badge.member.depleted { background: #fef3c7; color: #92400e; border: 1px solid #fcd34d; opacity: 0.7; }
.credit-pill {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 4px 10px;
  border-radius: 999px;
  background: var(--ok-soft);
  color: var(--ok);
  font-size: 11.5px; font-weight: 600;
  margin-left: 6px;
}
.credit-pill.zero { background: var(--no-soft); color: var(--no); }

.service-cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 10px; }
.service-card {
  background: white;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 10px 12px;
  cursor: pointer;
  transition: all 0.12s;
  position: relative;
}
.service-card.selected { border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft); }
.service-card:hover { border-color: var(--accent); }
.service-card .name { font-weight: 600; font-size: 13.5px; margin-bottom: 4px; }
.service-card .duration { color: var(--text-subtle); font-size: 11.5px; margin-bottom: 6px; }
.service-card .price { font-weight: 600; font-size: 14px; }
.service-card .price-strike { color: var(--text-subtle); text-decoration: line-through; font-weight: 400; font-size: 12px; margin-right: 6px; }
.service-card .price-label { font-size: 11px; font-weight: 600; padding: 2px 6px; border-radius: 4px; margin-left: 4px; }
.label-intro { background: var(--accent-soft); color: var(--accent); }
.label-member { background: #fef3c7; color: #92400e; }
.label-credit { display: block; margin-top: 4px; background: var(--ok-soft); color: var(--ok); padding: 3px 8px; border-radius: 4px; font-size: 11px; font-weight: 600; text-align: center; }
.label-credit-empty { display: block; margin-top: 4px; background: var(--no-soft); color: var(--no); padding: 3px 8px; border-radius: 4px; font-size: 11px; font-weight: 500; text-align: center; }
.label-promo { display: inline-block; margin-left: 6px; background: #ddd6fe; color: #5b21b6; padding: 2px 8px; border-radius: 4px; font-size: 11px; font-weight: 600; }
.label-consult { background: var(--warn-soft); color: var(--warn); padding: 4px 8px; border-radius: 4px; font-size: 11px; font-weight: 500; }
.service-card.consult .price-strike { display: none; }

.addon-list { display: grid; gap: 8px; }
.addon-row {
  background: white;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 9px 12px;
  display: flex; align-items: center; gap: 10px;
  font-size: 13px;
}
.addon-row .check {
  width: 16px; height: 16px;
  border: 1.5px solid var(--border);
  border-radius: 4px;
  display: inline-flex; align-items: center; justify-content: center;
  font-size: 10px; color: white;
}
.addon-row.selected .check { background: var(--accent); border-color: var(--accent); }
.addon-row.selected .check::after { content: "✓"; }
.addon-row .addon-name { flex: 1; }
.addon-row .addon-price { font-weight: 600; }
.addon-empty { color: var(--text-subtle); font-style: italic; padding: 12px; text-align: center; }

.staff-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.staff-card {
  background: white;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 12px;
  cursor: pointer;
  transition: all 0.12s;
}
.staff-card.selected { border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-soft); }
.staff-card .staff-name { font-weight: 600; font-size: 14px; }
.staff-card .staff-tag {
  display: inline-block; margin-top: 4px;
  padding: 2px 8px;
  background: #fef3c7; color: #92400e;
  border-radius: 4px; font-size: 11px; font-weight: 500;
}
.staff-card .staff-total { font-weight: 600; font-size: 14px; margin-top: 10px; }
.staff-card .line-row { display: flex; justify-content: space-between; font-size: 12px; color: var(--text-muted); margin: 2px 0; }
.staff-card .line-row.upgrade { color: var(--accent-hover); font-weight: 500; }

.checkout {
  background: white;
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 14px;
}
.checkout-card-input {
  display: flex; gap: 8px;
  padding: 8px 10px;
  background: var(--surface-alt);
  border-radius: 6px;
  margin-bottom: 12px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 12px;
  color: var(--text-subtle);
}
.checkout-line { display: flex; justify-content: space-between; padding: 4px 0; font-size: 13px; }
.checkout-line.discount { color: var(--ok); }
.checkout-line.upgrade { color: var(--accent-hover); }
.checkout-line.subtle { color: var(--text-muted); font-size: 12px; }
.checkout-divider { border-top: 1px dashed var(--border); margin: 8px 0; }
.checkout-total { display: flex; justify-content: space-between; font-weight: 700; font-size: 16px; padding-top: 8px; border-top: 1px solid var(--border); margin-top: 4px; }

/* ── Mindbody trace boxes ────────────────────────────────────── */
.trace-block {
  font-family: 'JetBrains Mono', monospace;
  font-size: 11.5px;
  margin: 6px 0;
}
.trace-method {
  display: inline-block;
  background: var(--accent);
  color: white;
  padding: 1px 5px;
  border-radius: 3px;
  font-size: 10px;
  margin-right: 4px;
  font-weight: 600;
}
.trace-endpoint { color: var(--accent-hover); font-weight: 500; }
.trace-fields {
  margin: 4px 0 8px 8px;
  color: var(--text-muted);
  font-size: 11px;
}
.trace-fields div { line-height: 1.5; }
.trace-fields b { color: var(--text); font-weight: 500; }
.raw-response {
  background: var(--code-block-bg);
  color: #e4e4e7;
  padding: 10px 12px;
  border-radius: 6px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 11px;
  line-height: 1.5;
  max-height: 240px;
  overflow: auto;
  margin: 6px 0 8px;
}
.raw-response::-webkit-scrollbar { width: 6px; height: 6px; }
.raw-response::-webkit-scrollbar-thumb { background: #3a3a3a; border-radius: 3px; }

/* ── Flag rows ───────────────────────────────────────────────── */
.flag-row {
  display: flex; align-items: center; gap: 8px;
  padding: 5px 0;
  font-size: 12.5px;
  border-bottom: 1px dashed var(--border-soft);
}
.flag-row:last-child { border-bottom: none; }
.flag-key { font-family: 'JetBrains Mono', monospace; font-size: 11.5px; color: var(--text-muted); flex: 1; }
.flag-val { font-weight: 600; font-family: 'JetBrains Mono', monospace; font-size: 11.5px; }
.flag-val.t { color: var(--ok); }
.flag-val.f { color: var(--text-subtle); }

.note { font-size: 12.5px; color: var(--text-muted); margin: 8px 0; padding: 8px 12px; background: var(--surface-alt); border-radius: 6px; border-left: 3px solid var(--text-subtle); }
.note-warn { border-left-color: var(--warn); background: var(--warn-soft); color: var(--warn); }

/* ── Appendix ────────────────────────────────────────────────── */
table { width: 100%; border-collapse: collapse; font-size: 13.5px; margin: 12px 0; }
table th { text-align: left; font-weight: 600; font-size: 11px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--text-muted); background: var(--surface-alt); padding: 8px 12px; border-bottom: 1px solid var(--border); }
table td { padding: 8px 12px; border-bottom: 1px solid var(--border-soft); vertical-align: top; }
td code { background: var(--code-bg); padding: 1px 6px; border-radius: 3px; font-size: 11.5px; }

code {
  font-family: 'JetBrains Mono', monospace;
  background: var(--code-bg);
  padding: 1px 5px;
  border-radius: 3px;
  font-size: 0.88em;
}
pre {
  background: var(--code-block-bg);
  color: #e4e4e7;
  padding: 14px 16px;
  border-radius: 8px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 12.5px;
  line-height: 1.55;
  overflow-x: auto;
  margin: 12px 0;
}

/* ── Responsive ──────────────────────────────────────────────── */
@media (max-width: 1100px) {
  .state-row, .state-row.row-2 { grid-template-columns: auto 1fr; }
  .step-body { grid-template-columns: 1fr; }
}
@media (max-width: 700px) {
  .container { padding: 24px 16px 64px; }
  .header-inner, .state-panel-inner { padding-left: 16px; padding-right: 16px; }
  .brand-meta { display: none; }
  main h1 { font-size: 24px; }
}
</style>
</head>
<body>
<header class="site">
  <div class="header-inner">
    <div class="brand">
      <span class="brand-dot"></span>
      Mindbody Booking Flow
      <span class="brand-meta">· Interactive walkthrough · Validation: Deka Lash Green Tree</span>
    </div>
  </div>
</header>

<div class="state-panel">
  <div class="state-panel-inner">
    <div class="state-row">
      <label>Customer</label>
      <select id="sel-persona"></select>

      <label>Service</label>
      <select id="sel-service"></select>

      <label>Staff</label>
      <select id="sel-staff"></select>
    </div>
    <div class="state-row row-2">
      <label>Add-ons</label>
      <div id="addon-toggles" class="addon-toggles"></div>

      <label>Promo</label>
      <select id="sel-promo"></select>
    </div>
  </div>
</div>

<div class="container">

<h1>From sync to checkout — every UI element, the Mindbody data that feeds it, and what flips when state changes</h1>
<p class="lead">Pick a customer persona, service, and staff from the panel above. Every component below redraws to show what that customer sees and which Mindbody fields fed each pixel. Toggle add-ons to see how the cart composes. All catalog values are pulled from the live Deka Lash PA – Green Tree site; customer identities are synthetic.</p>

<!-- ═══════════════════════════════════════════════════════════════ -->
<h2>§ 1 &nbsp; Sync flow — what we pre-compute</h2>
<p class="lead">Four reference cards. Sync runs once per location at onboarding, and refreshes nightly. Booking-time read paths build on what's already in our DB.</p>

<div class="sync-grid">

  <div class="sync-card">
    <h3>1 &nbsp; Service × Staff capability mapping</h3>
    <p class="sync-summary">Resolves "which services can this staff perform, and which of those are bookable online for customers"</p>
    <div class="sync-apis">
GET /site/sessiontypes
GET /site/sessiontypes?OnlineOnly=true   ← set diff = the toggle state
GET /staff/staff
GET /staff/sessiontypes?StaffId=&lt;id&gt;   ← per staff (N calls)
    </div>
    <div class="sync-example">
      <strong>Worked example:</strong> Lauren (StaffId 100000004) returns 66 assigned SessionType Ids. We intersect against the 61 toggle-ON IDs to get her customer-bookable services. Result: she can be picked for ~38 services in the consumer widget; the rest are internal/back-office.
    </div>
    <div class="sync-validate">
      Validate: <code>curl -G "$BASE/staff/sessiontypes" -d "StaffId=100000004" -H "Api-Key:..." -H "SiteId:..."</code> and count <code>StaffSessionTypes</code>.
    </div>
  </div>

  <div class="sync-card">
    <h3>2 &nbsp; Service × Pricing tier mapping</h3>
    <p class="sync-summary">Each SessionType has 1–3 Sale Service rows: Standard, optional (Intro), optional (Member). Joined by name match after stripping the tier suffix.</p>
    <div class="sync-apis">
GET /sale/services?limit=200            (page 1: 200)
GET /sale/services?limit=200&offset=200 (page 2: 52, total 252)

Match rule:
  saleService.Name = sessionType.Name + optional " (Intro)" or " (Member)"
    </div>
    <div class="sync-example">
      <strong>Worked example:</strong> <code>TrueXpress® | Full Set</code> (ST 46) maps to <code>$160</code> Standard, <code>$109.99</code> Intro (IntroOfferType=NewClients), <code>$115</code> Member (RestrictToMembershipIds = [10,11,12,13,14,15,40]).
    </div>
    <div class="sync-validate">
      Validate: <code>jq '.Services[] | select(.Name | startswith("TrueXpress® | Full Set"))'</code> against the response.
    </div>
  </div>

  <div class="sync-card">
    <h3>3 &nbsp; MLA Add-On × Staff mapping</h3>
    <p class="sync-summary">Identifies Master Lash Artists and computes per-(staff, parent service) surcharges. Derived from naming convention + staff assignments — no Mindbody field calls this out directly.</p>
    <div class="sync-apis">
Sourced from #1 (no extra calls)

Detection:  isMLA(staff) = staff.assignedSessionTypeIds ∩ {116, 117, 242, 243} ≠ ∅
Tokens:     auto-derived — substring after last "|" of any add-on SessionType
            whose name starts with "Master Lash Artist Add-On |"
              ST 116 → token "Full Set"        → Sale Svc 100103 ($20)
              ST 117 → token "Refill"          → Sale Svc 100104 ($10)
              ST 242 → token "Lash Lift"       → Sale Svc 100668 ($10)
              ST 243 → token "Brow Lamination" → Sale Svc 100669 ($10)
    </div>
    <div class="sync-example">
      <strong>String-match logic for the parent matching:</strong> see <a href="#-2-mla-mapping-logic-for-deka-lash-review-sign-off" style="color:var(--accent);font-weight:600;">§ 2 — MLA mapping logic (Deka review)</a> for the complete rule, the full token-by-token matrix against the live catalog, edge cases, and open questions awaiting Deka's confirmation. That section is designed to be shared with Deka for sign-off.
    </div>
    <div class="sync-validate">
      Validate: <code>SELECT addon_override FROM staff_services WHERE staff_id=lauren_id;</code> should be non-null for any SessionType whose name matches one of the 4 MLA tokens.
    </div>
  </div>

  <div class="sync-card">
    <h3>4 &nbsp; Service × Add-on visibility mapping</h3>
    <p class="sync-summary">For each parent service, which add-ons should the upsell step show? Derived rule, matches Mindbody widget behavior exactly.</p>
    <div class="sync-apis">
Sourced from #1 (no extra calls)

For each parent service, an add-on shows iff ALL hold:
  AvailableForAddOn == true
  bookable_online   == true                       (toggle-ON)
  ∀ staff who can perform parent at location:
        staff also has add-on assigned
  addon.SubcategoryId == parent.SubcategoryId
        OR addon.Category in ("Other", null)
    </div>
    <div class="sync-example">
      <strong>Worked example:</strong> For Classic Full Set (Subcategory "Eyelash extensions"), 8 toggle-ON add-ons exist globally. Subcategory + ∀-staff filter leaves 2: Hydrating Eye Mask (Category=Other, all staff) and Colored Lashes (Subcategory match, all staff). The widget shows exactly these 2.
    </div>
    <div class="sync-validate">
      Validate: open Mindbody consumer widget, navigate to add-on step for any service, confirm displayed set equals our derived set.
    </div>
  </div>

</div>

<!-- ═══════════════════════════════════════════════════════════════ -->
__DEKA_REVIEW_SECTION__

<!-- ═══════════════════════════════════════════════════════════════ -->
<h2>§ 3 &nbsp; Booking flow — what the customer sees</h2>
<p class="lead">Each step has 3 panels: the UI mock (left, reflects current state panel selections), the Mindbody data trace (middle, exact endpoints + fields that fed each part of the UI), and the active flags (right, the booleans driving conditional rendering). Change the state panel and watch all three redraw.</p>

<div id="steps"></div>

<!-- ═══════════════════════════════════════════════════════════════ -->
<h2>§ 4 &nbsp; Appendix</h2>

<h3>Catalog snapshot — services shown in this doc</h3>
<table id="appendix-services"></table>

<h3>The 7-membership-tier set</h3>
<p>Every <code>(Member)</code>-tagged Sale Service uses an identical <code>RestrictToMembershipIds</code> array:</p>
<pre id="appendix-member-ids"></pre>
<p>Therefore: "is this customer in the member tier?" is a single set-membership check against their active membership IDs.</p>

<h3>Endpoint quick reference</h3>
<table>
  <thead><tr><th>Endpoint</th><th>Used in</th></tr></thead>
  <tbody>
    <tr><td><code>POST /usertoken/issue</code></td><td>Auth — mint bearer JWT (expires ~24h)</td></tr>
    <tr><td><code>GET /site/sessiontypes</code></td><td>Sync #1 / #2 / #3 / #4 — catalog</td></tr>
    <tr><td><code>GET /site/sessiontypes?OnlineOnly=true</code></td><td>Sync #1 — bookable_online derivation</td></tr>
    <tr><td><code>GET /sale/services</code></td><td>Sync #2 — pricing tiers</td></tr>
    <tr><td><code>GET /site/memberships</code></td><td>Sync — discount % per tier</td></tr>
    <tr><td><code>GET /site/promocodes</code></td><td>Sync — promo whitelist</td></tr>
    <tr><td><code>GET /staff/staff</code></td><td>Sync — staff roster</td></tr>
    <tr><td><code>GET /staff/sessiontypes?StaffId=&lt;id&gt;</code></td><td>Sync — per-staff capabilities (N calls)</td></tr>
    <tr><td><code>GET /client/clients?SearchText=&lt;email&gt;</code></td><td>Booking Step 1 — identify</td></tr>
    <tr><td><code>GET /client/activeclientmemberships?ClientId=</code></td><td>Booking Step 1 — tier resolution</td></tr>
    <tr><td><code>GET /client/clientservices?ClientId=</code></td><td>Booking Step 1 — credit balance</td></tr>
    <tr><td><code>GET /appointment/bookableitems</code></td><td>Booking (between Step 4 and 5) — availability</td></tr>
    <tr><td><code>POST /sale/checkoutshoppingcart</code> Test:true</td><td>Booking Step 5 — promo validation only</td></tr>
    <tr><td><code>POST /appointment/addappointment</code></td><td>Booking Step 5 — write (dev-guarded)</td></tr>
  </tbody>
</table>

</div>

<script>
const CATALOG = __CATALOG__;
const PERSONAS = __PERSONAS__;

// ── State ──────────────────────────────────────────────────────
const state = {
  persona: 'maya',
  service: 44,
  staff: 100000006,
  addons: new Set(),
  promoCode: '',
};

// ── Helpers ────────────────────────────────────────────────────
const dollars = c => (c == null ? '—' : '$' + (c / 100).toFixed(2).replace(/\.00$/, ''));
const priceDollars = p => (p == null ? '—' : '$' + (p % 1 === 0 ? p.toFixed(0) : p.toFixed(2)));

function st(id) { return CATALOG.sessionTypes.find(x => x.Id === id); }
function staff(id) { return CATALOG.staff.find(x => x.Id === id); }
function getCapabilities(staffId) { return CATALOG.staffCapabilities[String(staffId)] || []; }

function persona() { return PERSONAS[state.persona]; }

function canStaffDoService(staffId, serviceId) {
  return getCapabilities(staffId).includes(serviceId);
}

// Resolve Sale Service for (parent SessionType, tier).
// Returns the matching row, or null if no Member/Intro row exists for this tier.
function resolveSaleService(sessionTypeId, tier) {
  const candidates = CATALOG.saleServices.filter(s =>
    s.ParentSessionTypeId === sessionTypeId
    && !s.Name.includes('Master Lash Artist')  // base parent only; MLA is layered separately
  );
  if (candidates.length === 0) return null;
  if (tier === 'member') {
    const m = candidates.find(s => s.Name.includes('(Member)'));
    if (m) return { row: m, tierLabel: 'Member' };
  }
  if (tier === 'new') {
    const i = candidates.find(s => s.Name.includes('(Intro)'));
    if (i) return { row: i, tierLabel: 'Intro' };
  }
  const std = candidates.find(s => !s.Name.includes('(Intro)') && !s.Name.includes('(Member)'));
  return std ? { row: std, tierLabel: 'Standard' } : null;
}

function standardPrice(sessionTypeId) {
  const std = CATALOG.saleServices.find(s =>
    s.ParentSessionTypeId === sessionTypeId
    && !s.Name.includes('(Intro)')
    && !s.Name.includes('(Member)')
    && !s.Name.includes('Master Lash Artist')
  );
  return std ? std.Price : null;
}

// MLA surcharge for (service, staff). Returns null if not applicable.
function mlaSurcharge(serviceId, staffId) {
  if (!isMLA(staffId)) return null;
  const service = st(serviceId);
  if (!service) return null;
  for (const [token, info] of Object.entries(CATALOG.mlaSurchargeMap)) {
    if (service.Name.includes(token) && getCapabilities(staffId).includes(info.addonStId)) {
      return { token, cents: info.cents, saleServiceId: info.saleServiceId };
    }
  }
  return null;
}

function isMLA(staffId) {
  const caps = getCapabilities(staffId);
  return [116, 117, 242, 243].some(id => caps.includes(id));
}

// Credit cost (in credits) to redeem a service for this persona — or null if not credit-eligible.
function creditCostForService(serviceId, p) {
  if (!p.derived.credit_cost_map) return null;
  if (!p.derived.credit_redeems_for_token) return null;
  const service = st(serviceId);
  if (!service) return null;
  if (!service.Name.includes(p.derived.credit_redeems_for_token)) return null;
  if (!p.derived.credit_redeems_against_program_ids.includes(service.ProgramId)) return null;
  // Match the right cost from the credit_cost_map (word-boundary substring)
  for (const [token, cost] of Object.entries(p.derived.credit_cost_map)) {
    const re = new RegExp("\\b" + token.replace(/[.*+?^${}()|[\\]\\\\]/g, "\\$&") + "\\b", "i");
    if (re.test(service.Name)) return cost;
  }
  return null;
}

// Does this service qualify for the persona's credit redemption AND does the persona have enough credits?
function creditCoversService(serviceId, p) {
  const cost = creditCostForService(serviceId, p);
  if (cost == null) return false;
  return p.derived.credits_remaining >= cost;
}

// Promo validation against synced catalog (matches what we'd do in production — no Mindbody call).
function validatePromo(code) {
  if (!code) return { ok: false, status: 'empty' };
  const promo = (CATALOG.promoCodes || []).find(p => p.Code === code);
  if (!promo) return { ok: false, status: 'unknown', reason: 'Promo code does not exist in synced catalog' };
  if (!promo.Active) return { ok: false, status: 'inactive', reason: 'Promo is inactive', promo };
  if (!promo.AllowOnline) return { ok: false, status: 'in_store_only', reason: 'Promo is in-store / phone only (AllowOnline=false)', promo };
  const now = new Date();
  const exp = promo.ExpirationDate ? new Date(promo.ExpirationDate) : null;
  if (exp && exp < now) return { ok: false, status: 'expired', reason: 'Promo expired ' + promo.ExpirationDate, promo };
  return { ok: true, status: 'valid', promo };
}

// Add-ons that should appear for the current service (4-clause rule).
// For demo: limit to add-on SessionTypes in our featured catalog.
function visibleAddonsFor(serviceId) {
  const parent = st(serviceId);
  if (!parent) return [];
  // Get parent's eligible staff (those with this SessionType assigned, among our 2)
  const eligibleStaff = CATALOG.staff.filter(s => canStaffDoService(s.Id, serviceId));
  if (eligibleStaff.length === 0) return [];

  return CATALOG.sessionTypes.filter(addon => {
    if (!addon.AvailableForAddOn) return false;
    if (!addon.BookableOnline) return false;
    // Hide MLA add-ons (auto-applied)
    if (addon.Name.startsWith('Master Lash Artist Add-On')) return false;
    // ∀-staff check
    if (!eligibleStaff.every(s => canStaffDoService(s.Id, addon.Id))) return false;
    // Subcategory match OR Other
    const subMatch = addon.SubcategoryId === parent.SubcategoryId;
    const isOther = addon.Category === 'Other' || addon.Category == null;
    return subMatch || isOther;
  });
}

function addonPrice(addonStId) {
  // Find the matching Sale Service for the add-on by name match
  const addon = st(addonStId);
  if (!addon) return null;
  const sale = CATALOG.saleServices.find(s => s.Name === addon.Name);
  return sale ? sale.Price : null;
}

// ── State panel population ─────────────────────────────────────
function initStatePanel() {
  const selP = document.getElementById('sel-persona');
  Object.entries(PERSONAS).filter(([k]) => k !== '_meta').forEach(([key, p]) => {
    const opt = document.createElement('option');
    opt.value = key;
    opt.textContent = p.display_name + ' — ' + p.tier_label;
    selP.appendChild(opt);
  });
  selP.value = state.persona;
  selP.addEventListener('change', e => { state.persona = e.target.value; render(); });

  const selS = document.getElementById('sel-service');
  CATALOG.sessionTypes
    .filter(s => s.BookableOnline && !s.AvailableForAddOn && !s.Name.includes('Master Lash Artist'))
    .forEach(s => {
      const opt = document.createElement('option');
      opt.value = s.Id;
      opt.textContent = s.Name;
      selS.appendChild(opt);
    });
  selS.value = state.service;
  selS.addEventListener('change', e => {
    state.service = +e.target.value;
    state.addons.clear();
    render();
  });

  const selSt = document.getElementById('sel-staff');
  CATALOG.staff.forEach(s => {
    const opt = document.createElement('option');
    opt.value = s.Id;
    opt.textContent = s.DisplayName + (isMLA(s.Id) ? ' (Master Lash Artist)' : '');
    selSt.appendChild(opt);
  });
  selSt.value = state.staff;
  selSt.addEventListener('change', e => { state.staff = +e.target.value; render(); });

  const selPromo = document.getElementById('sel-promo');
  const promoOptions = [
    { value: '', label: '(no promo)' },
    ...((CATALOG.promoCodes || []).map(p => ({
      value: p.Code,
      label: `${p.Code} — ${p.Name}${p.AllowOnline ? '' : ' (in-store)'}`,
    }))),
    { value: 'NOTAREALCODE', label: 'NOTAREALCODE — (demo invalid code)' },
  ];
  promoOptions.forEach(o => {
    const opt = document.createElement('option');
    opt.value = o.value; opt.textContent = o.label;
    selPromo.appendChild(opt);
  });
  selPromo.value = state.promoCode;
  selPromo.addEventListener('change', e => { state.promoCode = e.target.value; render(); });
}

function renderAddonToggles() {
  const div = document.getElementById('addon-toggles');
  const visible = visibleAddonsFor(state.service);
  if (visible.length === 0) {
    div.innerHTML = '<span class="addon-toggle disabled">(none for this service)</span>';
    return;
  }
  div.innerHTML = '';
  visible.forEach(addon => {
    const on = state.addons.has(addon.Id);
    const el = document.createElement('span');
    el.className = 'addon-toggle' + (on ? ' on' : '');
    el.innerHTML = `${on ? '✓' : '+'} ${addon.Name.replace(' Add-On', '')} ${addonPrice(addon.Id) != null ? '(' + priceDollars(addonPrice(addon.Id)) + ')' : ''}`;
    el.addEventListener('click', () => {
      if (on) state.addons.delete(addon.Id);
      else state.addons.add(addon.Id);
      render();
    });
    div.appendChild(el);
  });
}

// ── Step renderers ──────────────────────────────────────────────
function step(num, title, subtitle, mockHtml, traceHtml, flagsHtml) {
  return `
    <section class="step">
      <div class="step-header">
        <span class="step-num">${num}</span>
        <div>
          <div class="step-title">${title}</div>
          <div class="step-subtitle">${subtitle}</div>
        </div>
      </div>
      <div class="step-body">
        <div class="panel ui-mock"><h4>UI mock</h4>${mockHtml}</div>
        <div class="panel trace"><h4>Mindbody data trace</h4>${traceHtml}</div>
        <div class="panel flags"><h4>Active flags</h4>${flagsHtml}</div>
      </div>
    </section>
  `;
}

function trace(method, endpoint, fields) {
  return `<div class="trace-block"><span class="trace-method">${method}</span><span class="trace-endpoint">${endpoint}</span></div>` +
    (fields ? `<div class="trace-fields">${fields}</div>` : '');
}

function flag(key, val) {
  const cls = (val === true || val === 'YES' || (typeof val === 'number' && val > 0)) ? 't' : 'f';
  return `<div class="flag-row"><span class="flag-key">${key}</span><span class="flag-val ${cls}">${val}</span></div>`;
}

function renderStep1() {
  const p = persona();
  const tier = p.derived.tier;
  const credits = p.derived.credits_remaining;

  const tierBadge = `<span class="tier-badge ${tier}${tier === 'member' && credits === 0 ? ' depleted' : ''}">${p.tier_label_short}</span>` +
    (tier === 'member' ? `<span class="credit-pill${credits === 0 ? ' zero' : ''}">${credits} credits</span>` : '');

  const mock = `
    <div class="lead-form">
      <div class="form-row">
        <input value="${p.lead_form.first_name}" placeholder="First name">
        <input value="${p.lead_form.last_name}" placeholder="Last name">
      </div>
      <input value="${p.lead_form.email}" placeholder="Email">
      <input value="${p.lead_form.phone}" placeholder="Phone">
      <label class="consent"><input type="checkbox" ${p.lead_form.marketing_consent ? 'checked' : ''}> I'd like to receive marketing communications</label>
    </div>
    <div style="margin-top:14px;font-size:12px;color:var(--text-muted);">After submit:</div>
    ${tierBadge}
    ${tier === 'member' ? `<div style="margin-top:6px;font-size:12px;color:var(--text-muted);">${p.derived.credit_redeem_rule || ''}</div>` : ''}
  `;

  // CALL 1 — always made, regardless of tier
  let tr = `<div style="margin-bottom:6px;font-size:11.5px;color:var(--text-muted);"><b>The same 3 endpoints are exercised in this order for every persona.</b> Calls 2 + 3 are skipped only when Call 1 returns 0 clients (no <code>ClientId</code> to query with). The API sequence is identical — the data flow is what differs.</div>`;
  tr += trace('GET', `/client/clients?SearchText=${p.lead_form.email}`,
    `<div><b>Always called.</b> Result: ${tier === 'new' ? 'TotalResults = 0 → no ClientId → tier <b>new</b>' : 'returns Client (IsProspect=' + (tier === 'returning' ? 'true' : 'false') + ')'}</div>`);

  // CALL 2 — activeclientmemberships
  if (tier === 'new') {
    tr += trace('GET', `/client/activeclientmemberships?ClientId=&lt;none&gt;`,
      `<div style="color:var(--warn);">⏭ <b>Skipped</b> — no ClientId from Call 1. Tier defaults to <b>new</b>.</div>`);
  } else {
    const mb2 = p.mindbody_responses['GET /client/activeclientmemberships?ClientId=' + p.derived.platform_client_id];
    tr += trace('GET', `/client/activeclientmemberships?ClientId=${p.derived.platform_client_id}`,
      `<div><b>ClientMemberships:</b> ${mb2?.ClientMemberships?.length ?? 0} rows</div>` +
      (tier === 'member'
        ? `<div>MembershipId ∈ <b>{${p.derived.active_membership_ids.join(', ')}}</b> &nbsp; ⇒ tier <b>member</b></div>`
        : '<div>Empty → tier <b>returning</b> (client exists but no active membership)</div>'));
  }

  // CALL 3 — clientservices
  if (tier === 'new') {
    tr += trace('GET', `/client/clientservices?ClientId=&lt;none&gt;`,
      `<div style="color:var(--warn);">⏭ <b>Skipped</b> — no ClientId from Call 1.</div>`);
  } else if (tier === 'returning') {
    tr += trace('GET', `/client/clientservices?ClientId=${p.derived.platform_client_id}`,
      `<div>Returns empty <code>ClientServices</code> (no credits to track).</div>`);
  } else {
    tr += trace('GET', `/client/clientservices?ClientId=${p.derived.platform_client_id}`,
      `<div><b>Remaining = ${credits}</b> &nbsp; (sum of <code>Remaining</code> across ClientServices)</div>` +
      `<div>Name = "${p.derived.credit_redeem_rule || ''}" &nbsp; ← this <b>free-text Name field</b> encodes the redemption ratio (parse it!)</div>`);
  }

  tr += `<div style="margin:10px 0 4px;font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:0.06em;color:var(--text-subtle);">Raw Mindbody response — Call 1 (always made)</div>`;
  tr += `<div class="raw-response">${escapeHtml(JSON.stringify(p.mindbody_responses['GET /client/clients?SearchText=' + p.lead_form.email], null, 2))}</div>`;

  const flags = [
    flag('persona', state.persona),
    flag('tier', tier),
    flag('memberDiscountPct', p.derived.member_discount_pct + '%'),
    flag('creditsRemaining', credits),
    flag('isMember', tier === 'member'),
    flag('canIdentify', tier !== 'new'),
  ].join('');

  return step(1, 'Lookup', 'Email → resolve tier and credits before showing prices', mock, tr, flags);
}

function renderStep2() {
  const p = persona();
  const tier = p.derived.tier;

  // Show up to 6 service cards, one of them = currently selected
  const showServices = CATALOG.sessionTypes
    .filter(s => s.BookableOnline && !s.AvailableForAddOn && !s.Name.includes('Master Lash Artist'))
    .slice(0, 8);

  const cards = showServices.map(s => {
    const stdP = standardPrice(s.Id);
    const resolved = resolveSaleService(s.Id, tier);
    const cost = creditCostForService(s.Id, p);   // credit cost (null if not eligible)
    const creditCovers = creditCoversService(s.Id, p); // also checks affordability
    const selected = s.Id === state.service;
    const isConsult = resolved == null && stdP == null;

    let priceHtml = '';
    if (isConsult) {
      priceHtml = `<span class="label-consult">Price varies — consult</span>`;
    } else if (resolved && resolved.tierLabel !== 'Standard') {
      priceHtml = `<span class="price-strike">${priceDollars(stdP)}</span>` +
                  `<span>${priceDollars(resolved.row.Price)}</span>` +
                  `<span class="price-label ${resolved.tierLabel === 'Intro' ? 'label-intro' : 'label-member'}">${resolved.tierLabel.toUpperCase()}</span>`;
    } else {
      priceHtml = `<span>${priceDollars(stdP)}</span>`;
    }
    // Credit badge — only shown if persona has enough credits to cover this service
    if (creditCovers) {
      const costLabel = cost === 1 ? '1 credit' : (cost === 0.5 ? '½ credit' : cost + ' credits');
      priceHtml += `<span class="label-credit">${costLabel} · ${p.derived.credits_remaining} available</span>`;
    } else if (cost != null && p.derived.credits_remaining < cost) {
      // Eligible tier but insufficient credits — surface why no badge
      priceHtml += `<span class="label-credit-empty">Needs ${cost === 0.5 ? '½' : cost} credit · only ${p.derived.credits_remaining} left</span>`;
    }

    return `<div class="service-card${selected ? ' selected' : ''}${isConsult ? ' consult' : ''}" onclick="window._setService(${s.Id})">
      <div class="name">${s.Name}</div>
      <div class="duration">${s.DefaultTimeLength ? s.DefaultTimeLength + ' min' : ''}${s.Subcategory ? ' · ' + s.Subcategory : ''}</div>
      <div class="price">${priceHtml}</div>
    </div>`;
  }).join('');

  const mock = `<div class="service-cards">${cards}</div>
    <div class="note" style="margin-top:14px;">Click a service card above to make it the active selection. The state panel "Service" dropdown updates to match.</div>`;

  const currentSt = st(state.service);
  const currentRes = resolveSaleService(state.service, tier);
  const currentStd = standardPrice(state.service);

  let tr = trace('Catalog (synced)', `services WHERE bookable_online=true AND NOT availableForAddon`,
    `<div>${showServices.length} services shown.</div>`);
  tr += trace('Catalog (synced)', `For each: matching Sale Service rows joined by name`,
    `<div>Tier picker: <b>${tier}</b> → look up <code>(${tier === 'member' ? 'Member' : tier === 'new' ? 'Intro' : 'Standard'})</code>-tagged Sale Service row.</div>` +
    (currentRes
      ? `<div>Selected service <b>${currentSt.Name}</b>: Standard ${priceDollars(currentStd)}, tier-resolved → <b>${priceDollars(currentRes.row.Price)}</b> (${currentRes.tierLabel})</div>`
      : `<div>Selected service has no Sale Service backing → "consult required"</div>`)
  );
  if (tier === 'member') {
    tr += trace('Derived', 'creditCoversService — token match AND programId match AND credits ≥ cost',
      `<div>Persona credit token: <code>"${p.derived.credit_redeems_for_token}"</code></div>` +
      `<div>Credit redeem programs: <b>${JSON.stringify(p.derived.credit_redeems_against_program_ids)}</b></div>` +
      `<div>Credit cost map: <code>${JSON.stringify(p.derived.credit_cost_map)}</code> &nbsp; ← parsed from ClientServices.Name</div>` +
      `<div>Credits remaining: <b>${p.derived.credits_remaining}</b></div>` +
      `<div style="margin-top:6px;color:var(--text-muted);">Hide the credit badge entirely when <code>creditsRemaining &lt; cost</code> — see Avery (0 credits) for the empty state.</div>`);
  }

  const flags = [
    flag('tier', tier),
    flag('selectedServiceId', state.service),
    flag('selectedServiceName', currentSt ? currentSt.Name : '?'),
    flag('hasIntroPrice', !!(currentSt && CATALOG.saleServices.find(s => s.ParentSessionTypeId === state.service && s.Name.includes('(Intro)')))),
    flag('hasMemberPrice', !!(currentSt && CATALOG.saleServices.find(s => s.ParentSessionTypeId === state.service && s.Name.includes('(Member)')))),
    flag('creditCoversCurrentService', creditCoversService(state.service, p)),
  ].join('');

  return step(2, 'Service catalog', 'Tier-aware pricing rendered from sync data; no Mindbody round-trip', mock, tr, flags);
}

function renderStep3() {
  const visible = visibleAddonsFor(state.service);
  const currentSt = st(state.service);

  let mock;
  if (visible.length === 0) {
    mock = `<div class="addon-empty">No add-ons offered for this service.<br><br>This is the empty state for services that fail all 4 visibility clauses (subcategory mismatch, or no staff has the required add-on assigned).</div>`;
  } else {
    mock = '<div class="addon-list">' + visible.map(a => {
      const selected = state.addons.has(a.Id);
      const p = addonPrice(a.Id);
      return `<div class="addon-row${selected ? ' selected' : ''}" onclick="window._toggleAddon(${a.Id})">
        <span class="check"></span>
        <span class="addon-name">${a.Name}</span>
        <span class="addon-price">+${priceDollars(p)}</span>
      </div>`;
    }).join('') + '</div>';
  }

  let tr = trace('Derived (4-clause filter)', 'For current service + at-location staff',
    `<div>Service <b>${currentSt ? currentSt.Name : '?'}</b> subcategory: <b>${currentSt ? (currentSt.Subcategory || '(none)') : '?'}</b></div>` +
    `<div>Toggle-ON & AvailableForAddOn candidates: <b>${CATALOG.sessionTypes.filter(s => s.BookableOnline && s.AvailableForAddOn && !s.Name.startsWith('Master Lash Artist')).length}</b> in the bundled slice</div>` +
    `<div>After ∀-staff + subcategory filter: <b>${visible.length}</b> visible</div>`
  );
  tr += `<div style="margin-top:8px;font-size:11.5px;font-family:'JetBrains Mono',monospace;color:var(--text-muted);">For each visible add-on, price = lookup Sale Service by name match in <code>/sale/services</code></div>`;

  const flags = [
    flag('candidatesBeforeFilter', CATALOG.sessionTypes.filter(s => s.BookableOnline && s.AvailableForAddOn && !s.Name.startsWith('Master Lash Artist')).length),
    flag('candidatesAfterFilter', visible.length),
    flag('selectedAddonsCount', state.addons.size),
    flag('selectedAddons', state.addons.size > 0 ? Array.from(state.addons).join(',') : '(none)'),
  ].join('');

  return step(3, 'Cross-sell add-ons', 'The 4-clause filter — no Mindbody call, all derived at sync time', mock, tr, flags);
}

function renderStep4() {
  const p = persona();
  const tier = p.derived.tier;
  const currentSt = st(state.service);
  const resolved = resolveSaleService(state.service, tier);
  const basePrice = resolved ? resolved.row.Price : standardPrice(state.service);

  const staffCards = CATALOG.staff
    .filter(s => canStaffDoService(s.Id, state.service))
    .map(s => {
      const selected = s.Id === state.staff;
      const surcharge = mlaSurcharge(state.service, s.Id);
      const total = (basePrice || 0) + (surcharge ? surcharge.cents / 100 : 0);
      const mlaTag = isMLA(s.Id) ? `<div class="staff-tag">Master Lash Artist</div>` : '';
      return `<div class="staff-card${selected ? ' selected' : ''}" onclick="window._setStaff(${s.Id})">
        <div class="staff-name">${s.DisplayName}</div>
        ${mlaTag}
        <div class="line-row" style="margin-top:8px;"><span>Service</span><span>${basePrice != null ? priceDollars(basePrice) : '—'}</span></div>
        ${surcharge ? `<div class="line-row upgrade"><span>MLA Upgrade</span><span>+${dollars(surcharge.cents)}</span></div>` : ''}
        <div class="staff-total"><span style="float:left;color:var(--text-muted);font-size:12px;font-weight:500;">Total</span><span style="float:right;">${priceDollars(total)}</span><div style="clear:both;"></div></div>
      </div>`;
    }).join('');

  const mock = staffCards || `<div class="addon-empty">No staff available for this service. (In production this means the SessionType has zero qualified staff at this location — the catalog filter should have hidden the service entirely.)</div>`;

  let tr = trace('Catalog (synced)', `/staff/staff (display name cleaned of '(Master Lash Artist + ...)') intersected with /staff/sessiontypes for current service`,
    `<div>Eligible staff at location: <b>${CATALOG.staff.filter(s => canStaffDoService(s.Id, state.service)).length}</b></div>`);
  tr += trace('Derived', 'isMLA(staff) = staff.assignments ∩ {116, 117, 242, 243} ≠ ∅',
    CATALOG.staff.map(s => `<div>${s.DisplayName}: ${isMLA(s.Id) ? '<b style="color:var(--accent)">MLA</b>' : 'non-MLA'}</div>`).join(''));
  const sur = mlaSurcharge(state.service, state.staff);
  if (sur) {
    tr += trace('Derived', `mlaSurcharge(${state.service}, ${state.staff})`,
      `<div>Service name contains "<b>${sur.token}</b>" → matches MLA Add-On Sale Service <b>${sur.saleServiceId}</b></div>` +
      `<div>Surcharge: <b>${dollars(sur.cents)}</b></div>`);
  }

  const flags = [
    flag('selectedStaffId', state.staff),
    flag('isMLA(selected)', isMLA(state.staff)),
    flag('basePrice', basePrice != null ? priceDollars(basePrice) : '—'),
    flag('mlaSurchargeCents', sur ? sur.cents : 0),
    flag('mlaApplies', !!sur),
  ].join('');

  return step(4, 'Staff picker', 'Per-staff pricing computed locally — MLA surcharge added inline', mock, tr, flags);
}

function renderStep5() {
  const p = persona();
  const tier = p.derived.tier;
  const currentSt = st(state.service);
  const resolved = resolveSaleService(state.service, tier);
  const basePrice = resolved ? resolved.row.Price : standardPrice(state.service);
  const standardP = standardPrice(state.service);
  const sur = mlaSurcharge(state.service, state.staff);
  const selectedAddons = Array.from(state.addons).map(id => ({ id, st: st(id), price: addonPrice(id) }));
  const addonTotal = selectedAddons.reduce((a, b) => a + (b.price || 0), 0);

  let subtotal = (basePrice || 0) + (sur ? sur.cents / 100 : 0) + addonTotal;
  const creditCovers = creditCoversService(state.service, p);
  const creditCost = creditCostForService(state.service, p);
  const creditDeduction = creditCovers ? (basePrice || 0) : 0;
  const tax = (CATALOG.location.Tax1 || 0) * (subtotal - creditDeduction);
  const finalTotal = subtotal - creditDeduction + tax;

  const showStrikethrough = resolved && resolved.tierLabel !== 'Standard' && standardP != null;

  // Promo validation (against synced catalog — no Mindbody call per current product spec)
  const promoCheck = validatePromo(state.promoCode);
  let promoLineHtml = '';
  if (state.promoCode) {
    if (promoCheck.ok) {
      promoLineHtml = `<div class="checkout-line" style="color:#5b21b6;"><span>↳ Promo <b>${state.promoCode}</b> validated &nbsp;<span class="label-promo">PASSES AS NOTE</span></span><span></span></div>` +
        `<div class="checkout-line subtle"><span style="padding-left:12px;">${promoCheck.promo.Name} · ${promoCheck.promo.Discount?.Type === 'Percent' ? promoCheck.promo.Discount.Amount + '% off' : '$' + promoCheck.promo.Discount?.Amount + ' off'} (front desk applies discount in-studio)</span><span></span></div>`;
    } else {
      promoLineHtml = `<div class="checkout-line" style="color:var(--no);"><span>↳ Promo <b>${state.promoCode}</b> rejected</span><span>${promoCheck.status}</span></div>` +
        `<div class="checkout-line subtle"><span style="padding-left:12px;">${promoCheck.reason || ''}</span><span></span></div>`;
    }
  }

  const creditsAfter = creditCovers
    ? Math.round((p.derived.credits_remaining - creditCost) * 2) / 2
    : p.derived.credits_remaining;

  const mock = `
    <div class="checkout">
      <div class="checkout-card-input">[ Card on file: •••• 4242 (Visa) ]  · Edit</div>
      ${currentSt ? `
        <div class="checkout-line"><span>${currentSt.Name}</span><span>${showStrikethrough ? `<span class="price-strike">${priceDollars(standardP)}</span> ` : ''}${basePrice != null ? priceDollars(basePrice) : '—'}</span></div>
        ${resolved && resolved.tierLabel !== 'Standard' ? `<div class="checkout-line subtle"><span>↳ ${resolved.tierLabel} pricing applied</span><span></span></div>` : ''}
      ` : ''}
      ${sur ? `<div class="checkout-line upgrade"><span>Master Lash Artist upgrade</span><span>+${dollars(sur.cents)}</span></div>` : ''}
      ${selectedAddons.map(a => `<div class="checkout-line"><span>+ ${a.st.Name}</span><span>+${priceDollars(a.price)}</span></div>`).join('')}
      ${creditCovers ? `<div class="checkout-line discount"><span>↳ ${creditCost === 1 ? '1 credit' : creditCost === 0.5 ? '½ credit' : creditCost + ' credits'} applied (${p.derived.credit_redeems_for_token})</span><span>−${priceDollars(basePrice)}</span></div>` : ''}
      ${promoLineHtml}
      ${tax > 0 ? `<div class="checkout-line subtle"><span>Sales tax (${(CATALOG.location.Tax1 * 100).toFixed(0)}%)</span><span>+${priceDollars(tax)}</span></div>` : ''}
      <div class="checkout-total"><span>Due today</span><span>${priceDollars(finalTotal)}</span></div>
      ${tier === 'member' && p.derived.credits_remaining > 0 ? `<div class="note" style="margin-top:10px;">Credit balance after this booking: <b>${creditsAfter}</b> remaining (was ${p.derived.credits_remaining}${creditCovers ? `, used ${creditCost === 0.5 ? '½' : creditCost}` : ''})</div>` : ''}
    </div>
  `;

  let tr = trace('Composed', 'All line items derive from prior steps',
    `<div>baseService = Sale Service from Step 2 (${resolved ? resolved.tierLabel : 'unpriced'})</div>` +
    `<div>mlaSurcharge = derived map lookup (Step 4)</div>` +
    `<div>addonLines = Sale Service prices for each selected add-on</div>` +
    `<div>creditDeduction = baseService.Price if creditCoversService</div>` +
    `<div>tax = Location.Tax1 × (subtotal − creditDeduction) ⇐ <code>${CATALOG.location.Tax1}</code></div>`);

  if (state.promoCode) {
    tr += trace('Catalog (synced)', `Validate <code>${state.promoCode}</code> against /site/promocodes`,
      promoCheck.ok
        ? `<div><span class="ok" style="color:var(--ok);font-weight:600;">✓ Valid</span> &nbsp; Active=true, AllowOnline=true, not expired</div>` +
          `<div style="margin-top:6px;color:var(--text-muted);">Per product spec, promo does NOT change price client-side — the validated code is appended to the booking <code>Notes</code> field; front desk applies the discount at in-studio checkout.</div>` +
          `<div style="margin-top:6px;color:var(--text-muted);">Future enhancement: also call <code>POST /sale/checkoutshoppingcart Test:true</code> with the promo to surface the real discounted total in the UI.</div>`
        : `<div><span style="color:var(--no);font-weight:600;">✗ ${promoCheck.status}</span> — ${promoCheck.reason || ''}</div>`);
  } else {
    tr += trace('—', 'No promo code entered', '<div>Skipping promo validation.</div>');
  }

  tr += trace('POST', '/appointment/addappointment', `<div>Mindbody write call — dev-guarded by <code>assertMindbodyWriteAllowed</code>. The <code>Notes</code> field carries the full price breakdown + MLA SaleServiceId + promo code (if any) for front-desk cart reconciliation.</div>`);

  const flags = [
    flag('basePriceUSD', basePrice != null ? priceDollars(basePrice) : '—'),
    flag('mlaCents', sur ? sur.cents : 0),
    flag('addonsTotalUSD', priceDollars(addonTotal)),
    flag('creditCovers', creditCovers),
    flag('creditCost', creditCost != null ? creditCost : 'n/a'),
    flag('creditDeductionUSD', priceDollars(creditDeduction)),
    flag('promoCode', state.promoCode || '(none)'),
    flag('promoValid', promoCheck.ok),
    flag('taxUSD', priceDollars(tax)),
    flag('finalTotalUSD', priceDollars(finalTotal)),
  ].join('');

  return step(5, 'Checkout', 'Composed from all prior steps; promo validates against synced catalog (no Mindbody round-trip)', mock, tr, flags);
}

function escapeHtml(s) {
  return String(s).replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c]));
}

function render() {
  // Keep the state panel selects in sync with state
  document.getElementById('sel-persona').value = state.persona;
  document.getElementById('sel-service').value = state.service;
  document.getElementById('sel-staff').value = state.staff;
  renderAddonToggles();

  document.getElementById('steps').innerHTML = [
    renderStep1(),
    renderStep2(),
    renderStep3(),
    renderStep4(),
    renderStep5(),
  ].join('');
}

window._setService = id => { state.service = id; state.addons.clear(); render(); };
window._setStaff = id => { state.staff = id; render(); };
window._toggleAddon = id => { state.addons.has(id) ? state.addons.delete(id) : state.addons.add(id); render(); };

// ── Appendix population ────────────────────────────────────────
function renderAppendix() {
  const t = document.getElementById('appendix-services');
  t.innerHTML = `<thead><tr><th>ST Id</th><th>Name</th><th>Toggle</th><th>Subcategory</th><th>Sale Services</th></tr></thead><tbody>` +
    CATALOG.sessionTypes.map(s => {
      const tier = CATALOG.saleServices.filter(ss => ss.ParentSessionTypeId === s.Id && !ss.Name.includes('Master Lash Artist'));
      const tierStr = tier.length
        ? tier.map(ss => {
            const tag = ss.Name.includes('(Intro)') ? '(Intro)' : ss.Name.includes('(Member)') ? '(Member)' : '(Std)';
            return `${tag} ${priceDollars(ss.Price)}`;
          }).join(', ')
        : '<i style="color:var(--text-subtle);">none — consult</i>';
      return `<tr><td><code>${s.Id}</code></td><td>${s.Name}</td><td>${s.BookableOnline ? '<span class="flag-val t">ON</span>' : '<span class="flag-val f">off</span>'}</td><td>${s.Subcategory || '(none)'}</td><td style="font-family:JetBrains Mono,monospace;font-size:11.5px;">${tierStr}</td></tr>`;
    }).join('') + `</tbody>`;
  document.getElementById('appendix-member-ids').textContent = JSON.stringify(CATALOG.memberTierIds);
}

initStatePanel();
render();
renderAppendix();
</script>
</body>
</html>
"""

# ── 4. Inject data and write ─────────────────────────────────────
out = HTML.replace("__CATALOG__", json.dumps(CATALOG))
out = out.replace("__PERSONAS__", json.dumps(personas))
out = out.replace("__DEKA_REVIEW_SECTION__", DEKA_REVIEW_HTML)
OUT.write_text(out)
print(f"Wrote {OUT} ({len(out):,} bytes)")
print(f"  Catalog: {len(CATALOG['sessionTypes'])} SessionTypes, {len(CATALOG['saleServices'])} Sale Services")
print(f"  Personas: {len([k for k in personas if k != '_meta'])}")
