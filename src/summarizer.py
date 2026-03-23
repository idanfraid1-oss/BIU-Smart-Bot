import os
from google import genai
from google.genai import types

def summarize_emails(email_list):
    """
    Takes a list of email dictionaries and returns a summarized text from Gemini.
    """
    if not email_list:
        return "No emails to summarize."
        
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key or api_key == "your_api_key_here":
        return "Error: GEMINI_API_KEY is not set or valid in .env file."
        
    try:
        client = genai.Client(api_key=api_key)
        
        prompt = "You are a helpful assistant. Please summarize the following emails I received from my university (Bar Ilan University) in the last 24 hours. Provide a clear, organized summary highlighting the most important announcements, tasks, or updates.\n\n"
        prompt += "**IMPORTANT**: The output MUST be written entirely in HEBREW.\n\n"
        
        for i, email in enumerate(email_list, 1):
            prompt += f"--- דוא\"ל {i} ---\n"
            prompt += f"מאת: {email['sender']}\n"
            prompt += f"נושא: {email['subject']}\n"
            prompt += f"תאריך: {email['date']}\n"
            prompt += f"תוכן: {email['body'][:1000]}...\n\n" # Truncating long emails to avoid token limits
            
        prompt += "Please provide a concise and structured summary for the above."
        
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=prompt,
        )
        
        return response.text
        
    except Exception as e:
        return f"An error occurred during summarization: {e}"

def summarize_lemida_tasks(email_list):
    """
    Takes a list of Lemida-related email dictionaries and returns a summarized tasks list from Gemini.
    """
    if not email_list:
        return "לא נמצאו משימות או עדכונים חדשים בלמידה ב-7 הימים האחרונים."
        
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key or api_key == "your_api_key_here":
        return "Error: GEMINI_API_KEY is not set or valid in .env file."
        
    try:
        client = genai.Client(api_key=api_key)
        
        prompt = "You are a helpful assistant for a Bar Ilan University student. Please scan the following Lemida (Moodle) emails from the past week. Extract and summarize ANY assignments, new materials, upcoming deadlines, or important course forum announcements.\n\n"
        prompt += "**IMPORTANT FORMATTING**: The output MUST be written entirely in HEBREW. Use bullet points for clear readability. Group by course if possible. If an email is just a general discussion or irrelevant, briefly mention it or skip it, focus on TASKS and UNFINISHED deadlines.\n\n"
        
        for i, email in enumerate(email_list, 1):
            prompt += f"--- דוא\"ל {i} ---\n"
            prompt += f"מאת: {email['sender']}\n"
            prompt += f"נושא: {email['subject']}\n"
            prompt += f"תאריך: {email['date']}\n"
            prompt += f"תוכן: {email['body'][:1000]}...\n\n"
            
        prompt += "Please provide a concise and structured tasks summary for the above."
        
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=prompt,
        )
        
        return response.text
        
    except Exception as e:
        return f"An error occurred during Lemida summarization: {e}"

