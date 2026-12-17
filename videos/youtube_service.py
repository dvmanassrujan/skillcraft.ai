import re
import urllib.parse
import urllib.request
import json
import logging
from django.conf import settings

logger = logging.getLogger(__name__)

# Regex pattern matching standard 11-character YouTube video IDs
YOUTUBE_ID_PATTERN = re.compile(
    r'(?:https?:\/\/)?'
    r'(?:www\.|m\.)?'
    r'(?:youtube\.com\/(?:watch\?v=|embed\/|v\/|shorts\/)|youtu\.be\/)'
    r'([a-zA-Z0-9_-]{11})'
)


def extract_youtube_id(url_or_id: str) -> str:
    """
    Extracts the 11-character YouTube video ID from a URL, embed link, or raw ID.
    Examples:
      - https://www.youtube.com/watch?v=dQw4w9WgXcQ -> dQw4w9WgXcQ
      - https://youtu.be/dQw4w9WgXcQ -> dQw4w9WgXcQ
      - https://www.youtube.com/shorts/dQw4w9WgXcQ -> dQw4w9WgXcQ
      - dQw4w9WgXcQ -> dQw4w9WgXcQ
    """
    if not url_or_id:
        return ""

    clean_str = url_or_id.strip()

    # If raw 11-char alphanumeric ID
    if len(clean_str) == 11 and re.match(r'^[a-zA-Z0-9_-]{11}$', clean_str):
        return clean_str

    match = YOUTUBE_ID_PATTERN.search(clean_str)
    if match:
        return match.group(1)

    # Fallback parsing via urllib
    try:
        parsed = urllib.parse.urlparse(clean_str)
        if 'youtube.com' in parsed.netloc:
            qs = urllib.parse.parse_qs(parsed.query)
            if 'v' in qs and len(qs['v'][0]) == 11:
                return qs['v'][0]
        elif 'youtu.be' in parsed.netloc:
            path_id = parsed.path.strip('/')
            if len(path_id) == 11:
                return path_id
    except Exception:
        pass

    return ""


def parse_iso8601_duration(duration_str: str) -> int:
    """
    Converts ISO 8601 duration format (e.g. PT1H2M10S, PT15M33S, PT45S) into total seconds.
    """
    if not duration_str or not duration_str.startswith('PT'):
        return 0

    hours = 0
    minutes = 0
    seconds = 0

    h_match = re.search(r'(\d+)H', duration_str)
    m_match = re.search(r'(\d+)M', duration_str)
    s_match = re.search(r'(\d+)S', duration_str)

    if h_match:
        hours = int(h_match.group(1))
    if m_match:
        minutes = int(m_match.group(1))
    if s_match:
        seconds = int(s_match.group(1))

    return (hours * 3600) + (minutes * 60) + seconds


def fetch_youtube_video_details(video_id_or_url: str, api_key: str = None) -> dict:
    """
    Queries Google YouTube Data API v3 using the configured API key to retrieve:
      - title
      - description
      - duration_seconds
      - thumbnail_url
      - channel_title
      - embed_url
    """
    video_id = extract_youtube_id(video_id_or_url)
    if not video_id:
        return {
            'status': 'error',
            'message': 'Invalid YouTube URL or Video ID format.',
            'video_id': None,
        }

    key = api_key or getattr(settings, 'YOUTUBE_API_KEY', '')

    embed_url = f"https://www.youtube.com/embed/{video_id}?enablejsapi=1&rel=0&modestbranding=1"
    fallback_thumbnail = f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"

    # Default fallback data
    result = {
        'status': 'success',
        'video_id': video_id,
        'title': f'YouTube Masterclass ({video_id})',
        'description': '',
        'duration_seconds': 1800,  # 30 min default
        'thumbnail_url': fallback_thumbnail,
        'channel_title': 'SkillCraft.AI Academy',
        'embed_url': embed_url,
        'api_key': key,
    }

    if not key:
        return result

    endpoint = f"https://www.googleapis.com/youtube/v3/videos?part=snippet,contentDetails&id={video_id}&key={key}"

    try:
        req = urllib.request.Request(
            endpoint,
            headers={'User-Agent': 'SkillCraft-AI-LMS/1.0'}
        )
        with urllib.request.urlopen(req, timeout=5) as response:
            if response.status == 200:
                data = json.loads(response.read().decode('utf-8'))
                items = data.get('items', [])
                if items:
                    item = items[0]
                    snippet = item.get('snippet', {})
                    content_details = item.get('contentDetails', {})

                    title = snippet.get('title', result['title'])
                    description = snippet.get('description', '')
                    channel_title = snippet.get('channelTitle', result['channel_title'])

                    # Pick best available thumbnail
                    thumbnails = snippet.get('thumbnails', {})
                    thumbnail_url = (
                        thumbnails.get('maxres', {}).get('url') or
                        thumbnails.get('standard', {}).get('url') or
                        thumbnails.get('high', {}).get('url') or
                        thumbnails.get('medium', {}).get('url') or
                        thumbnails.get('default', {}).get('url') or
                        fallback_thumbnail
                    )

                    duration_raw = content_details.get('duration', 'PT30M')
                    duration_sec = parse_iso8601_duration(duration_raw)

                    result.update({
                        'title': title,
                        'description': description,
                        'duration_seconds': duration_sec if duration_sec > 0 else 1800,
                        'thumbnail_url': thumbnail_url,
                        'channel_title': channel_title,
                    })
    except Exception as e:
        logger.warning("YouTube API fetch error for %s: %s", video_id, e)
        # Use fallback result gracefully

    return result
