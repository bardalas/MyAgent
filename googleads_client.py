import os
from typing import Optional
from google.ads.googleads.client import GoogleAdsClient

def load_googleads_client(yaml_path: Optional[str] = None) -> GoogleAdsClient:
    yaml_path = yaml_path or os.getenv("GOOGLE_ADS_YAML_PATH", "google-ads.yaml")
    if not os.path.exists(yaml_path):
        raise FileNotFoundError(f"google-ads.yaml not found at: {yaml_path}")
    return GoogleAdsClient.load_from_storage(yaml_path)

def normalize_customer_id(customer_id: str) -> str:
    return customer_id.replace("-", "").strip()
