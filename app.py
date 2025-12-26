from flask import Flask, request, jsonify
from flask_cors import CORS
import pdfplumber
from io import BytesIO
import re
import os
import requests

# -------------------- APP SETUP --------------------

app = Flask(__name__)
CORS(app)

# -------------------- HF SETUP --------------------

HF_API_KEY = os.environ.get("HF_API_KEY")
HF_MODEL_ID = "NousResearch/Nous-Hermes-2-Mixtral-8x7B-DPO"
HF_API_URL = f"https://router.huggingface.co/hf-inference/models/{model}"

HF_HEADERS = {
    "Authorization": f"Bearer {HF_API_KEY}",
    "Content-Type": "application/json"
}

# -------------------- UTILS --------------------

def clean_markdown(text: str) -> str:
    if not text:
        return ""

    text = re.sub(r'<[^>]+>', '', text)
    text = re.sub(r'\*{3,}([^*]+)\*{3,}', r'**\1**', text)
    text = re.sub(r'[ \t]+', ' ', text)

    lines = [line.strip() for line in text.split('\n')]
    cleaned = '\n'.join(line for line in lines if line)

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
- Only answer contract-related questions
- If not contract-related, respond:
"⚠️ I focus only on contract-related queries.

Please use Chickle’s Legal Assistant instead:
👉 https://chicklelegalassistai.netlify.app"

User query:
{query}
"""
        else:
            prompt = query

        payload = {
            "inputs": prompt,
            "parameters": {
                "max_new_tokens": 900,
                "temperature": 0.25,
                "top_p": 0.9,
                "return_full_text": False
            }
        }

        response = requests.post(
            HF_API_URL,
            headers=HF_HEADERS,
            json=payload,
            timeout=120
        )

        if response.status_code != 200:
            print("[ERROR] HF API:", response.text)
            return "⚠️ AI service temporarily unavailable."

        data = response.json()

        if isinstance(data, list) and "generated_text" in data[0]:
            return clean_markdown(data[0]["generated_text"])

        return "⚠️ No response generated."

    except Exception as e:
        print("[ERROR] AI failure:", e)
        return "⚠️ Failed to process query."

# -------------------- ROUTE --------------------

@app.route("/ask", methods=["POST"])
def ask_contract_ai():
    user_query = ""
    pdf_text = ""

    try:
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

        else:
            data = request.get_json(silent=True) or {}
            user_query = data.get("query", "").strip()

        if not user_query:
            return jsonify({"error": "No query provided"}), 400

        lower = user_query.lower()
        print("[INFO] /ask →", user_query)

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
        print("[ERROR] Request failed:", e)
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

