import os
import json
import time
import logging
import urllib.parse
from io import BytesIO
import requests
from PIL import Image

# the "latest following" needs X's private graphql Following endpoint, which is
# gated to a logged-in web session (auth_token + ct0 cookies) - oauth1 app keys
# cannot reach it. so we use the web bearer + cookie scheme (see emusks docs).
# without cookies we fall back to a config username with a public avatar proxy.

WEB_BEARER = ("AAAAAAAAAAAAAAAAAAAAANRILgAAAAAAnNwIzUejRCOuH5E6I8xnZz4puTs"
              "%3D1Zv7ttfk8LF81IUq16cHjhLTvJu4FA33AGWWjCpTnA")
# x rotates this query id; override via X_FOLLOWING_QID in .env when it 404s
# (find the current one at x.com main.js -> operationName:"Following").
FOLLOWING_QID = os.getenv("X_FOLLOWING_QID", "PEIBUtChvR2i_NZCxbK3fA")
GQL_BASE = "https://x.com/i/api/graphql"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"

# required or the endpoint 400s; verbatim from the query registry
FEATURES = {
    "rweb_video_screen_enabled": True, "profile_label_improvements_pcf_label_in_post_enabled": True,
    "responsive_web_profile_redirect_enabled": True, "rweb_tipjar_consumption_enabled": True,
    "verified_phone_label_enabled": True, "creator_subscriptions_tweet_preview_api_enabled": True,
    "responsive_web_graphql_timeline_navigation_enabled": True,
    "responsive_web_graphql_skip_user_profile_image_extensions_enabled": True,
    "premium_content_api_read_enabled": True, "communities_web_enable_tweet_community_results_fetch": True,
    "c9s_tweet_anatomy_moderator_badge_enabled": True,
    "responsive_web_grok_analyze_button_fetch_trends_enabled": True,
    "responsive_web_grok_analyze_post_followups_enabled": True, "responsive_web_jetfuel_frame": True,
    "responsive_web_grok_share_attachment_enabled": True, "responsive_web_grok_annotations_enabled": True,
    "articles_preview_enabled": True, "responsive_web_edit_tweet_api_enabled": True,
    "graphql_is_translatable_rweb_tweet_is_translatable_enabled": True,
    "view_counts_everywhere_api_enabled": True, "longform_notetweets_consumption_enabled": True,
    "responsive_web_twitter_article_tweet_consumption_enabled": True, "tweet_awards_web_tipping_enabled": True,
    "responsive_web_grok_show_grok_translated_post": True,
    "responsive_web_grok_analysis_button_from_backend": True, "post_ctas_fetch_enabled": True,
    "freedom_of_speech_not_reach_fetch_enabled": True, "standardized_nudges_misinfo": True,
    "tweet_with_visibility_results_prefer_gql_limited_actions_policy_enabled": True,
    "longform_notetweets_rich_text_read_enabled": True, "longform_notetweets_inline_media_enabled": True,
    "responsive_web_grok_image_annotation_enabled": True,
    "responsive_web_grok_imagine_annotation_enabled": True,
    "responsive_web_grok_community_note_auto_translation_is_enabled": True,
    "responsive_web_enhance_cards_enabled": True,
}

#*//////////////////////////////////////////////////////////////////////*#

def _walk_users(node):
    # recursively find every user_results.result under the timeline instructions
    found = []
    if isinstance(node, dict):
        if "user_results" in node and isinstance(node["user_results"], dict):
            res = node["user_results"].get("result")
            if isinstance(res, dict):
                found.append(res)
        for v in node.values():
            found += _walk_users(v)
    elif isinstance(node, list):
        for v in node:
            found += _walk_users(v)
    return found

def _user_fields(res):
    core = res.get("core", {}) or {}
    legacy = res.get("legacy", {}) or {}
    avatar = res.get("avatar", {}) or {}
    username = core.get("screen_name") or legacy.get("screen_name")
    name = core.get("name") or legacy.get("name") or username
    url = avatar.get("image_url") or legacy.get("profile_image_url_https")
    if url:
        url = url.replace("_normal.", "_400x400.") # bigger than the 48px _normal
    return username, name, url

