import time
import schedule
import os
import sys
from datetime import datetime
from dotenv import load_dotenv

# Ensure src/ is on the path for imports
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_ENV_PATH = os.path.join(_PROJECT_ROOT, "config", ".env")

from auth import get_credentials
from gmail_client import get_recent_bar_ilan_emails
from summarizer import summarize_emails

def job():
    print("--- Starting Bar Ilan Gmail Bot Job ---")
    
    # 1. Load environment variables
    load_dotenv(_ENV_PATH)
    
    # 2. Get Gmail Credentials
    try:
        print("Authenticating with Gmail...")
        creds = get_credentials()
    except Exception as e:
        print(f"Authentication failed: {e}")
        return
        
    # 3. Fetch Recent Emails
    try:
        print("Fetching recent Bar Ilan emails...")
        emails = get_recent_bar_ilan_emails(creds)
    except Exception as e:
        print(f"Failed to fetch emails: {e}")
        return
        
    if not emails:
        print("No new emails to summarize.")
        print("--- Job Finished ---\n")
        return
        
    print(f"Found {len(emails)} emails. Summarizing...")
    
    # 4. Summarize and Save
    try:
        summary = summarize_emails(emails)
        
        output_dir = r"C:\Users\rayan\OneDrive\Desktop\BIU mails"
        os.makedirs(output_dir, exist_ok=True)
        
        today_str = datetime.now().strftime("%Y-%m-%d")
        file_path = os.path.join(output_dir, f"{today_str}.txt")
        
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(summary)
            
        print("\n================ DAILY SUMMARY ================\n")
        print(f"Summary saved to: {file_path}")
        print("\n===============================================\n")
    except Exception as e:
        print(f"Failed to summarize emails: {e}")
        
    print("--- Job Finished ---\n")

def main():
    print("Bar Ilan Gmail Bot Initialized.")
    
    # Run the job immediately once on startup to verify 
    job()
    
    # Schedule to run every 24 hours
    print("Scheduling job to run every 24 hours...")
    schedule.every(24).hours.do(job)
    
    # Keep the script running
    while True:
        schedule.run_pending()
        time.sleep(60) # Check every minute

if __name__ == '__main__':
    main()
