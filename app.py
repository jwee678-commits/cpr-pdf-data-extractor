import io
import re
from pathlib import Path

import fitz
import pandas as pd
import pytesseract
import streamlit as st
from PIL import Image
from pytesseract import Output

st.set_page_config(page_title="CPR PDF Data Extractor", page_icon="📊", layout="wide")

COLUMNS = [
    "Source PDF",
    "Session / Participant Filename",
    "CPR Score",
    "Stopwatch Timing",
    "Mean Depth",
    "Total Compressions",
    "Good Release (%)",
    "Good Depth (%)",
    "Average Rate",
    "Total Ventilations",
    "Average Volume",
    "Longest Pause",
    "Low Volume Count",
    "Good Volume Count",
    "High Volume Count",
]

# Label variants help the OCR parser find the metric even when punctuation differs.
LABELS = {
    "CPR Score": ["cpr score", "score"],
    "Mean Depth": ["mean depth", "average depth"],
    "Total Compressions": ["total compressions", "compressions"],
    "Good Release (%)": ["good release", "correct release"],
    "Good Depth (%)": ["good depth", "correct depth"],
    "Average Rate": ["average rate", "mean rate", "compression rate"],
    "Total Ventilations": ["total ventilations", "ventilations"],
    "Average Volume": ["average volume", "mean volume"],
    "Longest Pause": ["longest pause", "max pause"],
    "Low Volume Count": ["low volume", "low"],
    "Good Volume Count": ["good volume", "good"],
    "High Volume Count": ["high volume", "high"],
}

NUM_RE = re.compile(r"(?<![A-Za-z])[-+]?\d+(?:[.,]\d+)?\s*(?:%|mm|cm|ml|mL|/min|bpm|s|sec)?", re.I)
TIME_RE = re.compile(r"\b\d{1,2}:\d{2}\b")


def clean_word(s):
    return re.sub(r"[^a-z0-9%]", "", str(s).lower())


def word_boxes(data):
    items = []
    n = len(data["text"])
    for i in range(n):
        t = str(data["text"][i]).strip()
        if not t:
            continue
        items.append({
            "text": t,
            "norm": clean_word(t),
            "x": int(data["left"][i]),
            "y": int(data["top"][i]),
            "w": int(data["width"][i]),
            "h": int(data["height"][i]),
            "conf": float(data["conf"][i]) if str(data["conf"][i]).replace(".", "", 1).lstrip("-").isdigit() else -1,
        })
    return items


def find_label(words, phrase):
    target = [clean_word(x) for x in phrase.split()]
    if not target:
        return None
    for i in range(len(words) - len(target) + 1):
        seq = words[i:i + len(target)]
        if [w["norm"] for w in seq] == target:
            x0 = min(w["x"] for w in seq)
            y0 = min(w["y"] for w in seq)
            x1 = max(w["x"] + w["w"] for w in seq)
            y1 = max(w["y"] + w["h"] for w in seq)
            return (x0, y0, x1, y1)
    return None


def nearest_value(words, box, field):
    if not box:
        return ""
    x0, y0, x1, y1 = box
    candidates = []
    for w in words:
        # Ignore text forming the label itself.
        if x0 <= w["x"] <= x1 and y0 <= w["y"] <= y1:
            continue
        if not NUM_RE.search(w["text"]):
            continue
        cx = w["x"] + w["w"] / 2
        cy = w["y"] + w["h"] / 2
        # Prefer values to the right on the same line, then values immediately below.
        if cx >= x1 - 5 and abs(cy - (y0 + y1) / 2) < 65:
            score = abs(cy - (y0 + y1) / 2) * 1.0 + max(0, cx - x1) * 0.12
        elif cy >= y1 - 3 and cy - y1 < 110 and abs(cx - (x0 + x1) / 2) < 260:
            score = 80 + (cy - y1) + abs(cx - (x0 + x1) / 2) * 0.15
        else:
            continue
        candidates.append((score, w["text"]))
    if not candidates:
        return ""
    return min(candidates, key=lambda x: x[0])[1]


def ocr_page(page, dpi=220):
    pix = page.get_pixmap(matrix=fitz.Matrix(dpi / 72, dpi / 72), alpha=False)
    img = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
    data = pytesseract.image_to_data(img, output_type=Output.DICT, config="--psm 11")
    words = word_boxes(data)
    text = pytesseract.image_to_string(img, config="--psm 11")
    return words, text


