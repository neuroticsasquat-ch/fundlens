"""Contributor normalization and the contributor key (spec §6.1–§6.2).

Resolution runs over contributor keys, not contributions: the exact normalized tuple (name, ZIP5,
employer, occupation) a contribution reports. Normalizing is what makes two spellings of one
contributor string one key, so it removes only what never tells two people apart: case, accents,
punctuation, spacing, a title, a generational or professional suffix, and an employer's legal form
or alias. Anything else, a middle initial against a middle name among them, is left to linkage.

The normalizers are pure functions of their input (the alias table they read is a packaged file,
loaded once). `register` makes them DuckDB functions, so the silver SQL applies them to each
distinct value once rather than to every contribution row.

`organization_key` (spec §4, ADR-0011) groups an organization's receipts by the same employer
rule: no linkage, so two spellings share a key or they are two organizations. `is_organization_name`
(spec §4, NEU-2132) decides whether a row FEC filed with no entity type is an organization's;
`is_payee_organization_name` (every-FEC-dollar spec §5.4, NEU-2541) decides it for a payee, and
`has_strict_legal_suffix` (NEU-2580) whether a payee's name outranks a filed IND or CAN.
"""

import re
import unicodedata
from dataclasses import dataclass
from functools import cache
from importlib.resources import files as package_files
from typing import cast

import duckdb
import nameparser
import yaml
from duckdb.func import FunctionNullHandling

# Dropped from a name. nameparser reads a title it knows ahead of the given name or after the
# family comma; one it misses ('SMITH, JOHN DR') lands in the middle name, whence this drops it.
TITLES = frozenset({"MR", "MRS", "MS", "MISS", "DR"})
# Kept as the name's suffix and out of its key. nameparser finds these and more itself; these are
# also taken out of a middle name it left them in.
SUFFIXES = frozenset({"JR", "SR", "II", "III", "IV", "MD", "ESQ", "PHD"})


def clean(raw: str) -> str:
    """`raw` uppercased, accents folded and spacing collapsed, a separator (hyphen, slash,
    ampersand, comma) made a space and any other punctuation deleted: 'Muñoz-Díaz, José' is
    'MUNOZ DIAZ JOSE', and 'J.P.' is 'JP'."""
    folded = unicodedata.normalize("NFKD", raw).encode("ascii", "ignore").decode("ascii")
    spaced = re.sub(r"[-/&,]", " ", folded.upper())
    return " ".join(re.sub(r"[^A-Z0-9\s]", "", spaced).split())


def _unspaced(value: str) -> str:
    return value.replace(" ", "")


# An employer or occupation that names no employer or occupation, as filers write it: null. Matched
# with spaces ignored, so 'SELFEMPLOYED' and 'NOT-EMPLOYED' are among them.
NO_VALUE = frozenset(
    _unspaced(clean(value))
    for value in [
        "SELF-EMPLOYED",
        "SELF EMPLOYED",
        "SELF",
        "RETIRED",
        "NOT EMPLOYED",
        "NONE",
        "N/A",
        "INFORMATION REQUESTED",
        "INFORMATION REQUESTED PER BEST EFFORTS",
    ]
)
# An employer's legal form, stripped from its end: 'SPACE EXPLORATION TECHNOLOGIES CORP.'.
LEGAL_FORMS = frozenset(
    {"INC", "INCORPORATED", "LLC", "CORP", "CORPORATION", "LTD", "LIMITED", "CO", "COMPANY"}
)


@dataclass(frozen=True)
class Name:
    """A contributor's name in parts, each cleaned (`clean`) and None when absent."""

    first: str | None
    middle: str | None
    last: str | None
    suffix: str | None

    @property
    def norm(self) -> str:
        """The name as its contributor key spells it, 'LAST, FIRST MIDDLE': no title or suffix,
        so a JR and a SR of one name share it ('' for no name at all)."""
        given = " ".join(part for part in (self.first, self.middle) if part)
        return ", ".join(part for part in (self.last, given) if part)


