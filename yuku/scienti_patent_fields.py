"""Applicants, filing date and jurisdiction of ScienTI patents for Kahi.

CvLAC declares the applicant ("Nombre del solicitante de la patente") and an
"Institución" that is often the patent office (SIC, USPTO, INPI...); GrupLAC
declares the holder ("Nombre del titular"). These helpers turn the free-text
values of one occurrence into the Kahi patent fields:

* ``applicants``: ``[{"name", "source", "provenance"[, "type"]}]``. Patent
  offices and placeholders are dropped, several co-holders written in one value
  are split only when every part reads as an organization, and a value is a
  ``person`` only when it matches an author of the same record. Names are not
  resolved here: Kahi resolves them against its affiliations.
* ``date_filed`` / ``year_filed``: the CvLAC presentation date, which agrees with
  the filing date of the office for most patents. The GrupLAC year is a
  declared product year and is not used.
* ``jurisdiction``: ISO 3166-1 alpha-2 code of the declared country.
* the registration number as an ``external_ids`` entry.
* ``institution``: the CvLAC "Institución" when it is not a patent office; it
  becomes an affiliation evidence of the CvLAC owner.
"""

from __future__ import annotations

from datetime import datetime
import re
from typing import Any, Iterable
from unicodedata import normalize
from zoneinfo import ZoneInfo

BOGOTA = ZoneInfo("America/Bogota")
PATENT_CONTRACT_FIELDS = ("applicants", "date_filed", "year_filed", "jurisdiction")

COUNTRY_CODES = {
    "afganistan": "AF", "albania": "AL", "alemania": "DE", "angola": "AO",
    "antartica": "AQ", "argelia": "DZ", "argentina": "AR", "australia": "AU",
    "belgica": "BE", "bolivia": "BO", "brasil": "BR", "brazil": "BR",
    "britsh indian ocean": "IO", "british indian ocean": "IO", "brunei": "BN",
    "bulgaria": "BG", "canada": "CA", "chile": "CL", "china": "CN",
    "colombia": "CO", "corea del sur": "KR", "costa rica": "CR", "cuba": "CU",
    "dinamarca": "DK", "ecuador": "EC", "el salvador": "SV",
    "emiratos arabes unidos": "AE", "espana": "ES", "estados unidos": "US",
    "estados unidos de america": "US", "filipinas": "PH", "finlandia": "FI",
    "francia": "FR", "guatemala": "GT", "honduras": "HN", "india": "IN",
    "inglaterra": "GB", "israel": "IL", "italia": "IT", "japon": "JP",
    "mexico": "MX", "nicaragua": "NI", "nigeria": "NG", "noruega": "NO",
    "nueva zelanda": "NZ", "paises bajos": "NL", "panama": "PA",
    "paraguay": "PY", "peru": "PE", "polonia": "PL", "portugal": "PT",
    "puerto rico": "PR", "reino unido": "GB", "republica checa": "CZ",
    "republica de china": "TW", "republica dominicana": "DO", "rusia": "RU",
    "serbia": "RS", "singapur": "SG", "sudafrica": "ZA", "suecia": "SE",
    "suiza": "CH", "taiwan": "TW", "uruguay": "UY", "venezuela": "VE",
    "vietnam": "VN", "zimbabue": "ZW",
}

