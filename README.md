# Embedit Ads Agent — OpenRouter + Google Ads Publisher (Search Only)

## מה זה?
אפליקציית GUI (Streamlit) שעושה:
1) סריקת אתר בסיסית
2) יצירת Campaign Kit (Search) עם OpenRouter
3) הצעת Keyword Ideas דרך Google Ads API (Keyword Plan Idea Service)
4) יצירה ודחיפה לחשבון Google Ads: Campaign → AdGroups → Keywords → RSAs

> חשוב: זו מערכת "Publish Assist" עם Guardrails — אתה רואה Preview לפני Push.

---

## 1) איפה מכניסים API של OpenRouter?
מומלץ ב-Environment Variable:
- `OPENROUTER_API_KEY`

Mac/Linux:
```bash
export OPENROUTER_API_KEY="PASTE_YOUR_KEY"
```

Windows PowerShell:
```powershell
setx OPENROUTER_API_KEY "PASTE_YOUR_KEY"
```

אפשר גם להדביק ב-Sidebar (לא נשמר לדיסק).

---

## 2) חיבור Google Ads API (יש לך Developer Token ✅)
צריך 3 דברים:
1) `google-ads.yaml` (קובץ קונפיגורציה של הספרייה)
2) `client_secret.json` (OAuth client)
3) הרשאה/Refresh Token (הדרך הנוחה: להשתמש ב-google-ads.yaml שכבר כולל refresh_token)

### Template לקובץ google-ads.yaml
קיים בפרויקט: `google-ads.yaml.template` — העתק ל-`google-ads.yaml` ומלא ערכים.

---

## התקנה והרצה
```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

---

## קריאטיב "חינמי"
אין באמת API חינמי בלתי מוגבל ליצירת תמונות/וידאו אוטומטי.
בפרויקט תמצא 2 אופציות "חינמיות" פרקטיות:
1) **חינמי לגמרי (לוקאלי):** יצירת תמונות עם Stable Diffusion שרץ אצלך (AUTOMATIC1111 / ComfyUI) — דורש GPU.
2) **חינמי-כמעט (Freemium):** משיכת תמונות סטוק מ-Pexels/Unsplash (Tier חינמי) + יצירת וידאו Slideshow עם ffmpeg.

---

## אחריות/ביצועים
המערכת מסייעת לבנות ולפרסם קמפיין — תוצאות/לידים תלויים בשוק, תקציב, הצעת ערך, ומדידה (GA4/המרות). מומלץ להגדיר Conversion Tracking בהמשך.

---

## CLI Automation (crawl -> ideas -> kit -> creative briefs -> publish)

You can run the full pipeline without Streamlit:

```bash
python automation.py --site-url "https://www.example.com" --customer-id "1234567890" --publish
```

Key options:
- `--site-url`: landing site URL (required)
- `--customer-id`: Google Ads account ID (can also come from `GOOGLE_ADS_CUSTOMER_ID`)
- `--yaml-path`: path to `google-ads.yaml` (default: `google-ads.yaml`)
- `--daily-budget-ils`: campaign budget (default: `120`)
- `--max-pages`: crawl depth/pages (default: `6`)
- `--model`: OpenRouter model (default: `openai/gpt-4o-mini`)
- `--publish`: actually push to Google Ads (if omitted, it only prepares artifacts)
- `--output-dir`: custom folder for run outputs

Run artifacts are written to `runs/<timestamp>/`:
- `site_digest.json`
- `keyword_ideas.json`
- `campaign_kit.json`
- `creative_briefs.json`
- `publish_result.json`

### What gets published now
- Search campaign + budget (guardrail: campaign stays `PAUSED`)
- Ad groups + RSA ads (ads created as `PAUSED`)
- Positive keywords
- Negative keywords from kit ad groups
- Campaign assets from kit:
  - Sitelinks
  - Callouts
  - Structured snippets

---

## Daily Windows Automation (Task Scheduler)

Use the included script:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\register_daily_campaign_task.ps1 `
  -TaskName "EmbeditCampaignDaily" `
  -ProjectPath "G:\My Drive\embedit_openrouter_search_publisher" `
  -SiteUrl "https://www.example.com" `
  -CustomerId "1234567890" `
  -DailyTime "09:00"
```

The scheduled task runs `automation.py --publish` daily at the selected time.