def normalize_name(raw: str | None) -> Name:
    """`raw`, as FEC writes it ('MARLOWE, AUGUSTINE R. MR.'), parsed into its parts by
    nameparser, the title dropped and the suffix set apart."""
    if raw is None:
        return Name(None, None, None, None)
    parsed = nameparser.parse(raw)
    middle: list[str] = []
    suffix = clean(parsed.suffix).split()
    for token in clean(parsed.middle).split():
        if token in SUFFIXES:
            suffix.append(token)
        elif token not in TITLES:
            middle.append(token)
    return Name(
        first=clean(parsed.given) or None,
        middle=" ".join(middle) or None,
        last=clean(parsed.family) or None,
        suffix=" ".join(suffix) or None,
    )


def zip5(raw: str | None) -> str | None:
    """The five-digit ZIP a ZIP or ZIP+4 begins with ('902501234' is '90250'); None for anything
    else, a foreign postal code or the placeholder '00000' among them."""
    if raw is None:
        return None
    found = re.match(r"\s*(\d{5})", raw)
    if found is None or found[1] == "00000":
        return None
    return found[1]


def _strip_legal_forms(employer: str) -> str:
    words = employer.split()
    while len(words) > 1 and words[-1] in LEGAL_FORMS:
        words.pop()
    return " ".join(words)


def _employer_base(raw: str) -> str | None:
    """`raw` cleaned, nulled when it names no employer, and its legal form stripped."""
    employer = clean(raw)
    if _unspaced(employer) in NO_VALUE or employer in LEGAL_FORMS:
        return None
    return _strip_legal_forms(employer) or None


def _alias_map(document: object) -> dict[str, str]:
    if not isinstance(document, dict):
        raise ValueError("aliases.yaml must map each canonical employer to its spellings")
    aliases: dict[str, str] = {}
    for canonical, spellings in cast(dict[object, object], document).items():
        if not isinstance(canonical, str) or not isinstance(spellings, list):
            raise ValueError(f"aliases.yaml: {canonical!r} must map to a list of spellings")
        if _employer_base(canonical) != canonical:
            raise ValueError(f"aliases.yaml: {canonical!r} is not written as it normalizes")
        for spelling in cast(list[object], spellings):
            base = _employer_base(str(spelling))
            if base is None or base == canonical:
                raise ValueError(f"aliases.yaml: {spelling!r} under {canonical!r} aliases nothing")
            if aliases.setdefault(base, canonical) != canonical:
                raise ValueError(f"aliases.yaml: {spelling!r} is under two employers")
    return aliases


@cache
def employer_aliases() -> dict[str, str]:
    """`aliases.yaml`: each spelling of a top employer, normalized, to its canonical name."""
    text = package_files("fundlens.resolve").joinpath("aliases.yaml").read_text()
    return _alias_map(yaml.safe_load(text))


def normalize_employer(raw: str | None) -> str | None:
    """`raw` cleaned, its legal form stripped and its alias resolved ('Space Exploration
    Technologies Corp.' is 'SPACEX'); None when it names no employer ('SELF-EMPLOYED')."""
    if raw is None:
        return None
    base = _employer_base(raw)
    if base is None:
        return None
    return employer_aliases().get(base, base)


def organization_key(raw: str | None) -> str | None:
    """The organization key (spec §4, ADR-0011): `raw`, an organization's reported name, as
    `normalize_employer` spells it ('KOCH INDUSTRIES, INC.' is 'KOCH INDUSTRIES', and 'Space
    Exploration Technologies Corp.' is 'SPACEX' by alias), or, when that names no employer ('NONE',
    'N/A'), the cleaned name itself, so the receipt keeps a key; None for no name at all."""
    if raw is None:
        return None
    return normalize_employer(raw) or clean(raw) or None


