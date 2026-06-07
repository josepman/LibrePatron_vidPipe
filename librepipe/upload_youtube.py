#!/usr/bin/env python3
"""Upload videos listed in metadata.csv to YouTube, then upload matching SRT captions.

Optional future workflow:
1) Upload the full/original podcast first.
2) Use its returned YouTube URL inside every clip description.
"""
from __future__ import annotations
import argparse, csv, os, sys, time
from pathlib import Path
from typing import Optional
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload

SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.force-ssl"]
PLACEHOLDER_URL = "__ORIGINAL_VIDEO_URL__"

def get_service(client_secret: str, token_path: str):
    creds=None
    if os.path.exists(token_path):
        creds=Credentials.from_authorized_user_file(token_path, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow=InstalledAppFlow.from_client_secrets_file(client_secret, SCOPES)
            creds=flow.run_local_server(port=0)
        Path(token_path).write_text(creds.to_json(), encoding='utf-8')
    return build('youtube','v3',credentials=creds)

def read_text_file(path: str) -> str:
    return Path(path).read_text(encoding='utf-8') if path else ''

def upload_single_video(youtube, *, video_file: str, title: str, description: str, tags: list[str],
                        category_id: str = '22', language: str = 'es', privacy_status: str = 'private',
                        publish_at: str = '', dry_run: bool = False) -> Optional[str]:
    status={'privacyStatus': privacy_status, 'selfDeclaredMadeForKids': False}
    if publish_at:
        status['publishAt']=publish_at
        status['privacyStatus']='private'
    body={
        'snippet': {
            'title': title,
            'description': description,
            'tags': tags,
            'categoryId': category_id,
            'defaultLanguage': language,
            'defaultAudioLanguage': language,
        },
        'status': status,
    }
    print(f"Uploading: {title} -> {video_file}")
    if dry_run:
        return 'DRY_RUN_VIDEO_ID'
    media=MediaFileUpload(video_file, chunksize=-1, resumable=True, mimetype='video/*')
    request=youtube.videos().insert(part='snippet,status', body=body, media_body=media)
    response=None
    while response is None:
        status_obj, response = request.next_chunk()
        if status_obj:
            print(f"  progress: {int(status_obj.progress()*100)}%")
    vid=response['id']
    print(f"  video_id: {vid}")
    return vid

def upload_original_if_requested(youtube, args, rows: list[dict]) -> str:
    """Return the original podcast URL, either provided or obtained by uploading it."""
    if args.original_url:
        return args.original_url
    if not args.original_video:
        return ''
    first = rows[0] if rows else {}
    tags=[t.strip() for t in (args.original_tags or first.get('tags','')).split(',') if t.strip()]
    desc=read_text_file(args.original_description_file)
    vid=upload_single_video(
        youtube,
        video_file=args.original_video,
        title=args.original_title,
        description=desc,
        tags=tags,
        category_id=args.original_category_id or first.get('category_id','22'),
        language=args.original_language or first.get('language','es'),
        privacy_status=args.original_privacy_status,
        publish_at=args.original_publish_at,
        dry_run=args.dry_run,
    )
    return f"https://youtu.be/{vid}"

def description_for_row(row: dict, original_video_url: str) -> str:
    desc=read_text_file(row.get('description_file',''))
    url = original_video_url or row.get('original_video_url','')
    if url:
        desc = desc.replace(PLACEHOLDER_URL, url).replace('{original_video_url}', url)
    return desc

def upload_video(youtube, row: dict, original_video_url: str = '', dry_run=False) -> Optional[str]:
    video_file=row['video_file']
    desc=description_for_row(row, original_video_url)
    tags=[t.strip() for t in row.get('tags','').split(',') if t.strip()]
    return upload_single_video(
        youtube,
        video_file=video_file,
        title=row['title'],
        description=desc,
        tags=tags,
        category_id=row.get('category_id','22'),
        language=row.get('language','es'),
        privacy_status=row.get('privacy_status','private'),
        publish_at=row.get('publish_at',''),
        dry_run=dry_run,
    )

def upload_caption(youtube, video_id: str, srt_file: str, language='es', dry_run=False):
    if not srt_file or not Path(srt_file).exists():
        print("  no subtitles found, skipping captions")
        return
    print(f"  uploading captions: {srt_file}")
    if dry_run: return
    body={'snippet': {'videoId': video_id, 'language': language, 'name': f'{language} subtitles', 'isDraft': False}}
    media=MediaFileUpload(srt_file, mimetype='application/octet-stream', resumable=False)
    youtube.captions().insert(part='snippet', body=body, media_body=media).execute()

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--metadata', required=True)
    ap.add_argument('--client-secret', default='client_secret.json')
    ap.add_argument('--token', default='token.json')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--start-at', type=int, default=0)

    # Optional: upload the full/original podcast first and inject its URL into clip descriptions.
    ap.add_argument('--original-url', default='', help='Existing YouTube URL of the full podcast. If set, no original upload is done.')
    ap.add_argument('--original-video', default='', help='Path to the full podcast video to upload before the clips.')
    ap.add_argument('--original-title', default='Podcast completo', help='Title for the full podcast upload.')
    ap.add_argument('--original-description-file', default='', help='Text file with the full podcast description.')
    ap.add_argument('--original-privacy-status', default='private', choices=['private','unlisted','public'])
    ap.add_argument('--original-publish-at', default='', help='Optional ISO datetime for scheduling the full podcast.')
    ap.add_argument('--original-tags', default='', help='Comma-separated tags for the full podcast. Defaults to clip tags if empty.')
    ap.add_argument('--original-category-id', default='')
    ap.add_argument('--original-language', default='')

    args=ap.parse_args()
    youtube=None if args.dry_run else get_service(args.client_secret, args.token)
    with open(args.metadata, newline='', encoding='utf-8') as f:
        rows=list(csv.DictReader(f))

    original_video_url = upload_original_if_requested(youtube, args, rows)
    if original_video_url:
        print(f"Original podcast URL used for clips: {original_video_url}")

    for row in rows:
        if int(row.get('index',0)) < args.start_at:
            continue
        try:
            vid=upload_video(youtube, row, original_video_url, args.dry_run)
            upload_caption(youtube, vid, row.get('subtitle_file',''), row.get('language','es'), args.dry_run)
        except HttpError as e:
            print(f"YouTube API error for {row.get('title')}: {e}", file=sys.stderr)
            raise
        time.sleep(1)

if __name__=='__main__': main()
