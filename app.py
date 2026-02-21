import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import streamlit as st

from creatives_free import suggest_creative_briefs
from googleads_client import load_googleads_client, normalize_customer_id
from keyword_ideas import get_keyword_ideas
from llm_openrouter import OpenRouterJSONAgent
from prompts import JSON_SCHEMA_HINT, SYSTEM_PROMPT
from publisher import publish_search_campaign_from_kit
from site_crawler import fetch_site_text

DEFAULT_SETTINGS = {
    "site_url": "https://www.embedit.co.il/",
    "max_pages": 6,
    "openrouter_api_key": "",
    "model": "openai/gpt-4o-mini",
    "yaml_path": "google-ads.yaml",
    "customer_id": "",
    "language_code": "en",
    "daily_budget": 120,
    "max_keyword_ideas": 50,
    "output_root": "runs",
}
SETTINGS_PATH = Path("ui_settings.json")


def _css() -> None:
    st.markdown(
        """
        <style>
        .block-container {padding-top: 1.0rem; padding-bottom: 2rem;}
        .badge {display:inline-block; padding:4px 10px; border-radius:999px; font-size:12px; border:1px solid #d0d7de; margin-right:6px;}
        .small {font-size: 0.88rem; color: #55606f;}
        </style>
        """,
        unsafe_allow_html=True,
    )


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


def _load_settings() -> Dict[str, Any]:
    env_defaults = {
        "openrouter_api_key": os.getenv("OPENROUTER_API_KEY", ""),
        "yaml_path": os.getenv("GOOGLE_ADS_YAML_PATH", "google-ads.yaml"),
        "customer_id": os.getenv("GOOGLE_ADS_CUSTOMER_ID", ""),
    }
    settings = dict(DEFAULT_SETTINGS)
    settings.update(env_defaults)
    if SETTINGS_PATH.exists():
        try:
            data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                settings.update(data)
        except Exception:
            pass
    return settings


def _save_settings(settings: Dict[str, Any]) -> None:
    SETTINGS_PATH.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")


def _write_json(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _build_kit(settings: Dict[str, Any], site_digest: Dict[str, Any], keyword_ideas: List[Dict[str, Any]]) -> Dict[str, Any]:
    agent = OpenRouterJSONAgent(api_key=settings["openrouter_api_key"], model=settings["model"])
    payload = {
        "site_digest": site_digest,
        "keyword_ideas": keyword_ideas,
        "instructions": JSON_SCHEMA_HINT,
        "constraints": {"channel": "SEARCH", "goal": "LEADS", "no_ga4": True},
    }
    kit = agent.run_json(SYSTEM_PROMPT, payload, temperature=0.2)
    kit.setdefault("campaign", {})
    kit["campaign"]["daily_budget_ils"] = int(settings["daily_budget"])
    return kit


def _start_run_dir(settings: Dict[str, Any]) -> Path:
    run_dir = Path(settings["output_root"]) / datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)
    return run_dir


def _render_sidebar(settings: Dict[str, Any]) -> Dict[str, Any]:
    with st.sidebar:
        st.header("Settings")
        st.caption("All fields below are clickable and editable.")

        settings["site_url"] = st.text_input("Site URL", value=settings["site_url"])
        settings["max_pages"] = st.slider("Pages to crawl", min_value=2, max_value=20, value=int(settings["max_pages"]), step=1)

        st.subheader("OpenRouter")
        settings["openrouter_api_key"] = st.text_input("OPENROUTER_API_KEY", type="password", value=settings["openrouter_api_key"])
        settings["model"] = st.text_input("Model", value=settings["model"])

        st.subheader("Google Ads")
        settings["yaml_path"] = st.text_input("google-ads.yaml path", value=settings["yaml_path"])
        settings["customer_id"] = st.text_input("Customer ID", value=settings["customer_id"])
        settings["language_code"] = st.text_input("Keyword language code", value=settings["language_code"])

        st.subheader("Campaign")
        settings["daily_budget"] = st.number_input(
            "Daily budget (ILS)",
            min_value=20,
            max_value=50000,
            value=int(settings["daily_budget"]),
            step=10,
        )
        settings["max_keyword_ideas"] = st.number_input(
            "Max keyword ideas",
            min_value=10,
            max_value=500,
            value=int(settings["max_keyword_ideas"]),
            step=10,
        )
        settings["output_root"] = st.text_input("Output folder", value=settings["output_root"])

        c1, c2 = st.columns(2)
        if c1.button("Save Settings", use_container_width=True):
            _save_settings(settings)
            st.success(f"Saved to {SETTINGS_PATH}")
        if c2.button("Reset Settings", use_container_width=True):
            reset = _load_settings()
            st.session_state["ui_settings"] = reset
            st.rerun()
    return settings