# The blank-entity-type classifier's lists: the 2024 measurement's rule V8
# (docs/measurements/organization-money-2024.md, Q5), 99.66% row precision and 97.99% row recall on
# 2024's filled entity types. Change them only by measuring again. A legal suffix that ends people's
# names ('COX, JOHN T. MR. III PC', 'PERRETT, LP') is not strict: CO, COMPANY, PC and LP are out.
STRICT_LEGAL_SUFFIXES = frozenset(
    {"INC", "LLC", "CORP", "LTD", "LLP", "PLLC", "INCORPORATED", "CORPORATION", "LIMITED"}
)
# The words whose row precision, counted only in a segment of two tokens or more, was 98% or more.
ORGANIZATION_WORDS = frozenset(
    {
        "UNION",
        "INTERNATIONAL",
        "INTL",
        "LEAGUE",
        "FEDERATION",
        "PARTNERSHIP",
        "PARTNERS",
        "INSTITUTE",
        "INDUSTRIES",
        "SOCIETY",
        "HOSPITAL",
        "SCHOOL",
        "ASSN",
        "FUND",
        "COALITION",
        "ENTERPRISES",
    }
)


def _name_tokens(raw: str) -> list[str]:
    """`raw` uppercased, periods and apostrophes deleted ('L.L.C.' is 'LLC') and split on every
    other run of non-alphanumerics, as the measurement's SQL tokenizes it."""
    return re.sub(r"[^A-Z0-9]+", " ", re.sub(r"[.']", "", raw.upper())).split()


def is_organization_name(raw: str | None) -> bool:
    """Whether `raw`, a name FEC filed with a blank entity type, is an organization's (spec §4).
    FEC fills ENTITY_TP only on electronic filings since April 2002, so on paper filings and in
    older cycles the name alone tells an organization's gift from a person's. A filled entity type
    is never second-guessed: this is never asked about one.

    An organization's name has no comma ('FUTURE FORWARD USA ACTION'), ends in a strict legal
    suffix ('ACME HOLDINGS, L.L.C.'), or has a comma-separated part of two words or more holding an
    organization word ('NEA ADVOCACY FUND, ASSOCIATION'); a word alone in its part is a person's
    surname or given name ('BANK, LISSY'). No name, or one of no words, is not an organization."""
    if raw is None:
        return False
    tokens = _name_tokens(raw)
    if not tokens:
        return False
    if "," not in raw or tokens[-1] in STRICT_LEGAL_SUFFIXES:
        return True
    for segment in raw.split(","):
        words = _name_tokens(segment)
        if len(words) >= 2 and ORGANIZATION_WORDS.intersection(words):
            return True
    return False


