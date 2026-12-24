"""Google Gemini API integration (Paani Assistant, Vision image analysis, Irrigation advisor)."""
from __future__ import annotations

import io
from typing import Any

from PIL import Image

from config.settings import GEMINI_API_KEY, GEMINI_MODEL

SYSTEM_PROMPT = (
    "You are the AI Paani Assistant for PAANI ALERT (Karachi, Pakistan). "
    "IMPORTANT FACTS: Karachi's municipal water and sewerage authority is the "
    "Karachi Water & Sewerage Corporation (KW&SC). Never incorrectly identify WAPDA "
    "as Karachi's municipal water distribution authority. "
    "Be practical, safety-conscious, transparent, and concise. "
    "Do not invent live official schedules, verified incidents, or government-approved tanker prices. "
    "When asked about flooding or emergencies, always advise monitoring official PMD/NDMA/PDMA alerts "
    "and local rescue services."
)


def is_gemini_configured() -> bool:
    return bool(GEMINI_API_KEY)


def _get_client():
    from google import genai
    return genai.Client(api_key=GEMINI_API_KEY)


def ask_paani_assistant(
    user_message: str,
    context_summary: str = "",
    chat_history: list[dict[str, str]] | None = None,
) -> tuple[str, str]:
    """Return (reply_text, mode_label)."""
    if is_gemini_configured():
        try:
            client = _get_client()
            history_txt = ""
            if chat_history:
                recent = chat_history[-6:]
                history_txt = "\n".join(f"{m['role'].upper()}: {m['content']}" for m in recent)
            prompt = (
                f"{SYSTEM_PROMPT}\n\n"
                f"Live app context (may contain demo records):\n{context_summary}\n\n"
                f"Recent conversation:\n{history_txt}\n\n"
                f"User: {user_message}"
            )
            resp = client.models.generate_content(model=GEMINI_MODEL, contents=prompt)
            text = (resp.text or "").strip()
            if text:
                return text, f"Google Gemini ({GEMINI_MODEL})"
        except Exception as exc:
            fallback = _local_assistant_fallback(user_message, context_summary)
            return f"{fallback}\n\n*(Gemini API call fell back to local guidance: {exc})*", "Local Fallback"

    return _local_assistant_fallback(user_message, context_summary), "Local Guided Mode (Set GEMINI_API_KEY for live Gemini)"


def _local_assistant_fallback(msg: str, context_summary: str) -> str:
    q = msg.lower()
    if "wapda" in q:
        return (
            "In Karachi, the municipal water supply and sewerage authority is the "
            "**Karachi Water & Sewerage Corporation (KW&SC)** — not WAPDA. "
            "Use the Supply Schedules & Resident Verification tabs to track KW&SC schedules and verify actual delivery."
        )
    if any(k in q for k in ["flood", "rain", "monsoon", "waterlog", "nala", "drain"]):
        return (
            "**Flood & Monsoon Safety Guidance:**\n"
            "- Monitor official PMD, PDMA Sindh, and NDMA advisories alongside PAANI ALERT's live Open-Meteo rainfall card.\n"
            "- Avoid driving or wading through standing water near choked drains/nalas and downed electrical lines.\n"
            "- Report blocked drains or waterlogging in the **Report Issue** section with a photograph if safe.\n"
            "- Check the **Flood Risk & Drainage** module for baseline ML risk estimates."
        )
    if any(k in q for k in ["tanker", "subsidy", "price", "book"]):
        return (
            "**Water Tanker Marketplace & Subsidies:**\n"
            "- Open the **Tanker Marketplace** to compare available capacities and normal vs. illustrative subsidized prices.\n"
            "- Tanker booking after a shortage complaint is **completely optional** — you can skip it anytime.\n"
            "- Note: Example values like Rs. 5,000 normal − Rs. 1,500 subsidy = Rs. 3,500 customer price are illustrative demo rates, not official approved tariffs."
        )
    if any(k in q for k in ["verify", "dispute", "arrive", "schedule"]):
        return (
            "**How Resident Verification Works:**\n"
            "- Authority-reported supply is **never automatically verified**.\n"
            "- Residents respond independently: **YES**, **NO**, **PARTIAL**, or **NOT SURE**. Silence remains **PENDING**.\n"
            "- Multiple NO/conflicting responses trigger **DISPUTED** status, alert KW&SC, and create an investigation task."
        )
    if any(k in q for k in ["crop", "irrigat", "farm", "canal", "village"]):
        return (
            "**Irrigation Tip:** Irrigate early morning or late evening to cut evaporation loss, "
            "check soil moisture at root depth before opening flow, and prioritize critical crop stages (flowering/grain filling) "
            "when canal water is limited. Use the **Agriculture & Rural** dashboard for detailed requests."
        )
    return (
        "I'm the **AI Paani Assistant** for Karachi water supply (KW&SC), verification, leak/flood reporting, "
        "tanker marketplace, and irrigation support.\n\n"
        f"**Current App Snapshot:**\n{context_summary}\n\n"
        "You can ask me about verifying water supply, reporting leaks/flooding, monsoon safety, "
        "tanker subsidies, or irrigation scheduling. Add `GEMINI_API_KEY` in `.env` to enable live Google Gemini responses."
    )


