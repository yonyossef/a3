# News Sources Spreadsheet Setup

To add custom RSS feed sources to the AI News Service, create a Google Sheet with the following structure:

## Spreadsheet Structure

Create a sheet named "Sources" (or any name you specify in `SOURCES_SHEET_NAME`) with the following columns:

| Column A (Name) | Column B (RSS URL) | Column C (Enabled) |
|----------------|-------------------|-------------------|
| TechCrunch AI | https://techcrunch.com/tag/artificial-intelligence/feed/ | Y |
| MIT Technology Review | https://www.technologyreview.com/topic/artificial-intelligence/feed/ | Y |
| The Verge AI | https://www.theverge.com/ai-artificial-intelligence/rss/index.xml | Y |
| Your Custom Feed | https://example.com/rss | N |

### Column Descriptions:

1. **Column A (Source Name)**: A friendly name for the news source
2. **Column B (RSS URL)**: The RSS feed URL for the source
3. **Column C (Enabled)**: 
   - Use `Y`, `Yes`, `1`, `True`, or `On` to enable the source
   - Use `N`, `No`, `0`, `False`, or `Off` to disable it
   - Leave empty to default to enabled

### Example RSS Feed URLs:

- **TechCrunch AI**: `https://techcrunch.com/tag/artificial-intelligence/feed/`
- **MIT Technology Review AI**: `https://www.technologyreview.com/topic/artificial-intelligence/feed/`
- **The Verge AI**: `https://www.theverge.com/ai-artificial-intelligence/rss/index.xml`
- **ArXiv AI Papers**: `http://arxiv.org/rss/cs.AI`
- **Google News AI RSS**: `https://news.google.com/rss/search?q=AI+artificial+intelligence&hl=en-US&gl=US&ceid=US:en`

## Setup Steps:

1. **Create a Google Sheet** with the structure above
2. **Get the Spreadsheet ID** from the URL:
   - URL format: `https://docs.google.com/spreadsheets/d/SPREADSHEET_ID/edit`
   - Copy the `SPREADSHEET_ID` part
3. **Share the spreadsheet** with your service account email:
   - Get the service account email from your `service_account.json` file (it's the `client_email` field)
   - Share the spreadsheet with "Viewer" permissions to that email
4. **Set environment variables**:
   ```
   GOOGLE_SERVICE_ACCOUNT_FILE=service_account.json
   SOURCES_SPREADSHEET_ID=your_spreadsheet_id_here
   SOURCES_SHEET_NAME=Sources  # Optional, defaults to "Sources"
   ```

## Priority Order:

The service fetches articles in this order:
1. NewsAPI (if configured and available)
2. Custom RSS sources from Google Sheets (if configured)
3. Google News RSS (fallback, always available)

You can disable specific sources by setting Column C to `N` without removing the row.

