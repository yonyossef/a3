from __future__ import annotations

import json
import os
import base64

from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]  # read-write for tracking sent articles


def build_sheets_service(service_account_file: str):
    """Build a Google Sheets API service client
    
    Args:
        service_account_file: Either a file path to a JSON file, or JSON content as a string,
                             or base64-encoded JSON content
    """
    # Try to parse as JSON string first (for Railway/deployment environments)
    try:
        # Try to decode as base64 first (Railway might store it as base64)
        try:
            decoded = base64.b64decode(service_account_file).decode('utf-8')
            service_account_info = json.loads(decoded)
        except (ValueError, UnicodeDecodeError):
            # Not base64, try parsing as JSON directly
            service_account_info = json.loads(service_account_file)
        
        # If successful, use from_service_account_info
        creds = Credentials.from_service_account_info(
            service_account_info,
            scopes=SCOPES,
        )
    except (json.JSONDecodeError, ValueError, TypeError):
        # Not JSON content, assume it's a file path
        if os.path.exists(service_account_file):
            creds = Credentials.from_service_account_file(
                service_account_file,
                scopes=SCOPES,
            )
        else:
            raise ValueError(
                f"GOOGLE_SERVICE_ACCOUNT_FILE must be either a valid file path "
                f"or JSON content (got: {service_account_file[:50]}...)"
            )
    
    return build("sheets", "v4", credentials=creds, cache_discovery=False)

