# Patrika invitation studio

Run from this directory with `.venv/bin/python app.py` and visit http://127.0.0.1:18765. The local environment and three private fixtures are ready on this Mac. For a clean install use Python 3.12 and the following commands.

    python3 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
    .venv/bin/python import_legacy.py
    .venv/bin/python app.py

The importer expects the original Downloads/Patrika/templates/001-* and 002-* packages and Downloads/mangalsutra_editor.html. Skip import for upload-only use. Docker Compose can run the service with local fixtures mounted via `docker compose up --build`. Stop any instance on the same port first.

## Workflow

Choose an existing job in the top menu or start a new one. Use a legacy design to try the editor free. Inspect the proof, approve, change text and download. The operator ZIP contains the original sample, metadata and standalone editor. Download personalised SVG and PNG separately. Customer edits stay in browser memory. Use print for browser PDF output.

For licensed PNG, JPEG or WebP artwork confirm rights and approve the master. Approval runs local Marathi OCR on the approved master. Review proposals and drag only for missing lines. Install Tesseract 5 on PATH (brew install tesseract on macOS). The Marathi model in tessdata comes from https://github.com/tesseract-ocr/tessdata_fast under the included Apache license. If OCR is unavailable, manual mapping and optional paid AI detection remain available. Enter unique IDs, sample values, hex colors, sizes and weights (400 or 700). Check all rectangles carefully. Cleanup replaces every pixel inside the rectangles using Telea. Avoid ornaments and watermarks. Inspect the clean plate before approval and adjust masks if needed. Use a local Devanagari font. Standalone SVG appearance depends on installed fonts.

For inspiration, redact personal information yourself before uploading. Enter event, language and style instructions without private details. Generate creates an abstract brief from the reference then passes the image and brief together to the image edit endpoint. Regenerate from reference uses the upload and your notes directly and archives the previous master under versions. Review it before requesting optional region suggestions. Check transcription and placement manually. Optional AI proof review sends the master, artwork and rendered sample. No customer edits are sent. All paid actions require confirmation.

## API spend

Copy .env.example to .env, set OPENAI_API_KEY and a positive JOB_LIMIT_USD, then restart. Zero disables paid actions. The threshold stops subsequent calls once reached. One call can exceed it. No automatic retries. Failures without usage block further paid calls on that job. Reconcile unknowns with provider billing before starting another job. Never share .env or private job directories.

    .venv/bin/python costs.py
    .venv/bin/python costs.py --model gpt-6.2-sol --input 2000 --cached 500 --output 400
    .venv/bin/python costs.py --model gpt-image-2.6-sunburst --input 500 --output 4000

Input includes cache reads, writes and any image input. For image models --image specifies the image portion. The calculator examples use hypothetical token counts. Each job saves calls, token usage, rates and known USD subtotals by requested model in jobs/<id>/costs.json. Unknowns are excluded from the subtotal. Estimates use standard short-context pricing, default cache write duration and no tax, currency conversion or infrastructure charges. Requests over 128k input tokens or ambiguous mixed image caching are marked unknown. Prices can change. Update rates.json and restart after checking https://developers.openai.com/api/docs/models/ followed by each model ID. Rates checked 2026-12-16. Both image models list the same token rates. Token consumption can differ.

## Verification and scope

    .venv/bin/python -m unittest test_engine
    .venv/bin/python -m pip install playwright==1.58.0
    .venv/bin/python -m playwright install chromium
    .venv/bin/python browser_test.py

Local tests passed for simulated generation, rate arithmetic, duplicate protection, threshold checks, rights, approval ordering and mask preservation. Chromium covered Marathi changes, downloads, ZIP SVG parsing, standalone reopening on all three fixtures and licensed upload through proof. Browser tests use temporary jobs. Live API access, Docker, PDF geometry and visual approval remain unverified.

Single-operator local prototype. Keep it on loopback. No production authentication, tenant isolation, distributed queue, automatic redaction, retention policy, PDF/SVG ingestion, dedicated OCR, automatic complex retouching, interchangeable image slots, payments or public publishing. Manual inspection is required for overlap, fonts, glyphs and residual text. Job files persist until removed. Do not distribute private archive metadata or source art without permission.

### Editable headings and couple positions

Review all detected text, including headings and prefixes. OCR can miss calligraphy, short words or multi-column text. Add missing lines before cleanup. For paired controls, use field IDs groom and bride, plus matching suffixes Title, Parents and Relation for the two sides. Swap bride & groom moves those fields into each other's layout boxes. Any two fields can also trade positions via the field selectors. Approval records the current positions and styles in the template package. Personal text changes remain local. Check repeated dates in the invitation and schedule separately.

For newly mapped masters, every confirmed region gets Original and Edited previews. Original shows pixels from the approved master in their source position. Typing or choosing a font activates Edited. Switching to Original retains the draft in this tab. Reset, navigation and reload clear unsaved drafts. A moved field uses the font version until it returns to its original position. Standalone editor packages contain the original crops and sample data. Personalised PNG and SVG exports contain the selected appearance. Check all masks and spelling before sharing.
