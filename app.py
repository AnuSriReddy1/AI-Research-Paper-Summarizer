import streamlit as st
from transformers import PegasusTokenizer, PegasusForConditionalGeneration
import torch
import pdfplumber
import nltk
from nltk.tokenize import sent_tokenize
import io

# Download NLTK punkt
nltk.download("punkt")

# Streamlit page config
st.set_page_config(page_title="Research Paper Summarizer", layout="wide")

st.title("📄 Research Paper Summarizer")
st.write(
    "Upload a PDF research paper, and this app will extract the text, split it into chunks, "
    "summarize each chunk using the Pegasus model, and generate a final summary."
)

# Sidebar options
st.sidebar.header("⚙️ Settings")
MODEL_NAME = st.sidebar.selectbox(
    "Choose Pegasus model",
    ["google/pegasus-xsum", "google/pegasus-large", "google/pegasus-arxiv"],
    index=2
)
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
st.sidebar.write(f"Using device: **{DEVICE}**")

chunk_size = st.sidebar.slider("Sentences per chunk", 5, 60, 25)
summary_max_length = st.sidebar.slider("Max tokens per chunk summary", 30, 400, 120)
final_summary_max_length = st.sidebar.slider("Max tokens for final summary", 50, 600, 250)
num_beams = st.sidebar.slider("Beam search (higher = better quality, slower)", 1, 8, 4)

@st.cache_resource
def load_model(model_name):
    tokenizer = PegasusTokenizer.from_pretrained(model_name)
    model = PegasusForConditionalGeneration.from_pretrained(model_name).to(DEVICE)
    model.eval()
    return tokenizer, model

def extract_text_from_pdf(pdf_file):
    text = ""
    with pdfplumber.open(pdf_file) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                text += page_text + "\n"
    return text

def chunk_text(text, max_sentences=25):
    sentences = sent_tokenize(text)
    chunks = []
    for i in range(0, len(sentences), max_sentences):
        chunk = " ".join(sentences[i:i+max_sentences])
        chunks.append(chunk)
    return chunks

def summarize_text(chunks, tokenizer, model, max_length, beams):
    summaries = []
    for chunk in chunks:
        inputs = tokenizer([chunk], truncation=True, padding="longest", return_tensors="pt").to(DEVICE)
        with torch.no_grad():
            summary_ids = model.generate(
                **inputs,
                max_length=max_length,
                num_beams=beams,
                early_stopping=True,
                no_repeat_ngram_size=3
            )
        summary = tokenizer.decode(summary_ids[0], skip_special_tokens=True)
        summaries.append(summary)
    return summaries

# Main app
uploaded_file = st.file_uploader("Upload a research paper (PDF)", type=["pdf"])

if uploaded_file is not None:
    with st.spinner("Loading model..."):
        tokenizer, model = load_model(MODEL_NAME)
    st.success("Model loaded successfully ✅")

    raw_text = extract_text_from_pdf(uploaded_file)

    if not raw_text.strip():
        st.error("No text could be extracted. If your PDF is scanned images, please run OCR first.")
        st.stop()

    st.subheader("📜 Extracted Text (first 2000 characters)")
    st.code(raw_text[:2000] + ("..." if len(raw_text) > 2000 else ""))

    st.write("---")
    st.subheader("🔍 Chunking Document")
    chunks = chunk_text(raw_text, chunk_size)
    st.write(f"Document split into **{len(chunks)}** chunks.")

    if st.button("🚀 Start Summarization"):
        progress = st.progress(0)
        chunk_summaries = []
        for i, chunk in enumerate(chunks):
            summary = summarize_text([chunk], tokenizer, model, summary_max_length, num_beams)[0]
            chunk_summaries.append(summary)
            progress.progress((i+1) / len(chunks))

        st.subheader("📑 Per-chunk Summaries")
        for i, s in enumerate(chunk_summaries, 1):
            st.markdown(f"**Chunk {i}:** {s}")

        st.write("---")
        st.subheader("✨ Final Summary")

        combined = " ".join(chunk_summaries)
        combined_chunks = chunk_text(combined, chunk_size)

        if len(combined_chunks) > 1:
            temp_summaries = summarize_text(combined_chunks, tokenizer, model, final_summary_max_length, num_beams)
            final_input = " ".join(temp_summaries)
        else:
            final_input = combined

        final_ids = model.generate(
            **tokenizer([final_input], truncation=True, padding="longest", return_tensors="pt").to(DEVICE),
            max_length=final_summary_max_length,
            num_beams=num_beams,
            early_stopping=True
        )
        final_summary = tokenizer.decode(final_ids[0], skip_special_tokens=True)

        st.success("✅ Final Summary Generated")
        st.write(final_summary)

        st.download_button("📥 Download Summary", data=final_summary, file_name="summary.txt")

else:
    st.info("Upload a PDF to start summarizing.")
