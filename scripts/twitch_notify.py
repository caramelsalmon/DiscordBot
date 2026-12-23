#!/usr/bin/env python3
"""Check Twitch live status and send a Discord Embed notification.

All Discord credentials and target IDs are read from environment variables.
This script uses only the Python 3 standard library.
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

TWITCH_GQL_URL = "https://gql.twitch.tv/gql"
# Public Twitch web Client-ID; no expiring OAuth token is required.
TWITCH_GQL_CLIENT_ID = "kimne78kx3ncx6brgo4mv6wki5h1ko"
DEFAULT_EMBED_TITLE = "📢 鮭哥開台拉！"
EMBED_COLOR = 6570404
DEFAULT_COOLDOWN_HOURS = 3.0
TRUE_VALUES = {"1", "true", "yes", "on"}

REPO_ROOT = Path(__file__).resolve().parent.parent
STATE_PATH = REPO_ROOT / "state" / "twitch_state.json"


def env_flag(name, default=False):
    raw = os.environ.get(name)
    if raw is None or str(raw).strip() == "":
        return default
    return str(raw).strip().lower() in TRUE_VALUES


def env_text(name):
    return os.environ.get(name, "").strip()


def resolve_login(cli_login):
    login = (cli_login or "").strip() or env_text("TWITCH_LOGIN")
    if not login:
        raise RuntimeError("TWITCH_LOGIN is not set (use env TWITCH_LOGIN or --login)")
    return login


def resolve_cooldown_hours(cli_value):
    if cli_value is not None:
        return float(cli_value)
    raw = env_text("COOLDOWN_HOURS")
    if raw:
        return float(raw)
    return DEFAULT_COOLDOWN_HOURS


def twitch_url(login):
    return f"https://www.twitch.tv/{login}"


def fetch_stream_info(login):
    """Query Twitch public GraphQL API for live stream info."""
    query = (
        "query ($login: String!) { "
        "user(login: $login) { "
        "id login displayName "
        "stream { id title type createdAt viewersCount game { name } "
        "previewImageURL(width: 1280, height: 720) } "
        "} }"
    )
    payload = json.dumps({"query": query, "variables": {"login": login}}).encode("utf-8")
    req = urllib.request.Request(
        TWITCH_GQL_URL,
        data=payload,
        headers={
            "Client-ID": TWITCH_GQL_CLIENT_ID,
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    user = (data.get("data") or {}).get("user")
    if not user:
        return None
    stream = user.get("stream")
    if not stream or stream.get("type") != "live":
        return None

    thumb = stream.get("previewImageURL") or ""
    if thumb:
        sep = "&" if "?" in thumb else "?"
        thumb = f"{thumb}{sep}t={int(time.time())}"

    return {
        "stream_id": stream.get("id"),
        "title": stream.get("title") or "",
        "thumbnail_url": thumb,
    }


def load_state():
    if STATE_PATH.exists():
        try:
            data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            return {}
    return {}


def save_state(state):
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def parse_iso_utc(value):
    if not value or not isinstance(value, str):
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def should_skip(state, stream_id, cooldown_hours, now):
    last_stream_id = state.get("last_stream_id")
    if last_stream_id and stream_id and last_stream_id == stream_id:
        return "SKIP_ALREADY_NOTIFIED"

    last_notified_at = parse_iso_utc(state.get("last_notified_at"))
    if last_notified_at is not None:
        elapsed_hours = (now - last_notified_at).total_seconds() / 3600.0
        if elapsed_hours < cooldown_hours:
            return "SKIP_COOLDOWN"
    return None


def role_ping_enabled():
    return env_flag("ENABLE_ROLE_PING", default=False) and bool(env_text("DISCORD_ROLE_ID"))


def build_discord_payload(stream_info, login):
    title = env_text("EMBED_TITLE") or DEFAULT_EMBED_TITLE
    embed = {
        "title": title,
        "url": twitch_url(login),
        "description": stream_info["title"],
        "color": EMBED_COLOR,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    if stream_info.get("thumbnail_url"):
        embed["image"] = {"url": stream_info["thumbnail_url"]}

    body = {"embeds": [embed]}
    if role_ping_enabled():
        role_id = env_text("DISCORD_ROLE_ID")
        body["content"] = f"<@&{role_id}>"
        body["allowed_mentions"] = {"roles": [role_id]}
    else:
        body["content"] = ""
        body["allowed_mentions"] = {"parse": []}
    return body


def require_discord_send_config():
    token = env_text("DISCORD_BOT_TOKEN")
    if token.lower().startswith("bot "):
        token = token[4:].strip()
    channel_id = env_text("DISCORD_CHANNEL_ID")
    missing = []
    if not token:
        missing.append("DISCORD_BOT_TOKEN")
    if not channel_id:
        missing.append("DISCORD_CHANNEL_ID")
    if missing:
        raise RuntimeError("Missing required environment: " + ", ".join(missing))
    return token, channel_id


def send_discord_message(token, channel_id, body):
    req = urllib.request.Request(
        f"https://discord.com/api/v10/channels/{channel_id}/messages",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bot {token}",
            "Content-Type": "application/json",
            "User-Agent": "DiscordBot (https://discord.com, 1.0)",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Check Twitch live status and notify Discord."
    )
    parser.add_argument(
        "--login",
        default="",
        help="Twitch login name (defaults to env TWITCH_LOGIN)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Check Twitch and print whether a notification would be sent",
    )
    parser.add_argument(
        "--cooldown-hours",
        type=float,
        default=None,
        help="Hours to wait after the last notification (default: COOLDOWN_HOURS or 3)",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    login = resolve_login(args.login)
    cooldown_hours = resolve_cooldown_hours(args.cooldown_hours)

    info = fetch_stream_info(login)
    if not info:
        print("OFFLINE")
        return 0

    print("LIVE")
    now = datetime.now(timezone.utc)
    state = load_state()
    skip_reason = should_skip(state, info.get("stream_id"), cooldown_hours, now)
    if skip_reason:
        print(skip_reason)
        return 0

    payload = build_discord_payload(info, login)
    ping = role_ping_enabled()

    if args.dry_run:
        print("DRY_RUN_WOULD_SEND")
        print(f"title={payload['embeds'][0]['title']}")
        print(f"role_ping={'yes' if ping else 'no'}")
        return 0

    token, channel_id = require_discord_send_config()
    send_discord_message(token, channel_id, payload)
    save_state(
        {
            "last_stream_id": info.get("stream_id"),
            "last_notified_at": now.isoformat(),
        }
    )
    print("NOTIFIED")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except urllib.error.HTTPError as e:
        print(f"HTTP_ERROR {e.code}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"ERROR {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(1)
