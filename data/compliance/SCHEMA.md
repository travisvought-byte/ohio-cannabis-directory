# Compliance hub data (the-reefer.com)

Owner direction, December 18, 2026 (Travis Vought): free, tailorable compliance policies and
procedures for every kind of cannabis business, plain-language compliance guides with clear yes/no
answers, side-by-side state comparisons, and the reform paths people can take to their legislators.
California first, with a focus on small growers.

Files:
- `states/<CODE>.json` - one file per state with a licensed cannabis program (two-letter code, DC included).
- `templates.json` - the policy and procedure template library (not state specific).
- `hub.json` - page copy, business types, the review offer.

Check a file with: `python3 compliance_hub.py --check data/compliance/states/CA.json`

## Evidence rules (same as the rest of this repository)
- Every claim carries `source_ids` pointing at entries in that file's `sources`.
- Prefer primary sources: the statute, the administrative code, the regulator's own pages and
  guidance, the legislature's bill page, the tax agency. Secondary sources (trade groups, news,
  research) may support a pain point and are labeled by `kind`.
- `retrieved_on` is the date the page was actually read. A page that failed to load, asked for a bot
  check or refused the request was NOT reviewed: list it in `attempts` instead, never in `sources`.
- Never invent a fee, tax rate, date, section number, phone or URL. If a source does not establish
  it, leave the field null and add a line to `gaps`.
- Do not copy text from sources that prohibit it (Leafly, CCRC, Westlaw, Lexis). Summarize in your
  own plain words and link.
- No editorializing. Describe what the rule requires and what it costs, in numbers where a source
  gives them. "Harder/easier than most states" only when the comparison is measurable and the other
  states' figures are sourced. Reform ideas are framed as options people could propose, each tied to a
  state that already does it (with a source) or to a pending/filed bill (with its bill page).
- Plain language, 8th-grade reading level. Short sentences. Say who the rule applies to.

## states/<CODE>.json
```json
{
  "state": "CA",
  "name": "California",
  "program": "adult-use",            // "adult-use" | "medical-only"
  "as_of": "2026-12-18",             // date you finished the research
  "summary": "Two or three plain sentences: who regulates, what licenses exist, what makes compliance here hard or easy.",
  "regulator": {"name": "Department of Cannabis Control", "url": "https://cannabis.ca.gov/", "rules_url": "https://...", "contact_url": "https://...", "source_ids": ["ca-dcc-home"]},
  "license_types": [
    {"id": "small-outdoor", "name": "Small Outdoor cultivation", "category": "cultivation",
     "plain": "What it lets you do, size limits.", "annual_fee": "$1,410 (5,001-10,000 sq ft)", "application_fee": "$135",
     "source_ids": ["ca-ccr-15014"]}
  ],
  "topics": [
    {"id": "track-trace",                 // use the standard topic ids below
     "title": "Track and trace (Metrc)",
     "applies_to": ["cultivation", "manufacturing", "distribution", "retail", "microbusiness"],
     "plain": "What the rule means in everyday words, 2-4 sentences.",
     "qa": [
       {"q": "Do I have to tag every plant?", "a": "yes",   // "yes" | "no" | "depends"
        "detail": "One or two sentences with the specifics (numbers, deadlines).",
        "citation": "Cal. Code Regs. tit. 4, § 15049", "source_ids": ["ca-ccr-15049"]}
     ],
     "source_ids": ["ca-ccr-15047"]}
  ],
  "policies": [                            // written policies/SOPs the state requires (or strongly expects)
    {"policy": "security",                 // use the standard policy ids below
     "required": "required",               // "required" | "expected" (inspectors ask for it / guidance says so)
     "applies_to": ["retail"],
     "citation": "Cal. Code Regs. tit. 4, § 15042",
     "must_include": ["Specific items the rule says the written plan must cover, in plain words"],
     "source_ids": ["ca-ccr-15042"]}
  ],
  "pain_points": [
    {"id": "track-trace-cost",
     "title": "Short plain title",
     "who": "Small outdoor growers",
     "problem": "What the rule costs or demands in real life, with sourced numbers.",
     "elsewhere": "How one or more other states handle the same thing, with figures.",
     "reform_ideas": [
       {"idea": "A concrete change people could ask for", "example": "Where it is already done or proposed (state, bill number)", "source_ids": ["..."]}
     ],
     "source_ids": ["..."]}
  ],
  "comparison": {                          // every key present; value null + a gap line when not established
    "smallest_cultivation_annual_fee": {"display": "$1,410 for Small Outdoor", "usd": 1410, "source_ids": ["..."]},
    "application_fee":                 {"display": "...", "usd": 135, "source_ids": []},
    "retail_excise_tax":               {"display": "15% of gross receipts", "pct": 15, "source_ids": []},
    "other_cannabis_taxes":            {"display": "Cultivation tax ended July 1, 2022; local taxes vary", "source_ids": []},
    "track_trace_system":              {"display": "Metrc", "source_ids": []},
    "small_or_craft_cultivation_license": {"display": "Yes: Specialty Cottage", "yes": true, "source_ids": []},
    "microbusiness_license":           {"display": "Yes", "yes": true, "source_ids": []},
    "license_cap":                     {"display": "No statewide cap", "yes": false, "source_ids": []},
    "local_opt_out":                   {"display": "Cities and counties may ban; most do", "yes": true, "source_ids": []},
    "delivery_allowed":                {"display": "Yes, by licensed retailers", "yes": true, "source_ids": []},
    "social_equity_program":           {"display": "...", "yes": true, "source_ids": []},
    "direct_to_consumer_from_farm":    {"display": "...", "yes": false, "source_ids": []}
  },
  "legislature": {
    "find_legislator_url": "https://findyourrep.legislature.ca.gov/",
    "legislature_url": "https://www.legislature.ca.gov/",
    "committees": [{"name": "Assembly Business and Professions", "url": "https://..."}],
    "source_ids": ["ca-leg-find"]
  },
  "sources": [
    {"id": "ca-ccr-15042", "kind": "statute", "publisher": "California Department of Cannabis Control",
     "title": "Cal. Code Regs. tit. 4, § 15042, Security measures", "url": "https://...", "retrieved_on": "2026-12-18"}
  ],
  "attempts": [{"url": "https://...", "on": "2026-12-18", "result": "403 / bot check / timed out"}],
  "gaps": ["What you could not establish and why"]
}
```
`kind` is one of: statute (statutes AND administrative rules), regulator, government, organization,
compilation, news, research.

