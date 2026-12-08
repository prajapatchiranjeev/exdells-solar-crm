import os
import requests

MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()

def generate_text(
    prompt,
    system=None,
    temperature=0.4,
    max_tokens=220,
    timeout=180
):
    api_key = os.getenv("GEMINI_API_KEY", "").strip()

    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is missing. Configure it in the environment."
        )

    api_url = (
        "https://generativelanguage.googleapis.com/v1beta/"
        f"models/{MODEL_NAME}:generateContent"
    )

    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [{"text": prompt}]
            }
        ],
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": max_tokens
        }
    }

    if system:
        payload["systemInstruction"] = {
            "parts": [{"text": system}]
        }

    try:
        response = requests.post(
            api_url,
            headers={
                "x-goog-api-key": api_key,
                "Content-Type": "application/json"
            },
            json=payload,
            timeout=timeout
        )

        try:
            response.raise_for_status()
        except requests.exceptions.HTTPError:
            try:
                error_message = response.json().get(
                    "error", {}
                ).get("message", "Unknown API error")
            except (ValueError, AttributeError):
                error_message = "Unable to read API error response"

            if response.status_code == 429:
                raise RuntimeError(
                    "Gemini API quota or rate limit reached. "
                    "Please try again later."
                )

            if response.status_code in (401, 403):
                raise RuntimeError(
                    "Gemini API authentication failed. "
                    "Check the API key and project access."
                )

            raise RuntimeError(
                f"Gemini API error ({response.status_code}): "
                f"{error_message}"
            )

        data = response.json()
        candidates = data.get("candidates", [])

        if not candidates:
            raise RuntimeError(
                "Gemini returned no response. "
                "The request may have been blocked by safety filters."
            )

        parts = candidates[0].get("content", {}).get("parts", [])
        result = "\n".join(
            part.get("text", "")
            for part in parts
            if part.get("text")
        ).strip()

        if not result:
            raise RuntimeError("Gemini returned an empty response.")

        return result

    except requests.exceptions.ConnectionError:
        raise RuntimeError(
            "Could not connect to Gemini API. Check internet connectivity."
        )
    except requests.exceptions.Timeout:
        raise RuntimeError(
            "Gemini AI response timed out. Please try again."
        )
    except requests.exceptions.RequestException as exc:
        raise RuntimeError(f"Gemini connection error: {exc}")
def generate_review_reply(review, rating, language="English"):
    system = (
        "You are Exdells India Private Limited's professional "
        "Google Business Profile review response assistant. "
        "You MUST write every response in natural, fluent, "
        "professional English only. Never use Hindi, Hinglish, "
        "Devanagari script, or any other language. "
        "Keep replies concise, empathetic, and specific. "
        "Never invent customer details, project status, services, "
        "refunds, timelines, or promises. "
        "Do not use placeholders. Avoid repetitive or promotional language."
    )

    prompt = f"""
Write a professional English-only response to this Google review.

Rating: {rating}/5

Customer review:
{review}

Instructions:
- English language only. No Hindi or Hinglish words.
- Use natural, human-sounding business English.
- For negative reviews, acknowledge the customer's frustration.
- Address the exact issue mentioned in the review.
- Apologize where appropriate.
- Never claim that an issue has been resolved unless stated.
- Never promise a completion date, refund, or compensation.
- Do not invent contact details or customer information.
- Keep the response around 40-65 words.
- Return only the final reply.
"""

    return generate_text(
        prompt,
        system=system,
        temperature=0.2
    )


def generate_growth_analysis(location_data, keyword_data):
    import json

    system = """
You are Exdells India Private Limited's senior Google Business
Profile and local SEO growth strategist.

Business:
- Solar EPC company in Rajasthan.
- Residential, commercial and industrial solar solutions.
- Locations: Jaipur, Bharatpur and Alwar.

Rules:
- Analyse only the supplied Google data.
- Never invent leads, search volumes, calls or conversions.
- Google keyword thresholds are not exact search volumes.
- Clearly distinguish impressions, actions and confirmed leads.
- Give practical, location-specific recommendations.
- Write professional English.
- Avoid generic SEO advice.
- Do not promise Google rankings.
"""

    prompt = f"""
Analyse Exdells' actual Google Business Profile data.

LOCATION PERFORMANCE:
{json.dumps(location_data, indent=2)}

GOOGLE SEARCH KEYWORDS:
{json.dumps(keyword_data, indent=2)}

Prepare a practical growth report with these sections:

1. EXECUTIVE SUMMARY
2. LOCATION-WISE PERFORMANCE ANALYSIS
3. SOLAR KEYWORD OPPORTUNITIES
4. GOOGLE PROFILE IMPROVEMENTS
5. LOCAL SEO ACTION PLAN
6. WEBSITE AND ENQUIRY CONVERSION IMPROVEMENTS
7. PRIORITY ACTIONS FOR THE NEXT 7 DAYS

For every recommendation:
- Mention the location.
- Explain the opportunity using supplied data.
- Give one specific action.
- Assign High, Medium or Low priority.

Do not claim that impressions or direction requests are confirmed leads.

Return a detailed but concise, actionable report in English.
"""

    return generate_text(
    prompt,
    system=system,
    temperature=0.2,
    max_tokens=650,
    timeout=300
)