def _init_state() -> None:
    st.session_state.setdefault("ui_settings", _load_settings())
    st.session_state.setdefault("site_digest", None)
    st.session_state.setdefault("kw_ideas", None)
    st.session_state.setdefault("kit", None)
    st.session_state.setdefault("creative_briefs", None)
    st.session_state.setdefault("publish_result", None)
    st.session_state.setdefault("last_run_dir", "")


def _run_pipeline(settings: Dict[str, Any], publish: bool) -> None:
    run_dir = _start_run_dir(settings)
    st.session_state["last_run_dir"] = str(run_dir)

    with st.spinner("Step 1/5: Crawling website"):
        site_digest = fetch_site_text(settings["site_url"].strip(), max_pages=int(settings["max_pages"]))
    st.session_state["site_digest"] = site_digest
    _write_json(run_dir / "site_digest.json", site_digest)

    with st.spinner("Step 2/5: Fetching keyword ideas"):
        kw_ideas: List[Dict[str, Any]] = []
        customer_id = normalize_customer_id(settings["customer_id"]) if settings["customer_id"].strip() else ""
        if customer_id:
            client = load_googleads_client(settings["yaml_path"])
            seeds = _extract_seed_keywords(site_digest, fallback=["service", "pricing", "quote"])
            kw_ideas = get_keyword_ideas(
                client=client,
                customer_id=customer_id,
                seed_keywords=seeds,
                page_url=settings["site_url"].strip(),
                language_code=settings["language_code"].strip() or "en",
                max_results=int(settings["max_keyword_ideas"]),
            )
    st.session_state["kw_ideas"] = kw_ideas
    _write_json(run_dir / "keyword_ideas.json", {"items": kw_ideas})

    if not settings["openrouter_api_key"].strip():
        raise ValueError("OPENROUTER_API_KEY is required.")

    with st.spinner("Step 3/5: Building campaign kit"):
        kit = _build_kit(settings, site_digest, kw_ideas)
    st.session_state["kit"] = kit
    _write_json(run_dir / "campaign_kit.json", kit)

    with st.spinner("Step 4/5: Creating creative briefs"):
        positioning = kit.get("positioning", {}) or {}
        product = positioning.get("offer", "Your service")
        angles = positioning.get("angles", ["Fast", "Affordable", "Trusted"])
        if not isinstance(angles, list) or not angles:
            angles = ["Fast", "Trusted", "Affordable"]
        creative_briefs = suggest_creative_briefs(product, angles)
    st.session_state["creative_briefs"] = creative_briefs
    _write_json(run_dir / "creative_briefs.json", {"items": creative_briefs})

    publish_result: Dict[str, Any] = {"status": "not_published"}
    if publish:
        with st.spinner("Step 5/5: Publishing to Google Ads"):
            if not settings["customer_id"].strip():
                raise ValueError("Customer ID is required for publish.")
            client = load_googleads_client(settings["yaml_path"])
            publish_result = publish_search_campaign_from_kit(
                client=client,
                customer_id=normalize_customer_id(settings["customer_id"]),
                kit=kit,
                final_url=settings["site_url"].strip(),
            )
    st.session_state["publish_result"] = publish_result
    _write_json(run_dir / "publish_result.json", publish_result)


