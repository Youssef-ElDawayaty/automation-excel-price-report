# Word-to-PDF Price Automation

This application lets the user choose a Word document and creates one six-page PDF: the dated cover, Currency, Gold, Building Materials, Stock Market, and News pages. It refreshes prices, percentages, direction arrows, and the Arabic date. It also exports a separate updated JPG for each page.

## Folders

```text
input/
  templates/  Four JPG backgrounds
output/       Generated PDF files
```

The Word document can be anywhere on the computer; it does not need to be copied into the project. The original Word and JPG files are read-only inputs. The application does not edit them.

## Install

From the project directory in PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

PDF text overlays use the bundled Zain Bold font for Arabic and Manrope Bold for English and numbers. No system font configuration is required.

## Run

Open the application:

```powershell
python main.py
```

Choose a `.docx` file from any folder, click **Generate 6-Page PDF + JPG Images**, and choose where to save the PDF. The date is set to the computer's current date at export. The six updated JPGs are saved in a sibling folder named `<PDF name>_images`. The news page uses the first three numbered news items from the Word document because the supplied template has three story areas.

If a news item is an HTTPS Arab Finance article URL, the generator uses its Open Graph title and image in that item's template area. Other headlines are rendered as entered. Article links require an internet connection when generating the report.

To use the browser-based uploader locally:

```powershell
streamlit run streamlit_app.py
```

Upload a `.docx` file, enter the ZIP download name (with or without the `.zip` extension), and download an archive containing the combined PDF and six page images.

## Streamlit Community Cloud deployment

GitHub Pages cannot run the Python report generator. To deploy this app, push the project to GitHub, then create a new app in [Streamlit Community Cloud](https://share.streamlit.io/) using `streamlit_app.py` as the entry point. Keep the templates in `input/templates/` and fonts in `assets/fonts/`; they are required at runtime. The `.gitignore` excludes Word documents and generated reports.

Uploaded Word files are sent to Streamlit Community Cloud for processing. The app uses temporary storage for generation and holds the downloadable ZIP in the active session; it does not save uploaded documents or reports to the repository.

Generate PDFs once:

```powershell
python main.py --once
```

Run background automation (watches the configured Word document and checks it at the scheduled times):

```powershell
python main.py --watch
```

Continuous mode generates four separate PDFs on startup, watches the configured Word document for changes, and also runs at configured daily times. Press Ctrl+C to stop.

The outputs are `Gold.pdf`, `Currency.pdf`, `Building_Materials.pdf`, and `Stock_Market.pdf` under `output/`.

For background automation, set `PRICE_WORD_FILE` to the document to watch. This can point to a Word file in any folder:

```powershell
$env:PRICE_WORD_FILE = "D:\path\to\your-file.docx"
python main.py --watch
Remove-Item Env:PRICE_WORD_FILE
```

Without `PRICE_WORD_FILE`, background automation uses the most recently modified `.docx` in `input/word`.

## Configuration

Edit `config.py` to change the schedule (`SCHEDULE_TIMES`), paths, PDF page width, font, or per-field pixel coordinates, font sizes, and colors. Coordinates are measured from the top-left of each 1080×1350 template. The same file maps row labels to template positions, so table order does not determine the mapping.

The reader validates the expected table headers, labels, prices, and signed change directions. If the Word file is incomplete or changes during generation, it reports an error instead of publishing PDFs from that read. Watch events are debounced and concurrent requests are serialized.

## Tests

```powershell
python -m unittest -v
```