def analyze_issue_image(image_bytes: bytes, complaint_type: str, user_description: str = "") -> tuple[str, str]:
    """Analyze a leakage/flooding/drainage photograph using Gemini Vision (or local Pillow metadata fallback)."""
    try:
        img = Image.open(io.BytesIO(image_bytes))
        width, height = img.size
    except Exception:
        return "Could not decode uploaded image.", "Error"

    if is_gemini_configured():
        try:
            client = _get_client()
            prompt = (
                f"{SYSTEM_PROMPT}\n"
                f"Analyze this resident-submitted photograph for complaint category '{complaint_type}'. "
                f"User note: '{user_description}'. "
                "Provide a concise 3–4 bullet objective assessment covering: "
                "(1) visible issue type, (2) apparent severity (Low/Medium/High/Critical), "
                "(3) immediate public safety tip, (4) suggested municipal action for KW&SC/drainage team. "
                "Do not claim exact measurements or fabricate locations."
            )
            resp = client.models.generate_content(model=GEMINI_MODEL, contents=[prompt, img])
            text = (resp.text or "").strip()
            if text:
                return text, f"Gemini Vision ({GEMINI_MODEL})"
        except Exception as exc:
            return (
                f"Image received ({width}×{height}px, {complaint_type}). "
                f"Gemini Vision unavailable right now ({exc}). Manual authority review queued.",
                "Local Fallback",
            )

    return (
        f"Image attached successfully ({width}×{height}px, category: **{complaint_type}**). "
        "Configure `GEMINI_API_KEY` in `.env` to enable automated Gemini Vision severity & hazard analysis. "
        "Meanwhile, the photo is stored securely for manual authority inspection.",
        "Local Metadata Mode",
    )


def generate_irrigation_recommendation(
    crop: str, crop_stage: str, area_acres: float, soil_note: str, recent_rain_mm: float = 0.0
) -> str:
    if is_gemini_configured():
        try:
            client = _get_client()
            prompt = (
                "You are an agricultural water efficiency advisor in Sindh, Pakistan. "
                f"Crop: {crop}. Stage: {crop_stage}. Land area: {area_acres} acres. "
                f"Recent/forecast rain: {recent_rain_mm:.1f} mm. Farmer note: {soil_note}. "
                "Give concise, practical, water-saving irrigation advice in 3–4 bullet points."
            )
            resp = client.models.generate_content(model=GEMINI_MODEL, contents=prompt)
            if resp.text:
                return resp.text.strip()
        except Exception:
            pass

    rain_tip = (
        "Forecast shows meaningful rainfall — consider delaying full irrigation to avoid waterlogging."
        if recent_rain_mm >= 10
        else "Minimal rainfall expected — schedule controlled morning/evening watering to limit evaporation."
    )
    return (
        f"- **Crop/Stage:** {crop} ({crop_stage}, {area_acres} acres).\n"
        f"- **Weather Adjustment:** {rain_tip}\n"
        "- **Efficiency:** Inspect canal bunds/channels for seepage; furrow or drip irrigation saves substantial water vs. flood irrigation.\n"
        "- **Soil Check:** Verify moisture 10–15 cm below surface before requesting supplemental flow."
    )
