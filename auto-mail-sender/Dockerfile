FROM python:3.12-slim

WORKDIR /app

COPY auto-mail-sender/src ./src
COPY *.docx ./data/

CMD ["python", "src/mailer/main.py"]