# "all" is the real followers list. x gates it behind a valid
# x-client-transaction-id (the others aren't gated and work with a dummy one).
# override any query id via env when x rotates it (see x.com main.js).
FOLLOWER_SOURCES = {
    "all":      {"op": "Followers", "qid": os.getenv("X_FOLLOWERS_QID", "18SNsfvwgu2CYIweeUVHAw"),
                 "txid": True, "vars": {"withGrokTranslatedBio": True}},
    "verified": {"op": "BlueVerifiedFollowers", "qid": os.getenv("X_VERIFIED_FOLLOWERS_QID", "94iKIFXsW369GcGrPaEBcA"),
                 "txid": False, "vars": {}},
    "known":    {"op": "FollowersYouKnow", "qid": os.getenv("X_FOLLOWERS_YOU_KNOW_QID", "_eZH-acfZrss2leLwhIT6A"),
                 "txid": False, "vars": {}},
}

# generating a transaction id parses two fetched files; cache that context and
# reuse it (the derived txid itself is cheap and time-stamped per call)
_ct = {"obj": None, "ts": 0.0}
_CT_TTL = 1800

def _transaction_id(method, path, auth_token, ct0):
    now = time.time()
    if _ct["obj"] is None or now - _ct["ts"] > _CT_TTL:
        import bs4
        from x_client_transaction import ClientTransaction
        from x_client_transaction.utils import get_ondemand_file_url
        s = requests.Session()
        s.headers.update({"User-Agent": UA, "cookie": f"auth_token={auth_token}; ct0={ct0}"})
        home = bs4.BeautifulSoup(s.get("https://x.com", timeout=15).content, "html.parser")
        ondemand = bs4.BeautifulSoup(s.get(get_ondemand_file_url(home), timeout=15).content, "html.parser")
        _ct["obj"] = ClientTransaction(home, ondemand)
        _ct["ts"] = now
    return _ct["obj"].generate_transaction_id(method=method, path=path)

def _fetch_users(user_id, auth_token, ct0, qid, op, count, need_txid=False, extra_vars=None):
    # returns [(username, name, avatar_url), ...] newest-first for a timeline op
    if not (user_id and auth_token and ct0):
        return []
    variables = {"userId": str(user_id), "count": max(count, 20), "includePromotedContent": False}
    if extra_vars:
        variables.update(extra_vars)
    params = {
        "variables": json.dumps(variables, separators=(",", ":")),
        "features": json.dumps(FEATURES, separators=(",", ":")),
    }
    path = f"/i/api/graphql/{qid}/{op}"
    txid = _transaction_id("GET", path, auth_token, ct0) if need_txid else "0" * 94
    headers = {
        "authorization": f"Bearer {WEB_BEARER}",
        "x-csrf-token": ct0,
        "x-twitter-active-user": "yes",
        "x-twitter-auth-type": "OAuth2Session",
        "x-twitter-client-language": "en",
        "x-client-transaction-id": txid,
        "user-agent": UA,
        "referer": "https://x.com/",
        "cookie": f"auth_token={auth_token}; ct0={ct0}",
        "content-type": "application/json",
    }
    r = requests.get(f"https://x.com{path}?{urllib.parse.urlencode(params)}", headers=headers, timeout=15)
    r.raise_for_status()
    out = []
    for res in _walk_users(r.json()):
        username, name, avatar = _user_fields(res)
        if username:
            out.append((username, name, avatar))
    return out

def latest_followers(user_id, auth_token, ct0, count=3, source="all"):
    src = FOLLOWER_SOURCES.get(source, FOLLOWER_SOURCES["all"])
    try:
        users = _fetch_users(user_id, auth_token, ct0, src["qid"], src["op"], count, src["txid"], src["vars"])
        if users:
            return users[:count]
    except Exception as e:
        if source == "all": # txid path is the fragile one; degrade to verified
            logging.warning(f"followers 'all' failed ({e}); falling back to verified")
            v = FOLLOWER_SOURCES["verified"]
            return _fetch_users(user_id, auth_token, ct0, v["qid"], v["op"], count)[:count]
        raise
    return []

#*//////////////////////////////////////////////////////////////////////*#

def unavatar_url(username):
    return f"https://unavatar.io/x/{username.lstrip('@')}"

def download_avatar(url):
    try:
        r = requests.get(url, timeout=10)
        r.raise_for_status()
        return Image.open(BytesIO(r.content)).convert("RGBA")
    except Exception:
        return None
