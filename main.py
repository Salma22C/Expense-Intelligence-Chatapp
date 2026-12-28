import os
import json
import hashlib
import sqlite3
import logging
from pathlib import Path
from datetime import date
from uuid import uuid4
from io import BytesIO

import streamlit as st

from PIL import Image
from dotenv import load_dotenv

from src.business import get_clarification_questions

from src.views import (
    render_clarifications,
    render_finance_dashboard,
)

from src.database import (
    initialize_database,
    create_technician,
    get_technician,
    create_submission,
    create_expense,
    get_expenses,
)

from src.extraction import (
    create_gemini_client,
    extract_expenses,
    ExtractionError,
)


# Configuration

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"

load_dotenv(BASE_DIR / ".env")

st.set_page_config(
    page_title="Expense Intelligence",
    page_icon="🧾",
    layout="wide",
)

try:
    CONFIG = json.loads(
        (BASE_DIR / "config.json").read_text(
            encoding="utf-8"
        )
    )

    initialize_database()

except (OSError, ValueError, sqlite3.Error):
    st.error(
        "Application initialization failed. "
        "Check the configuration and database."
    )
    st.stop()


# Session state

if "messages" not in st.session_state:
    st.session_state.messages = {}

if "retry_jobs" not in st.session_state:
    st.session_state.retry_jobs = {}


# Receipt storage

def save_receipt(uploaded_file):
    image_bytes = uploaded_file.getvalue()

    if len(image_bytes) > 5 * 1024 * 1024:
        raise ValueError("Receipt exceeds the 5 MB limit.")

    with Image.open(BytesIO(image_bytes)) as image:
        image_format = image.format

        if image.width * image.height > 20_000_000:
            raise ValueError(
                "Receipt dimensions are too large."
            )

        image.verify()

    supported_formats = {
        "JPEG": (".jpg", "image/jpeg"),
        "PNG": (".png", "image/png"),
        "WEBP": (".webp", "image/webp"),
    }

    if image_format not in supported_formats:
        raise ValueError("Unsupported receipt format.")

    extension, mime_type = supported_formats[image_format]

    receipt_hash = hashlib.sha256(
        image_bytes
    ).hexdigest()

    UPLOAD_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    receipt_path = (
        UPLOAD_DIR / f"{uuid4().hex}{extension}"
    )

    receipt_path.write_bytes(image_bytes)

    return receipt_path, receipt_hash, mime_type


# Chat history

def add_message(technician_id, role, content):

    messages = st.session_state.messages.setdefault(
        technician_id, []
    )

    messages.append({
        "role": role,
        "content": content,
    })


# Extraction workflow

def process_submission(technician_id, job):

    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        add_message(
            technician_id,
            "assistant",
            "API key is missing. Your submission was saved.",
        )
        return

    client = None

    try:
        client = create_gemini_client(
            api_key=api_key
        )

        receipt_path = job["receipt_path"]

        image_bytes = (
            Path(receipt_path).read_bytes()
            if receipt_path
            else None
        )

        result = extract_expenses(
            client=client,
            model=CONFIG["model"],
            reference_date=job["reference_date"],
            text=job["text"],
            image_bytes=image_bytes,
            mime_type=job["mime_type"],
        )

    except (
        ExtractionError,
        ValueError,
        OSError,
        KeyError,
    ) as exc:

        logging.exception(
            "Extraction failed: %s",
            type(exc).__name__,
        )

        add_message(
            technician_id,
            "assistant",
            "Extraction failed. Your original submission "
            "is saved. Please retry.",
        )
        return

    except Exception as exc:

        logging.exception(
            "Unexpected extraction failure: %s",
            type(exc).__name__,
        )

        add_message(
            technician_id,
            "assistant",
            "An unexpected extraction error occurred. "
            "Your submission is saved.",
        )
        return

    finally:
        if client is not None:
            client.close()

    # Extraction succeeded. Do not blindly retry
    # after starting expense persistence.

    st.session_state.retry_jobs.pop(
        technician_id, None
    )

    if not result.expenses:

        add_message(
            technician_id,
            "assistant",
            "No expenses were identified. "
            "Please provide more details.",
        )
        return

    saved_count = 0
    failed_count = 0

    for candidate in result.expenses:

        try:
            questions = get_clarification_questions(
                expense=candidate,
                reference_date=job["reference_date"],
                amount_verified=False,
            )

            expense_id = create_expense(
                submission_id=job["submission_id"],
                expense=candidate,
                questions=questions,
            )

            saved_count += 1

            question_text = "\n\n".join(
                questions.values()
            )

            category = (
                candidate.category.value
                if candidate.category
                else "Unknown"
            )

            # FIXED: Use the candidate amount,
            # not the uninitialized display variable.

            amount_display = (
                f"{candidate.amount} EGP"
                if candidate.amount is not None
                else "Unknown"
            )

            add_message(
                technician_id,
                "assistant",
                f"Expense #{expense_id}\n\n"
                f"Category: {category}\n\n"
                f"Amount: {amount_display}\n\n"
                f"Status: PENDING\n\n"
                f"{question_text}",
            )

        except (sqlite3.Error, ValueError):

            failed_count += 1

    add_message(
        technician_id,
        "assistant",
        f"Saved {saved_count} pending expense(s).",
    )

    if failed_count:

        add_message(
            technician_id,
            "assistant",
            f"{failed_count} expense(s) could not be saved. "
            "The original submission is retained. "
            "Please review before resubmitting.",
        )


