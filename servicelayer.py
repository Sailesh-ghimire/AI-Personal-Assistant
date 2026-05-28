"""Flask HTTP front-end for MadMax.

Two ways to call POST /process_voice:

1. JSON body: { "text": "what time is it" }
   Use this from chat-style clients that already have a transcript.

2. multipart/form-data with an `audio` file (WAV/AIFF/FLAC).
   The file is transcribed with SpeechRecognition (Google Web ASR) and the
   resulting text is classified. Live mic capture is NOT performed here — that
   only happens in the Eel desktop app.

Either way, the response is:
   { "input": <transcribed/received text>, "tag": <intent>, "confidence": <0..1>, "response": <reply> }
"""

import json
import random

from flask import Flask, jsonify, request
from flask_cors import CORS

import asr
import llm
from actions import dispatch as run_action
from classifier import classify as classify_intent
from config import config
from Speak import Say

app = Flask(__name__)
CORS(app)

with open("intents.json", encoding="utf-8") as f:
    intents = json.load(f)

CONFIDENCE_THRESHOLD = config.confidence_threshold








@app.route("/process_voice", methods=["POST"])
def process_voice():
    try:
        # Pull text from either JSON body or transcribed audio upload.
        sentence = ""
        if request.is_json:
            sentence = (request.get_json(silent=True) or {}).get("text", "")
        elif "audio" in request.files:
            sentence = asr.transcribe_file(request.files["audio"])
        elif "text" in request.form:
            sentence = request.form["text"]

        sentence = (sentence or "").strip().lower()
        if not sentence:
            return jsonify({"error": "no text or audio provided"}), 400

        tag, confidence = classify_intent(sentence)
        result = {
            "input": sentence,
            "tag": tag,
            "confidence": confidence,
            "response": "",
        }

        if confidence <= CONFIDENCE_THRESHOLD:
            # Optional LLM fallback. Disabled by default; configure under [llm].
            llm_reply = llm.chat(sentence) if llm.is_active() else ""
            if llm_reply:
                Say(llm_reply)
                result["action"] = "llm"
                result["response"] = llm_reply
            else:
                msg = "I'm sorry, I didn't understand that."
                Say(msg)
                result["response"] = msg
            return jsonify(result)

        for intent in intents["intents"]:
            if intent["tag"] != tag:
                continue
            reply = random.choice(intent["responses"])
            action = intent.get("action", "none")
            result["action"] = action
            result["response"] = run_action(action, reply, sentence) or reply
            break

        return jsonify(result)

    except Exception as exc:
        app.logger.exception("process_voice failed")
        return jsonify({"error": f"An error occurred: {exc}"}), 500


@app.route("/health", methods=["GET"])
def health():
    return jsonify({
        "status": "ok",
        "intents": len(intents["intents"]),
        "classifier_backend": config.classifier_backend,
        "asr_backend": config.asr_backend,
        "llm_backend": config.llm_backend,
    })


if __name__ == "__main__":
    app.run(debug=True)
