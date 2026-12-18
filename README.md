# 🧵 StitchSpec AI

Chat with an AI pattern maker and download a crewneck T-shirt pattern (SVG, A4 tiled PDF, DXF).

**How it works:** Claude gathers and sanity-checks measurements, then calls the `generate_tshirt_pattern` tool.
A deterministic Python engine (shapely + reportlab + ezdxf) computes all curves. The LLM never draws geometry.

```
app.py                 Streamlit UI + Claude tool-use loop
system_prompt.md       StitchSpec AI persona and rules (edit freely)
stitchspec/engine.py   validation, Bezier drafting, seam allowances, layout
stitchspec/export.py   SVG / tiled A4 PDF / DXF writers
stitchspec/tool.py     tool JSON schema + runner
tests/                 pytest suite (runs in GitHub Actions)
```

## Run locally
```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...      # or paste it in the sidebar
streamlit run app.py
pytest -q
```

## Push to GitHub
```bash
git init && git add . && git commit -m "StitchSpec AI"
git branch -M main
git remote add origin https://github.com/<you>/stitchspec-ai.git
git push -u origin main
```

## Deploy free on Streamlit Community Cloud
1. Go to https://share.streamlit.io and choose **New app**, then pick this repo, branch `main`, file `app.py`.
2. Under **Advanced settings > Secrets** add: `ANTHROPIC_API_KEY = "sk-ant-..."`
3. Deploy. Optional secret: `STITCHSPEC_MODEL` to change the Claude model.

> A public deployment spends your API credits. Keep the app private, or add a password gate in `app.py`.

## Drafting notes
- Dimensions are finished garment measurements in cm. Cut line = stitch line + seam allowance (hem uses the hem allowance, folds have none).
- Sleeve cap height is solved so the cap equals the armhole length plus ease (0.5 to 1.5 cm depending on stretch).
- Neckband is cut shorter than the neck opening by 5 to 25% depending on fabric stretch.
- Always print the PDF at 100% and check the 10 x 10 cm calibration square on the cover page.
