import base64
from email.message import Message
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

def _get_message_body(payload: dict) -> str:
    """Recursively extract the body from the message payload."""
    if 'data' in payload.get('body', {}):
        data = payload['body']['data']
        return base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')
    
    if 'parts' in payload:
        for part in payload['parts']:
            mime_type = part.get('mimeType')
            if mime_type == 'text/plain':
                data = part.get('body', {}).get('data', '')
                if data:
                    return base64.urlsafe_b64decode(data).decode('utf-8', errors='ignore')
            elif mime_type == 'multipart/alternative':
                return _get_message_body(part)
    
    return ""

def get_recent_bar_ilan_emails(creds):
    """
    Fetches emails from Bar Ilan domains from the past 24 hours.
    Returns a list of dictionaries containing email metadata and body.
    """
    try:
        service = build('gmail', 'v1', credentials=creds)
        
        # Query: from biu.ac.il or subdomains, newer than 1 day
        query = "from:(*@biu.ac.il OR *@campus.biu.ac.il OR *@live.biu.ac.il) newer_than:1d"
        
        results = service.users().messages().list(userId='me', q=query).execute()
        messages = results.get('messages', [])
        
        if not messages:
            print("No new emails found from Bar Ilan University in the last 24 hours.")
            return []
            
        email_data_list = []
        for msg in messages:
            msg_id = msg['id']
            message = service.users().messages().get(userId='me', id=msg_id, format='full').execute()
            
            payload = message.get('payload', {})
            headers = payload.get('headers', [])
            
            subject = "No Subject"
            sender = "Unknown Sender"
            date = "Unknown Date"
            
            for header in headers:
                if header['name'].lower() == 'subject':
                    subject = header['value']
                elif header['name'].lower() == 'from':
                    sender = header['value']
                elif header['name'].lower() == 'date':
                    date = header['value']
                    
            body = _get_message_body(payload)
            
            email_data_list.append({
                'subject': subject,
                'sender': sender,
                'date': date,
                'body': body
            })
            
        return email_data_list

    except HttpError as error:
        print(f"An error occurred: {error}")
        return []

def get_recent_lemida_emails(creds):
    """
    Fetches Lemida/Moodle related task emails from the past 7 days.
    Returns a list of dictionaries containing email metadata and body.
    """
    try:
        service = build('gmail', 'v1', credentials=creds)
        
        # Query: looking for Moodle/Lemida emails (assignments, forum posts, system updates)
        # Using a 7-day window to catch unfinished tasks
        query = "(from:moodle OR from:lemida OR subject:moodle OR subject:lemida OR subject:\"למידה\") newer_than:7d"
        
        results = service.users().messages().list(userId='me', q=query).execute()
        messages = results.get('messages', [])
        
        if not messages:
            print("No new Lemida emails found in the last 7 days.")
            return []
            
        email_data_list = []
        for msg in messages:
            msg_id = msg['id']
            message = service.users().messages().get(userId='me', id=msg_id, format='full').execute()
            
            payload = message.get('payload', {})
            headers = payload.get('headers', [])
            
            subject = "No Subject"
            sender = "Unknown Sender"
            date = "Unknown Date"
            
            for header in headers:
                if header['name'].lower() == 'subject':
                    subject = header['value']
                elif header['name'].lower() == 'from':
                    sender = header['value']
                elif header['name'].lower() == 'date':
                    date = header['value']
                    
            body = _get_message_body(payload)
            
            email_data_list.append({
                'subject': subject,
                'sender': sender,
                'date': date,
                'body': body
            })
            
        return email_data_list

    except HttpError as error:
        print(f"An error occurred: {error}")
        return []

