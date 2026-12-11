"""Extract auditable English text features for the existing CV–JD manifest."""

import csv
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

if __package__:
    from .prepare_matching import CHECKSUMS, DATA, content_id, source_file, write_csv
else:
    from prepare_matching import CHECKSUMS, DATA, content_id, source_file, write_csv


def clean(text):
    text = unicodedata.normalize("NFKC", text).replace("’", "'").replace("–", "-").replace("—", "-")
    # The source often joins section labels and the next word, e.g. ExperienceStaff.
    text = re.sub(r"(Summary|Experience|Skills|Qualifications|Requirements|Responsibilities|Title)(?=[A-Z])",
                  r"\1 ", text)
    # Restore boundaries lost by PDF-to-text while preserving known names (e.g. JavaScript/QuickBooks).
    text = re.sub(r"[A-Za-z]+", split_glued_words, text)
    return re.sub(r"[ \t]+", " ", text).casefold()


def term_key(term):
    return re.sub(r"[\s-]+", " ", term).strip()


def load_terms():
    terms = defaultdict(dict)
    with Path(__file__).with_name("matching_terms.tsv").open(encoding="utf8", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            canonical = row["canonical"]
            for term in [canonical, *(row["aliases"].split("|") if row["aliases"] != "-" else [])]:
                key = term_key(term)
                entry = (canonical, row["family"])
                if terms[row["kind"]].get(key, entry) != entry:
                    raise ValueError(f"Ambiguous alias: {key}")
                terms[row["kind"]][key] = entry
    return terms


def matcher(terms):
    alternatives = [re.escape(key).replace(r"\ ", r"[\s-]+") for key in sorted(terms, key=lambda s: (-len(s), s))]
    return re.compile(r"(?<![\w+#])(?:" + "|".join(alternatives) + r")(?![\w+#])")


TERMS = load_terms()
SINGLE_WORDS = {key for group in TERMS.values() for key in group if key.isalpha()}


def split_glued_words(match):
    word = match[0]
    if word.casefold() in SINGLE_WORDS:
        return word
    pieces = re.split(r"(?<=[a-z])(?=[A-Z][a-z])", word)
    # A known compound can also touch the next heading, e.g. JavaScriptExperience.
    result = []
    i = 0
    while i < len(pieces):
        end = i + 1
        for j in range(i + 2, min(i + 4, len(pieces)) + 1):
            if "".join(pieces[i:j]).casefold() in SINGLE_WORDS:
                end = j
        result.append("".join(pieces[i:end]))
        i = end
    return " ".join(result)


SKILLS = matcher(TERMS["skill"])
TITLES = matcher(TERMS["title"])
SCOPES = {**TERMS["title"], **TERMS["scope"], **TERMS["skill"]}
SCOPE = matcher(SCOPES)
NUMBERS = dict(zip("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen".split(),
                   range(16)))
NUM = r"(?:\d{1,2}(?:\.\d)?|" + "|".join(NUMBERS) + ")"
YEAR_DURATION = (r"(?P<low>" + NUM + r")(?:\s*(?:-|to)\s*(?P<high>" + NUM +
                 r"))?\s*(?P<plus>\+)?\s*(?:years?|yrs?)\b['’]?")
YEARS = re.compile(r"(?<![\w.])" + YEAR_DURATION)
# PDF exports sometimes join the end of a sentence to the next number ("field.5+ years").
# Replacing only the separator preserves offsets and decimal durations such as 2.5 years.
JD_JOINED_YEAR = re.compile(r"(?<=[a-z)])\.(?=" + YEAR_DURATION + r")")
JD_EXTRA_SCOPES = {"architecture", "software architecture", "software design", "cloud technologies",
                   "technical resource supervision", "staff supervision", "team supervision",
                   "people management", "team management", "management", "coding", "programming"}
JD_TERM = matcher(SCOPES.keys() | JD_EXTRA_SCOPES).pattern
JD_SCOPE_PHRASE = re.compile(JD_TERM + r"(?:(?:\s*,\s*(?:(?:and|or)\s+)?|\s+(?:and/or|and|or)\s+)" + JD_TERM + r")*")
JD_EXPERIENCE_FIELD = re.compile(r"\b(?:years? of (?:professional |work )?experience|total (?:work )?experience)\s*:\s*$")
REQ = r"(?:required|mandatory|must(?:\s+have)?|minimum requirements?|requirements?|essential)"
PREF = r"(?:preferred|desirable|desir(?:ed|able)|nice[\s-]to[\s-]have|a plus|optional)"
MODE = re.compile(r"\b(?:" + REQ + "|" + PREF + r")\b")
CLAUSE = re.compile(r"[;\n!?•]|\.(?=\s|$)")
NEG = re.compile(r"\b(?:no|without|not|lack(?:s|ing)?)\b")
REF = re.compile(r"\b(?:report(?:s|ing)? to|assist(?:s|ed|ing)?|support(?:s|ed|ing)?|"
                 r"collaborat(?:e|ing) with|work(?:s|ed|ing)? with|team of|supervis(?:e|ed|ing))\s+"
                 r"(?:(?:a|an|the|our|senior|lead|other)\s+)*$")


def window(text, start, end):
    return CLAUSE.split(text[max(0, start-100):start])[-1], CLAUSE.split(text[end:end+90], maxsplit=1)[0]


def status(before, after, side):
    if (NEG.search(before.split(",")[-1][-45:]) or
        re.match(r"\s*(?:(?:experience|knowledge)\s+)?(?:(?:is|are)\s+)?not\s+(?:needed|required)", after)):
        return "excluded"
    if side == "cv":
        return "mentioned"
    # Direct postpositive wording ('CPA preferred') takes precedence over a heading.
    direct = re.match(r"^\s*[:,]?\s*(?:(?:is|are)\s+)?(" + PREF + "|" + REQ + r")\b", after)
    markers = list(MODE.finditer(before))
    marker = direct.group(1) if direct else markers[-1][0] if markers else ""
    if re.search(r"\bor\b|and/or", before + " " + after) or after.lstrip().startswith("/"):
        return "mentioned"
    if re.fullmatch(PREF, marker):
        return "preferred"
    return "required" if marker else "mentioned"


def mentions(text, side, kind, regex):
    result = []
    for m in regex.finditer(text):
        before, after = window(text, *m.span())
        if kind == "title" and REF.search(before):
            continue
        if kind == "title" and m[0] == "accountant" and before.endswith("certified public "):
            continue
        if m[0] == "excel" and re.match(r"\s+(?:in|at|as)\b", after):
            continue
        mode = status(before, after, side)
        if mode == "excluded":
            continue
        term, family = TERMS[kind][term_key(m[0])]
        result.append(dict(term=term, family=family, status=mode, span=m.span()))
    return result


def number(value):
    return NUMBERS[value] if value in NUMBERS else float(value)


WORK_SECTION = re.compile(r"(?:(?:professional|work|relevant|employment|career) (?:experience|history)|employment|experience):?")
OTHER_SECTION = re.compile(r"(?:education|certifications?|skills|projects|qualifications|summary|interests)(?: and [a-z ]+)?:?")
ROLE_TENURE = re.compile(r"(?P<role>[a-z][a-z0-9+#.&/'-]*(?: [a-z0-9+#.&/'-]+){0,8})"
                         r" *(?:\|| · | - |:) *(?:at least )?" + YEARS.pattern + r"\.?")
OCCUPATION = re.compile(r"\b(?:advisor|adviser|consultant|developer|engineer|designer|analyst|manager|"
                        r"specialist|technician|director|coordinator|officer|assistant|associate|supervisor|lead)$")


def role_tenures(text):
    """Index explicit role-duration headers by the start of the number in the normalized CV."""
    headers = {}
    section = None
    for line in re.finditer(r"(?m)^ *(\S[^\n]*?) *\r?$", text):
        value = line[1]
        if WORK_SECTION.fullmatch(value):
            section = "work"
        elif OTHER_SECTION.fullmatch(value):
            section = "other"
        match = ROLE_TENURE.fullmatch(value)
        if not match or section == "other":
            continue
        role = match["role"]
        known = TERMS["title"].get(term_key(role))
        if not known and section == "work" and OCCUPATION.search(role):
            if re.search(r"\b(?:for|to|with|our|team of|contract|warranty|degree|course|seeking)\b", role):
                continue
            known = next((TERMS["title"][term_key(m[0])] for m in TITLES.finditer(role) if m.end() == len(role)), None)
        elif not known:
            continue
        headers[line.start(1) + match.start("low")] = (known[0] if known else role, role)
    return headers


def experience(text, side):
    facts = []
    headers = role_tenures(text) if side == "cv" else {}
    if side == "jd":
        text = JD_JOINED_YEAR.sub("\n", text)
    for m in YEARS.finditer(text):
        before, after = window(text, *m.span())
        lead = re.match(r"^\s*(?:of\s+)?(?:(?:hands-on|professional|relevant|related|progressive)\s+)*"
                        r"(?:(?:experience|expertise)\b\s*)?"
                        r"(?:(?:working (?:in|as|with)|in|with|using|as|managing|developing|programming in)\s+)?"
                        r"(?:(?:a|an)\s+)?", after)
        subject = SCOPE.match(after, lead.end())
        # Keep coordinated scopes as one phrase. Twelve years across A, B and C
        # is insufficient evidence for twelve years in each individual area.
        phrase = JD_SCOPE_PHRASE.match(after, lead.end()) if side == "jd" else None
        qualifier_context = after
        header = headers.get(m.start())
        if header:
            scope, role = header
        elif (phrase and (not subject or phrase.end() > subject.end())
              and re.match(r"\s*(?:$|\.|(?:experience|expertise|required|preferred|desired|is)\b)", after[phrase.end():])):
            subject = phrase
            scope = term_key(phrase[0])
            qualifier_context = after[phrase.end():]
        elif subject:
            # Alternatives / combined durations cannot be allocated to a single subject.
            tail = after[subject.end():]
            if re.match(r"\s*(?:/|,|\band\b|\bor\b)", tail) and not re.match(
                r"\s*,?\s*(?:and\s+)?" + NUM + r"\s*\+?\s*years?\b", tail
            ):
                continue
            if re.match(r"\s+(?:education|coursework|studies|degree|warranty|contract)\b", tail):
                continue
            scope = SCOPES[term_key(subject[0])][0]
        elif (side == "jd" and JD_EXPERIENCE_FIELD.search(before)
              and re.match(r"^\s*(?:$|\.|(?:required|preferred|desired)\b)", after)):
            scope = "_overall"
        elif re.match(r"^\s*(?:of\s+)?(?:total|overall)\s+(?:professional\s+|work\s+)?experience\b", after):
            scope = "_overall"
        elif re.match(r"^\s*(?:of\s+)?(?:[\w-]+\s+){0,3}(?:experience|expertise)\b", after):
            # Keep the stated duration for auditing, but never compare unscoped durations.
            scope = "_unspecified"
            if re.search(r"\b(?:with|offering|bringing|having)\s+(?:(?:over|more than|at least)\s+)?$", before):
                for title in TITLES.finditer(before):
                    if re.fullmatch(r"\s+(?:with|offering|bringing|having)\s+(?:(?:over|more than|at least)\s+)?",
                                    before[title.end():]):
                        if not re.match(r"^.*?\bexperience\s+(?:in|with|as|using)\s+", after):
                            scope = SCOPES[term_key(title[0])][0]
        else:
            continue
        if re.search(r"\b(?:company|firm|organization|we|our team)\b.{0,45}$", before):
            continue
        low = number(m["low"])
        high = number(m["high"]) if m["high"] else None
        mode = status(before, qualifier_context, side)
        if mode == "excluded" or low > 60 or (high is not None and (high < low or high > 60)):
            continue
        if re.search(r"\b(?:up to|under|less than|maximum(?: of)?|twenty|thirty|forty|fifty)[ -]*$", before):
            continue
        # Include local trailing qualifiers ('3 years of accounting experience preferred').
        if side == "jd":
            tail = after[subject.end():] if subject else after
            if re.match(r"^\s*(?:(?:experience|expertise)\s*)?(?:(?:is|are)\s+)?not (?:required|needed)\b", tail):
                continue
            qual = re.match(r"^\s*(?:experience\s*)?(?:is\s+)?(" + PREF + "|" + REQ + r")\b", tail)
            if qual:
                mode = "preferred" if re.fullmatch(PREF, qual[1]) else "required"
        minimum = bool(m["plus"] or re.search(r"\bat least\s+$", before))
        facts.append(dict(scope=scope, years=low, upper=high, minimum=minimum, status=mode, span=m.span()))
        if header:
            facts[-1]["role"] = role
    return facts


def profile(value, side):
    text = clean(value)
    return dict(skills=mentions(text, side, "skill", SKILLS), titles=mentions(text, side, "title", TITLES),
                experience=experience(text, side))


def values(facts, mode=None):
    return {f["term"] for f in facts if mode is None or f["status"] == mode}


def fraction(present, requested):
    return len(present & requested) / len(requested) if present and requested else None


def compare(cv, jd):
    skills = values(cv["skills"])
    titles = values(cv["titles"])
    # A mention is evidence in the document; it need not be a held or target role.
    skill_overlap = fraction(skills, values(jd["skills"]))
    gaps = []
    for scope in {f["scope"] for f in jd["experience"]} - {"_unspecified"}:
        held = {f["years"] for f in cv["experience"] if f["scope"] == scope}
        asked = {f["years"] for f in jd["experience"] if f["scope"] == scope and f["status"] != "preferred"}
        if len(held) == len(asked) == 1:
            gaps.append(next(iter(held)) - next(iter(asked)))
    return dict(skill_mention_coverage=skill_overlap,
                required_skill_coverage=fraction(skills, values(jd["skills"], "required")),
                preferred_skill_coverage=fraction(skills, values(jd["skills"], "preferred")),
                title_mention_coverage=fraction(titles, values(jd["titles"])),
                comparable_experience_scopes=len(gaps), min_stated_years_difference=min(gaps, default=None))


def main():
    with (DATA / "prepared/pairs.csv").open(encoding="utf8", newline="") as f:
        rows = list(csv.DictReader(f))
    lookup = {(r["source"], int(r["record"])): r for r in rows}
    profiles = {"cv": {}, "jd": {}}
    for source in CHECKSUMS:
        with source_file(source, False).open(encoding="utf-8-sig", newline="") as f:
            for i, raw in enumerate(csv.DictReader(f), 1):
                row = lookup.get((source, i))
                if row is None:
                    continue
                for side, field in (("cv", "resume_text"), ("jd", "job_description_text")):
                    key = row[side + "_id"]
                    if key not in profiles[side]:
                        if key != content_id(raw[field]):
                            raise ValueError("Source ID mismatch")
                        profiles[side][key] = profile(raw[field], side)
    features = [dict(row, **compare(profiles["cv"][row["cv_id"]], profiles["jd"][row["jd_id"]])) for row in rows]
    out = DATA / "features"
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "pairs.csv", features, list(features[0]))
    (out / "profiles.json").write_text(json.dumps(profiles, ensure_ascii=False), encoding="utf8")
    report = {}
    for side, items in profiles.items():
        report[side] = {"documents": len(items), **{kind: sum(bool(p[kind]) for p in items.values())
                        for kind in ("skills", "titles", "experience")}}
        for kind in ("skills", "titles"):
            freq = Counter(family for p in items.values() for family in {f["family"] for f in p[kind]})
            report[side][kind + "_by_family"] = dict(sorted(freq.items()))
        report[side]["experience_with_scope"] = sum(any(f["scope"] != "_unspecified" for f in p["experience"])
                                                   for p in items.values())
    report["available_pairs"] = {k: sum(r[k] is not None for r in features)
                                 for k in features[0] if k not in rows[0]}
    result = json.dumps(report, indent=2)
    (out / "coverage.json").write_text(result + "\n", encoding="utf8")
    print(result)


if __name__ == "__main__":
    main()
