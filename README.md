# 🔥 Kajole Dating Coach — KAJ

**The empowered AI dating coach for short-term dating, hookups, and sexually exciting romance.**

Powered by Kajole's Deepsyke chemistry analysis and Google Gemini AI.

---

## ✨ Features

- 8 Kajole chemistry archetypes (Mystic, Maiden, Queen, Huntress, Magician, Knight, Warrior, King)
- Birth-date based chemistry profiling (Deepsyke AI)
- Empowered, sex-positive, shame-free coaching
- Multi-model Gemini AI with automatic fallback
- Vertex AI support via environment variables
- Texting coaching, escalation techniques, hookup guidance
- Fully responsive gorgeous UI

---

## 🚀 Quick Start

```bash
pip install -r requirements.txt
export GEMINI_API_KEY=your_key_here
python app.py
```

---

## ⚙️ Environment Variables

| Variable | Required | Description |
|---|---|---|
| `GEMINI_API_KEY` | Yes | Google AI Studio API key |
| `VERTEX_PROJECT` | No | GCP project ID (enables Vertex AI mode) |
| `VERTEX_LOCATION` | No | Vertex region (default: `us-central1`) |
| `PORT` | No | Server port (default: `9025`) |

---

## 🤖 AI Model Priority

The app automatically tries these models in order, falling back on quota/errors:

1. `gemini-2.0-flash` ← primary
2. `gemini-2.0-flash-lite`
3. `gemini-1.5-flash`
4. `gemini-1.5-flash-8b`
5. `gemini-1.5-pro`

---

## 🌐 Deploy on Render

1. Push to GitHub
2. Connect repo on [render.com](https://render.com)
3. Add `GEMINI_API_KEY` environment variable in Render dashboard
4. Deploy — the `render.yaml` handles everything

---

## 🔗 Links

- **Kajole App**: [kajole.com](https://kajole.com)
- **Sign Up Free**: [loha.dating/user/sign-up](https://loha.dating/user/sign-up)

---

*Kajole — Date Bold. Own Your Chemistry. Zero Apologies.*