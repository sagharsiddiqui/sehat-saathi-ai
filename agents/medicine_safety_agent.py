def _confidence(m):
    try:
        c=float(m.get("confidence"))
    except Exception:
        return None
    return max(0.0,min(1.0,c))

def safety_checks(medicines, existing_names=None):
    """Return (warnings, passes). Only warnings count as safety flags."""
    warnings=[]; passes=[]; seen={}; _low=[]
    meds=[]
    for m in (medicines or []):
        if not isinstance(m,dict):
            warnings.append("Unclear medicine entry — manual review required. AI will not guess.")
            continue
        meds.append(m)
        name=str(m.get("name") or "").strip()
        if not name:
            warnings.append("Medicine name unclear — manual review required. AI will not guess.")
            continue
        key=(name.lower(),"".join(str(m.get("strength") or "").lower().split()))
        if key in seen:
            warnings.append(f"Duplicate medicine flagged: {name} {m.get('strength','')} appears more than once. Caregiver/pharmacist must check.")
        seen[key]=1
        conf=_confidence(m)
        if m.get("needs_review") or conf is None or conf<0.8:
            _low.append(name)
    existing=[str(n) for n in (existing_names or []) if n]
    dup_existing=[n for n in existing if any(str(m.get("name") or "").lower()==n.lower() for m in meds)]
    if _low:
        warnings.append(f"Please verify manually: {', '.join(_low)} — AI will not guess.")
    if dup_existing:
        warnings.append(f"Already in schedule (possible duplicate): {', '.join(dup_existing)}. Caregiver must check before saving.")
    if meds and not warnings and not dup_existing and len(seen)==len([m for m in meds if str(m.get('name') or '').strip()]):
        passes.append("✓ Duplicate therapy check pass — no duplicate medicine found.")
    return warnings,passes

def safety_flags(medicines, existing_names=None):
    return safety_checks(medicines,existing_names)[0]
