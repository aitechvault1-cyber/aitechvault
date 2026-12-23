#!/usr/bin/env python3
"""
TheAITechVault Automated Trending Tech Publisher
Fetches live trending tech topics (Google News Tech RSS, TechCrunch, Hacker News),
uses Google Gemini API to craft a deep, AdSense-compliant 1100+ word guide,
downloads a matching Unsplash photograph locally, updates index/category/sitemap,
and prepares the repository for automatic Cloudflare Pages deployment.
"""

import datetime
import glob
import html as html_lib
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARTICLES_DIR = os.path.join(REPO_ROOT, "articles")
CATEGORIES_DIR = os.path.join(REPO_ROOT, "categories")
UNSPLASH_DIR = os.path.join(REPO_ROOT, "assets", "images", "unsplash")
INDEX_PATH = os.path.join(REPO_ROOT, "index.html")
SITEMAP_PATH = os.path.join(REPO_ROOT, "sitemap.xml")

ADSENSE_PUB_ID = os.environ.get("ADSENSE_PUB_ID", "ca-pub-3819376974660075").strip()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip().strip('"').strip("'")
UNSPLASH_ACCESS_KEY = os.environ.get("UNSPLASH_ACCESS_KEY", "").strip().strip('"').strip("'")

DEFAULT_GEMINI_MODELS = [
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.0-flash",
    "gemini-flash-latest",
]


def discover_gemini_models() -> list:
    """Queries ModelService.ListModels dynamically so we always use valid models for this key."""
    url = f"https://generativelanguage.googleapis.com/v1beta/models?key={GEMINI_API_KEY}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=12) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        available = []
        for m in data.get("models", []):
            name = m.get("name", "").replace("models/", "")
            methods = m.get("supportedGenerationMethods", [])
            if "generateContent" in methods and "gemini" in name:
                # Skip specialized non-text models (tts, image, audio, robotics, embedding)
                if any(bad in name for bad in ["tts", "image", "audio", "robotics", "embedding", "aqa", "thinking-exp"]):
                    continue
                available.append(name)

        # Rank flash models first, newest versions higher
        def rank_key(n: str):
            score = 0
            if "hydrogen" in n or "flash" in n:
                score += 100
            if "lite" in n:
                score -= 10
            if "preview" in n or "exp" in n:
                score -= 5
            if "gemini-4" in n:
                score += 50
            elif "3.5" in n:
                score += 40
            elif "gemini-3" in n:
                score += 30
            elif "2.5" in n:
                score += 25
            elif "2.0" in n:
                score += 20
            return -score

        ranked = sorted(available, key=rank_key)
        print(f"      Discovered {len(ranked)} Gemini models: {ranked[:6]}", flush=True)
        return ranked if ranked else DEFAULT_GEMINI_MODELS
    except urllib.error.HTTPError as http_err:
        err_body = http_err.read().decode("utf-8", errors="replace")
        print(f"[WARN] ListModels HTTP {http_err.code}: {err_body[:350]}", flush=True)
        if http_err.code in (400, 403) and "API_KEY" in err_body:
            raise RuntimeError(f"Invalid GEMINI_API_KEY: {err_body[:350]}")
    except Exception as exc:
        print(f"[WARN] ListModels failed: {exc}", flush=True)
    return DEFAULT_GEMINI_MODELS

AUTHORS = {
    "Dr. Sarah Lin": {
        "initials": "SL",
        "bio": "Dr. Sarah Lin specializes in open-weights model deployment, quantized inference engines, and enterprise LLM economics.",
    },
    "Marcus Vance": {
        "initials": "MV",
        "bio": "Marcus Vance has over 11 years of experience architecting distributed cloud systems and evaluating developer tooling.",
    },
    "Elena Rostova": {
        "initials": "ER",
        "bio": "Elena Rostova is a cybersecurity architect specializing in enterprise zero-trust architectures and prompt-injection defense.",
    },
}

USER_AGENT = "TheAITechVault-AutoPublisher/1.0 (+https://theaitechvault.com)"


def http_get_text(url: str, timeout: int = 12) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def fetch_rss_titles(url: str, limit: int = 8) -> list:
    titles = []
    try:
        xml_text = http_get_text(url)
        root = ET.fromstring(xml_text)
        for item in root.findall(".//item")[:limit]:
            title_el = item.find("title")
            if title_el is not None and title_el.text:
                titles.append(title_el.text.strip())
    except Exception as exc:
        print(f"[WARN] Could not fetch RSS {url}: {exc}", flush=True)
    return titles