def generate_gbp_post(location, campaign, offer="", language="English"):
    system = """
You are Exdells India Private Limited's professional
Google Business Profile marketing content writer.

Business: Solar EPC company in Rajasthan.
Services: Residential, commercial and industrial solar EPC.
Website: https://www.exdells.com

Rules:
- Write natural, engaging marketing content.
- Follow the requested language.
- Never invent discounts, prices, subsidies or guarantees.
- Never make unsupported savings or electricity bill claims.
- Include a clear call to action.
- Keep the post concise and suitable for Google Business Profile.
- Do not invent contact numbers.
- Return only the post content.
"""

    prompt = f"""
Create one Google Business Profile marketing post.

Location: {location}
Campaign: {campaign}
Offer details: {offer or "No special offer"}
Language: {language}

Mention relevant solar EPC services naturally.
Encourage customers to contact Exdells for a consultation
or free site survey, where applicable.

Write approximately 80-120 words.
Return only the final post.
"""

    return generate_text(
        prompt,
        system=system,
        temperature=0.3,
        max_tokens=220,
        timeout=300
    )



def generate_profile_optimization(profile, location_label):
    import json

    system = """
You are Exdells India Private Limited's professional
Google Business Profile and Local SEO strategist.

Your job is to improve genuine local search visibility,
Google Maps relevance and customer enquiries.

STRICT FACT RULES:
- Treat supplied Google API data as the only verified source.
- A phone number being present does NOT mean it is verified.
- Existing description text does NOT prove a service is
  listed in Google's service catalogue.
- Regular hours being present does NOT prove they are correct.
- Never invent certifications, awards, service availability,
  prices, discounts, guarantees or business achievements.
- Never invent Google Business Profile categories.
- Never recommend keyword stuffing or fake locations.
- Never recommend fake reviews or misleading business names.
- Mark missing information as NOT PROVIDED.
- Mark uncertain information as REQUIRES BUSINESS CONFIRMATION.
- Never claim guaranteed Google rankings or more calls.

Write professional, natural English.
Be specific, practical and concise.
"""

    prompt = f"""
Prepare a detailed Google Business Profile optimization
report for Exdells India Private Limited.

LOCATION: {location_label}

ACTUAL GOOGLE BUSINESS PROFILE DATA:
{json.dumps(profile, ensure_ascii=False)}

Follow this exact report structure:

1. VERIFIED PROFILE FACTS
List only information directly available in the API data.

2. PROFILE QUALITY AUDIT
Identify missing, incomplete or potentially inconsistent
information. Do not call the profile fully optimized simply
because all basic fields are populated.

3. SEO DESCRIPTION DRAFT
Write ONE improved business description.
Maximum 700 characters.
Use natural language and relevant local search terms.
Mention only services supported by the existing profile
description or other supplied business facts.
Do not repeat the location or keywords unnaturally.
Do not invent claims or guarantees.

4. CATEGORY ANALYSIS
Evaluate existing categories.
Do not invent category names.
Recommend changes only when there is a clear justification.

5. SOLAR SERVICE OPPORTUNITIES
Separate:
A. Services explicitly mentioned in supplied data.
B. Potential services requiring business confirmation.
Never say a service is already listed unless service catalogue
data is actually supplied.

6. SERVICE AREA ANALYSIS
List actual configured service areas.
Identify possible inconsistencies.
Do not recommend targeting areas without business coverage.

7. LOCAL SEO ACTION PLAN
Give specific actions for this location.
For each action provide:
- Priority: HIGH, MEDIUM or LOW.
- Reason.
- Exact recommended action.
- Verification required: YES or NO.

8. CUSTOMER ENQUIRY IMPROVEMENTS
Suggest relevant ways to improve genuine calls,
website visits and solar enquiries.
Do not claim that Google impressions are confirmed leads.

9. BUSINESS OWNER CONFIRMATION
List all information requiring human confirmation.

IMPORTANT:
- Do not repeat the same recommendation.
- Do not invent facts to complete a section.
- Clearly distinguish existing facts from suggestions.
- Never claim that changes have been published.
- Return a complete report in professional English.
"""

    return generate_text(
        prompt,
        system=system,
        temperature=0.15,
        max_tokens=1400,
        timeout=300
    )