### Standard business categories (`applies_to`, `license_types[].category`)
cultivation, manufacturing, distribution, retail, delivery, testing, microbusiness, all

### Standard topic ids (use these; cover as many as the state's rules address)
licensing, local-approval, track-trace, security, inventory-records, testing, packaging-labeling,
advertising, waste, pesticides-environment, employees, sales-limits, delivery-transport, taxes,
inspections-recalls, ownership-changes, banking

### Standard policy ids (match templates.json)
security, inventory, track-trace, waste, recall, quality-testing, packaging-labeling, advertising,
employee-training, visitor-access, transport, sales-id, delivery, pesticide-ipm, emergency,
record-retention, diversion-prevention, odor-control, patient-privacy, complaints, bank-aml,
sanitation, water-environment, ownership-reporting

## hemp/<CODE>.json (hemp business guides)

Owner direction, December 24, 2026 (Travis Vought): cover the states the hub did not have yet. A hemp guide
is for people who grow, process, make or sell hemp. It is its own page (`<state>-hemp-compliance.html`) and
is always labeled as a hemp guide, so nobody takes it for a cannabis license guide. A state with a licensed
cannabis program keeps that program in `states/<CODE>.json`; it can also have a hemp file here.

Same shape and evidence rules as `states/<CODE>.json`, with these differences:

```json
{
  "state": "IN", "name": "Indiana", "program": "hemp", "as_of": "2026-12-24",
  "summary": "Two or three plain sentences on who licenses hemp here and what is strict or loose.",
  "cannabis_status": {
    "licensable": "none",              // "none" | "medical" | "tribal"
    "plain": "One or two sentences: can anyone in this state get a license to grow, make or sell cannabis (marijuana)?",
    "illegal": "What stays a crime, with the statute.",
    "pending": [{"text": "Reform: bill number, what it would do, last action and date", "source_ids": ["..."]}],
    "source_ids": ["..."]
  },
  "federal": {                         // how the new federal hemp definition lands in this state
    "plain": "Does the state's own definition follow the federal one automatically, or keep its own limit?",
    "source_ids": ["..."]
  },
  "regulator": {...}, "license_types": [...], "topics": [...], "policies": [...], "pain_points": [...],
  "hemp_comparison": {...}, "legislature": {...}, "operating_rules": {...}, "sources": [...], "attempts": [...], "gaps": [...]
}
```

- Hemp categories (`applies_to`, `license_types[].category`): hemp-grower, hemp-processor, hemp-wholesale,
  hemp-retail, hemp-testing, all
- Hemp topic ids: cannabis-law, licensing, growing-sampling, processing, products-allowed, retail-sales, age-id,
  testing, packaging-labeling, advertising, waste-disposal, inventory-records, delivery-transport, local-rules, taxes,
  inspections-recalls, employees, banking, federal-hemp
- Hemp policy ids: hemp-crop (growing, sampling, harvest and disposal), hemp-processing (extracting and making),
  hemp-product-check (is this product lawful to stock?), hemp-sales (store sales and age checks), plus these shared ones:
  security, inventory, waste, recall, quality-testing, packaging-labeling, advertising, employee-training, transport,
  record-retention, sanitation, complaints, bank-aml, ownership-reporting, visitor-access, emergency, pesticide-ipm
- `hemp_comparison` keys (null + a gap line when not established): grower_regulator, grower_fee (usd = lowest yearly
  license or registration fee), processor_license, processor_fee (usd), retail_license, retail_fee (usd), min_age,
  thc_limit, smokable_hemp, converted_thc (delta-8 and similar), product_tax, product_testing

Check a hemp file with: `python3 compliance_hub.py --check data/compliance/hemp/IN.json`
