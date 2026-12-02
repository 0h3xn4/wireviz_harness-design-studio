# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Import an approved-parts list (CSV, TSV, JSON or XLSX) into the project's parts library (D-12).
An export of a parts program such as InvenTree is such a list: its IPN column is read as the part ID,
its Name or Description as the description, its MPN as the part number (D-165); the file is read
offline, nothing connects to a server.

The tool does not know any program's list format, so columns are mapped by header name (with
common aliases) and the meaning of the approval column is stated by you: values you list as
approved, pending or rejected. A status that is not in any of your lists is an error for that
row; the tool never guesses whether a part is approved. A column Tool or Crimp tool is read into
the tool of a contact part (the crimp tool or its setting, 1.7.0); other categories ignore it.
A column Link (also URL) is read into the part's web link (format 3: `https://` or `http://` only).
A column headed with the name of a rating (`contact_current_a`, `rated_voltage_v` ...) is read into
`Part.ratings` (D-193); a mass is read in grams unless the caller says another unit.
Preview first, apply as one undo step.
"""

import re
from dataclasses import dataclass, field

from pydantic import ValidationError

from harness_design_studio.core.commands import Op, Put, SetLibraryInfo
from harness_design_studio.core.ids import ID_RE
from harness_design_studio.core.imports import ImportError_
from harness_design_studio.core.model import Part, Project, evolve
from harness_design_studio.core.model.base import MAX_DEPTH_MM
from harness_design_studio.core.model.library import DEPTH_CATEGORIES, PART_CATEGORIES
from harness_design_studio.core.vcs.release import valid_date

Table = list[list[str]]

FIELDS: tuple[tuple[str, str], ...] = (
    ("id", "Part ID"), ("category", "Category"), ("manufacturer", "Manufacturer"),
    ("part_number", "Part number"), ("description", "Description"), ("specification", "Specification"),
    ("approval", "Approval status"), ("pin_count", "Pin count"), ("mass_g", "Mass (g)"),
    ("mass_per_m_g", "Mass per metre (g/m)"), ("mates_with", "Mating part ID"),
    ("tool", "Crimp tool"), ("conductors", "Conductors"), ("link", "Link"),
    ("depth_mm", "Depth (mm)"),
)  # fmt: skip
_ALIASES = {
    "id": (
        "ipn",
        "partipn",
        "internalpartnumber",
        "id",
        "partid",
        "part",
        "item",
        "ref",
    ),  # InvenTree: the IPN is the name people use, its "ID" is a database number
    "category": ("category", "type", "class", "kind"),
    "manufacturer": ("manufacturer", "mfr", "vendor", "supplier", "maker"),
    "part_number": ("partnumber", "pn", "mpn", "partno", "number"),
    "description": ("description", "desc", "name", "title"),
    "specification": ("specification", "spec", "standard"),
    "approval": ("approval", "status", "approvalstatus", "eppl", "approved", "qualification"),
    "pin_count": ("pincount", "pins", "contacts", "positions"),
    "mass_g": ("massg", "mass", "weightg", "weight"),
    "mass_per_m_g": ("masspermg", "gpm", "massperm", "weightperm"),
    "mates_with": ("mateswith", "mate", "mating", "matingpart"),
    "tool": ("tool", "crimptool", "crimpingtool", "crimpsetting"),
    "conductors": ("conductors", "conductorcount", "cores", "numberofconductors"),
    # a web page of the part (format 3, design of 3.0.0 section 4.1); InvenTree exports `Link`
    "link": ("link", "url", "weblink", "partlink", "parturl"),
    # the depth of a connector or backshell part, in millimetres (format 5, design of 5.0.0
    # section 4.2): `Depth`, `Depth (mm)`, `Connector depth`
    "depth_mm": ("depthmm", "depth", "connectordepth"),
}


@dataclass
class PartRow:
    row_number: int
    ok: bool
    message: str
    part_id: str = ""
    action: str = ""  # "added" | "updated" | "unchanged"
    # masses read in another unit than grams: (field, the cell as written, the value stored in g or g/m)
    converted: tuple[tuple[str, str, float], ...] = ()
    # the category as written, when the row is left out because it is not a harness part (a
    # resistor, a screw): such a row is not an error and does not stop the import
    left_out: str = ""


@dataclass
class PartsPlan:
    rows: list[PartRow] = field(default_factory=list)
    ops: list[Op] = field(default_factory=list)
    # values of the approval column that no --approved/--pending/--rejected names: as first
    # written -> rows (5.3.0: one line that names them, instead of an error per row only)
    unknown_approval: dict[str, int] = field(default_factory=dict)
    approval_column: bool = False  # the file has a column read as the approval

    @property
    def ok_count(self) -> int:
        return sum(r.ok for r in self.rows)

    @property
    def problems(self) -> list[PartRow]:
        """The rows with an error: they stop the import unless the bad rows are skipped."""
        return [r for r in self.rows if not r.ok and not r.left_out]

    @property
    def left_out(self) -> list[PartRow]:
        """The rows that are not harness parts (their category is none of `PART_CATEGORIES`)."""
        return [r for r in self.rows if r.left_out]

    @property
    def new_pending(self) -> int:
        """New parts that are pending only because the file says nothing about approval."""
        return 0 if self.approval_column else sum(r.ok and r.action == "added" for r in self.rows)

    def approval_text(self, heading: str = "") -> str:
        """What to do about the values of the approval column that have no meaning yet, or ''."""
        if not self.unknown_approval:
            return ""
        values = ", ".join(f"{v} ({n})" for v, n in self.unknown_approval.items())
        column = f"The column {heading}" if heading else "The approval column"
        return (
            f"{column} has values that you have not given a meaning: {values}. Say what each "
            "means with --approved VALUE, --pending VALUE or --rejected VALUE (repeat for each "
            "value). The tool never guesses an approval."
        )

    def no_approval_text(self) -> str:
        """The note when the file has no approval column, or ''."""
        n = self.new_pending
        if not n:
            return ""
        return (
            f"The file has no approval column, so the {n} new part{'' if n == 1 else 's'} "
            f"{'is' if n == 1 else 'are'} pending (not approved). A column headed Approval, "
            "Status or EPPL is read as the approval."
        )

    def left_out_text(self) -> str:
        """'3 rows left out: not a harness category (Capacitors 1, Resistors 2).' or ''."""
        if not self.left_out:
            return ""
        counts: dict[str, int] = {}
        for r in self.left_out:
            counts[r.left_out] = counts.get(r.left_out, 0) + 1
        what = ", ".join(
            f"{name} {n}" for name, n in sorted(counts.items(), key=lambda x: x[0].casefold())
        )
        n = len(self.left_out)
        return f"{n} row{'' if n == 1 else 's'} left out: not a harness category ({what})."


def guess_mapping(header: list[str]) -> dict[str, int]:
    norm = ["".join(ch for ch in h.lower() if ch.isalnum()) for h in header]
    if sum(h in _ALIASES["approval"] for h in norm) > 1:  # which one would be meant?
        raise ImportError_(
            "Two columns of the file are both about the approval status; keep only one."
        )
    out: dict[str, int] = {}
    used: set[int] = set()
    for key, _ in FIELDS:
        for alias in _ALIASES[key]:
            hit = next((i for i, h in enumerate(norm) if h == alias and i not in used), None)
            if hit is not None:
                out[key] = hit
                used.add(hit)
                break
    return out


MASS_UNITS_G: dict[str, float] = {"g": 1.0, "kg": 1000.0, "lb": 453.59237, "oz": 28.349523125}
# the ratings the rules of the tool read (`Part.ratings` keys); the key of the contact current is
# the one `config/derating.json` names (`contact_rating_key`) as well
RATING_KEYS: tuple[str, ...] = (
    "contact_current_a", "rated_voltage_v", "dielectric_withstand_v", "max_temp_c",
    "mating_cycles", "shield_insulated", "conductive_finish",
)  # fmt: skip
_RATING_PREFIX = re.compile(r"^ratings?_")


def _rating_name(heading: str) -> str:
    """A column heading as the name of a rating: `Contact current (A)` -> `contact_current_a`,
    `ratings.rated_voltage_v` -> `rated_voltage_v`."""
    name = re.sub(r"[^a-z0-9]+", "_", heading.casefold()).strip("_")
    return _RATING_PREFIX.sub("", name)


def rating_keys(project: Project) -> tuple[str, ...]:
    """The ratings a column may carry: those the rules read, and the key the derating
    configuration names for the contact current."""
    derating = project.config.get("derating")
    named = derating.values.get("contact_rating_key") if derating is not None else None
    return RATING_KEYS if not isinstance(named, str) or not named else (*RATING_KEYS, named)


def rating_columns(project: Project, header: list[str], mapping: dict[str, int]) -> dict[str, int]:
    """Columns headed with the name of a rating (and not already a field of `mapping`):
    rating key -> column index."""
    taken = set(mapping.values())
    keys = set(rating_keys(project))
    out: dict[str, int] = {}
    for i, h in enumerate(header):
        name = _rating_name(h)
        if i not in taken and name in keys and name not in out:
            out[name] = i
    return out


def _category_word(text: str) -> str:
    """`Connectors/D-Sub`, `Connectors/Contacts` and `Wires` as a program with category trees
    (InvenTree) exports them: the deepest step of the path that is one of the tool's categories or
    its plural, as that category (`Connectors/Contacts` is a contact, not a connector). Any other
    text is returned as it is (and then left out or refused, never guessed)."""
    steps = [x.strip().lower() for x in re.split(r"[/>|\\]", text)]
    for step in reversed(steps):
        word = step[:-1] if step.endswith("s") and step[:-1] in PART_CATEGORIES else step
        if word in PART_CATEGORIES:
            return str(word)
    return text.strip().lower()


def _leaf(text: str) -> str:
    """The last step of a category path as written: `Electronics/Passives/Resistors` -> `Resistors`."""
    steps = [x.strip() for x in re.split(r"[/>|\\]", text) if x.strip()]
    return steps[-1] if steps else text.strip()


def _words(values: list[str]) -> set[str]:
    return {v.strip().casefold() for v in values if v.strip()}


MAX_PIN_COUNT = 1000
_PLAIN = re.compile(r"[0-9]{1,15}(\.[0-9]{1,12})?")
_COMMA = re.compile(r"([0-9]{1,15}),([0-9]{1,12})")
_WHOLE = re.compile(r"[0-9]{1,6}(\.0+)?")


def _number(text: str) -> float | None:
    """A plain number: digits with a point, or with one decimal comma. Not 1e3, 1_0, -0, inf, a
    thousands separator (1,234 could be 1.234 or 1234) or digits of another script."""
    text = text.strip()
    if _PLAIN.fullmatch(text):
        return float(text)
    m = _COMMA.fullmatch(text)
    if m and len(m.group(2)) != 3:  # three digits after a comma: thousands or decimals?
        return float(f"{m.group(1)}.{m.group(2)}")
    return None


def _number_problem(text: str, label: str) -> str:
    if _COMMA.fullmatch(text.strip()):
        return f"{label} '{text}' could mean {text.replace(',', '.')} or a thousands separator; write it with a point"  # fmt: skip
    return f"{label} '{text}' is not a plain number (digits, with a point for decimals)"


def _field_message(exc: ValidationError) -> str:
    """The first problem of a part as 'Label: what is wrong', never the raw validation text."""
    labels = dict(FIELDS)
    err = exc.errors()[0]
    name = str(err["loc"][0]) if err["loc"] else "part"
    what = str(err["msg"]).removeprefix("Value error, ")
    return f"{labels.get(name, name)}: {what}"


def plan_parts_import(
    project: Project,
    table: Table,
    mapping: dict[str, int],
    *,
    approved: list[str],
    pending: list[str] | None = None,
    rejected: list[str] | None = None,
    default_category: str | None = None,
    mass_scale: float = 1.0,
) -> PartsPlan:
    """One result per data row. `approved`, `pending` and `rejected` say what the values of the
    approval column mean in YOUR list. `mass_scale` is the grams in one unit of the mass columns
    (1 for grams, see `MASS_UNITS_G`)."""
    ok_words, pend_words, rej_words = (
        _words(approved),
        _words(pending or []),
        _words(rejected or []),
    )
    overlap = (ok_words & rej_words) | (ok_words & pend_words) | (pend_words & rej_words)
    if overlap:
        raise ImportError_(
            f"'{sorted(overlap)[0]}' is listed under more than one of approved, pending and "
            "rejected; a value can mean only one of them."
        )
    plan = PartsPlan(approval_column="approval" in mapping)
    seen: dict[str, Part] = {}
    first_row: dict[str, int] = {}
    by_fold = {p.casefold(): p for p in project.parts}
    rating_cols = rating_columns(project, table[0] if table else [], mapping)
    for n, row in enumerate(table[1:], start=2):

        def cell(key: str, row: list[str] = row) -> str:
            i = mapping.get(key)
            return row[i].strip() if i is not None and i < len(row) else ""

        pid = cell("id") or cell("part_number")
        if not pid:
            plan.rows.append(PartRow(n, False, "The row has no part ID or part number"))
            continue
        if not ID_RE.fullmatch(pid) or pid.endswith("."):
            plan.rows.append(
                PartRow(
                    n,
                    False,
                    f"'{pid}' cannot be used as a part ID (letters, digits, - _ . and a letter first); put a usable ID in the ID column",
                    pid,
                )
            )
            continue
        if pid in first_row:
            plan.rows.append(
                PartRow(
                    n,
                    False,
                    f"'{pid}' is already in row {first_row[pid]} of this file; each part may appear once",
                    pid,
                )
            )
            continue
        clash = by_fold.get(pid.casefold())
        if clash is not None and clash != pid:
            plan.rows.append(
                PartRow(n, False, f"'{pid}' differs only in upper/lower case from '{clash}'", pid)
            )
            continue
        category = _category_word(cell("category") or default_category or "")
        old = seen.get(pid) or project.parts.get(pid)
        if category not in PART_CATEGORIES:
            if old is None and cell("category"):  # a resistor, a screw: not a harness part
                plan.rows.append(
                    PartRow(
                        n,
                        False,
                        f"Left out: '{cell('category')}' is not a harness category",
                        pid,
                        left_out=_leaf(cell("category")),
                    )
                )
                continue
            if old is None or cell("category"):
                shown = category or "(empty)"
                plan.rows.append(
                    PartRow(
                        n,
                        False,
                        f"Category '{shown}' is not one of {', '.join(PART_CATEGORIES)}",
                        pid,
                    )
                )
                continue
            category = old.category
        status = cell("approval").casefold()
        if not status:
            approval = old.approval if old is not None else "pending"
        elif status in ok_words:
            approval = "approved"
        elif status in rej_words:
            approval = "not_approved"
        elif status in pend_words:
            approval = "pending"
        else:
            known = next((v for v in plan.unknown_approval if v.casefold() == status), cell("approval"))  # fmt: skip
            plan.unknown_approval[known] = plan.unknown_approval.get(known, 0) + 1
            plan.rows.append(
                PartRow(
                    n,
                    False,
                    f"Approval status '{cell('approval')}' is not in your approved, pending or rejected lists; say what it means",
                    pid,
                )
            )
            continue
        changes: dict[str, object] = {
            "category": category,
            "approval": approval,
            "unverified": False,
        }
        problem = ""
        for key in (
            "manufacturer", "part_number", "description", "specification", "mates_with", "link",
        ):  # fmt: skip
            if cell(key):
                changes[key] = cell(key)
        if cell("tool") and category == "contact":  # only a contact part is crimped
            changes["tool"] = cell("tool")
        converted: list[tuple[str, str, float]] = []
        for key in ("mass_g", "mass_per_m_g"):
            if cell(key):
                value = _number(cell(key))
                if value is None:
                    problem = problem or _number_problem(cell(key), dict(FIELDS)[key])
                elif mass_scale != 1.0:
                    value = round(value * mass_scale, 9)
                    converted.append((key, cell(key), value))
                changes[key] = value
        new_ratings: dict[str, float] = {}
        for name, col in rating_cols.items():
            text = row[col].strip() if col < len(row) else ""
            if not text:
                continue
            value = _number(text)
            if value is None:
                problem = problem or _number_problem(text, name)
            else:
                new_ratings[name] = value
        if new_ratings:
            changes["ratings"] = {**(old.ratings if old is not None else {}), **new_ratings}
        if cell("pin_count"):
            text = cell("pin_count")
            if _WHOLE.fullmatch(text) and 1 <= float(text) <= MAX_PIN_COUNT:
                changes["pin_count"] = int(float(text))
            else:
                problem = problem or (
                    f"Pin count '{text}' is not a whole number from 1 to {MAX_PIN_COUNT}"
                )
        if cell("depth_mm"):  # a connector or backshell part only: the model refuses another
            text = cell("depth_mm")
            depth = _number(text)
            if depth is None or not 0 < depth <= MAX_DEPTH_MM:
                problem = problem or (
                    f"Depth '{text}' is not a number of millimetres above 0 and at most "
                    f"{MAX_DEPTH_MM:g}"
                )
            elif category not in DEPTH_CATEGORIES:
                problem = problem or (
                    f"Only a connector or backshell part has a depth; {pid} is a part of "
                    f"category {category}"
                )
            else:
                changes["depth_mm"] = depth
        if cell("conductors") and category == "wire":  # only a wire part has conductors
            text = cell("conductors")
            if _WHOLE.fullmatch(text) and 1 <= float(text) <= 64:
                changes["conductors"] = int(float(text))
            else:
                problem = problem or f"Conductors '{text}' is not a whole number from 1 to 64"
        if problem:
            plan.rows.append(PartRow(n, False, problem, pid))
            continue
        try:
            part = evolve(old, **changes) if old is not None else Part(id=pid, **changes)  # type: ignore[arg-type]
        except ValidationError as exc:
            plan.rows.append(PartRow(n, False, _field_message(exc), pid))
            continue
        except ValueError as exc:
            plan.rows.append(PartRow(n, False, str(exc).splitlines()[0][:120], pid))
            continue
        seen[pid] = part
        first_row[pid] = n
        by_fold.setdefault(pid.casefold(), pid)
        action = "added" if old is None else "unchanged" if old == part else "updated"
        plan.rows.append(PartRow(n, True, "", pid, action, tuple(converted)))
    for k, prow in enumerate(plan.rows):  # a mating part must exist (now or after this import)
        cand = seen.get(prow.part_id or "") if prow.ok else None
        if cand is not None and cand.mates_with and cand.mates_with not in {*project.parts, *seen}:
            plan.rows[k] = PartRow(
                prow.row_number,
                False,
                f"Mating part '{cand.mates_with}' is not in the library or in this file",
                prow.part_id,
            )
    good = {r.part_id for r in plan.rows if r.ok and r.action != "unchanged"}
    plan.ops = [Put("parts", part) for part in seen.values() if part.id in good]
    return plan


def library_ops(
    project: Project,
    *,
    name: str | None = None,
    version: str | None = None,
    source: str | None = None,
    date: str | None = None,
) -> list[Op]:
    """Operations that record where the library comes from; fields left as None stay as they are.
    A bad value raises ImportError_ before anything changes; only a bad date gets the date message."""
    given = {k: v for k, v in (("name", name), ("version", version), ("source", source), ("date", date)) if v is not None}  # fmt: skip
    if not given:
        return []
    if date is not None and not valid_date(date):
        raise ImportError_("The library date must be written YYYY-MM-DD (for example 2026-10-08).")
    for key, value in given.items():  # say which field is wrong, and what is wrong with it
        try:
            evolve(project.library_info, **{key: value})
        except ValidationError as exc:
            what = str(exc.errors()[0]["msg"]).removeprefix("Value error, ")
            raise ImportError_(f"The library {key} is not acceptable: {what}.") from exc
    info = evolve(project.library_info, **given)
    return [] if info == project.library_info else [SetLibraryInfo(info)]


def describe_library(project: Project) -> str:
    """One line for people: name, version, source and date of the library."""
    i = project.library_info
    parts = [f"{i.name} (version {i.version})"]
    parts.append(f"source: {i.source}" if i.source else "source: not recorded")
    parts.append(f"data of {i.date}" if i.date else "date: not recorded")
    return ", ".join(parts)
