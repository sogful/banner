import html
import requests

def get_status_summary(user):
    url = f"https://status.cafe/users/{user}/status.json"
    r = requests.get(url, timeout=10)
    r.raise_for_status()
    data = r.json()
    content = data.get("content", "N/A")
    content = html.unescape(content)
    content = content.replace("\r\n", "\n").replace("\r", "\n")
    time_ago = data.get("timeAgo", "")
    small = f"{time_ago} (from status.cafe/{user})"
    return content, small
