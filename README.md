# CPR PDF Data Extractor

A small Streamlit app that reads CPR report PDFs and creates an editable data table.

## What it does

- Accepts multiple PDF uploads.
- Assumes each entry occupies two pages.
- Processes only pages 1, 3, 5, 7, etc. from each PDF.
- Creates one row per processed page.
- Provides an editable review table.
- Exports to Excel (`.xlsx`) and CSV (`.csv`).

## Important

OCR extraction is a first pass. It can misread numbers or associate a value with the wrong label, especially when the PDF layout changes. Always compare the editable table with the source PDF before using the results. Blank values mean the app could not locate a likely value; they do not mean zero.

## Run locally

1. Install Python 3.10 or newer.
2. Install Tesseract OCR:
   - Windows: install the Tesseract OCR application and add its install folder to PATH.
   - macOS: `brew install tesseract`
   - Ubuntu/Debian: `sudo apt-get install tesseract-ocr`
3. In this folder, run:

   ```bash
   pip install -r requirements.txt
   streamlit run app.py
   ```

## Deploy with GitHub + Streamlit Community Cloud

1. Create a GitHub repository (for example, `cpr-pdf-data-extractor`).
2. Upload `app.py`, `requirements.txt`, `packages.txt`, and `README.md`.
3. Open Streamlit Community Cloud and connect your GitHub account.
4. Choose the repository, branch `main`, and main file `app.py`.
5. Deploy.

The `packages.txt` file installs the Tesseract engine on Streamlit's Linux host.

## Data handling

The app does not use a database or send documents to an external AI API. The PDFs are processed by the app's hosting environment. For sensitive or identifiable training records, use only an organisation-approved hosting environment and follow your organisation's data-handling requirements. A public GitHub repository should contain code only, never participant PDFs or exported records.