# Matched against key(value): lowercase ASCII words separated by one space.
OFFICE_RE = re.compile(
    r"\bpropr?ie?dade? (industrial|intelectual)\b"
    r"|\bintellectual propr?|\bindustrial property\b"
    r"|\bpatent( and)? trademark\b|\btrademark office\b|\bpatent office\b"
    r"|\bpatent cooperation treaty\b|\bunited stated? patent\b"
    r"|\bregist(ro|er) (de la propiedad|of patents)\b"
    r"|\b(departamento|instituto nacional) de patentes\b"
    r"|\boficina (espanola|europea|cubana|internacional) de\b"
    r"|\bpatentes( y)? marcas\b|\bmarcas( y)? patentes\b"
    r"|\bsuperintendencia de industria y comercio\b"
    r"|\bdireccion nacional de derechos? de autor\b"
    r"|\b(ompi|wipo|inpi|impi|oepm|uspto|nipo|kipo|indecopi|patentscope|sic)\b"
    r"|\bs i c\b"
)
PLACEHOLDER_RE = re.compile(r"(jos )?patentes?( na pratica)?( \d+)?")
LABEL_RE = re.compile(r"^\s*nombre del solicitante de la patente\s*:?\s*", re.I)
PERCENT_RE = re.compile(r"\(?\s*\d{1,3}(?:[.,]\d+)?\s*%\s*\)?")
# " - " is left out: it joins aliases, acronyms, campuses and parent bodies
# far more often than co-holders ("Corporación ... - Corporación Biotec").
PARTY_SEPARATOR_RE = re.compile(r"\s*[;,/]\s*|\s+(?:y|&|and)\s+", re.I)
ORG_HEADS = {
    "academia", "academy", "agencia", "alcaldia", "armada", "asociacion",
    "association", "banco", "camara", "center", "centre", "centro", "clinica",
    "colegio", "college", "comite", "compania", "company", "consejo",
    "consorcio", "cooperativa", "corporacion", "corporation", "council",
    "departamento", "ejercito", "empresa", "escuela", "facultad",
    "federacion", "foundation", "fuerza", "fundacion", "gobernacion",
    "grupo", "hospital", "industria", "industrias", "institucion",
    "institute", "instituto", "laboratorio", "laboratorios", "ministerio",
    "ministry", "organizacion", "organization", "parque", "policia",
    "politecnico", "polytechnic", "pontificia", "school", "secretaria",
    "servicio", "sociedad", "society", "tecnologico", "unidad", "universidad",
    "universidade", "universitat", "university",
}
LEGAL_SUFFIX_RE = re.compile(
    r"\b(s a s|sas|s a|sa|ltda|limitada|e s p|esp|inc|llc|corp|ltd|gmbh|bic"
    r"|s l|srl|s r l|spa|n v|b v|plc|ag)$"
)


def key(value: Any) -> str:
    """Lowercase ASCII words separated by single spaces."""
    text = normalize("NFKD", str(value or ""))
    text = "".join(char for char in text if not 0x300 <= ord(char) <= 0x36F)
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text.lower()).split())


def clean_party(value: Any) -> str:
    text = LABEL_RE.sub("", str(value or ""))
    text = PERCENT_RE.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip(" ,.;:-")


def is_ip_office(value: Any) -> bool:
    return bool(OFFICE_RE.search(key(value)))


def is_placeholder(value: Any) -> bool:
    return bool(PLACEHOLDER_RE.fullmatch(key(value)))


def jurisdiction_code(country: Any) -> str | None:
    return COUNTRY_CODES.get(key(country))


def filing_date(value: Any) -> tuple[int | None, int | None]:
    """Epoch (Bogotá midnight) and year of an explicit YYYY-MM-DD date."""
    match = re.match(r"\s*(\d{4})-(\d{2})-(\d{2})", str(value or ""))
    if not match:
        return None, None
    try:
        parsed = datetime(*(int(part) for part in match.groups()), tzinfo=BOGOTA)
    except ValueError:
        return None, None
    return int(parsed.timestamp()), parsed.year


def org_like(value: Any) -> bool:
    normalized = key(value)
    if not normalized:
        return False
    return normalized.split()[0] in ORG_HEADS or bool(LEGAL_SUFFIX_RE.search(normalized))


def split_parties(value: str) -> list[str]:
    parts = [part.strip(" ,.;:-") for part in PARTY_SEPARATOR_RE.split(value)]
    return [part for part in parts if part]


def _name_tokens(value: Any) -> set[str]:
    return {token for token in key(value).split() if len(token) >= 3}


def _matches_author(value: str, author_names: Iterable[str]) -> bool:
    tokens = _name_tokens(value)
    if len(tokens) < 2:
        return False
    return any(len(tokens & _name_tokens(name)) >= 2 for name in author_names)


def parties(value: str, author_names: Iterable[str] = ()) -> list[tuple[str, str]]:
    """``(name, type)`` pairs of one declared value; type is "person" or "".

    The value is split only when every part is an organization or an author
    of the record; otherwise it stays whole, and it is a person only when it
    matches an author.
    """
    names = [name for name in author_names if name]
    parts = split_parties(value)
    if len(parts) > 1:
        typed = []
        for part in parts:
            if org_like(part):
                typed.append((part, ""))
            elif _matches_author(part, names):
                typed.append((part, "person"))
            else:
                break
        else:
            return typed
    if not org_like(value) and _matches_author(value, names):
        return [(value, "person")]
    return [(value, "")]


