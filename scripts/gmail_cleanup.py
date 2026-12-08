"""Review Gmail SPAM/PROMOTIONS and delete only what is clearly stale.

Dry run by default: prints the messages with date, sender and subject and marks
anything that still looks relevant (payments, receipts, codes, contracts,
SignPath, GitHub, Telegram) as PROTECTED. Only ``--apply`` moves the rest to
Trash; PROTECTED messages are never touched.

The app password is read from ``secrets/gmail_app_password.txt`` (never
committed). Enable 2FA and create an App Password:
https://myaccount.google.com/apppasswords

    python scripts/gmail_cleanup.py you@gmail.com            # review
    python scripts/gmail_cleanup.py you@gmail.com --apply    # delete the rest
"""

from __future__ import annotations

import argparse
import email
import imaplib
import re
import sys
from email.header import decode_header
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PASSWORD_PATH = ROOT / "secrets" / "gmail_app_password.txt"
IMAP_HOST = "imap.gmail.com"
HEADER_FIELDS = "(BODY.PEEK[HEADER.FIELDS (SUBJECT FROM DATE)])"

# Anything matching these stays: receipts, payments, codes, contracts, accounts.
PROTECT = re.compile(
    r"(?i)(signpath|yookassa|юkassa|юмани|мой\s*налог|чек|квитанц|договор|оферт|"
    r"сбербанк|тинькофф|альфа|втб|банк|плат[её]ж|возврат|invoice|receipt|payment|"
    r"refund|verification|код\s*подтвержд|подтвержд|github|telegram|"
    r"security|безопасн|пароль|password|вход)"
)


def _decode(raw: str) -> str:
    parts = []
    for chunk, charset in decode_header(raw or ""):
        if isinstance(chunk, bytes):
            parts.append(chunk.decode(charset or "utf-8", errors="replace"))
        else:
            parts.append(chunk)
    return " ".join("".join(parts).split())


def _folder(imap: imaplib.IMAP4_SSL, flag: str) -> str:
    """Find a special folder by IMAP flag (\\All, \\Trash) — names are localised."""
    _status, data = imap.list()
    for entry in data or []:
        if isinstance(entry, tuple):
            entry = entry[0]
        if not isinstance(entry, bytes):
            continue
        text = entry.decode(errors="replace")
        if f"\\{flag}" in text:
            name = text.rsplit(' "/" ', 1)[-1].strip()
            return name if name.startswith('"') else f'"{name}"'
    return f'"[Gmail]/{flag}"'


def _connect(address: str) -> imaplib.IMAP4_SSL:
    if not PASSWORD_PATH.exists():
        sys.exit(f"GMAIL_FAILED: нет файла {PASSWORD_PATH}")
    # Google shows the app password with spaces; IMAP wants it without them.
    password = "".join(PASSWORD_PATH.read_text(encoding="utf-8").split())
    if not password:
        sys.exit("GMAIL_FAILED: пароль приложения пуст")
    imap = imaplib.IMAP4_SSL(IMAP_HOST)
    imap.login(address, password)
    return imap


def collect(imap: imaplib.IMAP4_SSL, query: str) -> list[tuple[str, str, str, str]]:
    """Returns (uid, date, sender, subject); headers only, fetched in batches."""
    imap.select(_folder(imap, "All"), readonly=True)
    status, data = imap.uid("SEARCH", "UTF-8", "X-GM-RAW", f'"{query}"')
    if status != "OK":
        sys.exit(f"GMAIL_FAILED: поиск {query}: {status}")
    uids = [uid.decode() for uid in (data[0] or b"").split()]
    rows = []
    for start in range(0, len(uids), 200):
        batch = ",".join(uids[start : start + 200])
        status, raw = imap.uid("FETCH", batch, HEADER_FIELDS)
        if status != "OK":
            continue
        for item in raw or []:
            if not (isinstance(item, tuple) and len(item) >= 2):
                continue
            match = re.search(rb"UID (\d+)", item[0])
            if match is None:
                continue
            header = email.message_from_bytes(item[1])
            rows.append(
                (
                    match.group(1).decode(),
                    _decode(str(header.get("Date", "")))[:31],
                    _decode(str(header.get("From", "")))[:40],
                    _decode(str(header.get("Subject", "")))[:90],
                )
            )
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("address", help="ваш адрес Gmail")
    parser.add_argument("--apply", action="store_true", help="удалить не-важные письма")
    parser.add_argument(
        "--queries",
        default="category:spam|category:promotions",
        help="Gmail-запросы через |",
    )
    args = parser.parse_args()

    imap = _connect(args.address)
    stale: list[tuple[str, str, str, str]] = []
    protected = 0
    for query in args.queries.split("|"):
        for uid, date, sender, subject in collect(imap, query):
            if PROTECT.search(subject) or PROTECT.search(sender):
                protected += 1
                continue
            stale.append((uid, date, sender, subject))

    print(f"к удалению: {len(stale)}, защищено: {protected}")
    for _uid, date, sender, subject in stale[:40]:
        print(f"  {date:<32} {sender[:28]:<30} {subject[:55]}")

    if not args.apply:
        print("\nрежим просмотра: ничего не удалено (запустите с --apply)")
        imap.logout()
        return 0

    imap.select(_folder(imap, "All"))
    trash = _folder(imap, "Trash")
    # Gmail keeps "All Mail" virtual: \Deleted alone does not remove a message
    # there, it has to be copied to Trash. Batches keep the round-trips low.
    failed = 0
    for start in range(0, len(stale), 200):
        batch = ",".join(uid for uid, *_ in stale[start : start + 200])
        status, _ = imap.uid("COPY", batch, trash)
        if status != "OK":
            failed += 1
            continue
        imap.uid("STORE", batch, "+FLAGS", "(\\Deleted)")
    imap.expunge()
    imap.logout()
    if failed:
        print(f"часть пакетов не удалена: {failed}")
        return 1
    print(f"удалено в корзину: {len(stale)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
