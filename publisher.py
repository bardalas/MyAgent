from typing import Dict, Any
from google.ads.googleads.client import GoogleAdsClient

def _money_micros(ils: float) -> int:
    return int(float(ils) * 1_000_000)

def _keyword_match_from_text(client: GoogleAdsClient, text: str):
    stripped = (text or "").strip()
    if stripped.startswith("[") and stripped.endswith("]"):
        return stripped[1:-1].strip(), client.enums.KeywordMatchTypeEnum.EXACT
    if stripped.startswith('"') and stripped.endswith('"'):
        return stripped[1:-1].strip(), client.enums.KeywordMatchTypeEnum.PHRASE
    return stripped, client.enums.KeywordMatchTypeEnum.PHRASE

def publish_search_campaign_from_kit(
    client: GoogleAdsClient,
    customer_id: str,
    kit: Dict[str, Any],
    final_url: str,
) -> Dict[str, Any]:
    campaign_service = client.get_service("CampaignService")
    budget_service = client.get_service("CampaignBudgetService")
    ad_group_service = client.get_service("AdGroupService")
    ad_group_criterion_service = client.get_service("AdGroupCriterionService")
    ad_group_ad_service = client.get_service("AdGroupAdService")
    asset_service = client.get_service("AssetService")
    campaign_asset_service = client.get_service("CampaignAssetService")

    campaign = kit.get("campaign", {})
    ad_groups = kit.get("ad_groups", [])
    assets = kit.get("assets", {}) or {}

    # Budget
    budget_op = client.get_type("CampaignBudgetOperation")
    budget = budget_op.create
    budget.name = (campaign.get("name", "Embedit Search") + " Budget")[:255]
    budget.amount_micros = _money_micros(float(campaign.get("daily_budget_ils", 120)))
    budget.delivery_method = client.enums.BudgetDeliveryMethodEnum.STANDARD

    budget_response = budget_service.mutate_campaign_budgets(customer_id=customer_id, operations=[budget_op])
    budget_resource = budget_response.results[0].resource_name

    # Campaign
    camp_op = client.get_type("CampaignOperation")
    camp = camp_op.create
    camp.name = (campaign.get("name", "Embedit Search")[:255])
    camp.advertising_channel_type = client.enums.AdvertisingChannelTypeEnum.SEARCH
    camp.status = client.enums.CampaignStatusEnum.PAUSED  # guardrail
    camp.campaign_budget = budget_resource
    camp.manual_cpc.enhanced_cpc_enabled = True

    camp_response = campaign_service.mutate_campaigns(customer_id=customer_id, operations=[camp_op])
    campaign_resource = camp_response.results[0].resource_name

    created = {
        "budget": budget_resource,
        "campaign": campaign_resource,
        "ad_groups": [],
        "keywords": 0,
        "negative_keywords": 0,
        "ads": 0,
        "sitelinks": 0,
        "callouts": 0,
        "structured_snippets": 0,
        "status": "PAUSED",
        "note": "Campaign & ads created as PAUSED for review.",
    }

    for ag in ad_groups:
        # AdGroup
        ag_op = client.get_type("AdGroupOperation")
        ag_create = ag_op.create
        ag_create.name = (ag.get("name", "Ad Group")[:255])
        ag_create.campaign = campaign_resource
        ag_create.status = client.enums.AdGroupStatusEnum.ENABLED
        ag_create.type_ = client.enums.AdGroupTypeEnum.SEARCH_STANDARD

        ag_resp = ad_group_service.mutate_ad_groups(customer_id=customer_id, operations=[ag_op])
        ag_resource = ag_resp.results[0].resource_name
        created["ad_groups"].append(ag_resource)

        # Keywords
        kw_ops = []
        for kw in (ag.get("keywords", []) or [])[:50]:
            text = (kw.get("text") or "").strip()
            if not text:
                continue
            match = (kw.get("match") or "PHRASE").upper()

            op = client.get_type("AdGroupCriterionOperation")
            c = op.create
            c.ad_group = ag_resource
            c.status = client.enums.AdGroupCriterionStatusEnum.ENABLED
            c.keyword.text = text[:80]

            if match == "EXACT":
                c.keyword.match_type = client.enums.KeywordMatchTypeEnum.EXACT
            elif match == "BROAD":
                c.keyword.match_type = client.enums.KeywordMatchTypeEnum.BROAD
            else:
                c.keyword.match_type = client.enums.KeywordMatchTypeEnum.PHRASE

            kw_ops.append(op)

        if kw_ops:
            ad_group_criterion_service.mutate_ad_group_criteria(customer_id=customer_id, operations=kw_ops)
            created["keywords"] += len(kw_ops)

        # Negatives
        neg_ops = []
        for neg_kw in (ag.get("negatives", []) or [])[:50]:
            if not isinstance(neg_kw, str):
                continue
            neg_text, neg_match = _keyword_match_from_text(client, neg_kw)
            if not neg_text:
                continue
            op = client.get_type("AdGroupCriterionOperation")
            c = op.create
            c.ad_group = ag_resource
            c.negative = True
            c.keyword.text = neg_text[:80]
            c.keyword.match_type = neg_match
            neg_ops.append(op)

        if neg_ops:
            ad_group_criterion_service.mutate_ad_group_criteria(customer_id=customer_id, operations=neg_ops)
            created["negative_keywords"] += len(neg_ops)

        # RSA
        rsa = ag.get("rsa", {}) or {}
        headlines = [h for h in (rsa.get("headlines") or []) if isinstance(h, str) and h.strip()][:15]
        descs = [d for d in (rsa.get("descriptions") or []) if isinstance(d, str) and d.strip()][:4]
        if not headlines:
            headlines = ["Get a quote today", "Fast service", "Trusted experts"]
        if not descs:
            descs = ["Contact us now for a quick quote.", "Quality work. Fair pricing."]

        ad_op = client.get_type("AdGroupAdOperation")
        aga = ad_op.create
        aga.ad_group = ag_resource
        aga.status = client.enums.AdGroupAdStatusEnum.PAUSED  # guardrail

        ad = aga.ad
        ad.final_urls.append(final_url)

        rsa_ad = ad.responsive_search_ad
        for h in headlines:
            asset = client.get_type("AdTextAsset")
            asset.text = h[:30]
            rsa_ad.headlines.append(asset)

        for d in descs:
            asset = client.get_type("AdTextAsset")
            asset.text = d[:90]
            rsa_ad.descriptions.append(asset)

        ad_group_ad_service.mutate_ad_group_ads(customer_id=customer_id, operations=[ad_op])
        created["ads"] += 1

    # Campaign assets from kit (sitelinks/callouts/structured snippets)
    for sitelink in (assets.get("sitelinks", []) or [])[:20]:
        if not isinstance(sitelink, dict):
            continue
        text = (sitelink.get("text") or "").strip()
        url = (sitelink.get("final_url") or final_url).strip() or final_url
        if not text:
            continue

        asset_op = client.get_type("AssetOperation")
        a = asset_op.create
        a.name = f"Sitelink {text[:40]}"
        a.final_urls.append(url)
        a.sitelink_asset.link_text = text[:25]
        d1 = (sitelink.get("desc1") or "").strip()
        d2 = (sitelink.get("desc2") or "").strip()
        if d1:
            a.sitelink_asset.description1 = d1[:35]
        if d2:
            a.sitelink_asset.description2 = d2[:35]

        asset_resp = asset_service.mutate_assets(customer_id=customer_id, operations=[asset_op])
        asset_resource = asset_resp.results[0].resource_name

        link_op = client.get_type("CampaignAssetOperation")
        ca = link_op.create
        ca.campaign = campaign_resource
        ca.asset = asset_resource
        ca.field_type = client.enums.AssetFieldTypeEnum.SITELINK
        campaign_asset_service.mutate_campaign_assets(customer_id=customer_id, operations=[link_op])
        created["sitelinks"] += 1

    for callout_text in (assets.get("callouts", []) or [])[:20]:
        if not isinstance(callout_text, str) or not callout_text.strip():
            continue
        asset_op = client.get_type("AssetOperation")
        a = asset_op.create
        text = callout_text.strip()
        a.name = f"Callout {text[:40]}"
        a.callout_asset.callout_text = text[:25]

        asset_resp = asset_service.mutate_assets(customer_id=customer_id, operations=[asset_op])
        asset_resource = asset_resp.results[0].resource_name

        link_op = client.get_type("CampaignAssetOperation")
        ca = link_op.create
        ca.campaign = campaign_resource
        ca.asset = asset_resource
        ca.field_type = client.enums.AssetFieldTypeEnum.CALLOUT
        campaign_asset_service.mutate_campaign_assets(customer_id=customer_id, operations=[link_op])
        created["callouts"] += 1

    for snippet in (assets.get("structured_snippets", []) or [])[:10]:
        if not isinstance(snippet, dict):
            continue
        header = (snippet.get("header") or "").strip()
        values = [v.strip() for v in (snippet.get("values") or []) if isinstance(v, str) and v.strip()]
        if not header or not values:
            continue

        asset_op = client.get_type("AssetOperation")
        a = asset_op.create
        a.name = f"Snippet {header[:30]}"
        a.structured_snippet_asset.header = header[:25]
        for value in values[:10]:
            a.structured_snippet_asset.values.append(value[:25])

        asset_resp = asset_service.mutate_assets(customer_id=customer_id, operations=[asset_op])
        asset_resource = asset_resp.results[0].resource_name

        link_op = client.get_type("CampaignAssetOperation")
        ca = link_op.create
        ca.campaign = campaign_resource
        ca.asset = asset_resource
        ca.field_type = client.enums.AssetFieldTypeEnum.STRUCTURED_SNIPPET
        campaign_asset_service.mutate_campaign_assets(customer_id=customer_id, operations=[link_op])
        created["structured_snippets"] += 1

    return created
