import logging
import smtplib
import os
import shutil
import sys
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
import pathlib
import unicodedata
from config import LOCATION_CONFIG


SCRIPT = pathlib.Path(__file__)

PYTHON_PACKAGE = pathlib.Path(__file__).resolve().parent
SRC_DIR = pathlib.Path(__file__).resolve().parents[1]
WORKSPACE_DIR = pathlib.Path(__file__).resolve().parents[2]
ACCOUNT_MANAGEMENT_DIR = WORKSPACE_DIR / "data"
SENT_DIR = ACCOUNT_MANAGEMENT_DIR / "skickat"
LOG_DIR = ACCOUNT_MANAGEMENT_DIR / "logs"
LOG_FILE = LOG_DIR / "mailer.log"

PASSWORD = os.getenv("PASSWORD")
SENDER = os.getenv("EMAIL")
SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 587

logger = logging.getLogger("mailer")


def setup_logging():
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(LOG_FILE, encoding="utf-8"),
        ],
    )


def get_files(folder):
    return [
        f for f in os.listdir(folder)
        if f.endswith(".docx") and not f.startswith("~$")
    ]


def send_mail_with_attachment(recipient, subject, body, attachment_path):
    msg = MIMEMultipart()
    msg["From"] = SENDER
    msg["To"] = recipient
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "plain"))

    with open(attachment_path, "rb") as f:
        part = MIMEBase("application", "octet-stream")
        part.set_payload(f.read())
        encoders.encode_base64(part)
        part.add_header(
            "Content-Disposition",
            "attachment",
            filename=os.path.basename(attachment_path)
        )
        msg.attach(part)

    with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
        server.starttls()
        server.login(SENDER, PASSWORD)
        server.sendmail(SENDER, recipient, msg.as_string())


def process_all_files():
    logger.info("Processing files in %s", ACCOUNT_MANAGEMENT_DIR)

    normalized_config = {
        unicodedata.normalize("NFC", key.lower()): value
        for key, value in LOCATION_CONFIG.items()
    }

    files = get_files(ACCOUNT_MANAGEMENT_DIR)
    if not files:
        logger.info("No .docx files found — nothing to send.")
        return 0

    sent_count = 0
    failed_count = 0

    # matchningen är helt beroende av att filnamnet börjar med exakt samma platsnamn (fram till första _) som en nyckel i LOCATION_CONFIG — annars loggas "No config for location..." och filen hoppas över.
    for filename in files:
        location = filename.split("_")[0]
        config = normalized_config.get(unicodedata.normalize("NFC", location.lower()))

        if not config:
            logger.warning("No config for location '%s' — skipping %s", location, filename)
            failed_count += 1
            continue

        filepath = os.path.join(ACCOUNT_MANAGEMENT_DIR, filename)
        person_name = os.path.splitext(filename)[0].split("_", 1)[1]
        body = (
            f"Hej {location} säk. Detta är ett automatiserat meddelande från "
            f"IT-enheten med inloggningsuppgifter för personen {person_name}. "
            "Vänligen, IT-Enheten"
        )

        try:
            logger.info("Sending mail to %s for file %s", config["to"], filename)
            send_mail_with_attachment(
                recipient=config["to"],
                subject=filename,
                body=body,
                attachment_path=filepath
            )
        except Exception:
            logger.error("Failed to send %s to %s", filename, config["to"], exc_info=True)
            failed_count += 1
            continue

        try:
            SENT_DIR.mkdir(parents=True, exist_ok=True)
            shutil.move(filepath, SENT_DIR / filename)
        except Exception:
            logger.error(
                "Mail for %s was sent but the file could not be moved to %s",
                filename, SENT_DIR, exc_info=True
            )
            failed_count += 1
            continue

        sent_count += 1

    logger.info("Done. Sent: %d, Failed/skipped: %d", sent_count, failed_count)
    return failed_count


if __name__ == "__main__":
    setup_logging()

    if not PASSWORD or not SENDER:
        logger.critical("PASSWORD and/or EMAIL env vars are not set — aborting.")
        sys.exit(1)

    try:
        failed = process_all_files()
    except Exception:
        logger.critical("Unexpected error while processing files", exc_info=True)
        sys.exit(1)

    sys.exit(1 if failed else 0)
