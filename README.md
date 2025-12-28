# AI News Service

A service that queries ChatGPT for the top 5 most recent AI-related news published in the past 30 minutes around the world and emails the results with reference URLs.

## Features

- Fetches recent AI news articles (optional: uses NewsAPI for better results)
- Uses ChatGPT/OpenAI to curate and summarize the top 5 most important items
- Sends formatted email with HTML formatting and clickable URLs
- Designed to run on Railway as a scheduled worker

## Setup

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Environment Variables

Copy `env_template.txt` to `.env` and fill in your credentials:

```bash
cp env_template.txt .env
```

Required environment variables:

- `OPENAI_API_KEY` - Your OpenAI API key (required)
- `EMAIL_TO` - Your email address to receive news (required)
- `SENDGRID_API_KEY` - SendGrid API key (recommended for Railway/cloud platforms)
- `EMAIL_FROM` - Verified sender email address in SendGrid

Optional environment variables:

- `OPENAI_MODEL` - OpenAI model to use (default: `gpt-4o-mini`)
- `NEWSAPI_KEY` - NewsAPI key for fetching recent articles (optional but recommended)
- `GOOGLE_SERVICE_ACCOUNT_FILE` - Path to Google service account JSON file for custom RSS sources
- `SOURCES_SPREADSHEET_ID` - Google Sheets ID containing your custom RSS feed sources
- `SOURCES_SHEET_NAME` - Sheet name in the spreadsheet (default: "Sources")
- `EMAIL_USERNAME`, `EMAIL_PASSWORD`, `SMTP_SERVER`, `SMTP_PORT` - For SMTP fallback

### 3. Running Locally

Run once:
```bash
python3 ai_news_service.py --once
```

### 4. Deploying to Railway

1. Make sure you have the Railway CLI installed and are logged in:
```bash
railway login
```

2. Initialize Railway project (if not already done):
```bash
railway init
```

3. Set environment variables in Railway:
```bash
railway variables set OPENAI_API_KEY=your_key
railway variables set EMAIL_TO=your_email@example.com
railway variables set SENDGRID_API_KEY=your_key
railway variables set EMAIL_FROM=your_verified_sender@example.com
```

Or use the Railway dashboard to set environment variables.

4. Deploy:
```bash
railway up
```

5. Configure as a scheduled job:
   - In Railway dashboard, go to your service
   - Add a Cron job or use Railway's scheduled tasks
   - Set it to run once per day (recommended: `0 9 * * *` for 9:00 AM UTC daily)
   - Command: `python3 ai_news_service.py --once`

## How It Works

1. **Fetch Recent News** (multiple sources, tried in order):
   - NewsAPI (if `NEWSAPI_KEY` is configured)
   - Custom RSS feeds from Google Sheets (if `SOURCES_SPREADSHEET_ID` is configured)
   - Google News RSS (fallback, always available)
2. **Query ChatGPT**: The service sends the articles to ChatGPT/OpenAI, asking for the top 5 most important AI news from the recent time window
3. **Format & Email**: ChatGPT's response is formatted into a nice HTML email with clickable URLs and sent to your email address

### Custom RSS Sources

You can add custom RSS feed sources via a Google Sheet. See `SOURCES_SPREADSHEET_TEMPLATE.md` for detailed instructions on setting up your sources spreadsheet.

## Notes

- The service runs once and exits when using `--once` flag (perfect for cron jobs)
- SendGrid is recommended for email delivery on cloud platforms like Railway
- NewsAPI is optional but provides better results by giving ChatGPT real recent articles to work with
- If NewsAPI is not provided, ChatGPT will use its knowledge to find recent news

## API Keys

### OpenAI API Key
1. Go to https://platform.openai.com/api-keys
2. Create a new API key
3. Copy and add to `OPENAI_API_KEY`

### SendGrid API Key (Recommended)
1. Go to https://app.sendgrid.com/settings/api_keys
2. Create a new API key with "Mail Send" permissions
3. Verify your sender email at https://app.sendgrid.com/settings/sender_auth/senders
4. Copy and add to `SENDGRID_API_KEY` and `EMAIL_FROM`

### NewsAPI Key (Optional)
1. Go to https://newsapi.org/register
2. Sign up for a free account
3. Get your API key from the dashboard
4. Copy and add to `NEWSAPI_KEY`

### Google Sheets for Custom RSS Sources (Optional)
1. Create a Google Sheet with RSS feed URLs (see `SOURCES_SPREADSHEET_TEMPLATE.md`)
2. Get your Google Service Account JSON file (same one used in a1 project)
3. Share the spreadsheet with your service account email (with "Viewer" permissions)
4. Get the Spreadsheet ID from the URL
5. Set `GOOGLE_SERVICE_ACCOUNT_FILE`, `SOURCES_SPREADSHEET_ID`, and optionally `SOURCES_SHEET_NAME`

## Troubleshooting

- **Email not sending**: Make sure your SendGrid sender email is verified
- **No recent news found**: This is expected if there are no AI news in the past 30 minutes. ChatGPT will still provide relevant recent news
- **OpenAI API errors**: Check your API key and ensure you have credits available