def fetch_hacker_news_titles(limit: int = 8) -> list:
    titles = []
    try:
        ids_raw = http_get_text("https://hacker-news.firebaseio.com/v0/topstories.json", timeout=10)
        story_ids = json.loads(ids_raw)[:limit]
        for sid in story_ids:
            try:
                item_raw = http_get_text(f"https://hacker-news.firebaseio.com/v0/item/{sid}.json", timeout=6)
                item = json.loads(item_raw)
                if item and item.get("title"):
                    titles.append(item["title"].strip())
            except Exception:
                continue
    except Exception as exc:
        print(f"[WARN] Could not fetch Hacker News: {exc}", flush=True)
    return titles


def get_existing_articles_info() -> tuple:
    slugs = set()
    titles = []
    for path in sorted(glob.glob(os.path.join(ARTICLES_DIR, "*.html"))):
        slug = os.path.splitext(os.path.basename(path))[0]
        slugs.add(slug)
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                head_chunk = f.read(1400)
            m = re.search(r"<title>(.*?)\s*-\s*TheAITechVault</title>", head_chunk, re.IGNORECASE | re.DOTALL)
            if m:
                titles.append(html_lib.unescape(m.group(1).strip()))
        except Exception:
            pass
    return slugs, titles


def slugify(text: str) -> str:
    s = text.lower().strip()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    s = re.sub(r"-+", "-", s).strip("-")
    return s[:75].rstrip("-")


def parse_json_safely(raw_text: str) -> dict:
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned, strict=False)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if m:
            return json.loads(m.group(0), strict=False)
        raise