# Page navigation

page = st.sidebar.radio(
    "Navigation",
    ["Technician Chat", "Finance Dashboard"],
)

if page == "Finance Dashboard":
    render_finance_dashboard()
    st.stop()


# Technician identification

st.sidebar.header("Technician")

technician_id = st.sidebar.text_input(
    "Technician ID"
).strip()

if not technician_id:
    st.info("Enter your technician ID to continue.")
    st.stop()

try:
    technician = get_technician(technician_id)

except sqlite3.Error:
    st.error("Could not access technician records.")
    st.stop()

if technician is None:

    name = st.sidebar.text_input(
        "Technician name"
    ).strip()

    if st.sidebar.button("Register technician"):

        if not name:
            st.sidebar.warning("Enter your name.")

        else:

            try:
                create_technician(
                    technician_id,
                    name,
                )

            except sqlite3.Error:
                st.sidebar.error(
                    "Registration failed."
                )

            else:
                st.rerun()

    st.info("Register your technician account first.")
    st.stop()

st.sidebar.success(
    f"Welcome, {technician['name']}"
)


# Main interface

st.title("Expense Intelligence Chat")

st.caption(
    "Tareeq Field Services | Expenses in EGP"
)


# Display chat history

for message in st.session_state.messages.get(
    technician_id, []
):
    with st.chat_message(message["role"]):
        st.write(message["content"])


# Retry failed extractions

retry_job = st.session_state.retry_jobs.get(
    technician_id
)

if retry_job is not None:

    st.warning(
        "A saved submission requires another "
        "extraction attempt."
    )

    if st.button("Retry extraction"):

        with st.spinner("Retrying extraction..."):

            process_submission(
                technician_id,
                retry_job,
            )

        st.rerun()


# Chat input

prompt = st.chat_input(
    "Describe an expense or upload a receipt",
    accept_file=True,
    file_type=["jpg", "jpeg", "png", "webp"],
    disabled=retry_job is not None,
)


# Process new submissions

if prompt is not None:

    text = prompt.text.strip()

    uploaded_file = (
        prompt.files[0]
        if prompt.files
        else None
    )

    receipt_path = None
    receipt_hash = None
    mime_type = None

    try:

        if uploaded_file is not None:

            (
                receipt_path,
                receipt_hash,
                mime_type,
            ) = save_receipt(uploaded_file)

        submission_id = create_submission(
            technician_id=technician_id,
            original_text=text or None,
            receipt_path=(
                str(receipt_path)
                if receipt_path
                else None
            ),
            receipt_hash=receipt_hash,
        )

    except (OSError, ValueError, sqlite3.Error):

        st.error(
            "Could not save the submission. "
            "Check the receipt and try again."
        )

    else:

        message = text or "Receipt attached"

        add_message(
            technician_id,
            "user",
            message,
        )

        job = {
            "submission_id": submission_id,
            "text": text,
            "receipt_path": receipt_path,
            "mime_type": mime_type,
            "reference_date": date.today(),
        }

        st.session_state.retry_jobs[
            technician_id
        ] = job

        with st.spinner("Extracting expenses..."):

            process_submission(
                technician_id,
                job,
            )

        st.rerun()


# Clarification interface

render_clarifications(technician_id)