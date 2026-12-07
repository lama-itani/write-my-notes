# Streamlit UI: upload mp3 -> generate notes -> show + download.
import streamlit as st

from webapp.service import generate_notes


def main() -> None:
    st.set_page_config(page_title="Meeting notes", page_icon="📝")
    st.title("Meeting audio to notes")

    upload = st.file_uploader("Upload a meeting recording", type=["mp3"])

    if upload and st.button("Generate notes", type="primary"):
        st.session_state.pop("result", None)
        try:
            with st.spinner("Transcribing and extracting notes (a 30-min file takes a few minutes)..."):
                st.session_state["result"] = generate_notes(upload.name, upload.getvalue())
        except Exception as exc:
            st.error(f"Failed: {exc}")

    if "result" in st.session_state:
        name, notes = st.session_state["result"]
        st.download_button("Download notes.md", notes, file_name=f"{name}-notes.md", mime="text/markdown")
        st.divider()
        st.markdown(notes)
