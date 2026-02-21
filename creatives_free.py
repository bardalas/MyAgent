'''
חינמי: אין "יצירה" חינמית בלתי מוגבלת דרך API.
כאן שמים חיבורים אופציונליים ל:
- Pexels/Unsplash (סטוק חינמי בטיר) -> להוריד תמונות לפי מילות מפתח
- ffmpeg (חינמי) -> לייצר וידאו Slideshow

הקובץ הוא stub: שילוב מלא תלוי במפתח API (לסטוק) ובהתקנת ffmpeg מקומית.
'''
from typing import List, Dict

def suggest_creative_briefs(product_or_service: str, angles: List[str]) -> List[Dict]:
    briefs: List[Dict] = []
    for a in angles:
        briefs.append({
            "angle": a,
            "formats": ["1:1", "9:16", "16:9"],
            "overlay_text_examples": [
                f"{product_or_service} — {a}",
                "Free quote",
                "Call now",
            ],
            "stock_search_terms": [product_or_service, a, "professional", "service", "before after"],
            "video_idea": "Slideshow (5-8 images) + bold overlay text + CTA end card"
        })
    return briefs
