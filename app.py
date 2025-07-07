from flask import Flask, request, jsonify
import google.generativeai as genai
from flask_cors import CORS

app = Flask(__name__)
CORS(app)  # Enable CORS to allow requests from frontend

# Configure Gemini API
genai.configure(api_key="AIzaSyADz1NKCwyDqniOj2N6A-VhJNQjCYTR4C0")
model = genai.GenerativeModel("gemini-2.5-pro")

# List of legal keywords for quick filtering
LEGAL_KEYWORDS = [
    # Core terms
    "law", "legal", "attorney", "advocate", "lawyer", "judge", "court", "lawsuit",
    "case", "act", "section", "article", "clause", "statute", "bill", "penalty",
    "fine", "offense", "crime", "violation", "liable", "guilty", "innocent",
    "punishment", "evidence", "trial", "prosecution", "defense", "bail",
    
    # Contracts
    "contract", "agreement", "terms", "conditions", "breach", "enforce", 
    "termination", "void", "obligation", "liability", "indemnity", "consideration",
    "party", "parties", "offer", "acceptance", "negotiation", "memorandum", 
    "mou", "nda", "non-disclosure", "non compete", "warranty", "guarantee", 
    "payment terms", "signatory", "binding", "counterpart", "execution",

    # Corporate/Business
    "corporate", "company", "firm", "organization", "startup", "shareholder", 
    "director", "ceo", "founder", "stock", "equity", "dividend", "partnership", 
    "joint venture", "ipo", "merger", "acquisition", "compliance", "regulation",
    "policy", "bylaws", "governance", "risk", "audit", "due diligence", "contractor",

    # Property / IP
    "property", "ownership", "title", "transfer", "lease", "rent", "tenancy",
    "land", "mortgage", "real estate", "intellectual property", "ip", "patent", 
    "copyright", "trademark", "infringement", "license", "licensing", "rights",
    "usage rights", "royalty",

    # Employment Law
    "employment", "employee", "employer", "termination", "resignation", "layoff",
    "contractor", "full-time", "part-time", "salary", "wages", "working hours", 
    "overtime", "leave", "benefits", "harassment", "discrimination", 
    "equal opportunity", "labor law", "grievance", "disciplinary", "notice period",
    "hiring", "firing", "non-compete", "employment contract",

    # Civil/Criminal
    "civil", "criminal", "family", "marriage", "divorce", "custody", "child support", 
    "alimony", "domestic", "injunction", "tort", "negligence", "damages", 
    "compensation", "fraud", "forgery", "assault", "theft", "homicide", "bail",
    "remand", "arrest", "conviction", "acquittal",

    # Regulatory/Compliance
    "gdpr", "data protection", "privacy", "compliance", "sebi", "sec", "ftc", "hipaa",
    "registration", "certification", "filing", "reporting", "kpi",
    "internal audit", "external audit", "risk assessment", "sanction", "penal code",
    "financial act", "banking regulation", "tax", "gst", "irs", "income tax",
    "customs", "duty", "import", "export", "foreign exchange", "aml", "kyc",

    # Misc Legal
    "jurisdiction", "precedent", "litigation", "arbitration", "mediation", "settlement",
    "hearing", "deposition", "affidavit", "notarized", "power of attorney", 
    "will", "testament", "estate", "inheritance", "trust", "executor", "beneficiary"
]


def is_legal_query(query):
    """Checks if query contains legal-related keywords."""
    return any(keyword in query.lower() for keyword in LEGAL_KEYWORDS)


def query_gemini_for_legal(query):
    """Generates a legal answer using Gemini Flash (single prompt)."""
    try:
        prompt = f"""
You are an AI Legal Expert. Only respond to legal queries involving law, compliance, rights, or contracts. And analyzing and creating contract including T&C, privacy policy, etc,..
If the query is not legal-related, respond with:
⚠️ Please provide a valid legal query .

User query: {query}
"""
        response = model.generate_content(prompt)
        return response.candidates[0].content.parts[0].text
    except Exception as e:
        print(f"[ERROR] Gemini API failed: {e}")
        return "⚠️ Failed to process query. Please try again later."

@app.route("/ask", methods=["POST"])
def ask_legal_ai():
    data = request.json
    user_query = data.get("query", "").strip()

    print("[INFO] /ask was called. Query:", user_query)

    if not user_query:
        return jsonify({"error": "No query provided"}), 400

    try:
        if is_legal_query(user_query):
            response_text = query_gemini_for_legal(user_query)
        else:
            response_text = "⚠️ This is not a legal question. I can help you to analyze legal contracts and legal contract generation. So please provide a  valid legal query."
    except Exception as e:
        print(f"[ERROR] Processing failed: {e}")
        response_text = "⚠️ Internal error. Please try again later."

    return jsonify({"response": response_text})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
