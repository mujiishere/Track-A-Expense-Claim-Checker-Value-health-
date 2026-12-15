# Known Limitations

1. **Regex fallback limitations**: Unstructured free-form prose bills without `Key: Value` labels rely on live LLM extraction (Gemini/Groq/Ollama); the regex fallback expects semi-structured invoice text.
2. **Scanned image-only PDFs**: `pdfplumber` extracts embedded PDF text; scanned raster-only PDFs without OCR text layer are not OCR'd in the baseline pipeline.
3. **Synthetic data**: Current dev/test sets are synthetically generated; real-world vendor formats may introduce unseen invoice layouts.
4. **Judgment rules offline**: Without an API key or running Ollama instance, judgment rules (`G-5`, `T-2`) fall back to keyword heuristics.
