from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional


@dataclass(frozen=True)
class NewsSource:
    """Represents a news source from the spreadsheet"""
    name: str
    rss_url: str
    enabled: bool


class NewsSourcesRepo:
    """Repository for reading news sources from Google Sheets"""
    
    def __init__(self, service, spreadsheet_id: str, sheet_name: str = "Sources"):
        self._service = service
        self._spreadsheet_id = spreadsheet_id
        self._sheet_name = sheet_name
    
    def _range(self, a1: str) -> str:
        return f"{self._sheet_name}!{a1}"
    
    def read_sources(self, start_row: int = 2, max_rows: int = 100) -> List[NewsSource]:
        """
        Read news sources from the spreadsheet.
        Expected columns:
        - A: Source Name
        - B: RSS Feed URL
        - C: Enabled (Y/Yes/1/True or N/No/0/False)
        """
        end_row = start_row + max_rows - 1
        a1 = f"A{start_row}:C{end_row}"
        
        try:
            result = (
                self._service.spreadsheets()
                .values()
                .get(spreadsheetId=self._spreadsheet_id, range=self._range(a1))
                .execute()
            )
            
            values = result.get("values", [])
            sources = []
            
            for i, row in enumerate(values):
                if len(row) < 2:  # Need at least name and URL
                    continue
                
                name = row[0].strip() if len(row) > 0 and row[0] else ""
                rss_url = row[1].strip() if len(row) > 1 and row[1] else ""
                enabled_str = row[2].strip().lower() if len(row) > 2 and row[2] else "y"
                
                # Skip empty rows
                if not name or not rss_url:
                    continue
                
                # Parse enabled flag
                enabled = enabled_str in ("y", "yes", "1", "true", "on")
                
                sources.append(NewsSource(
                    name=name,
                    rss_url=rss_url,
                    enabled=enabled
                ))
            
            return sources
            
        except Exception as e:
            print(f"Error reading news sources from spreadsheet: {e}")
            return []

