import argparse
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from creatives_free import suggest_creative_briefs
from googleads_client import load_googleads_client, normalize_customer_id
from keyword_ideas import get_keyword_ideas
from llm_openrouter import OpenRouterJSONAgent
from prompts import JSON_SCHEMA_HINT, SYSTEM_PROMPT
from publisher import publish_search_campaign_from_kit
from site_crawler import fetch_site_text


def _extract_seed_keywords(site_digest: Dict[str, Any], fallback: List[str]) -> List[str]:
    seed: List[str] = []
    for page in (site_digest.get("pages", []) or [])[:8]:
        title = (page.get("title") or "").strip()
        if not title:
            continue
        words = [w.strip(" ,.-_/") for w in title.split() if len(w.strip(" ,.-_/")) > 2]
        seed.extend(words[:8])
    deduped = list(dict.fromkeys([s for s in seed if s]))
    return deduped[:30] if deduped else fallback


def _write_json(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _build_kit(
    *,
    api_key: str,
    model: str,
    site_digest: Dict[str, Any],
    keyword_ideas: List[Dict[str, Any]],
    daily_budget_ils: int,
) -> Dict[str, Any]:
    agent = OpenRouterJSONAgent(api_key=api_key, model=model)
    payload = {
        "site_digest": site_digest,
        "keyword_ideas": keyword_ideas,
        "instructions": JSON_SCHEMA_HINT,
        "constraints": {"channel": "SEARCH", "goal": "LEADS", "no_ga4": True},
    }
    kit = agent.run_json(SYSTEM_PROMPT, payload, temperature=0.2)
    kit.setdefault("campaign", {})
    kit["campaign"]["daily_budget_ils"] = int(daily_budget_ils)
    return kit


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Automate Google Search campaign generation and optional publishing."
    )
    parser.add_argument("--site-url", required=True, help="Landing site URL.")
    parser.add_argument("--customer-id", default=os.getenv("GOOGLE_ADS_CUSTOMER_ID", ""), help="Google Ads customer ID.")
    parser.add_argument("--yaml-path", default=os.getenv("GOOGLE_ADS_YAML_PATH", "google-ads.yaml"), help="Path to google-ads.yaml.")
    parser.add_argument("--openrouter-api-key", default=os.getenv("OPENROUTER_API_KEY", ""), help="OpenRouter API key.")
    parser.add_argument("--model", default="openai/gpt-4o-mini", help="OpenRouter model.")
    parser.add_argument("--language-code", default="en", help="Keyword ideas language code.")
    parser.add_argument("--daily-budget-ils", type=int, default=120, help="Daily campaign budget (ILS).")
    parser.add_argument("--max-pages", type=int, default=6, help="Max site pages to crawl.")
    parser.add_argument("--max-keyword-ideas", type=int, default=50, help="Max keyword ideas to request.")
    parser.add_argument("--publish", action="store_true", help="Publish generated campaign to Google Ads.")
    parser.add_argument("--output-dir", default="", help="Output directory for artifacts.")
    args = parser.parse_args()

    output_dir = Path(args.output_dir) if args.output_dir else Path("runs") / datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"[1/5] Crawling site: {args.site_url}")
    site_digest = fetch_site_text(args.site_url.strip(), max_pages=int(args.max_pages))
    _write_json(output_dir / "site_digest.json", site_digest)

    customer_id = normalize_customer_id(args.customer_id) if args.customer_id else ""
    keyword_ideas: List[Dict[str, Any]] = []
    if customer_id:
        print("[2/5] Fetching keyword ideas from Google Ads")
        client = load_googleads_client(args.yaml_path)
        seed = _extract_seed_keywords(site_digest, fallback=["service", "pricing", "quote"])
        keyword_ideas = get_keyword_ideas(
            client=client,
            customer_id=customer_id,
            seed_keywords=seed,
            page_url=args.site_url.strip(),
            language_code=args.language_code.strip() or "en",
            max_results=int(args.max_keyword_ideas),
        )
    else:
        print("[2/5] Skipping keyword ideas (no customer ID provided)")
    _write_json(output_dir / "keyword_ideas.json", {"items": keyword_ideas})

    if not args.openrouter_api_key:
        raise ValueError("Missing OpenRouter API key. Set --openrouter-api-key or OPENROUTER_API_KEY.")

    print(f"[3/5] Building campaign kit with model: {args.model}")
    kit = _build_kit(
        api_key=args.openrouter_api_key,
        model=args.model,
        site_digest=site_digest,
        keyword_ideas=keyword_ideas,
        daily_budget_ils=args.daily_budget_ils,
    )
    _write_json(output_dir / "campaign_kit.json", kit)

    print("[4/5] Creating creative briefs")
    positioning = kit.get("positioning", {}) or {}
    product = positioning.get("offer", "Your service")
    angles = positioning.get("angles", ["Fast", "Affordable", "Trusted"])
    if not isinstance(angles, list) or not angles:
        angles = ["Fast", "Trusted", "Affordable"]
    creative_briefs = suggest_creative_briefs(product, angles)
    _write_json(output_dir / "creative_briefs.json", {"items": creative_briefs})

    publish_result: Dict[str, Any] = {"status": "not_published"}
    if args.publish:
        if not customer_id:
            raise ValueError("--publish requires --customer-id (or GOOGLE_ADS_CUSTOMER_ID).")
        print("[5/5] Publishing to Google Ads")
        client = load_googleads_client(args.yaml_path)
        publish_result = publish_search_campaign_from_kit(
            client=client,
            customer_id=customer_id,
            kit=kit,
            final_url=args.site_url.strip(),
        )
    else:
        print("[5/5] Publish skipped (run with --publish to push campaign)")

    _write_json(output_dir / "publish_result.json", publish_result)
    print("\nAutomation complete.")
    print(f"Artifacts directory: {output_dir}")
    print(f"Generated ad groups: {len(kit.get('ad_groups', []))}")
    print(f"Keyword ideas: {len(keyword_ideas)}")
    print(f"Publish status: {publish_result.get('status', 'n/a')}")


if __name__ == "__main__":
    main()
