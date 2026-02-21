from typing import List, Dict, Any, Optional
from google.ads.googleads.client import GoogleAdsClient

def get_keyword_ideas(
    client: GoogleAdsClient,
    customer_id: str,
    seed_keywords: List[str],
    page_url: Optional[str] = None,
    language_code: str = "en",
    geo_target_constants: Optional[List[str]] = None,
    max_results: int = 50,
) -> List[Dict[str, Any]]:
    service = client.get_service("KeywordPlanIdeaService")
    ga_service = client.get_service("GoogleAdsService")

    lang = ga_service.language_constant_path(language_code)

    request = client.get_type("GenerateKeywordIdeasRequest")
    request.customer_id = customer_id
    request.language = lang

    if geo_target_constants:
        for g in geo_target_constants:
            request.geo_target_constants.append(g)

    clean_seed_keywords = [k.strip() for k in seed_keywords if isinstance(k, str) and k.strip()]
    if clean_seed_keywords and page_url:
        request.keyword_and_url_seed.url = page_url
        request.keyword_and_url_seed.keywords.extend(clean_seed_keywords)
    elif clean_seed_keywords:
        request.keyword_seed.keywords.extend(clean_seed_keywords)
    elif page_url:
        request.url_seed.url = page_url
    else:
        raise ValueError("At least one seed keyword or page URL is required for keyword ideas.")

    results = []
    for idea in service.generate_keyword_ideas(request=request):
        m = idea.keyword_idea_metrics
        results.append({
            "text": idea.text,
            "avg_monthly_searches": getattr(m, "avg_monthly_searches", None),
            "competition": str(getattr(m, "competition", "")),
            "low_top_of_page_bid_micros": getattr(m, "low_top_of_page_bid_micros", None),
            "high_top_of_page_bid_micros": getattr(m, "high_top_of_page_bid_micros", None),
        })
        if len(results) >= max_results:
            break
    return results