def main() -> None:
    st.set_page_config(page_title="Campaign Automation GUI", layout="wide")
    _css()
    _init_state()

    settings = dict(st.session_state["ui_settings"])
    settings = _render_sidebar(settings)
    st.session_state["ui_settings"] = settings

    st.title("Google Campaign Automation GUI")
    st.caption("Click buttons to crawl, generate assets, and publish campaigns from one place.")

    badges = [
        f"Site: {settings['site_url']}",
        f"Budget: {settings['daily_budget']} ILS/day",
        f"Model: {settings['model']}",
    ]
    st.markdown("".join([f"<span class='badge'>{b}</span>" for b in badges]), unsafe_allow_html=True)

    summary1, summary2, summary3, summary4 = st.columns(4)
    summary1.metric("Pages Crawled", len((st.session_state.get("site_digest") or {}).get("pages", [])))
    summary2.metric("Keyword Ideas", len(st.session_state.get("kw_ideas") or []))
    summary3.metric("Ad Groups", len((st.session_state.get("kit") or {}).get("ad_groups", [])))
    summary4.metric("Last Publish Status", (st.session_state.get("publish_result") or {}).get("status", "n/a"))

    actions = st.container()
    with actions:
        a1, a2, a3, a4 = st.columns(4)
        if a1.button("Run Full Pipeline", use_container_width=True):
            try:
                _run_pipeline(settings, publish=False)
                st.success("Pipeline completed. Publish was skipped.")
            except Exception as e:
                st.error(str(e))
        if a2.button("Run Full + Publish", use_container_width=True):
            try:
                _run_pipeline(settings, publish=True)
                st.success("Pipeline and publish completed.")
            except Exception as e:
                st.error(str(e))
        if a3.button("Save Artifacts Snapshot", use_container_width=True):
            run_dir = _start_run_dir(settings)
            st.session_state["last_run_dir"] = str(run_dir)
            _write_json(run_dir / "site_digest.json", st.session_state.get("site_digest") or {})
            _write_json(run_dir / "keyword_ideas.json", {"items": st.session_state.get("kw_ideas") or []})
            _write_json(run_dir / "campaign_kit.json", st.session_state.get("kit") or {})
            _write_json(run_dir / "creative_briefs.json", {"items": st.session_state.get("creative_briefs") or []})
            _write_json(run_dir / "publish_result.json", st.session_state.get("publish_result") or {})
            st.success(f"Snapshot saved to {run_dir}")
        if a4.button("Clear Current Results", use_container_width=True):
            st.session_state["site_digest"] = None
            st.session_state["kw_ideas"] = None
            st.session_state["kit"] = None
            st.session_state["creative_briefs"] = None
            st.session_state["publish_result"] = None
            st.success("Cleared session results.")

    tabs = st.tabs(["Website", "Keyword Ideas", "Campaign Kit", "Creative Briefs", "Publish", "Run History"])

    with tabs[0]:
        digest = st.session_state.get("site_digest")
        if digest and digest.get("pages"):
            rows = []
            for p in digest["pages"]:
                rows.append(
                    {
                        "url": p.get("url", ""),
                        "title": p.get("title", ""),
                        "meta_description": p.get("meta_description", ""),
                    }
                )
            st.dataframe(rows, use_container_width=True, hide_index=True)
            with st.expander("Raw Website Digest JSON"):
                st.json(digest)
        else:
            st.info("No crawl data yet. Click `Run Full Pipeline` or `Run Full + Publish`.")

    with tabs[1]:
        ideas = st.session_state.get("kw_ideas")
        if ideas:
            st.dataframe(ideas, use_container_width=True, hide_index=True)
        else:
            st.info("No keyword ideas yet.")

    with tabs[2]:
        kit = st.session_state.get("kit")
        if kit:
            st.json(kit)
            st.download_button(
                "Download campaign_kit.json",
                data=json.dumps(kit, ensure_ascii=False, indent=2),
                file_name="campaign_kit.json",
                mime="application/json",
            )
        else:
            st.info("No campaign kit yet.")

    with tabs[3]:
        briefs = st.session_state.get("creative_briefs")
        if briefs:
            st.json(briefs)
        else:
            st.info("No creative briefs yet.")

    with tabs[4]:
        st.warning("Guardrail: Campaign and ads are published as PAUSED for review.")
        result = st.session_state.get("publish_result")
        if result:
            st.json(result)
        else:
            st.info("Nothing published yet.")

    with tabs[5]:
        last_run_dir = st.session_state.get("last_run_dir", "")
        if last_run_dir:
            st.write(f"Last run output: `{last_run_dir}`")
        else:
            st.write("No runs yet.")

        output_root = Path(settings["output_root"])
        if output_root.exists():
            run_dirs = sorted([p for p in output_root.iterdir() if p.is_dir()], reverse=True)[:20]
            if run_dirs:
                st.write("Recent runs:")
                st.dataframe([{"path": str(p), "created": datetime.fromtimestamp(p.stat().st_ctime).isoformat()} for p in run_dirs], hide_index=True, use_container_width=True)


if __name__ == "__main__":
    main()
