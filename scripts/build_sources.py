"""Builds sources.json from sources_master.json.

Run:  python -m scripts.build_sources
- Keeps only entries that are verified, marked current_candidate, and in KEEP_DEPARTMENTS.
- Finds each PDF anywhere under data/regulatory_docs (any subfolder).
- Converts dates to YYYY-MM-DD; anything unclear becomes "Not provided" (never guessed).
"""
import json
import re
from pathlib import Path

DOCS = Path("data/regulatory_docs")
MASTER = DOCS / "sources_master.json"
OUT = DOCS / "sources.json"

# First set: food-business relevant departments only. Add "FBR", "PRA", "PERA" later.
KEEP_DEPARTMENTS = {"PFA", "EPA"}

# Internal PFA administration documents, not relevant to food businesses.
SKIP_FILES = {
    "PFA-Deligation-of-Powers-Regulations-2017.pdf",
    "PFA-Financial-Regulations-2017.pdf",
    "PFA_Employees_Healthcare_Regulations_2019.pdf",
}


def fix_date(value) -> str:
    v = str(value or "").strip()
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})(?!\d)", v)
    if m:
        y, mo, d = map(int, m.groups())
    else:
        m = re.match(r"^(\d{1,2})[.\-/](\d{1,2})[.\-/](\d{4})(?!\d)", v)
        if not m:
            return "Not provided"
        d, mo, y = map(int, m.groups())
    if not (1 <= mo <= 12 and 1 <= d <= 31):
        return "Not provided"
    return f"{y:04d}-{mo:02d}-{d:02d}"


def main() -> None:
    data = json.loads(MASTER.read_text(encoding="utf-8"))

    index: dict[str, list[Path]] = {}
    for p in DOCS.rglob("*.pdf"):
        index.setdefault(p.name, []).append(p)

    out, skipped = [], []
    for e in data["sources"]:
        name = Path(e["file"]).name
        if e.get("department") not in KEEP_DEPARTMENTS:
            skipped.append((name, "department not in first set"))
            continue
        if name in SKIP_FILES:
            skipped.append((name, "internal PFA document"))
            continue
        if e.get("verified") is not True or e.get("document_status") != "current_candidate":
            skipped.append((name, f"not verified/current (status: {e.get('document_status')})"))
            continue

        hits = index.get(name, [])
        non_archive = [p for p in hits if "archive" not in p.as_posix().lower()]
        hits = non_archive or hits
        if not hits:
            skipped.append((name, "PDF NOT FOUND under data/regulatory_docs"))
            continue
        if len(hits) > 1:
            tail = "/".join(e.get("relative_path", "").replace("\\", "/").split("/")[-2:])
            hits = [p for p in hits if p.as_posix().endswith(tail)] or hits
        pdf = hits[0]

        entry = {
            "file": pdf.relative_to(DOCS).as_posix(),
            "title": e["title"],
            "department": e["department"],
            "source_url": e["source_url"],
            "jurisdiction": e["jurisdiction"],
            "publication_date": fix_date(e.get("publication_date")),
            "effective_date": fix_date(e.get("effective_date")),
            "verification_date": fix_date(e.get("verification_date")),
            "version": e.get("version") or "Not provided",
            "verified": True,
        }
        pub, eff = entry["publication_date"], entry["effective_date"]
        if "Not provided" not in (pub, eff) and eff < pub:
            print(f"CHECK THIS: {name}: effective date ({eff}) is before publication date ({pub}). Look at the PDF cover.")
        out.append(entry)

    OUT.write_text(json.dumps({"sources": out}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nWrote {len(out)} entries to {OUT}\n")
    for e in out:
        print(f"  pub {e['publication_date']} | eff {e['effective_date']} | {e['file']}")
    print(f"\nSkipped {len(skipped)}:")
    for name, why in skipped:
        print(f"  - {name}: {why}")


if __name__ == "__main__":
    main()