def extract_record(pdf_name, page_number, page):
    words, full_text = ocr_page(page)
    record = {c: "" for c in COLUMNS}
    record["Source PDF"] = pdf_name

    # Capture a likely participant/session filename from the upper portion of the page.
    upper = [w for w in words if w["y"] < 260]
    upper_text = " ".join(w["text"] for w in sorted(upper, key=lambda z: (z["y"], z["x"])))
    filename_match = re.search(r"[\w .()-]+?\.(?:pdf|csv|xlsx|jpg|png)", upper_text, re.I)
    if filename_match:
        record["Session / Participant Filename"] = filename_match.group(0).strip()
    else:
        # A readable header is a useful editable starting point when no literal filename is printed.
        lines = [ln.strip() for ln in full_text.splitlines() if ln.strip()]
        record["Session / Participant Filename"] = lines[0][:100] if lines else ""

    # Stopwatch time is usually printed near its icon, so use the first visible mm:ss token.
    times = TIME_RE.findall(full_text)
    if times:
        record["Stopwatch Timing"] = times[0]

    for field, variants in LABELS.items():
        found = None
        for variant in variants:
            found = find_label(words, variant)
            if found:
                break
        if found:
            record[field] = nearest_value(words, found, field)

    return record, full_text


def process_pdf(upload):
    raw = upload.getvalue()
    doc = fitz.open(stream=raw, filetype="pdf")
    rows, logs = [], []
    if len(doc) == 0:
        return rows, ["The PDF contains no pages."]
    # Each entry occupies two pages: process page 1, 3, 5, ...
    for idx in range(0, len(doc), 2):
        rec, text = extract_record(upload.name, idx + 1, doc[idx])
        rows.append(rec)
        logs.append(f"Page {idx + 1}: extracted one entry. OCR text preview: {text[:1200]}")
    return rows, logs


st.title("CPR PDF Data Extractor")
st.caption("Upload CPR report PDFs, extract one record from the first page of each two-page entry, review the results, then export to Excel or CSV.")

with st.expander("Extraction rules", expanded=False):
    st.markdown("""
    - Each entry is assumed to occupy **two pages**.
    - Only pages **1, 3, 5, 7…** are processed.
    - One row is created per entry.
    - Values are OCR suggestions, not verified clinical records. Review and correct the table before exporting.
    - Blank cells mean the app could not confidently locate a value; do not treat blanks as zero.
    """)

uploads = st.file_uploader("Upload one or more PDF files", type=["pdf"], accept_multiple_files=True)

if uploads:
    if st.button("Extract data", type="primary"):
        all_rows, all_logs, errors = [], [], []
        progress = st.progress(0)
        for i, upload in enumerate(uploads):
            try:
                rows, logs = process_pdf(upload)
                all_rows.extend(rows)
                all_logs.extend([f"{upload.name} — {x}" for x in logs])
            except Exception as exc:
                errors.append(f"{upload.name}: {exc}")
            progress.progress((i + 1) / len(uploads))
        st.session_state["records"] = all_rows
        st.session_state["logs"] = all_logs
        st.session_state["errors"] = errors

if "records" in st.session_state and st.session_state["records"]:
    df = pd.DataFrame(st.session_state["records"], columns=COLUMNS)
    st.subheader(f"Extracted records ({len(df)})")
    st.info("Click any cell to correct it. Check participant/session filenames and all numerical values against the original PDF before using the data.")
    edited = st.data_editor(
        df,
        use_container_width=True,
        hide_index=True,
        num_rows="dynamic",
        key="review_table",
        column_config={
            "Source PDF": st.column_config.TextColumn(disabled=True),
            "Session / Participant Filename": st.column_config.TextColumn(width="large"),
        },
    )
    csv_bytes = edited.to_csv(index=False).encode("utf-8-sig")
    xlsx_buffer = io.BytesIO()
    with pd.ExcelWriter(xlsx_buffer, engine="openpyxl") as writer:
        edited.to_excel(writer, index=False, sheet_name="CPR Data")
    c1, c2 = st.columns(2)
    with c1:
        st.download_button("Download Excel (.xlsx)", xlsx_buffer.getvalue(),
                           file_name="cpr_extracted_data.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           use_container_width=True)
    with c2:
        st.download_button("Download CSV (.csv)", csv_bytes,
                           file_name="cpr_extracted_data.csv",
                           mime="text/csv", use_container_width=True)

    if st.session_state.get("errors"):
        st.error("Some files could not be processed:\n\n" + "\n".join(st.session_state["errors"]))
    with st.expander("OCR diagnostics"):
        st.caption("Use these previews to troubleshoot extraction. They may contain sensitive participant information; avoid sharing screenshots publicly.")
        for log in st.session_state.get("logs", []):
            st.text(log)
elif "records" in st.session_state:
    st.warning("No records were extracted. Check that the PDFs are readable and try again.")

st.divider()
st.caption("This app runs OCR in the hosting environment. Uploaded PDFs are processed for the current session and are not intentionally saved to a database.")
