"""Send the academic evidence tracker summary by SMTP."""

import argparse
import datetime as dt
import json
import os
import smtplib
import ssl
from email.message import EmailMessage
from pathlib import Path


def summarize(output):
    catalog_path = output / "catalog.json"
    report_path = output / "novedades.md"
    records = []
    if catalog_path.exists():
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
        records = list(catalog.get("records", {}).values())

    today = os.environ.get("TODAY", dt.datetime.now(dt.timezone.utc).date().isoformat())
    first_seen_today = sorted(
        record["title"]
        for record in records
        if record.get("first_seen") == today
        and record.get("title")
    )
    report = report_path.read_text(encoding="utf-8") if report_path.exists() else ""
    return records, first_seen_today, report


def build_message(sender, recipient, run_url, records, first_seen_today, report):
    message = EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = f"Rastreo academico: {len(first_seen_today)} referencias nuevas"

    title_lines = [f"- {title}" for title in first_seen_today[:20]]
    titles = "\n".join(title_lines) if title_lines else "- Sin referencias nuevas."
    body = (
        "Busqueda automatica de evidencia academica\n\n"
        f"Referencias registradas: {len(records)}\n"
        f"Referencias nuevas: {len(first_seen_today)}\n\n"
        "Referencias nuevas detectadas:\n"
        f"{titles}\n\n"
        "Resumen del rastreo:\n"
        f"{report[:3000]}\n\n"
        f"Ver ejecucion y artefacto: {run_url}\n"
    )
    message.set_content(body)
    return message


def send_email(message, password, host, port):
    context = ssl.create_default_context()
    if port == 465:
        server_context = smtplib.SMTP_SSL(host, port, context=context, timeout=30)
    else:
        server_context = smtplib.SMTP(host, port, timeout=30)
    with server_context as server:
        if port != 465:
            server.ehlo()
            server.starttls(context=context)
            server.ehlo()
        server.login(message["From"], password)
        server.send_message(message)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--sender", required=True)
    parser.add_argument("--recipient", required=True)
    parser.add_argument("--run-url", required=True)
    args = parser.parse_args()

    password = os.environ.get("SMTP_PASSWORD")
    if not password:
        raise RuntimeError("SMTP_PASSWORD is not configured")
    host = os.environ.get("SMTP_HOST", "smtp.serviciodecorreo.es")
    try:
        port = int(os.environ.get("SMTP_PORT", "465"))
    except ValueError as error:
        raise ValueError("SMTP_PORT must be an integer") from error

    records, first_seen_today, report = summarize(args.output)
    message = build_message(
        args.sender,
        args.recipient,
        args.run_url,
        records,
        first_seen_today,
        report,
    )
    send_email(message, password, host, port)


if __name__ == "__main__":
    main()