def generate_article_with_gemini(trending_headlines: list, existing_titles: list, existing_slugs: set) -> dict:
    today_str = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    year_str = datetime.datetime.now(datetime.timezone.utc).strftime("%Y")

    headlines_block = "\n".join(f"- {h}" for h in trending_headlines[:20])
    existing_block = "\n".join(f"- {t}" for t in existing_titles)

    prompt = f"""You are the Lead Technical Editor at TheAITechVault (https://theaitechvault.com), a high-authority technology publication covering AI & Automation, Cybersecurity & Privacy, and Cloud & DevOps.

Today's date: {today_str}

Here are today's live trending tech headlines from Google News Tech, TechCrunch, and Hacker News:
{headlines_block}

Here are existing articles already published on our site (DO NOT duplicate, rephrase, or repeat ANY of these topics or companies/codenames):
{existing_block}

Your task:
1. Pick ONE high-value, trending, AdSense-safe technical topic inspired by today's headlines above. Avoid politics, celebrity gossip, crypto hype/scams, gambling, get-rich-quick/passive-income claims, or copyrighted/pirated software. Focus on actionable software engineering, AI architectures, enterprise cloud/DevOps, or defensive security best practices.
2. Write a comprehensive, original, 1,100 to 1,500 word technical guide / deep-dive analysis on that topic for {year_str}.
3. Return ONLY valid JSON matching the requested schema.

AdSense Policy & Quality Requirements:
- Strictly use clean, defensive enterprise engineering terminology. NEVER use words like "jailbreak", "exploit", "harvesting", "hijacking", "cracking", "brute-force", or "payload" anywhere in titles or body text.
- Include 5 to 6 rich sections in "sections" so total article length is strictly 1,100+ words (never write short summaries).
- Include 3 to 4 practical Q&As in "faqs".
- Inside each section's "html" string, use valid HTML tags (`<p>`, `<ul>`, `<li>`, `<strong>`, `<code>`, `<pre><code>`, and at least ONE `<div class="table-responsive"><table class="comparison-table">...</table></div>` across the article). Do NOT include `<h1>` or `<h2>` inside "html".
- Escape any HTML tags inside `<pre><code>` using `&lt;` and `&gt;`."""

    response_schema = {
        "type": "OBJECT",
        "properties": {
            "slug": {"type": "STRING"},
            "title": {"type": "STRING"},
            "meta_desc": {"type": "STRING"},
            "category": {"type": "STRING", "enum": ["AI & Automation", "Cybersecurity & Privacy", "Cloud & DevOps"]},
            "author": {"type": "STRING", "enum": ["Dr. Sarah Lin", "Marcus Vance", "Elena Rostova"]},
            "read_time": {"type": "STRING"},
            "unsplash_query": {"type": "STRING"},
            "sections": {
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "h2": {"type": "STRING"},
                        "html": {"type": "STRING"},
                    },
                    "required": ["h2", "html"],
                },
            },
            "faqs": {
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "q": {"type": "STRING"},
                        "a": {"type": "STRING"},
                    },
                    "required": ["q", "a"],
                },
            },
        },
        "required": ["slug", "title", "meta_desc", "category", "author", "read_time", "unsplash_query", "sections", "faqs"],
    }

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.7,
            "responseMimeType": "application/json",
            "responseSchema": response_schema,
        },
    }

    last_error = None
    article = None
    models_to_try = discover_gemini_models()

    for model_name in models_to_try[:8]:
        print(f"      Trying Gemini model: {model_name}...", flush=True)
        endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={GEMINI_API_KEY}"
        req = urllib.request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                raw = json.loads(resp.read().decode("utf-8"))
            text_out = raw["candidates"][0]["content"]["parts"][0]["text"]
            article = parse_json_safely(text_out)
            print(f"      Successfully generated article using {model_name}.", flush=True)
            break
        except urllib.error.HTTPError as http_err:
            err_body = http_err.read().decode("utf-8", errors="replace")
            print(f"[WARN] Model {model_name} HTTP {http_err.code}: {err_body[:400]}", flush=True)
            last_error = f"HTTP {http_err.code}: {err_body[:300]}"
            # If API key is invalid (400/403 API_KEY_INVALID), no need to retry other models
            if http_err.code in (400, 403) and "API_KEY" in err_body:
                raise RuntimeError(f"Invalid GEMINI_API_KEY: {err_body[:300]}")
            # If responseSchema caused a 400 on this model, retry once with plain JSON mimeType
            if http_err.code == 400 and "responseSchema" in err_body:
                fallback_payload = {
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": 0.7, "responseMimeType": "application/json"},
                }
                req2 = urllib.request.Request(
                    endpoint,
                    data=json.dumps(fallback_payload).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                try:
                    with urllib.request.urlopen(req2, timeout=90) as resp2:
                        raw2 = json.loads(resp2.read().decode("utf-8"))
                    article = parse_json_safely(raw2["candidates"][0]["content"]["parts"][0]["text"])
                    print(f"      Successfully generated article using {model_name} (without responseSchema).", flush=True)
                    break
                except Exception as exc2:
                    print(f"[WARN] Retry without schema failed on {model_name}: {exc2}", flush=True)
        except Exception as exc:
            print(f"[WARN] Model {model_name} failed: {exc}", flush=True)
            last_error = str(exc)

    if article is None:
        raise RuntimeError(f"All Gemini models failed. Last error: {last_error}")

    # Normalize slug & ensure uniqueness
    base_slug = slugify(article.get("slug") or article["title"])
    if not base_slug:
        base_slug = f"tech-guide-{today_str}"
    slug = base_slug
    counter = 2
    while slug in existing_slugs:
        slug = f"{base_slug}-{counter}"
        counter += 1
    article["slug"] = slug

    cat = article.get("category", "AI & Automation")
    if "Cybersecurity" in cat or "Privacy" in cat:
        article["category"] = "Cybersecurity & Privacy"
        article["cat_slug"] = "cybersecurity"
        article["data_category"] = "security"
    elif "Cloud" in cat or "DevOps" in cat:
        article["category"] = "Cloud & DevOps"
        article["cat_slug"] = "cloud-devops"
        article["data_category"] = "cloud"
    else:
        article["category"] = "AI & Automation"
        article["cat_slug"] = "ai-and-automation"
        article["data_category"] = "ai"

    if article.get("author") not in AUTHORS:
        article["author"] = "Dr. Sarah Lin"

    return article


def fetch_unsplash_image(query: str, slug: str) -> dict:
    os.makedirs(UNSPLASH_DIR, exist_ok=True)
    target_path = os.path.join(UNSPLASH_DIR, f"{slug}.jpg")
    default_meta = {
        "file": "/assets/images/ai-tools.svg",
        "alt": query,
        "author": "Unsplash",
        "author_url": "https://unsplash.com",
    }

    if not UNSPLASH_ACCESS_KEY:
        print("[WARN] UNSPLASH_ACCESS_KEY not set; using fallback vector graphic.", flush=True)
        return default_meta

    search_url = (
        f"https://api.unsplash.com/search/photos?"
        f"query={urllib.parse.quote(query)}&per_page=3&orientation=landscape&client_id={UNSPLASH_ACCESS_KEY}"
    )
    try:
        req = urllib.request.Request(search_url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        results = data.get("results") or []
        if not results:
            fallback_url = (
                f"https://api.unsplash.com/search/photos?"
                f"query=modern+technology+computer&per_page=3&orientation=landscape&client_id={UNSPLASH_ACCESS_KEY}"
            )
            req2 = urllib.request.Request(fallback_url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req2, timeout=15) as resp2:
                results = (json.loads(resp2.read().decode("utf-8")).get("results")) or []

        if results:
            photo = results[0]
            img_url = photo["urls"]["regular"]
            img_req = urllib.request.Request(img_url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(img_req, timeout=20) as img_resp:
                img_bytes = img_resp.read()
            if len(img_bytes) > 5000:
                with open(target_path, "wb") as f_out:
                    f_out.write(img_bytes)
                return {
                    "file": f"/assets/images/unsplash/{slug}.jpg",
                    "alt": photo.get("alt_description") or query,
                    "author": photo["user"]["name"],
                    "author_url": photo["user"]["links"]["html"],
                }
    except Exception as exc:
        print(f"[WARN] Unsplash image fetch failed: {exc}", flush=True)

    return default_meta


def build_article_html(article: dict, img_meta: dict, today_iso: str) -> str:
    slug = article["slug"]
    title_esc = html_lib.escape(article["title"])
    desc_esc = html_lib.escape(article["meta_desc"])
    author_name = article["author"]
    author_info = AUTHORS[author_name]
    cat_esc = html_lib.escape(article["category"])

    sections_html = ""
    for sec in article["sections"]:
        h2_esc = html_lib.escape(sec["h2"])
        sections_html += f"        <h2>{h2_esc}</h2>\n        {sec['html']}\n\n"

    faqs_html = "        <h2>Frequently Asked Questions</h2>\n"
    for faq in article.get("faqs", []):
        q_esc = html_lib.escape(faq["q"])
        a_esc = html_lib.escape(faq["a"])
        faqs_html += f"        <h3>{q_esc}</h3>\n        <p>{a_esc}</p>\n\n"

    schema_json = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "TechArticle",
            "headline": article["title"],
            "author": {"@type": "Person", "name": author_name},
            "datePublished": today_iso,
            "publisher": {
                "@type": "Organization",
                "name": "TheAITechVault",
                "logo": {
                    "@type": "ImageObject",
                    "url": "https://theaitechvault.com/assets/images/logo.svg",
                },
            },
            "description": article["meta_desc"],
        },
        indent=2,
    )

    alt_esc = html_lib.escape(img_meta["alt"])
    photo_author_esc = html_lib.escape(img_meta["author"])

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta name="google-adsense-account" content="{ADSENSE_PUB_ID}">
  <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={ADSENSE_PUB_ID}" crossorigin="anonymous"></script>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{title_esc} - TheAITechVault</title>
  <meta name="description" content="{desc_esc}">
  <meta name="author" content="{html_lib.escape(author_name)}">
  <link rel="stylesheet" href="/assets/css/style.css">
  <link rel="canonical" href="https://theaitechvault.com/articles/{slug}">
  <link rel="icon" type="image/svg+xml" href="/assets/images/logo.svg">
  <meta property="og:title" content="{title_esc}">
  <meta property="og:description" content="{desc_esc}">
  <meta property="og:image" content="https://theaitechvault.com{img_meta['file']}">
  <meta property="og:type" content="article">
  <script type="application/ld+json">
  {schema_json}
  </script>
</head>
<body>
  <header class="site-header">
    <div class="nav-container">
      <a href="/index.html" class="logo">
        <img src="/assets/images/logo.svg" alt="TheAITechVault Logo" width="32" height="32" style="border-radius: 8px;">
        TheAITech<span>Vault</span>
      </a>
      <button class="mobile-menu-btn" aria-label="Toggle Menu">☰</button>
      <nav>
        <ul class="nav-links">
          <li><a href="/index.html">Home</a></li>
          <li><a href="/categories/ai-and-automation">AI &amp; Automation</a></li>
          <li><a href="/categories/cybersecurity">Cybersecurity</a></li>
          <li><a href="/categories/cloud-devops">Cloud &amp; DevOps</a></li>
          <li><a href="/about">About</a></li>
        </ul>
      </nav>
    </div>
  </header>

  <main class="container">
    <article class="article-wrapper">
      <header class="article-header">
        <span class="category-tag">{cat_esc}</span>
        <h1 class="article-title">{title_esc}</h1>
        <div class="article-meta">
          <span>By <strong>{html_lib.escape(author_name)}</strong></span>
          <span>•</span>
          <span>Published on {today_iso}</span>
          <span>•</span>
          <span id="reading-time">{html_lib.escape(article.get('read_time', '10 min read'))}</span>
        </div>
      </header>

      <div style="margin: 1.5rem 0;">
        <img src="{img_meta['file']}" alt="{alt_esc}" style="width: 100%; max-height: 480px; object-fit: cover; border-radius: 12px; box-shadow: 0 4px 12px rgba(0,0,0,0.08);">
        <p style="font-size: 0.8rem; color: #94a3b8; margin-top: 0.4rem; text-align: right;">Photo via <a href="{img_meta['author_url']}" target="_blank" rel="noopener noreferrer" style="color: #64748b;">{photo_author_esc} on Unsplash</a></p>
      </div>

      <div class="article-content">
{sections_html}
{faqs_html}
      </div>

      <div class="author-bio">
        <div class="author-avatar">{author_info['initials']}</div>
        <div>
          <h4 style="color: #0f172a; margin-bottom: 0.25rem;">{html_lib.escape(author_name)}</h4>
          <p style="font-size: 0.9rem; color: #64748b; margin: 0;">{html_lib.escape(author_info['bio'])}</p>
        </div>
      </div>
    </article>
  </main>

  <footer class="site-footer">
    <div class="footer-container">
      <div class="footer-col">
        <h4>TheAITechVault</h4>
        <p>Empowering professionals, creators, and developers with actionable guides on AI tools, productivity software, and digital security.</p>
      </div>
      <div class="footer-col">
        <h4>Quick Links</h4>
        <ul>
          <li><a href="/index.html">Home</a></li>
          <li><a href="/about">About Us</a></li>
          <li><a href="/contact">Contact Us</a></li>
        </ul>
      </div>
      <div class="footer-col">
        <h4>Legal &amp; Compliance</h4>
        <ul>
          <li><a href="/privacy-policy">Privacy Policy</a></li>
          <li><a href="/terms">Terms of Service</a></li>
          <li><a href="/disclaimer">Disclaimer</a></li>
        </ul>
      </div>
    </div>
    <div class="footer-bottom">
      <p>&copy; 2025-2026 TheAITechVault. All rights reserved.</p>
      <p>Built for clarity, speed, and trusted tech knowledge.</p>
    </div>
  </footer>
  <script src="/assets/js/analytics.js"></script>
  <script src="/assets/js/main.js"></script>
</body>
</html>
"""


def build_card_html(article: dict, img_meta: dict, include_data_category: bool = True) -> str:
    slug = article["slug"]
    title_esc = html_lib.escape(article["title"])
    desc_esc = html_lib.escape(article["meta_desc"])
    alt_esc = html_lib.escape(img_meta["alt"])
    cat_esc = html_lib.escape(article["category"])
    author_esc = html_lib.escape(article["author"])
    read_time_esc = html_lib.escape(article.get("read_time", "10 min read"))
    attr = f' data-category="{article["data_category"]}"' if include_data_category else ""

    return f"""      <!-- Auto-Published Article: {slug} -->
      <article class="post-card"{attr}>
        <div class="card-img-wrap"><img src="{img_meta['file']}" alt="{alt_esc}" style="width: 100%; height: 100%; object-fit: cover;"></div>
        <div class="card-body">
          <span class="category-tag">{cat_esc}</span>
          <h3 class="card-title"><a href="/articles/{slug}">{title_esc}</a></h3>
          <p class="card-excerpt">{desc_esc}</p>
          <div class="card-meta"><span>By {author_esc}</span><span>{read_time_esc}</span></div>
        </div>
      </article>"""


def update_index_and_category(article: dict, img_meta: dict, total_articles: int) -> None:
    with open(INDEX_PATH, "r", encoding="utf-8") as f:
        idx_html = f.read()

    idx_html = re.sub(r"Search \d+\+ guides", f"Search {total_articles}+ guides", idx_html)
    idx_html = re.sub(r"All Topics \(\d+\)", f"All Topics ({total_articles})", idx_html)

    card_home = build_card_html(article, img_meta, include_data_category=True)
    marker = '<div class="posts-grid" id="posts-container">\n'
    if marker not in idx_html:
        raise RuntimeError("Could not find posts-container marker in index.html")
    idx_html = idx_html.replace(marker, marker + card_home + "\n", 1)

    with open(INDEX_PATH, "w", encoding="utf-8") as f:
        f.write(idx_html)

    cat_file = os.path.join(CATEGORIES_DIR, f"{article['cat_slug']}.html")
    if os.path.exists(cat_file):
        with open(cat_file, "r", encoding="utf-8") as f:
            chtml = f.read()
        card_cat = build_card_html(article, img_meta, include_data_category=False)
        c_marker = '<div class="posts-grid">\n'
        if c_marker in chtml:
            chtml = chtml.replace(c_marker, c_marker + card_cat + "\n", 1)
            with open(cat_file, "w", encoding="utf-8") as f:
                f.write(chtml)


def update_sitemap(slug: str, today_iso: str) -> None:
    with open(SITEMAP_PATH, "r", encoding="utf-8") as f:
        sxml = f.read()

    new_url = f"https://theaitechvault.com/articles/{slug}"
    if new_url in sxml:
        return

    entry = f"""  <url>
    <loc>{new_url}</loc>
    <lastmod>{today_iso}</lastmod>
    <changefreq>weekly</changefreq>
    <priority>0.7</priority>
  </url>
</urlset>"""

    sxml = sxml.replace("</urlset>", entry, 1)
    with open(SITEMAP_PATH, "w", encoding="utf-8") as f:
        f.write(sxml)


def main() -> int:
    if not GEMINI_API_KEY:
        print("[ERROR] GEMINI_API_KEY environment variable is empty or not set.", flush=True)
        return 1

    print(f"[1/5] Fetching live trending tech topics (GEMINI_API_KEY length={len(GEMINI_API_KEY)}, UNSPLASH_ACCESS_KEY set={bool(UNSPLASH_ACCESS_KEY)})...", flush=True)
    trending = []
    trending.extend(fetch_rss_titles("https://news.google.com/rss/headlines/section/topic/TECHNOLOGY?hl=en-US&gl=US&ceid=US:en", 10))
    trending.extend(fetch_rss_titles("https://techcrunch.com/feed/", 8))
    trending.extend(fetch_hacker_news_titles(8))

    if not trending:
        print("[ERROR] No trending topics retrieved from feeds.", flush=True)
        return 1

    existing_slugs, existing_titles = get_existing_articles_info()
    print(f"[2/5] Found {len(trending)} trending headlines and {len(existing_slugs)} existing articles.", flush=True)

    print("[3/5] Generating deep, AdSense-safe article via Gemini API...", flush=True)
    article = generate_article_with_gemini(trending, existing_titles, existing_slugs)
    slug = article["slug"]
    print(f"      -> Topic selected: {article['title']} ({article['category']})", flush=True)

    print(f"[4/5] Fetching Unsplash photo for query: '{article['unsplash_query']}'...", flush=True)
    img_meta = fetch_unsplash_image(article["unsplash_query"], slug)
    print(f"      -> Image saved: {img_meta['file']}", flush=True)

    today_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    article_html = build_article_html(article, img_meta, today_iso)

    # Enforce minimum word count guard so thin pages are never published
    m_body = re.search(r'<div class="article-content">(.*?)<div class="author-bio">', article_html, re.S)
    word_count = len(re.sub(r"<[^>]+>", " ", m_body.group(1) if m_body else article_html).split())
    print(f"      -> Verified article word count: {word_count} words", flush=True)
    if word_count < 850:
        raise RuntimeError(f"Generated article too thin ({word_count} words < 850 minimum). Aborting publish.")

    article_path = os.path.join(ARTICLES_DIR, f"{slug}.html")
    with open(article_path, "w", encoding="utf-8") as f:
        f.write(article_html)

    total_articles = len(glob.glob(os.path.join(ARTICLES_DIR, "*.html")))
    print(f"[5/5] Updating index.html (total: {total_articles}), category hub, and sitemap.xml...", flush=True)
    update_index_and_category(article, img_meta, total_articles)
    update_sitemap(slug, today_iso)

    print(f"[SUCCESS] Published /articles/{slug}", flush=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        import traceback
        print(f"[FATAL ERROR] {exc}", flush=True)
        traceback.print_exc()
        sys.exit(1)
