from flask import Flask, request, jsonify
from flask_cors import CORS
import pdfplumber
from io import BytesIO
import re
import os
from openai import OpenAI

# -------------------- APP SETUP --------------------

app = Flask(__name__)
CORS(app)

# -------------------- LLM CONFIG (multi-provider with automatic fallback) --------------------
# Every provider below speaks the OpenAI API format, so switching = changing env vars only.
# A provider is used only if BOTH its key and model are set. They are tried in order;
# if one fails (quota, rate limit, outage), the next one answers.
#
#   Render env vars:
#     GROQ_API_KEY, GROQ_MODEL              (default model: openai/gpt-oss-120b)
#     GEMINI_API_KEY, GEMINI_MODEL          (model required, e.g. a Flash model free in AI Studio)
#     OPENROUTER_API_KEY, OPENROUTER_MODEL  (model required, pick one ending in :free)
#     AI_PROVIDER_ORDER                     (optional, e.g. "gemini,groq,openrouter")

PROVIDER_SPECS = {
    "groq": ("GROQ_API_KEY", "https://api.groq.com/openai/v1", "GROQ_MODEL", "openai/gpt-oss-120b"),
    "gemini": ("GEMINI_API_KEY", "https://generativelanguage.googleapis.com/v1beta/openai/", "GEMINI_MODEL", ""),
    "openrouter": ("OPENROUTER_API_KEY", "https://openrouter.ai/api/v1", "OPENROUTER_MODEL", ""),
}


def build_providers():
    order = os.environ.get("AI_PROVIDER_ORDER", "groq,gemini,openrouter")
    providers = []
    for name in [n.strip().lower() for n in order.split(",") if n.strip()]:
        spec = PROVIDER_SPECS.get(name)
        if not spec:
            continue
        key_env, base_url, model_env, default_model = spec
        key = os.environ.get(key_env, "").strip()
        model = os.environ.get(model_env, default_model).strip()
        if key and model:
            providers.append({
                "name": name,
                "model": model,
                "client": OpenAI(api_key=key, base_url=base_url, timeout=60, max_retries=0),
            })
    return providers


PROVIDERS = build_providers()
print("[INFO] LLM providers active:", [f"{p['name']}:{p['model']}" for p in PROVIDERS] or "NONE")


def call_llm(system_prompt: str, user_prompt: str) -> str:
    """Try each configured provider in order. Returns text, or "" if all fail."""
    for p in PROVIDERS:
        try:
            r = p["client"].chat.completions.create(
                model=p["model"],
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.3,
                max_tokens=4096,
            )
            text = (r.choices[0].message.content or "") if r.choices else ""
            # strip reasoning blocks some models emit
            text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
            if text:
                return text
            print(f"[WARN] {p['name']} returned an empty response, trying next")
        except Exception as e:
            print(f"[ERROR] {p['name']} failed:", repr(e)[:300])
    return ""

SYSTEM_PROMPT = "You are a professional legal contract analyst."

# -------------------- UTILS --------------------

def clean_markdown(text: str) -> str:
    if not text:
        return ""

    # Remove HTML tags
    text = re.sub(r'<[^>]+>', '', text)

    # Normalize bold markers
    text = re.sub(r'\*{3,}([^*]+)\*{3,}', r'**\1**', text)

    # Collapse multiple spaces and tabs inside lines
    text = re.sub(r'[ \t]+', ' ', text)

    # Strip leading/trailing spaces for each line
    lines = [line.lstrip() for line in text.split('\n')]

    # Remove empty lines
    cleaned = '\n'.join(line for line in lines if line.strip())

    return cleaned.strip()


# -------------------- AI QUERY --------------------

def query_ai_for_contract(query: str, is_file: bool = False) -> str:
    try:
        if not is_file:
            prompt = f"""
You are Chickle, an AI Contract Expert. Provide clear, structured, and legally sound responses.

Guidelines:
- Use ## for main sections and ### for subsections
- Use bullet points (-)
- Use **bold** for legal terms
- Be concise and professional
- No greetings unless user greets first

Rules:
- If the user greets, greet back
- Only answer contract-related questions
- If not contract-related, respond exactly with:
"⚠️ I focus only on contract-related queries.
## My Capabilities
    - Draft contracts
    - Analyze agreements
    - Identify risks
    - Improve clauses
    - Explain legal terms
Please use Chickle’s Legal Assistant instead:
👉 https://chicklelegalassistai.netlify.app 

- Always keep the conversation open    
    "

User query:
{query}
"""
        else:
            prompt = query

        text = call_llm(SYSTEM_PROMPT, prompt)
        if not text:
            return "⚠️ AI service temporarily unavailable."

        return clean_markdown(text)

    except Exception as e:
        print("[ERROR] LLM failure:", e)
        return "⚠️ AI service temporarily unavailable."

# -------------------- ROUTE --------------------

@app.route("/ask", methods=["POST"])
def ask_contract_ai():
    user_query = ""
    pdf_text = ""

    try:
        # -------- PDF REQUEST --------
        if request.content_type and request.content_type.startswith("multipart/form-data"):
            user_query = request.form.get("query", "").strip()
            file = request.files.get("file")

            if file and file.filename.lower().endswith(".pdf"):
                with pdfplumber.open(BytesIO(file.read())) as pdf:
                    for page in pdf.pages:
                        text = page.extract_text()
                        if text:
                            pdf_text += text + "\n"

                pdf_text = pdf_text.strip()
                if not pdf_text:
                    return jsonify({"response": "⚠️ Empty or unreadable PDF."})

        # -------- JSON REQUEST --------
        else:
            data = request.get_json(silent=True) or {}
            user_query = data.get("query", "").strip()

        if not user_query:
            return jsonify({"error": "No query provided"}), 400

        lower = user_query.lower()
        print("[INFO] /ask →", user_query)

        # -------- BASIC RESPONSES --------
        if any(p in lower for p in ["who are you", "what is your name"]):
            response = "I am Chickle, your AI Contract Analyzer."

        elif "what can you do" in lower:
            response = """
## My Capabilities
- Draft contracts
- Analyze agreements
- Identify risks
- Improve clauses
- Explain legal terms
"""

        # -------- AI HANDLING --------
        else:
            if pdf_text:
                combined = f"""
Analyze the contract below and answer the question.

--- CONTRACT ---
{pdf_text}

--- QUESTION ---
{user_query}
"""
                response = query_ai_for_contract(combined, is_file=True)
            else:
                response = query_ai_for_contract(user_query)

    except Exception as e:
        print("[ERROR] Request failure:", e)
        response = "⚠️ Internal server error."

    response = clean_markdown(response)
    return jsonify({"response": response})

# -------------------- ENTRY --------------------

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug=False
    )
