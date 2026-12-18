"""StitchSpec AI: chat with Claude, get a downloadable T-shirt pattern."""
import base64
import json
import os
from pathlib import Path

import anthropic
import streamlit as st

from stitchspec.tool import TOOL, run_tool

st.set_page_config(page_title="StitchSpec AI", page_icon="🧵", layout="wide")

SYSTEM_PROMPT = (Path(__file__).parent / "system_prompt.md").read_text(encoding="utf-8")
GREETING = (
    "Hi, I'm **StitchSpec AI**. Tell me a size (XS to XXL) and fit (slim, regular, oversized), your fabric "
    "(stretchy jersey or rigid cotton), and the export you want (SVG preview, A4 tiled PDF, or DXF). "
    "Or give me exact measurements in cm or inches."
)
ss = st.session_state
ss.setdefault("chat", [("assistant", GREETING)])   # what the user sees
ss.setdefault("api", [])                           # what Claude sees
ss.setdefault("pattern", None)                     # latest generated files


def secret(name: str, default: str = "") -> str:
    if os.getenv(name):
        return os.environ[name]
    try:
        return st.secrets[name]
    except Exception:
        return default


with st.sidebar:
    st.title("🧵 StitchSpec AI")
    key = secret("ANTHROPIC_API_KEY") or st.text_input("Anthropic API key", type="password")
    model = st.text_input("Model", secret("STITCHSPEC_MODEL", "claude-sonnet-5-5"))
    if st.button("New pattern / reset chat"):
        for k in ("chat", "api", "pattern"):
            ss.pop(k, None)
        st.rerun()
    st.caption("Geometry is computed by a deterministic engine, never by the LLM. "
               "Claude only gathers and validates measurements, then calls the pattern tool.")


def run_agent(client: anthropic.Anthropic) -> None:
    for _ in range(6):                             # safety cap on tool round-trips
        resp = client.messages.create(model=model, max_tokens=2000, system=SYSTEM_PROMPT,
                                      tools=[TOOL], messages=ss.api)
        blocks = []
        for b in resp.content:
            if b.type == "text" and b.text.strip():
                blocks.append({"type": "text", "text": b.text})
            elif b.type == "tool_use":
                blocks.append({"type": "tool_use", "id": b.id, "name": b.name, "input": b.input})
        ss.api.append({"role": "assistant", "content": blocks})
        text = "\n\n".join(b["text"] for b in blocks if b["type"] == "text")
        if text:
            ss.chat.append(("assistant", text))
        if resp.stop_reason != "tool_use":
            return
        results = []
        for b in blocks:
            if b["type"] == "tool_use":
                summary, files = run_tool(b["input"])
                if files:
                    ss.pattern = {"files": files, "summary": summary}
                results.append({"type": "tool_result", "tool_use_id": b["id"],
                                "content": json.dumps(summary), "is_error": summary["status"] == "error"})
        ss.api.append({"role": "user", "content": results})


if prompt := st.chat_input("e.g. Size M regular fit, cotton jersey, give me an A4 PDF"):
    if not key:
        st.warning("Add your Anthropic API key in the sidebar (or set ANTHROPIC_API_KEY) to start.")
    else:
        n_api, n_chat = len(ss.api), len(ss.chat)
        ss.chat.append(("user", prompt))
        ss.api.append({"role": "user", "content": prompt})
        try:
            with st.spinner("Drafting..."):
                run_agent(anthropic.Anthropic(api_key=key))
        except anthropic.APIError as e:            # roll back so the history stays valid
            del ss.api[n_api:], ss.chat[n_chat:]
            st.error(f"Anthropic API error: {e}")

left, right = st.columns([5, 6], gap="large")
with left:
    for role, text in ss.chat:
        with st.chat_message(role):
            st.markdown(text)

with right:
    pat = ss.pattern
    if not pat:
        st.info("Your pattern preview and downloads will appear here once you confirm the measurements.")
    else:
        f, info = pat["files"], pat["summary"]
        b64 = base64.b64encode(f["svg"].encode()).decode()
        st.markdown(f'<img src="data:image/svg+xml;base64,{b64}" '
                    'style="width:100%;background:#fff;border:1px solid #ddd;border-radius:8px">',
                    unsafe_allow_html=True)
        for w in info["warnings"]:
            st.warning(w)
        d = info["derived"]
        st.caption(f"Armhole depth {d['armhole_depth_cm']} cm | sleeve cap height {d['sleeve_cap_height_cm']} cm | "
                   f"neck opening {d['neck_opening_cm']} cm | neckband {d['neckband_stitched_length_cm']} cm")
        cols = st.columns(3)
        cols[0].download_button("⬇ SVG", f["svg"], "tshirt_pattern.svg", "image/svg+xml")
        if "pdf" in f:
            cols[1].download_button(f"⬇ A4 PDF ({info['pdf_pages']} pages)", f["pdf"], "tshirt_pattern_a4.pdf",
                                    "application/pdf")
        if "dxf" in f:
            cols[2].download_button("⬇ DXF", f["dxf"], "tshirt_pattern.dxf", "application/dxf")
