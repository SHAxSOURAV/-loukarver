import time
import urllib.parse
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timedelta, timezone
import httpx
from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorClient
from app.core.db import get_client, get_db
from app.core.config import settings

class YouTubeMusicService:
    def __init__(self) -> None:
        self.client = get_client()
        self.db = get_db()
        self.user_links = self.db["user_music_links"]
        self.shared_tracks = self.db["shared_tracks"]
        self.users = self.db["users"]
        self.cache_collection = self.db["youtube_search_cache"]
        self._http_client: Optional[httpx.AsyncClient] = None
        self._search_cache: Dict[str, Tuple[float, List[Dict[str, Any]]]] = {}

    async def init_indexes(self):
        try:
            await self.cache_collection.create_index("clean_query", unique=True)
            await self.cache_collection.create_index("created_at", expireAfterSeconds=86400 * 7)
            await self.shared_tracks.create_index("added_by")
            await self.user_links.create_index([("user_id", 1), ("provider", 1)], unique=True)
        except Exception as e:
            print(f"Index initialization note in youtube: {e}")

    def _get_http_client(self) -> httpx.AsyncClient:
        if self._http_client is None or self._http_client.is_closed:
            self._http_client = httpx.AsyncClient(
                timeout=12.0,
                limits=httpx.Limits(max_keepalive_connections=20, max_connections=50)
            )
        return self._http_client

    def get_auth_url(self) -> str:
        base_url = "https://accounts.google.com/o/oauth2/v2/auth"
        params = {
            "client_id": settings.YOUTUBE_CLIENT_ID,
            "redirect_uri": settings.YOUTUBE_REDIRECT_URI,
            "response_type": "code",
            "scope": "https://www.googleapis.com/auth/youtube",
            "access_type": "offline",
            "prompt": "consent"
        }
        url = f"{base_url}?{urllib.parse.urlencode(params)}"
        return url

    async def exchange_code(self, user_id: str, code: str) -> None:
        url = "https://oauth2.googleapis.com/token"
        data = {
            "client_id": settings.YOUTUBE_CLIENT_ID,
            "client_secret": settings.YOUTUBE_CLIENT_SECRET,
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": settings.YOUTUBE_REDIRECT_URI
        }
        async with httpx.AsyncClient() as client:
            resp = await client.post(url, data=data)
            resp.raise_for_status()
            tokens = resp.json()
            
        expires_in = tokens.get("expires_in", 3600)
        expires_at = datetime.utcnow() + timedelta(seconds=expires_in)
        
        await self.user_links.update_one(
            {"user_id": user_id, "provider": "youtube"},
            {"$set": {
                "access_token": tokens["access_token"],
                "refresh_token": tokens.get("refresh_token"),  # May not be returned if not first prompt
                "expires_at": expires_at
            }},
            upsert=True
        )
        
        await self.ensure_playlist(user_id)

    async def _get_valid_token(self, user_id: str) -> str:
        link = await self.user_links.find_one({"user_id": user_id, "provider": "youtube"})
        if not link:
            raise Exception("User has not linked YouTube account")
            
        if datetime.utcnow() >= link["expires_at"] - timedelta(minutes=5):
            # Refresh token
            if not link.get("refresh_token"):
                raise Exception("Token expired and no refresh token available. Re-authenticate.")
                
            url = "https://oauth2.googleapis.com/token"
            data = {
                "client_id": settings.YOUTUBE_CLIENT_ID,
                "client_secret": settings.YOUTUBE_CLIENT_SECRET,
                "refresh_token": link["refresh_token"],
                "grant_type": "refresh_token"
            }
            async with httpx.AsyncClient() as client:
                resp = await client.post(url, data=data)
                resp.raise_for_status()
                tokens = resp.json()
                
            expires_in = tokens.get("expires_in", 3600)
            expires_at = datetime.utcnow() + timedelta(seconds=expires_in)
            
            await self.user_links.update_one(
                {"_id": link["_id"]},
                {"$set": {
                    "access_token": tokens["access_token"],
                    "expires_at": expires_at
                }}
            )
            return tokens["access_token"]
            
        return link["access_token"]

    async def ensure_playlist(self, user_id: str) -> str:
        link = await self.user_links.find_one({"user_id": user_id, "provider": "youtube"})
        if link and link.get("playlist_id"):
            return link["playlist_id"]
            
        token = await self._get_valid_token(user_id)
        
        # Check if they already have one named "Songs for us."
        url = "https://www.googleapis.com/youtube/v3/playlists"
        params = {
            "part": "snippet",
            "mine": "true",
            "maxResults": 50
        }
        headers = {"Authorization": f"Bearer {token}"}
        
        async with httpx.AsyncClient() as client:
            resp = await client.get(url, params=params, headers=headers)
            if resp.status_code == 200:
                playlists = resp.json().get("items", [])
                for pl in playlists:
                    if pl["snippet"]["title"] == "Songs for us.":
                        pl_id = pl["id"]
                        await self.user_links.update_one(
                            {"_id": link["_id"]},
                            {"$set": {"playlist_id": pl_id}}
                        )
                        return pl_id
                        
            # Create it
            data = {
                "snippet": {
                    "title": "Songs for us.",
                    "description": "Synced across our accounts by Relationship Wellness Platform."
                },
                "status": {
                    "privacyStatus": "private"
                }
            }
            try:
                resp = await client.post(f"{url}?part=snippet,status", json=data, headers=headers)
                resp.raise_for_status()
            except httpx.HTTPStatusError as e:
                error_detail = e.response.text
                raise Exception(f"YouTube API Error: {error_detail}")
            
            pl_id = resp.json()["id"]
            
            await self.user_links.update_one(
                {"_id": link["_id"]},
                {"$set": {"playlist_id": pl_id}}
            )
            return pl_id

    async def search_tracks(self, query: str) -> List[Dict[str, Any]]:
        clean_query = query.strip().lower()
        now_ts = time.time()

        # 1. Level 1: In-memory cache (15 minutes TTL)
        if clean_query in self._search_cache:
            ts, cached_data = self._search_cache[clean_query]
            if now_ts - ts < 900:
                return cached_data

        # 2. Level 2: MongoDB persistent cache (7 days TTL)
        try:
            cached_doc = await self.cache_collection.find_one({"clean_query": clean_query})
            if cached_doc and "results" in cached_doc:
                results = cached_doc["results"]
                self._search_cache[clean_query] = (now_ts, results)
                return results
        except Exception:
            pass

        # 3. Level 3: External YouTube API call
        url = "https://www.googleapis.com/youtube/v3/search"
        params = {
            "part": "snippet",
            "q": query + " music",
            "type": "video",
            "videoCategoryId": "10", # Music
            "maxResults": 10,
            "key": settings.YOUTUBE_API_KEY
        }

        client = self._get_http_client()
        resp = await client.get(url, params=params)
        resp.raise_for_status()
        items = resp.json().get("items", [])

        results = []
        for item in items:
            snippet = item["snippet"]
            results.append({
                "id": item["id"]["videoId"],
                "title": snippet["title"],
                "artist": snippet["channelTitle"],
                "cover_url": snippet["thumbnails"]["high"]["url"],
                "provider": "youtube"
            })

        # Cache in memory and MongoDB
        self._search_cache[clean_query] = (now_ts, results)
        try:
            from datetime import timezone
            await self.cache_collection.update_one(
                {"clean_query": clean_query},
                {"$set": {"clean_query": clean_query, "results": results, "created_at": datetime.now(timezone.utc)}},
                upsert=True
            )
        except Exception:
            pass
        return results

    async def add_track(self, user_id: str, track_id: str, title: str, artist: str, cover_url: str) -> None:
        # Save to shared_tracks
        new_track = {
            "youtube_video_id": track_id,
            "title": title,
            "artist": artist,
            "cover_url": cover_url,
            "added_by": user_id,
            "provider": "youtube",
            "created_at": datetime.utcnow()
        }
        await self.shared_tracks.insert_one(new_track)
        
        # Add to user's playlist
        await self._add_to_youtube_playlist(user_id, track_id)
        
        # Add to partner's playlist if linked
        user = await self.users.find_one({"_id": ObjectId(user_id)})
        if user and user.get("partner"):
            partner_id = user["partner"]["user_id"]
            user_name = user.get("name", "Your partner")
            try:
                await self._add_to_youtube_playlist(partner_id, track_id)
            except Exception:
                pass # Ignore if partner hasn't linked youtube

            # Broadcast WebSocket event
            try:
                from app.core.websocket import ws_manager
                await ws_manager.broadcast_to_user(partner_id, {"type": "PLAYLIST_UPDATED", "track": new_track})
            except Exception:
                pass

            # Send Notification to Partner (Bell Icon + Push)
            try:
                from app.services.notification import notification_service
                from app.schemas.notification import NotificationCreate, NotificationType
                await notification_service.schedule_notification(
                    sender_id=user_id,
                    payload=NotificationCreate(
                        recipient_id=partner_id,
                        title=f"🎵 {user_name} Added a Song!",
                        message=f"{user_name} added \"{title}\" by {artist} to your shared playlist.",
                        type=NotificationType.PLAYLIST_UPDATE,
                        scheduled_for=datetime.now(timezone.utc),
                        timezone="UTC",
                        metadata={"screen": "Music", "track_id": track_id, "title": title, "artist": artist}
                    )
                )
            except Exception as notif_err:
                print(f"Failed to notify partner on add_track: {notif_err}")

    async def _add_to_youtube_playlist(self, user_id: str, video_id: str) -> None:
        token = await self._get_valid_token(user_id)
        playlist_id = await self.ensure_playlist(user_id)
        
        url = "https://www.googleapis.com/youtube/v3/playlistItems?part=snippet"
        headers = {"Authorization": f"Bearer {token}"}
        data = {
            "snippet": {
                "playlistId": playlist_id,
                "resourceId": {
                    "kind": "youtube#video",
                    "videoId": video_id
                }
            }
        }
        
        async with httpx.AsyncClient() as client:
            resp = await client.post(url, json=data, headers=headers)
            resp.raise_for_status()

    async def get_shared_playlist(self, user_id: str) -> List[Dict[str, Any]]:
        user = await self.users.find_one({"_id": ObjectId(user_id)})
        partner_id = None
        partner_name = "Partner"
        user_name = user.get("name", "Me") if user else "Me"
        
        if user and user.get("partner"):
            partner_id = user["partner"]["user_id"]
            partner_name = user["partner"].get("name", "Partner")
            
        user_ids = [user_id]
        if partner_id:
            user_ids.append(partner_id)
            
        cursor = self.shared_tracks.find({"added_by": {"$in": user_ids}}).sort("created_at", -1)
        docs = await cursor.to_list(length=None)
        
        results = []
        for doc in docs:
            is_partner = doc["added_by"] != user_id
            author = partner_name if is_partner else user_name
            results.append({
                "id": doc.get("youtube_video_id", str(doc["_id"])),
                "title": doc["title"],
                "artist": doc["artist"],
                "cover_url": doc.get("cover_url"),
                "added_by": doc["added_by"],
                "added_by_name": author,
                "is_partner": is_partner,
                "provider": doc.get("provider", "youtube")
            })
            
        return results

youtube_service = YouTubeMusicService()
