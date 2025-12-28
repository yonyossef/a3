#!/usr/bin/env python3
"""
AI News Service
Fetches top 5 most recent AI-related news from the past 30 minutes
and emails them with reference URLs using ChatGPT
"""

import os
import sys
import re
import argparse
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Set
from xml.etree import ElementTree as ET
from urllib.parse import quote, urlparse
from email.utils import parsedate_to_datetime
from dotenv import load_dotenv
from openai import OpenAI

# Try to import SendGrid (preferred for cloud platforms)
try:
    from sendgrid import SendGridAPIClient
    from sendgrid.helpers.mail import Mail
    SENDGRID_AVAILABLE = True
except ImportError:
    SENDGRID_AVAILABLE = False

# Try to import NewsAPI
try:
    import requests
    REQUESTS_AVAILABLE = True
except ImportError:
    REQUESTS_AVAILABLE = False

# Load environment variables
load_dotenv()

# Try to import Google Sheets adapter
try:
    from adapters.sheets_client import build_sheets_service
    from adapters.news_sources_repo import NewsSourcesRepo
    from adapters.sent_articles_repo import SentArticlesRepo
    GOOGLE_SHEETS_AVAILABLE = True
except ImportError:
    GOOGLE_SHEETS_AVAILABLE = False


class AINewsService:
    def __init__(self):
        """Initialize the AI news service"""
        # OpenAI configuration
        self.openai_api_key = os.getenv("OPENAI_API_KEY")
        if not self.openai_api_key:
            raise ValueError(
                "Missing OPENAI_API_KEY environment variable.\n"
                "Get your API key from https://platform.openai.com/api-keys"
            )
        self.openai_client = OpenAI(api_key=self.openai_api_key)
        self.openai_model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        
        # Translation configuration
        self.output_language = os.getenv("OUTPUT_LANGUAGE", "en").lower().strip()
        # Normalize language codes
        if self.output_language in ("en", "en-us", "eng", "english", "eng-us"):
            self.output_language = "en"
        elif self.output_language in ("he", "heb", "hebrew", "עברית"):
            self.output_language = "he"
        else:
            # Default to English if unknown
            self.output_language = "en"
        
        self.should_translate = (self.output_language != "en")
        
        # NewsAPI configuration (optional, for fetching recent news)
        self.newsapi_key = os.getenv("NEWSAPI_KEY", "")
        
        # Google Sheets configuration (optional, for custom RSS sources and tracking sent articles)
        self.google_service_account_file = os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE", "")
        self.sources_spreadsheet_id = os.getenv("SOURCES_SPREADSHEET_ID", "")
        self.sources_sheet_name = os.getenv("SOURCES_SHEET_NAME", "Sources")
        self.sent_articles_sheet_name = os.getenv("SENT_ARTICLES_SHEET_NAME", "Sent Articles")
        self.sheets_service = None
        self.sent_articles_repo = None
        if self.google_service_account_file and self.sources_spreadsheet_id and GOOGLE_SHEETS_AVAILABLE:
            try:
                self.sheets_service = build_sheets_service(self.google_service_account_file)
                self.sent_articles_repo = SentArticlesRepo(
                    self.sheets_service,
                    self.sources_spreadsheet_id,
                    self.sent_articles_sheet_name
                )
                print("Google Sheets integration enabled for custom news sources and sent articles tracking")
            except Exception as e:
                print(f"Warning: Could not initialize Google Sheets service: {e}")
        
        # Email configuration
        self.sendgrid_api_key = os.getenv("SENDGRID_API_KEY")
        self.email_from = os.getenv("EMAIL_FROM", os.getenv("EMAIL_USERNAME", "noreply@example.com"))
        self.email_to = os.getenv("EMAIL_TO")
        
        if not self.email_to:
            raise ValueError(
                "Missing EMAIL_TO environment variable.\n"
                "Required: EMAIL_TO (and SENDGRID_API_KEY for cloud platforms)"
            )
        
        # Use SendGrid if available (preferred for Railway/cloud platforms)
        if self.sendgrid_api_key:
            if not SENDGRID_AVAILABLE:
                raise ValueError(
                    "SendGrid API key provided but sendgrid package not installed.\n"
                    "Run: pip install sendgrid"
                )
            self.sendgrid_client = SendGridAPIClient(self.sendgrid_api_key)
            print("Using SendGrid for email delivery")
        else:
            # Fallback to SMTP
            self.smtp_server = os.getenv("SMTP_SERVER", "smtp.gmail.com")
            self.smtp_port = int(os.getenv("SMTP_PORT", "587"))
            self.email_username = os.getenv("EMAIL_USERNAME")
            self.email_password = os.getenv("EMAIL_PASSWORD")
            
            if not all([self.email_username, self.email_password]):
                raise ValueError(
                    "Missing email credentials.\n"
                    "Required: SENDGRID_API_KEY (preferred) OR (EMAIL_USERNAME, EMAIL_PASSWORD)"
                )
            self.sendgrid_client = None
            print("Using SMTP for email delivery")
    
    def fetch_rss_feed(self, rss_url: str, source_name: str = "RSS Feed", num_articles: int = 20) -> List[Dict]:
        """Fetch news from any RSS feed URL"""
        articles = []
        
        if not REQUESTS_AVAILABLE:
            return articles
        
        try:
            response = requests.get(rss_url, timeout=30, headers={
                'User-Agent': 'Mozilla/5.0 (compatible; AI News Service RSS Reader/1.0)'
            })
            response.raise_for_status()
            
            # Parse RSS XML
            root = ET.fromstring(response.content)
            
            # Extract articles
            items = root.findall('.//item')[:num_articles]
            
            for item in items:
                title_elem = item.find('title')
                link_elem = item.find('link')
                pub_date_elem = item.find('pubDate')
                description_elem = item.find('description')
                
                title = title_elem.text if title_elem is not None and title_elem.text else ""
                link = link_elem.text if link_elem is not None and link_elem.text else ""
                pub_date = pub_date_elem.text if pub_date_elem is not None and pub_date_elem.text else ""
                description = description_elem.text if description_elem is not None and description_elem.text else ""
                
                # Parse publication date
                published_at = None
                published_at_str = pub_date
                try:
                    if pub_date:
                        published_at = parsedate_to_datetime(pub_date)
                        if published_at.tzinfo:
                            from datetime import timezone
                            published_at = published_at.astimezone(timezone.utc).replace(tzinfo=None)
                        published_at_str = published_at.strftime("%Y-%m-%dT%H:%M:%SZ")
                    else:
                        continue
                except (ValueError, TypeError, AttributeError):
                    continue
                
                if title and link and published_at:
                    articles.append({
                        "title": title,
                        "description": description,
                        "url": link,
                        "source": source_name,
                        "publishedAt": published_at_str,
                        "_published_at": published_at
                    })
            
        except Exception as e:
            print(f"Error fetching RSS feed {rss_url}: {e}")
            articles = []
        
        return articles
    
    def fetch_google_news_rss(self, query: str = "AI artificial intelligence", num_articles: int = 20, time_threshold: Optional[datetime] = None) -> List[Dict]:
        """Fetch news from Google News RSS feed (no API key required)"""
        articles = []
        
        if not REQUESTS_AVAILABLE:
            return articles
        
        try:
            print(f"Fetching recent AI news from Google News RSS...")
            # Google News RSS feed URL (sorted by date, most recent first)
            encoded_query = quote(query)
            rss_url = f"https://news.google.com/rss/search?q={encoded_query}&hl=en-US&gl=US&ceid=US:en"
            
            response = requests.get(rss_url, timeout=30)
            response.raise_for_status()
            
            # Parse RSS XML
            root = ET.fromstring(response.content)
            
            # Extract articles
            items = root.findall('.//item')[:num_articles]
            
            for item in items:
                title_elem = item.find('title')
                link_elem = item.find('link')
                pub_date_elem = item.find('pubDate')
                description_elem = item.find('description')
                source_elem = item.find('source')
                
                title = title_elem.text if title_elem is not None and title_elem.text else ""
                link = link_elem.text if link_elem is not None and link_elem.text else ""
                pub_date = pub_date_elem.text if pub_date_elem is not None and pub_date_elem.text else ""
                description = description_elem.text if description_elem is not None and description_elem.text else ""
                source = source_elem.text if source_elem is not None and source_elem.text else "Google News"
                
                # Clean up title (Google News RSS often has source prefix like "Source: Title")
                if " - " in title:
                    parts = title.split(" - ", 1)
                    if len(parts) == 2:
                        source = parts[0].strip()
                        title = parts[1].strip()
                
                # Parse publication date
                published_at = None
                published_at_str = pub_date
                try:
                    # Try to parse RFC 822 format (e.g., "Wed, 27 Dec 2025 19:00:00 GMT")
                    if pub_date:
                        published_at = parsedate_to_datetime(pub_date)
                        # Convert to UTC naive datetime for comparison
                        if published_at.tzinfo:
                            # Convert to UTC
                            from datetime import timezone
                            published_at = published_at.astimezone(timezone.utc).replace(tzinfo=None)
                        published_at_str = published_at.strftime("%Y-%m-%dT%H:%M:%SZ")
                    else:
                        # No publication date, skip this article
                        continue
                except (ValueError, TypeError, AttributeError) as e:
                    # If parsing fails, skip this article (we can't verify its age)
                    # Don't print warning for every article to avoid spam
                    continue
                
                # Don't filter during fetch - we'll filter after to avoid timezone issues
                
                if title and link and published_at:
                    articles.append({
                        "title": title,
                        "description": description,
                        "url": link,
                        "source": source,
                        "publishedAt": published_at_str,
                        "_published_at": published_at  # Store datetime object for sorting
                    })
            
            # Sort articles by publication date (newest first)
            articles.sort(key=lambda x: x.get("_published_at", datetime.min), reverse=True)
            
            # Remove the internal _published_at field before returning
            for article in articles:
                article.pop("_published_at", None)
            
            print(f"Found {len(articles)} articles from Google News RSS")
            
        except Exception as e:
            print(f"Error fetching from Google News RSS: {e}")
            articles = []
        
        return articles
    
    def fetch_recent_ai_news(self) -> tuple[List[Dict], datetime]:
        """Fetch recent AI news using NewsAPI, custom RSS sources, or Google News RSS"""
        articles = []
        
        # Calculate time thresholds (try 30 minutes first, then expand to 1 hour, then 2 hours)
        time_threshold_30min = datetime.utcnow() - timedelta(minutes=30)
        time_threshold_1hour = datetime.utcnow() - timedelta(hours=1)
        time_threshold_2hours = datetime.utcnow() - timedelta(hours=2)
        time_threshold = time_threshold_30min  # Default to 30 minutes
        
        # Try NewsAPI first if key is available
        if self.newsapi_key and REQUESTS_AVAILABLE:
            try:
                print("Fetching recent AI news from NewsAPI...")
                url = "https://newsapi.org/v2/everything"
                params = {
                    "q": "AI OR artificial intelligence OR machine learning OR ChatGPT OR OpenAI OR LLM",
                    "sortBy": "publishedAt",
                    "language": "en",
                    "pageSize": 50,
                    "apiKey": self.newsapi_key
                }
                
                response = requests.get(url, params=params, timeout=30)
                response.raise_for_status()
                data = response.json()
                
                if data.get("status") == "ok":
                    articles = data.get("articles", [])
                    print(f"Found {len(articles)} articles from NewsAPI")
                    
                    # Filter articles from the last 30 minutes
                    filtered_articles = []
                    for article in articles:
                        published_at_str = article.get("publishedAt", "")
                        if published_at_str:
                            try:
                                # Parse ISO format datetime
                                published_at = datetime.fromisoformat(
                                    published_at_str.replace("Z", "+00:00")
                                ).replace(tzinfo=None)
                                
                                if published_at >= time_threshold_30min:
                                    filtered_articles.append({
                                        "title": article.get("title", ""),
                                        "description": article.get("description", ""),
                                        "url": article.get("url", ""),
                                        "source": article.get("source", {}).get("name", "Unknown"),
                                        "publishedAt": published_at_str
                                    })
                            except (ValueError, AttributeError) as e:
                                print(f"Error parsing date {published_at_str}: {e}")
                                continue
                    
                    articles = filtered_articles
                    print(f"Filtered to {len(articles)} articles from the past 30 minutes")
                    # For NewsAPI, always use 30 minute threshold
                    time_threshold = time_threshold_30min
                    
            except Exception as e:
                print(f"Error fetching from NewsAPI: {e}")
                print("Falling back to other sources...")
                articles = []
                time_threshold = time_threshold_30min
        
        # Try custom RSS sources from Google Sheets if configured (combine with NewsAPI results)
        custom_articles = []
        if self.sheets_service and REQUESTS_AVAILABLE:
            try:
                print("Fetching custom RSS sources from Google Sheets...")
                sources_repo = NewsSourcesRepo(
                    self.sheets_service,
                    self.sources_spreadsheet_id,
                    self.sources_sheet_name
                )
                custom_sources = sources_repo.read_sources()
                enabled_sources = [s for s in custom_sources if s.enabled]
                print(f"Found {len(enabled_sources)} enabled RSS sources from spreadsheet")
                
                for source in enabled_sources:
                    print(f"  Fetching from {source.name}: {source.rss_url}")
                    source_articles = self.fetch_rss_feed(source.rss_url, source.name, num_articles=30)
                    custom_articles.extend(source_articles)
                    print(f"    Found {len(source_articles)} articles from {source.name}")
                
                if custom_articles:
                    print(f"Total {len(custom_articles)} articles from custom RSS sources")
            except Exception as e:
                print(f"Error fetching from custom RSS sources: {e}")
        
        # Combine NewsAPI and custom RSS articles
        if custom_articles:
            articles.extend(custom_articles)
            # Sort all articles by publication date (newest first)
            # Normalize all dates to datetime objects for sorting
            for article in articles:
                if not isinstance(article, dict):
                    continue
                if "_published_at" not in article and "publishedAt" in article:
                    # Convert NewsAPI date string to datetime for sorting
                    try:
                        pub_str = article["publishedAt"]
                        if isinstance(pub_str, str):
                            pub_dt = datetime.fromisoformat(pub_str.replace("Z", "+00:00")).replace(tzinfo=None)
                            article["_published_at"] = pub_dt
                        else:
                            article["_published_at"] = datetime.min
                    except (ValueError, AttributeError):
                        article["_published_at"] = datetime.min
            
            # Sort articles, filtering out any non-dict items
            articles = [a for a in articles if isinstance(a, dict)]
            articles.sort(key=lambda x: x.get("_published_at", datetime.min), reverse=True)
            # Remove internal _published_at field
            for article in articles:
                if isinstance(article, dict):
                    article.pop("_published_at", None)
            print(f"Combined total: {len(articles)} articles (NewsAPI + custom RSS sources)")
        
        # Fallback to Google News RSS if NewsAPI and custom sources didn't work or weren't configured
        if not articles and REQUESTS_AVAILABLE:
            articles = self.fetch_google_news_rss(
                query="AI artificial intelligence machine learning ChatGPT OpenAI LLM",
                num_articles=50  # Fetch more to increase chances of finding recent ones
            )
            print(f"Retrieved {len(articles)} articles from Google News RSS")
            
            # Filter articles - try 30 minutes first, then expand window if needed
            filtered_articles = []
            now_utc = datetime.utcnow()
            time_threshold = time_threshold_30min
            time_window_label = "past 30 minutes"
            
            for article in articles:
                published_at_str = article.get("publishedAt", "")
                if published_at_str:
                    try:
                        # Parse the datetime string we stored
                        published_at = datetime.strptime(published_at_str, "%Y-%m-%dT%H:%M:%SZ")
                        # Check if article is from past 30 minutes
                        if published_at >= time_threshold:
                            filtered_articles.append(article)
                    except (ValueError, AttributeError) as e:
                        # Skip articles with invalid dates
                        continue
            
            # If we don't have enough articles from past 30 minutes, try past hour
            if len(filtered_articles) < 5:
                print(f"Only found {len(filtered_articles)} articles from past 30 minutes, expanding to past hour...")
                filtered_articles = []
                time_threshold = time_threshold_1hour
                time_window_label = "past hour"
                for article in articles:
                    published_at_str = article.get("publishedAt", "")
                    if published_at_str:
                        try:
                            published_at = datetime.strptime(published_at_str, "%Y-%m-%dT%H:%M:%SZ")
                            if published_at >= time_threshold:
                                filtered_articles.append(article)
                        except (ValueError, AttributeError):
                            continue
                
                # If still not enough, try past 2 hours
                if len(filtered_articles) < 5:
                    print(f"Only found {len(filtered_articles)} articles from past hour, expanding to past 2 hours...")
                    filtered_articles = []
                    time_threshold = time_threshold_2hours
                    time_window_label = "past 2 hours"
                    for article in articles:
                        published_at_str = article.get("publishedAt", "")
                        if published_at_str:
                            try:
                                published_at = datetime.strptime(published_at_str, "%Y-%m-%dT%H:%M:%SZ")
                                if published_at >= time_threshold:
                                    filtered_articles.append(article)
                            except (ValueError, AttributeError):
                                continue
            
            articles = filtered_articles
            # Store the time window used for the prompt
            articles.append({"__time_window": time_window_label, "__time_threshold": time_threshold})
            print(f"Filtered to {len(articles)-1} articles from the {time_window_label}")
        
        return articles, time_threshold if 'time_threshold' in locals() else time_threshold_30min
    
    def get_top_5_ai_news(self, articles: List[Dict], time_threshold: datetime, sent_urls: Set[str] = None) -> tuple[str, List[Dict]]:
        """Use ChatGPT to identify and summarize the top 5 AI news items. Returns (formatted_text, selected_articles_list)"""
        if sent_urls is None:
            sent_urls = set()
        
        # Extract time window info if present (metadata dict at the end)
        time_window_label = "past 30 minutes"
        actual_articles = articles
        if articles and isinstance(articles[-1], dict) and "__time_window" in articles[-1]:
            time_window_label = articles[-1]["__time_window"]
            actual_articles = articles[:-1]  # Remove the metadata
        
        # Filter out already-sent articles
        new_articles = [a for a in actual_articles 
                       if isinstance(a, dict) and a.get('url') and a.get('url') not in sent_urls]
        
        # If we don't have enough new articles, include older ones (but still filter sent ones)
        # Sort all articles by date (newest first) for better selection
        if len(new_articles) < 50:
            # Include more articles if we need them, but prioritize new ones
            all_filtered = [a for a in actual_articles 
                           if isinstance(a, dict) and a.get('url') and a.get('url') not in sent_urls]
            new_articles = all_filtered[:100]  # Take top 100 unsent articles
        
        current_time_str = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
        
        if new_articles and len(new_articles) > 0:
            # Build context from fetched articles
            articles_text = "\n\n".join([
                f"Title: {article['title']}\n"
                f"Description: {article.get('description', 'No description')}\n"
                f"Source: {article.get('source', 'Unknown')}\n"
                f"Published: {article.get('publishedAt', 'Unknown')}\n"
                f"URL: {article['url']}"
                for article in new_articles[:100]  # Send up to 100 articles for selection
                if isinstance(article, dict) and 'title' in article and 'url' in article
            ])
            
            new_count = len(new_articles)
            language_instruction = ""
            if self.output_language == "he":
                language_instruction = "\n\nIMPORTANT: Please respond in Hebrew (עברית). Translate all headlines, summaries, and labels to Hebrew, but keep URLs and source names in their original form."
            
            prompt = f"""You are a news curator specializing in AI-related news.

Current time: {current_time_str}

I need you to select EXACTLY 5 AI-related news items from the articles provided below. These articles have NOT been sent before.{language_instruction}

CRITICAL REQUIREMENTS:
1. You MUST select exactly 5 articles - no more, no less
2. Prioritize the most interesting and important news
3. Ensure DIVERSITY - cover different areas/topics (e.g., research, business, ethics, technology, applications)
4. Prefer more recent articles, but prioritize quality and diversity over strict recency
5. Select articles that are genuinely interesting and significant

Here are {new_count} articles that have not been sent before:
{articles_text}

Please:
1. Select EXACTLY 5 articles that are the most interesting and important
2. Ensure your selection covers different AI topics/areas (diversity is key)
3. For each selected news item, provide:
   - A clear, concise headline (use or improve the title from the article)
   - A brief summary (2-3 sentences) based on the description provided
   - The source name (from the article)
   - The publication date/time (from the article - show the exact "Published:" value)
   - The reference URL (use the EXACT URL from the article)

Format your response as follows:

## Top 5 AI News

### 1. [Headline]
**Source:** [Source Name] | **Published:** [Exact publication date/time from article]
**Summary:** [Brief summary based on the article description]
**URL:** [Exact URL from the article]

### 2. [Headline]
**Source:** [Source Name] | **Published:** [Exact publication date/time from article]
**Summary:** [Brief summary based on the article description]
**URL:** [Exact URL from the article]

### 3. [Headline]
**Source:** [Source Name] | **Published:** [Exact publication date/time from article]
**Summary:** [Brief summary based on the article description]
**URL:** [Exact URL from the article]

### 4. [Headline]
**Source:** [Source Name] | **Published:** [Exact publication date/time from article]
**Summary:** [Brief summary based on the article description]
**URL:** [Exact URL from the article]

### 5. [Headline]
**Source:** [Source Name] | **Published:** [Exact publication date/time from article]
**Summary:** [Brief summary based on the article description]
**URL:** [Exact URL from the article]

IMPORTANT: 
- You MUST return exactly 5 articles
- Use the EXACT URLs provided - do not make up or modify URLs
- Show the exact publication date/time from the "Published:" field for each article
- Ensure diversity in topics/areas covered"""
        else:
            # No articles available
            prompt = f"""You are a news curator specializing in AI-related news.

Current time: {current_time_str}

Unfortunately, I was unable to find any articles that have not been sent before.

Please respond with:

## Top 5 AI News

**No new articles found**: All available articles have already been sent. Please check back later when new articles are available.

**Generated at**: {current_time_str}"""
            
            # For the no-articles case, still call ChatGPT and return empty list
            try:
                print("Querying ChatGPT (no new articles case)...")
                response = self.openai_client.chat.completions.create(
                    model=self.openai_model,
                    messages=[
                        {
                            "role": "system",
                            "content": "You are a helpful AI news curator."
                        },
                        {
                            "role": "user",
                            "content": prompt
                        }
                    ],
                    temperature=0.7,
                    max_tokens=500
                )
                result = response.choices[0].message.content.strip()
                print("Successfully received response from ChatGPT")
                return result, []  # Return message and empty list
            
            except Exception as e:
                error_msg = f"Error querying ChatGPT: {e}"
                print(error_msg)
                return "## Top 5 AI News\n\n**Error**: Unable to fetch news articles.", []

        try:
            print("Querying ChatGPT for top 5 AI news...")
            system_message = "You are a helpful AI news curator that provides accurate, recent news with proper citations and URLs. Always return exactly 5 articles when possible, ensuring diversity in topics."
            if self.output_language == "he":
                system_message += " Respond in Hebrew (עברית)."
            
            response = self.openai_client.chat.completions.create(
                model=self.openai_model,
                messages=[
                    {
                        "role": "system",
                        "content": system_message
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                temperature=0.7,
                max_tokens=2500
            )
            
            result = response.choices[0].message.content.strip()
            print("Successfully received response from ChatGPT")
            
            # Extract the selected articles by matching URLs from the response
            selected_articles = []
            for article in new_articles:
                url = article.get('url', '')
                if url and url in result:
                    selected_articles.append(article)
                    if len(selected_articles) >= 5:
                        break
            
            # If we couldn't match URLs, try to find at least 5 by looking for partial matches
            if len(selected_articles) < 5:
                # Take first 5 articles that appear to match (by checking if title appears in result)
                for article in new_articles[:20]:  # Check top 20
                    title = article.get('title', '')
                    url = article.get('url', '')
                    if title and (title[:50] in result or url in result) and article not in selected_articles:
                        selected_articles.append(article)
                        if len(selected_articles) >= 5:
                            break
            
            # Final fallback: just take first 5 if we still don't have enough
            if len(selected_articles) < 5:
                for article in new_articles:
                    if article not in selected_articles:
                        selected_articles.append(article)
                        if len(selected_articles) >= 5:
                            break
            
            return result, selected_articles[:5]  # Return formatted text and selected articles
            
        except Exception as e:
            error_msg = f"Error querying ChatGPT: {e}"
            print(error_msg)
            raise Exception(error_msg)
    
    def translate_news_content(self, content: str, target_language: str) -> str:
        """Translate content to the target language using OpenAI"""
        if target_language == "en":
            return content  # No translation needed
        
        language_names = {
            "he": "Hebrew",
            "en": "English"
        }
        target_lang_name = language_names.get(target_language, "English")
        
        try:
            print(f"Translating content to {target_lang_name}...")
            response = self.openai_client.chat.completions.create(
                model=self.openai_model,
                messages=[
                    {
                        "role": "system",
                        "content": f"You are a professional translator. Translate the following text to {target_lang_name}. Maintain the exact formatting, markdown structure, and URLs. Only translate the text content, not URLs or markdown syntax."
                    },
                    {
                        "role": "user",
                        "content": content
                    }
                ],
                temperature=0.3,
                max_tokens=3000
            )
            
            translated = response.choices[0].message.content.strip()
            print(f"Translation completed")
            return translated
            
        except Exception as e:
            print(f"Warning: Translation failed: {e}. Using original content.")
            return content
    
    def send_email(self, subject: str, message_text: str, message_html: Optional[str] = None):
        """Send email notification using SendGrid API or SMTP"""
        # Use SendGrid API if available (preferred for cloud platforms)
        if self.sendgrid_client:
            try:
                message = Mail(
                    from_email=self.email_from,
                    to_emails=self.email_to,
                    subject=subject,
                    plain_text_content=message_text,
                    html_content=message_html if message_html else None
                )
                
                response = self.sendgrid_client.send(message)
                print(f"Email sent successfully via SendGrid to {self.email_to} (Status: {response.status_code})")
                return True
            except Exception as e:
                error_msg = str(e)
                print(f"Error sending email via SendGrid: {error_msg}")
                
                if "403" in error_msg or "Forbidden" in error_msg:
                    print("\n⚠️  SendGrid 403 Forbidden - Common causes:")
                    print("  1. Sender email not verified in SendGrid")
                    print("     → Go to https://app.sendgrid.com/settings/sender_auth/senders")
                    print("  2. API key doesn't have 'Mail Send' permissions")
                    print("     → Check at https://app.sendgrid.com/settings/api_keys")
                
                return False
        
        # Fallback to SMTP
        import smtplib
        from email.mime.text import MIMEText
        from email.mime.multipart import MIMEMultipart
        
        msg = MIMEMultipart('alternative')
        msg['Subject'] = subject
        msg['From'] = self.email_username
        msg['To'] = self.email_to
        
        text_part = MIMEText(message_text, 'plain')
        msg.attach(text_part)
        
        if message_html:
            html_part = MIMEText(message_html, 'html')
            msg.attach(html_part)
        
        try:
            print(f"Attempting to send email via {self.smtp_server}:{self.smtp_port}...")
            server = smtplib.SMTP(self.smtp_server, self.smtp_port, timeout=30)
            server.starttls()
            server.login(self.email_username, self.email_password)
            server.send_message(msg)
            server.quit()
            print(f"Email sent successfully to {self.email_to}")
            return True
        except Exception as e:
            print(f"Error sending email via SMTP: {e}")
            return False
    
    def format_email_html(self, news_content: str, language: str = "en") -> str:
        """Convert markdown-style news content to HTML with RTL support for Hebrew"""
        # RTL configuration for Hebrew
        is_rtl = (language == "he")
        dir_attr = 'dir="rtl"' if is_rtl else 'dir="ltr"'
        text_align = 'text-align: right;' if is_rtl else 'text-align: left;'
        font_family = "Arial, 'Arial Hebrew', 'Segoe UI', sans-serif" if is_rtl else "Arial, sans-serif"
        
        # Convert URLs to clickable links first (before other replacements)
        url_pattern = r'(https?://[^\s<>"]+)'
        html = re.sub(url_pattern, r'<a href="\1" target="_blank">\1</a>', news_content)
        
        # Convert headers
        html = re.sub(r'^### (.+)$', r'<h3>\1</h3>', html, flags=re.MULTILINE)
        html = re.sub(r'^## (.+)$', r'<h2>\1</h2>', html, flags=re.MULTILINE)
        
        # Convert bold text (**text**)
        html = re.sub(r'\*\*([^\*]+)\*\*', r'<strong>\1</strong>', html)
        
        # Convert italic text (*text* or _text_)
        html = re.sub(r'\*([^\*]+)\*', r'<em>\1</em>', html)
        
        # Convert line breaks (preserve double newlines as paragraphs)
        paragraphs = html.split('\n\n')
        formatted_paragraphs = []
        for para in paragraphs:
            para = para.strip()
            if para:
                # Replace single newlines with <br> within paragraphs
                para = para.replace('\n', '<br>')
                formatted_paragraphs.append(f'<p {dir_attr}>{para}</p>')
        
        html_body = ''.join(formatted_paragraphs)
        
        # Header and footer text
        header_text = "Top 5 AI News" if language == "en" else "5 החדשות המובילות ב-AI"
        footer_text = "Generated at" if language == "en" else "נוצר ב"
        
        return f"""
        <html {dir_attr}>
            <head>
                <meta charset="UTF-8">
                <style>
                    body {{ font-family: {font_family}; line-height: 1.6; color: #333; max-width: 800px; margin: 0 auto; padding: 20px; {text_align} }}
                    h2 {{ color: #2c3e50; border-bottom: 2px solid #3498db; padding-bottom: 10px; {text_align} }}
                    h3 {{ color: #34495e; margin-top: 20px; {text_align} }}
                    p {{ margin: 10px 0; {text_align} }}
                    a {{ color: #3498db; text-decoration: none; }}
                    a:hover {{ text-decoration: underline; }}
                </style>
            </head>
            <body {dir_attr}>
                <h2>{header_text}</h2>
                <p><em>{footer_text} {datetime.now().strftime("%Y-%m-%d %H:%M:%S UTC")}</em></p>
                {html_body}
            </body>
        </html>
        """
    
    def run(self):
        """Main execution: fetch news, get top 5, and email"""
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Starting AI News Service...")
        
        try:
            # Get already-sent article URLs
            sent_urls = set()
            if self.sent_articles_repo:
                print("Checking for previously sent articles...")
                sent_urls = self.sent_articles_repo.get_sent_urls()
                print(f"Found {len(sent_urls)} previously sent articles")
            
            # Fetch recent AI news articles
            articles, time_threshold = self.fetch_recent_ai_news()
            
            # Get top 5 from ChatGPT (filtering out sent articles)
            news_content, selected_articles = self.get_top_5_ai_news(articles, time_threshold, sent_urls)
            
            print(f"Selected {len(selected_articles)} articles for this email")
            
            # Note: Translation is handled via prompt instruction to ChatGPT, so no separate translation step needed
            
            # Format email
            subject_prefix = "Top 5 AI News" if self.output_language == "en" else "5 החדשות המובילות ב-AI"
            subject = f"{subject_prefix} - {datetime.now().strftime('%Y-%m-%d %H:%M')}"
            
            footer_text = "Generated at" if self.output_language == "en" else "נוצר ב"
            message_text = f"""Top 5 AI News

{news_content}

---
{footer_text} {datetime.now().strftime("%Y-%m-%d %H:%M:%S UTC")}
"""
            message_html = self.format_email_html(news_content, self.output_language)
            
            # Send email
            self.send_email(subject, message_text, message_html)
            
            # Mark articles as sent
            if self.sent_articles_repo and selected_articles:
                self.sent_articles_repo.mark_as_sent(selected_articles)
            
            print("✅ AI News Service completed successfully")
            
        except Exception as e:
            error_msg = f"Error in AI News Service: {e}"
            print(error_msg)
            # Try to send error notification
            try:
                self.send_email(
                    "AI News Service Error",
                    f"An error occurred while fetching AI news:\n\n{error_msg}"
                )
            except:
                pass
            raise


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(description='AI News Service - Get top 5 recent AI news via ChatGPT')
    parser.add_argument('--once', action='store_true',
                       help='Run once and exit (useful for cron jobs or scheduled tasks)')
    args = parser.parse_args()
    
    try:
        service = AINewsService()
        service.run()
    except ValueError as e:
        print(f"Configuration Error: {e}")
        print("\nPlease set up your environment variables with the required credentials.")
        sys.exit(1)
    except Exception as e:
        print(f"Fatal Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()

