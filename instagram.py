"""Instagram Reels joylash (Meta Graph API) va butun reel pipeline'i."""
import asyncio

import httpx

import brain
import reel_maker
import store
from config import settings

GRAPH = "https://graph.facebook.com/v21.0"


async def publish_reel_from_url(video_url: str, caption: str) -> str:
    async with httpx.AsyncClient(timeout=60) as http:
        # 1) konteyner yaratish
        r = await http.post(
            f"{GRAPH}/{settings.ig_user_id}/media",
            data={
                "media_type": "REELS",
                "video_url": video_url,
                "caption": caption,
                "access_token": settings.ig_token,
            },
        )
        r.raise_for_status()
        container = r.json()["id"]

        # 2) Instagram videoni qayta ishlashini kutish
        for _ in range(40):
            s = await http.get(
                f"{GRAPH}/{container}",
                params={"fields": "status_code", "access_token": settings.ig_token},
            )
            s.raise_for_status()
            status = s.json().get("status_code")
            if status == "FINISHED":
                break
            if status == "ERROR":
                raise RuntimeError(f"Instagram videoni qabul qilmadi: {s.json()}")
            await asyncio.sleep(5)
        else:
            raise TimeoutError("Instagram videoni o'z vaqtida qayta ishlamadi")

        # 3) nashr qilish
        p = await http.post(
            f"{GRAPH}/{settings.ig_user_id}/media_publish",
            data={"creation_id": container, "access_token": settings.ig_token},
        )
        p.raise_for_status()
        return p.json()["id"]


async def publish_reel() -> str:
    plan = await brain.make_reel_plan(store.recent_topics("reel"))
    caption = plan["caption"] + "\n\n" + " ".join(plan.get("hashtags", []))

    video = await asyncio.to_thread(reel_maker.make_video, plan["slides"])

    if settings.dry_run:
        print(f"[DRY_RUN] Reel tayyor: {video}\nMavzu: {plan['topic']}\nCaption:\n{caption}\n")
        return str(video)

    if not settings.public_base_url:
        raise RuntimeError("PUBLIC_BASE_URL kerak: Instagram videoni ochiq manzildan oladi")

    media_id = await publish_reel_from_url(f"{settings.public_base_url}/media/{video.name}", caption)
    store.add_post("reel", plan["topic"])
    return media_id