def applicant_entries(
    record: dict[str, Any], source_kind: str, author_names: Iterable[str] = ()
) -> list[dict[str, Any]]:
    author_names = list(author_names)
    entries: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    def add(name: str, party_type: str = "") -> None:
        identity = (key(name), party_type)
        if not identity[0] or identity in seen:
            return
        seen.add(identity)
        entry = {"name": name, "source": "minciencias", "provenance": source_kind}
        if party_type:
            entry["type"] = party_type
        entries.append(entry)

    for field in ("applicant", "holder"):
        value = clean_party(record.get(field))
        if not value or is_ip_office(value) or is_placeholder(value):
            continue
        for name, party_type in parties(value, author_names):
            add(name, party_type)
    return entries


def institution_name(record: dict[str, Any]) -> str | None:
    value = clean_party(record.get("affiliation"))
    if not value or is_ip_office(value) or is_placeholder(value):
        return None
    return value


def registration_external_id(record: dict[str, Any]) -> dict[str, Any] | None:
    value = str(record.get("registration_number") or "").strip()
    if not value:
        return None
    return {"provenance": "minciencias", "source": "registration_number", "id": value}


def patent_fields(
    record: dict[str, Any], source_kind: str, author_names: Iterable[str] = ()
) -> dict[str, Any]:
    """Kahi patent fields of one normalized CvLAC or GrupLAC occurrence."""
    date_filed, year_filed = (
        filing_date(record.get("presentation_date")) if source_kind == "cvlac" else (None, None)
    )
    registration = registration_external_id(record)
    return {
        "applicants": applicant_entries(record, source_kind, author_names),
        "date_filed": date_filed,
        "year_filed": year_filed,
        "jurisdiction": jurisdiction_code(record.get("country")),
        "external_ids": [registration] if registration else [],
        "institution": institution_name(record),
    }


def merge_applicants(*values: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for entries in values:
        for entry in entries or []:
            identity = (
                key(entry.get("name")), str(entry.get("type") or ""),
                str(entry.get("provenance") or ""),
            )
            if identity[0] and identity not in seen:
                seen.add(identity)
                output.append(dict(entry))
    return output


def merge_filing(left: dict[str, Any], right: dict[str, Any]) -> tuple[Any, Any]:
    """Earliest declared filing date wins; its year goes with it."""
    candidates = [
        (value.get("date_filed"), value.get("year_filed"))
        for value in (left, right)
        if value.get("date_filed") is not None
    ]
    if not candidates:
        return None, left.get("year_filed") or right.get("year_filed")
    return min(candidates, key=lambda item: item[0])


def fields_from_occurrences(document: dict[str, Any]) -> dict[str, Any]:
    """Patent fields of a snapshot document from its source occurrences.

    Used to backfill patents imported before the fields were published; the
    result has the same shape as :func:`patent_fields` plus ``institutions``,
    a list of ``{"owner": COD_RH, "name": ...}`` for the CvLAC owners.
    """
    author_names = [
        str(author.get("full_name") or "") for author in document.get("authors") or []
    ]
    output: dict[str, Any] = {
        "applicants": [], "date_filed": None, "year_filed": None,
        "jurisdiction": None, "external_ids": [], "institutions": [],
    }
    jurisdictions: list[str] = []
    for occurrence in (document.get("source_metadata") or {}).get("occurrences") or []:
        kind = str(occurrence.get("source_kind") or "")
        fields = patent_fields(occurrence.get("metadata") or {}, kind, author_names)
        output["applicants"] = merge_applicants(output["applicants"], fields["applicants"])
        output["date_filed"], output["year_filed"] = merge_filing(output, fields)
        if fields["jurisdiction"]:
            jurisdictions.append(fields["jurisdiction"])
        for item in fields["external_ids"]:
            if item not in output["external_ids"]:
                output["external_ids"].append(item)
        if fields["institution"] and kind == "cvlac":
            item = {"owner": str(occurrence.get("source_id") or ""), "name": fields["institution"]}
            if item not in output["institutions"]:
                output["institutions"].append(item)
    if jurisdictions:
        output["jurisdiction"] = max(
            sorted(set(jurisdictions)), key=jurisdictions.count
        )
    return output
