def safety_flags(medicines, existing_names=None):
    flags=[]; seen={}
    for m in medicines:
        key=(m.get("name","").strip().lower(),(m.get("strength") or "").strip().lower())
        if key in seen: flags.append(f"Duplicate medicine flagged: {m.get('name')} {m.get('strength','')} appears more than once. Caregiver/pharmacist must check.")
        seen[key]=1
        if m.get("needs_review") or float(m.get("confidence") or 0)<0.8:
            flags.append(f"Unclear/low-confidence field for {m.get('name','medicine')} — manual review required. AI will not guess.")
    for name in (existing_names or []):
        if any(m.get("name","").lower()==name.lower() for m in medicines):
            flags.append(f"{name} already exists in schedule — possible duplicate. Caregiver must check before saving.")
    return flags