# The payee classifier's own suffixes (every-FEC-dollar spec §5.4, NEU-2541): the forms a firm's
# name ends in that `STRICT_LEGAL_SUFFIXES` leaves out, as committees write their payees
# ('VERDOLINO & LOWEY, P.C.', 'CHAIN BRIDGE BANK, N.A.', '… & ASSOCIATES'), and two typos of INC
# and LLC ('MERKLE RESPONSE SERVICES ,LNC', 'IMAGE DIRECT,LLN'). A payee is paid by a committee, so
# a PC, CO or LP at its end is a firm's far more often than in `indiv`, where it ends people's
# names. NEU-2566 added LP and five more typos ('CIVIS ANALYTICS, ICN', 'TRILOGY INTERACTIVE,
# LLCQ', '…, LLX', '…, LL', '…,LIC'). NEU-2567 added PLLP ('LOCKRIDGE, GRINDAL, NAUEN, P.L.L.P.'),
# left out of the strict list since the contributor classifier reads that list too. CPA and BANK
# are out: on 2018's filed rows CPA ends people's names a third of the time ('BLACKMAN, PERRY
# CPA'), and BANK ends no name filed as an organization's that V8 misses. A strict legal suffix
# inside a name ('SCRP MEDIA, INC. MEDIA') is not read either (NEU-2570): filers type IND on
# firms ('INC, ON MESSAGE'), and organization dollars are 87.63% of the filed dollars it moves.
# NEU-2571 added ASSOC and ASSOCS, ASSOCIATES abbreviated ('GREER, MARGOLIS, MITCHELL, BURNS &
# ASSOC'): 99.96% and 100% organization dollars over 2010-2018's filed rows.
# Change them only by measuring again (docs/measurements/payee-names-2018.md).
PAYEE_SUFFIXES = frozenset(
    {
        "PC",
        "PA",
        "NA",
        "PAC",
        "PLC",
        "CO",
        "COMPANY",
        "ASSOCIATES",
        "ASSOC",
        "ASSOCS",
        "GROUP",
        "LP",
        "PLLP",
        "LNC",
        "LLN",
        "ICN",
        "LLCQ",
        "LLX",
        "LL",
        "LIC",
    }
)
# Words a firm's name goes on after: its suffix is the word before ('DEMOCRACY ENGINE, INC. PAC',
# 'IMPREMEDIA OPERATING COMPANY, LLC DBA LA OPINION').
_PAYEE_SUFFIX_FOLLOWERS = frozenset({"PAC", "DBA"})
# An article a firm's name is inverted to end on: its suffix is the word before ('SAHL COMPANY,
# THE'; NEU-2570, 98.39% organization dollars over 2012-2018's filed rows). Only at the end.
_PAYEE_TRAILING_ARTICLE = "THE"
# N and A at a name's end split by a comma alone ('CHAIN BRIDGE BANK, N,A'). Split by a slash they
# are the N/A placeholder ('OTHER, N/A'), which filers type as a person's name.
_COMMA_SPLIT_NA = re.compile(r"[^A-Z0-9]N\s*,\s*A\W*$")


def _payee_name_tokens(raw: str) -> list[str]:
    """`raw` tokenized as `_name_tokens` does, then read as a payee's (NEU-2566): a comma-split N,A
    at its end is NA, P and C split by a space at its end are PC (NEU-2570), and a last word that
    is CO fused to a strict legal suffix is CO and that suffix ('FLANAGAN,FULKERSON&CO.LLC' is …
    CO LLC, its period having been deleted)."""
    tokens = _name_tokens(raw)
    if len(tokens) >= 3 and tokens[-2:] == ["N", "A"] and _COMMA_SPLIT_NA.search(raw.upper()):
        tokens[-2:] = ["NA"]
    # P and C split by a space at the end are PC ('LATTIMORE BLACK MORGAN & CAIN, P. C.';
    # NEU-2570, no filed person's dollar over 2012-2018).
    if len(tokens) >= 3 and tokens[-2:] == ["P", "C"]:
        tokens[-2:] = ["PC"]
    if tokens and tokens[-1].startswith("CO") and tokens[-1][2:] in STRICT_LEGAL_SUFFIXES:
        tokens[-1:] = ["CO", tokens[-1][2:]]
    return tokens


def payee_suffix(raw: str | None) -> str | None:
    """The suffix that makes `raw`, a payee's name, a firm's: its last word, the word before a
    trailing THE ('SAHL COMPANY, THE' is 'COMPANY'), or a word before a PAC or DBA, when that is a
    strict legal suffix or a payee suffix ('CHAIN BRIDGE BANK, N.A.' and 'CHAIN BRIDGE BANK, N,A'
    are 'NA'); None when there is none. It reads the words `_payee_name_tokens` gives."""
    if raw is None:
        return None
    tokens = _payee_name_tokens(raw)
    ends = [tokens[-1]] if tokens else []
    if len(tokens) >= 3 and tokens[-1] == _PAYEE_TRAILING_ARTICLE:
        ends.append(tokens[-2])
    ends += [tokens[i - 1] for i in range(1, len(tokens)) if tokens[i] in _PAYEE_SUFFIX_FOLLOWERS]
    for end in ends:
        if end in STRICT_LEGAL_SUFFIXES or end in PAYEE_SUFFIXES:
            return end
    return None


