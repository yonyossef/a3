from __future__ import annotations

from typing import Set, List, Optional
from datetime import datetime


class SentArticlesRepo:
    """Repository for tracking sent articles in Google Sheets"""
    
    def __init__(self, service, spreadsheet_id: str, sheet_name: str = "Sent Articles"):
        self._service = service
        self._spreadsheet_id = spreadsheet_id
        self._sheet_name = sheet_name
    
    def _range(self, a1: str) -> str:
        # Handle sheet names with spaces by using single quotes
        if ' ' in self._sheet_name or '-' in self._sheet_name:
            return f"'{self._sheet_name}'!{a1}"
        return f"{self._sheet_name}!{a1}"
    
    def _ensure_header_row(self):
        """Ensure the header row exists in the sheet"""
        try:
            # Try to get the sheet first, create if it doesn't exist
            try:
                # Check if header row exists
                result = (
                    self._service.spreadsheets()
                    .values()
                    .get(spreadsheetId=self._spreadsheet_id, range=self._range("A1:E1"))
                    .execute()
                )
                values = result.get("values", [])
                
                if not values or len(values) == 0 or (len(values) > 0 and len(values[0]) > 0 and values[0][0] != "URL"):
                    # Create header row
                    header = [["URL", "Title", "Source", "Published Date", "Sent Date"]]
                    (
                        self._service.spreadsheets()
                        .values()
                        .update(
                            spreadsheetId=self._spreadsheet_id,
                            range=self._range("A1:E1"),
                            valueInputOption="RAW",
                            body={"values": header}
                        )
                        .execute()
                    )
            except Exception as e:
                # Sheet might not exist, try to create it
                error_str = str(e)
                if "Unable to parse range" in error_str or "Unable to find range" in error_str:
                    # Sheet doesn't exist, we'll create it by appending to it (which auto-creates)
                    # First, let's try to add the sheet via batchUpdate
                    try:
                        request_body = {
                            "requests": [{
                                "addSheet": {
                                    "properties": {
                                        "title": self._sheet_name
                                    }
                                }
                            }]
                        }
                        (
                            self._service.spreadsheets()
                            .batchUpdate(
                                spreadsheetId=self._spreadsheet_id,
                                body=request_body
                            )
                            .execute()
                        )
                        # Now add header
                        header = [["URL", "Title", "Source", "Published Date", "Sent Date"]]
                        (
                            self._service.spreadsheets()
                            .values()
                            .update(
                                spreadsheetId=self._spreadsheet_id,
                                range=self._range("A1:E1"),
                                valueInputOption="RAW",
                                body={"values": header}
                            )
                            .execute()
                        )
                    except Exception as e2:
                        print(f"Warning: Could not create sheet '{self._sheet_name}': {e2}")
                        raise e
                else:
                    raise e
        except Exception as e:
            print(f"Warning: Could not ensure header row: {e}")
    
    def get_sent_urls(self, max_rows: int = 10000) -> Set[str]:
        """Get a set of URLs that have already been sent"""
        sent_urls = set()
        
        try:
            self._ensure_header_row()
            
            # Read all sent articles (skip header row, start from row 2)
            result = (
                self._service.spreadsheets()
                .values()
                .get(
                    spreadsheetId=self._spreadsheet_id,
                    range=self._range(f"A2:A{max_rows + 1}")
                )
                .execute()
            )
            
            values = result.get("values", [])
            for row in values:
                if row and len(row) > 0 and row[0]:
                    sent_urls.add(row[0].strip())
            
        except Exception as e:
            print(f"Error reading sent articles: {e}")
        
        return sent_urls
    
    def mark_as_sent(self, articles: List[dict]) -> None:
        """Mark articles as sent by adding them to the sheet"""
        if not articles:
            return
        
        try:
            self._ensure_header_row()
            
            # Prepare new rows
            new_rows = []
            current_date = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
            
            for article in articles:
                url = article.get("url", "")
                title = article.get("title", "")
                source = article.get("source", "Unknown")
                published = article.get("publishedAt", "")
                
                if url:  # Only add if URL exists
                    new_rows.append([url, title, source, published, current_date])
            
            if new_rows:
                # Append to the sheet
                (
                    self._service.spreadsheets()
                    .values()
                    .append(
                        spreadsheetId=self._spreadsheet_id,
                        range=self._range("A:E"),
                        valueInputOption="RAW",
                        insertDataOption="INSERT_ROWS",
                        body={"values": new_rows}
                    )
                    .execute()
                )
                print(f"Marked {len(new_rows)} articles as sent")
            
        except Exception as e:
            print(f"Error marking articles as sent: {e}")

