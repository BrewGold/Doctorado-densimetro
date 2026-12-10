"""Retrieve Crossref metadata; generate candidate references, not scientific claims."""

import argparse
import datetime as dt
import hashlib
import html
import json
import logging
import os
from pathlib import Path
import re
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request


ROOT = Path(__file__).resolve().parents[1]
API = "https://api.crossref.org/works"
LOGGER = logging.getLogger(__name__)


def plain_text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", value)).split())


def markdown(value):
    text = " ".join(str(value).split())
    return re.sub(r"([\\`*_{}\[\]<>|])", r"\\\1", text)


def record_id(item):
    doi = item.get("DOI", "").strip().lower()
    if doi:
        return "doi:" + doi
    title = plain_text(" ".join(item.get("title", []))).casefold()
    if not title:
        raise ValueError("Crossref returned an item without DOI or title")
    # A title match is only a fallback, not proof that two editions are identical.
    return "title:" + hashlib.sha256(title.encode("utf-8")).hexdigest()


def request_json(url, mailto="", attempts=3):
    agent = "DoctoradoAcademicTracker/1.0"
    if mailto:
        agent += f" (mailto:{mailto})"
    for attempt in range(attempts):
        request = urllib.request.Request(url, headers={"User-Agent": agent})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt == attempts - 1:
                raise
            retry_after = error.headers.get("Retry-After", "")
            delay = min(60, int(retry_after)) if retry_after.isdigit() else 2 ** attempt
            LOGGER.warning("HTTP %s; retrying in %ss", error.code, delay)
            time.sleep(delay)
        except (urllib.error.URLError, TimeoutError) as error:
            if attempt == attempts - 1:
                raise
            LOGGER.warning("Network failure %s; retrying", error)
            time.sleep(2 ** attempt)
    raise RuntimeError("Request attempts exhausted")


def validate_config(config):
    for key, maximum in (("rows_per_page", 100), ("max_pages_per_query", 5),
                         ("overlap_days", 365)):
        value = config.get(key)
        if type(value) is not int or not 1 <= value <= maximum:
            raise ValueError(f"{key} must be an integer between 1 and {maximum}")
    queries = config.get("queries")
    if not isinstance(queries, list) or not 1 <= len(queries) <= 20:
        raise ValueError("queries must contain between 1 and 20 entries")
    ids = set()
    for query in queries:
        for key in ("id", "block", "query", "evidence_needed"):
            if not isinstance(query.get(key), str) or not query[key].strip():
                raise ValueError(f"Each query requires a nonempty {key}")
        if query["id"] in ids:
            raise ValueError("Duplicate query id")
        ids.add(query["id"])


def query_signature(query):
    return hashlib.sha256(query["query"].encode("utf-8")).hexdigest()


def fetch_query(query, config, previous, today, mailto, fetch=request_json):
    cursor = "*"
    parameters = {
        "query.bibliographic": query["query"],
        "rows": config["rows_per_page"],
        "sort": "relevance",
    }
    if previous and previous["signature"] == query_signature(query):
        since = dt.date.fromisoformat(previous["date"]) - dt.timedelta(
            days=config["overlap_days"])
        # Index dates include newly indexed old papers and metadata corrections.
        parameters["filter"] = f"from-index-date:{since},until-index-date:{today}"
    if mailto:
        parameters["mailto"] = mailto
    items = []
    for _ in range(config["max_pages_per_query"]):
        parameters["cursor"] = cursor
        payload = fetch(API + "?" + urllib.parse.urlencode(parameters), mailto)
        message = payload["message"]
        page = message["items"]
        if not isinstance(page, list):
            raise ValueError("Invalid Crossref items response")
        items.extend(page)
        next_cursor = message.get("next-cursor")
        if len(page) < config["rows_per_page"] or not next_cursor or next_cursor == cursor:
            break
        cursor = next_cursor
    return items


def merge_item(records, item, query, today):
    key = record_id(item)
    existing = records.get(key, {})
    title = plain_text(" ".join(item.get("title", [])))
    authors = []
    for author in item.get("author", []):
        name = author.get("name") or " ".join(
            part for part in (author.get("given"), author.get("family")) if part)
        if name:
            authors.append(name)
    date_parts = item.get("published", {}).get("date-parts", [])
    doi = item.get("DOI", "").strip().lower()
    record = {
        **existing,
        "id": key,
        "doi": doi,
        "title": title,
        "authors": authors,
        "year": date_parts[0][0] if date_parts and date_parts[0] else None,
        "source": "Crossref",
        "url": "https://doi.org/" + urllib.parse.quote(doi, safe="/") if doi else item.get("URL", ""),
        "abstract": plain_text(item.get("abstract", "")),
        "first_seen": existing.get("first_seen", today),
        "queries": sorted(set(existing.get("queries", [])) | {query["id"]}),
        "review_status": existing.get("review_status", "pending"),
    }
    records[key] = record
    return key


