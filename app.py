from flask import Flask, request, jsonify
from flask_cors import CORS
from openai import OpenAI
import pdfplumber
from io import BytesIO
import re
import os

# -------------------- APP SETUP --------------------

app = Flask(__name__)
CORS(app)

# -------------------- OPENAI SETUP --------------------

client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))

MODEL_NAME = "gpt-4o-mini" 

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

# -------------------- OPENAI QUERY --------------------

def query_openai_for_contract(query: str, is_file: bool = False) -> str:
    try:
        if is_file:
            final_prompt = query
        else:
            final_prompt = f"""
You are Chickle, an AI Contract Expert. Provide clear, structured, and legally sound responses for contract-related tasks.

Guidelines:
- Use ## for main sections and ### for subsections
- Use bullet points (-) for lists
- Use **bold** for contract-specific legal terms
- Be concise and professional
- No greetings unless user greets first

Rules:
- Only answer contract-related questions
- If non-contract legal query, respond:
"⚠️ I focus only on contract-related queries.

Please use Chickle’s Legal Assistant instead:
👉 https://chicklelegalassistai.netlify.app"

User query:
{query}
"""

        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": "You are a legal contract expert AI."},
                {"role": "user", "content": final_prompt}
            ],
            temperature=0.3,
            max_tokens=1200
        )

        text = response.choices[0].message.content
        return clean_markdown(text)

    except Exception as e:
        print("[ERROR] OpenAI failure:", e)
        return "⚠️ Failed to process query. Please try again later."

# -------------------- ROUTE --------------------

@app.route("/ask", methods=["POST"])
def ask_contract_ai():
    user_query = ""
    pdf_text = ""

    try:
        # ---------- MULTIPART (PDF UPLOAD) ----------
        if request.content_type and request.content_type.startswith("multipart/form-data"):
            user_query = request.form.get("query", "").strip()
            file = request.files.get("file")

            if file and file.filename.lower().endswith(".pdf"):
                try:
                    with pdfplumber.open(BytesIO(file.read())) as pdf:
                        for page in pdf.pages:
                            text = page.extract_text()
                            if text:
                                pdf_text += text + "\n"

                    pdf_text = pdf_text.strip()

                    if not pdf_text:
                        return jsonify({
                            "response": "⚠️ The uploaded PDF appears empty or unreadable."
                        })

                except Exception as e:
                    print("[ERROR] PDF read failed:", e)
                    return jsonify({
                        "response": "⚠️ Failed to read the uploaded PDF."
                    })

        # ---------- JSON ----------
        else:
            data = request.get_json(silent=True) or {}
            user_query = data.get("query", "").strip()

        if not user_query:
            return jsonify({"error": "No query provided"}), 400

        lower_query = user_query.lower()
        print("[INFO] /ask →", user_query)

        # ---------- STATIC RESPONSES ----------
        if any(p in lower_query for p in ["who are you", "what is your name", "who r u"]):
            response_text = "I am Chickle, your AI Contract Analyzer."

        elif any(p in lower_query for p in [
            "what can you do", "what you can do", "your features",
            "your capabilities", "what services", "what do you do"
        ]):
            response_text = """
## My Capabilities

- 📄 Drafting professional contracts
- 📑 Analyzing uploaded contracts
- ✍️ Improving or editing clauses
- ⚠️ Identifying legal risks
- ✅ Ensuring compliance
- 🧠 Explaining contract terms simply

📎 Upload a contract or ask a contract-related question.
"""

        # ---------- OPENAI ----------
        else:
            if pdf_text:
                combined_prompt = f"""
Analyze the following contract and answer the user query.

--- CONTRACT ---
{pdf_text}

--- QUESTION ---
{user_query}
"""
                response_text = query_openai_for_contract(combined_prompt, is_file=True)
            else:
                response_text = query_openai_for_contract(user_query)

    except Exception as e:
        print("[ERROR] Request failed:", e)
        response_text = "⚠️ Internal server error. Please try again."

    response_text = clean_markdown(response_text)

    if not response_text:
        response_text = "⚠️ No response generated. Please refine your query."

    return jsonify({"response": response_text})

# -------------------- ENTRY --------------------

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug=False
    )
