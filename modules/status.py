import html
import requests

def get_status_summary(user):
    # status.cafe status, returns (content, "[time ago] (from status.cafe/<user>)")
    # content may contain <a href> links; unescaped/rendered by the drawer
    url = f"https://status.cafe/users/{user}/status.json"
    r = requests.get(url, timeout=10)
    r.raise_for_status()
    data = r.json()
    content = data.get("content", "N/A")
    content = html.unescape(content) # &amp; &#39; etc -> real chars
    content = content.replace("\r\n", "\n").replace("\r", "\n") # drop stray CRs
    time_ago = data.get("timeAgo", "")
    small = f"{time_ago} (from status.cafe/{user})"
    return content, small