def atomic_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8",
                                     dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(content)
        except OSError:
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def write_outputs(output, catalog, config, new_ids, matched_ids, errors, today):
    atomic_write(output / "catalog.json",
                 json.dumps(catalog, ensure_ascii=False, indent=2) + "\n")
    records = catalog["records"]
    lines = [
        "# Rastreo de evidencia academica", "",
        f"Fecha UTC: {today}. Fuente: Crossref.",
        f"Referencias nuevas: {len(new_ids)}. Candidatas recuperadas: {len(matched_ids)}.",
        "",
        "**Estos resultados son candidatos bibliograficos, no evidencia verificada.**",
        "No se han extraido ni validado ecuaciones o conclusiones del texto completo.",
        "La busqueda esta limitada por consulta; no es una revision exhaustiva.",
        "",
    ]
    if errors:
        lines += ["## Fuentes o consultas fallidas", ""]
        lines.extend(f"- {markdown(error)}" for error in errors)
        lines += ["", "Ejecucion parcial: no se avanza la fecha incremental.", ""]
    for query in config["queries"]:
        lines += [f"## {markdown(query['block'])}", "",
                  f"Consulta: {markdown(query['query'])}",
                  f"Se necesita: {markdown(query['evidence_needed'])}", ""]
        candidates = [records[key] for key in sorted(matched_ids)
                      if query["id"] in records[key]["queries"]]
        if not candidates:
            lines += ["Sin candidatos recuperados; esto no demuestra ausencia de literatura.", ""]
        for record in candidates:
            tag = "NUEVA" if record["id"] in new_ids else "YA REGISTRADA"
            lines += [
                f"- **{markdown(record['title'] or record['doi'])}** ({record['year'] or 'sin ano'}) [{tag}]",
                f"  Autores: {markdown('; '.join(record['authors']) or 'no disponibles')}.",
                f"  DOI: {markdown(record['doi'] or 'no disponible')}.",
                f"  Enlace: {markdown(record['url'])}",
                f"  Revision: {markdown(record['review_status'])}.", "",
            ]
    atomic_write(output / "novedades.md", "\n".join(lines) + "\n")
    # Drafts never overwrite human-reviewed notes in references/notes/.
    for key in sorted(new_ids):
        record = records[key]
        filename = hashlib.sha256(key.encode("utf-8")).hexdigest()[:24] + ".md"
        draft = [
            f"# {markdown(record['title'] or record['doi'])}", "",
            "Estado: pendiente de revision humana.",
            f"DOI: {markdown(record['doi'])}",
            f"Fuente: Crossref. Consulta(s): {markdown(', '.join(record['queries']))}.",
            "", "## Resumen disponible en metadatos",
            markdown(record["abstract"]) if record["abstract"] else "No disponible.",
            "", "## Evidencia por completar",
        ]
        for field in ("Sistema y geometria", "Bloque del modelo",
                      "Ecuacion o resultado y pagina/seccion",
                      "Hipotesis y aproximaciones", "Parametros y unidades",
                      "Rango de validez", "Validacion experimental",
                      "Incertidumbre", "Aplicabilidad a la capsula",
                      "Limitaciones y evidencia contraria"):
            draft.append(f"- {field}: pendiente.")
        atomic_write(output / "evidence-drafts" / filename, "\n".join(draft) + "\n")


def run(config, catalog, output, today, mailto="", fetch=request_json):
    validate_config(config)
    if catalog.get("schema_version") != 1:
        raise ValueError("Unsupported catalog schema")
    records = catalog["records"]
    state = catalog.setdefault("query_state", {})
    known_ids = set(records)
    matched_ids = set()
    errors = []
    next_state = dict(state)
    for query in config["queries"]:
        try:
            items = fetch_query(query, config, state.get(query["id"]), today, mailto, fetch)
            for item in items:
                matched_ids.add(merge_item(records, item, query, today))
            next_state[query["id"]] = {"date": today, "signature": query_signature(query)}
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, TypeError) as error:
            detail = f"{query['id']}: {error}"
            LOGGER.error("%s", detail)
            errors.append(detail)
    if not errors:
        catalog["query_state"] = next_state
    write_outputs(output, catalog, config, set(records) - known_ids,
                  matched_ids, errors, today)
    return 1 if errors else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "scripts/academic_queries.json")
    parser.add_argument("--catalog", type=Path, default=ROOT / "references/papers/catalog.json")
    parser.add_argument("--output", type=Path, default=ROOT / "academic-results")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    config = json.loads(args.config.read_text(encoding="utf-8"))
    catalog = json.loads(args.catalog.read_text(encoding="utf-8"))
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    return run(config, catalog, args.output, today, os.environ.get("CROSSREF_MAILTO", ""))


if __name__ == "__main__":
    raise SystemExit(main())
