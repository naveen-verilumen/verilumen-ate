# IDDQ Optimizer (block B03), upload-driven

    cd tools/iddq_opt
    pip install -r requirements.txt
    python -m pytest -q

The app opens with synthetic demo data (`demo/demo_data.xlsx`, made-up values that pass the checks); an upload replaces it. Tests read `../../IDDQ_Dataset.xlsx`.

Rebuild the screen after frontend changes: `cd frontend && npm ci && npm run build`
