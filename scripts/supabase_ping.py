import json
import urllib.parse
import urllib.request

from backend.settings import get_supabase_config


def main() -> None:
    cfg = get_supabase_config()
    query = urllib.parse.urlencode({"select": "id", "limit": 1})
    url = f"{cfg['url'].rstrip('/')}/rest/v1/documents?{query}"
    req = urllib.request.Request(
        url,
        headers={
            "apikey": cfg["anon_key"],
            "Authorization": f"Bearer {cfg['anon_key']}",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            payload = resp.read().decode("utf-8")
            print("OK", resp.status, payload)
    except Exception as exc:
        print("ERROR", str(exc))


if __name__ == "__main__":
    main()