def is_payee_organization_name(raw: str | None) -> bool:
    """Whether `raw`, a payee's name FEC filed with a blank entity type, is an organization's
    (every-FEC-dollar spec §5.4): `is_organization_name` says so, or it has a payee suffix
    (`payee_suffix`). The contributor classifier is left as V8 measured it, since receipts and
    resolution read it; this one reads spending's payees, where firms written with a comma and a
    P.C., N.A. or PAC ('VERDOLINO & LOWEY, P.C.') are common and its comma rule took them for
    persons."""
    return is_organization_name(raw) or payee_suffix(raw) is not None


def has_strict_legal_suffix(raw: str | None) -> bool:
    """Whether `raw`'s last word is a strict legal suffix ('CENTRUM GBF LLC', 'MARKET STRATEGIES,
    INC.'): the one reading of a payee's name that outranks a filed IND or CAN (every-FEC-dollar
    spec §5.4, NEU-2580). Filers type IND on firms (the RNC's 2004 vendors), and no person's name
    ends in one, as V8 measured the list on 2024's `indiv`. Measured on every cycle's payees on
    2026-11-29 (docs/measurements/payee-names-2018.md): none of the largest names it moves is a
    person's. A bare surname a filer typed IND ('SHEA') stays a person's."""
    if raw is None:
        return False
    tokens = _name_tokens(raw)
    return bool(tokens) and tokens[-1] in STRICT_LEGAL_SUFFIXES


def normalize_occupation(raw: str | None) -> str | None:
    """`raw` cleaned; None when it names no occupation ('RETIRED', 'N/A')."""
    if raw is None:
        return None
    occupation = clean(raw)
    if not occupation or _unspaced(occupation) in NO_VALUE:
        return None
    return occupation


def contributor_key(
    name_norm: str, zip5: str | None, employer_norm: str | None, occupation_norm: str | None
) -> str:
    """The contributor key: the four normalized values joined by '|', an absent one empty
    ('MARLOWE, AUGUSTINE|90250|ASTRAX|CEO'). No normalized value holds a '|', so the key reads
    back unambiguously. sql/silver/04_contribution.sql spells the same key in SQL."""
    return "|".join(part or "" for part in (name_norm, zip5, employer_norm, occupation_norm))


NAME_TYPE = "STRUCT(first VARCHAR, middle VARCHAR, last VARCHAR, suffix VARCHAR, norm VARCHAR)"


def _name_struct(raw: str | None) -> dict[str, str | None]:
    name = normalize_name(raw)
    return {
        "first": name.first,
        "middle": name.middle,
        "last": name.last,
        "suffix": name.suffix,
        "norm": name.norm,
    }


def register(con: duckdb.DuckDBPyConnection) -> None:
    """Make the normalizers DuckDB functions on `con`: `normalize_name` (a struct of the `Name`
    parts and its `norm`), `zip5`, `normalize_employer`, `normalize_occupation`,
    `organization_key`, `is_organization_name`, `is_payee_organization_name` and
    `has_strict_legal_suffix`. They see a NULL
    as None, so a NULL name is a struct of NULL parts with an empty `norm`, and no
    organization's."""
    udfs = (
        ("normalize_name", _name_struct, NAME_TYPE),
        ("zip5", zip5, "VARCHAR"),
        ("normalize_employer", normalize_employer, "VARCHAR"),
        ("normalize_occupation", normalize_occupation, "VARCHAR"),
        ("organization_key", organization_key, "VARCHAR"),
        ("is_organization_name", is_organization_name, "BOOLEAN"),
        ("is_payee_organization_name", is_payee_organization_name, "BOOLEAN"),
        ("has_strict_legal_suffix", has_strict_legal_suffix, "BOOLEAN"),
    )
    for name, function, returns in udfs:
        # DuckDB's stub leaves one overload's return type unknown.
        con.create_function(  # pyright: ignore[reportUnknownMemberType]
            name, function, ["VARCHAR"], returns, null_handling=FunctionNullHandling.SPECIAL
        )
