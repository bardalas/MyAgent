import json
from typing import Dict, Any, Optional
from openai import OpenAI

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

class OpenRouterJSONAgent:
    def __init__(self, api_key: Optional[str], model: str, app_title: str="Embedit Ads Agent", referer: str="http://localhost"):
        self.client = OpenAI(
            api_key=api_key,
            base_url=OPENROUTER_BASE_URL,
            default_headers={"HTTP-Referer": referer, "X-Title": app_title},
            timeout=90.0,
            max_retries=3,
        )
        self.model = model

    def run_json(self, system_prompt: str, user_payload: Dict[str, Any], temperature: float=0.2) -> Dict[str, Any]:
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
            ],
            temperature=temperature,
        )
        text = (resp.choices[0].message.content or "").strip()
        return best_effort_json(text)

def best_effort_json(text: str) -> Dict[str, Any]:
    try:
        return json.loads(text)
    except Exception:
        pass
    s = text.find("{")
    e = text.rfind("}")
    if s >= 0 and e > s:
        return json.loads(text[s:e+1])
    raise ValueError("Invalid JSON from model. Raw:\n" + text[:2000])
