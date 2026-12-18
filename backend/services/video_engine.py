"""Gemini-Directed Cinematic MP4 Video Studio Engine (Ken Burns Motion + Live Visuals + H.264)."""

import base64
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import math
from pathlib import Path
import re
import textwrap
from typing import Any, Dict, List, Optional
import uuid

import httpx
import imageio
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from services.llm_client import LLMClient, inspect_image_metadata


VIDEO_OUTPUT_DIR = Path(__file__).resolve().parent.parent / "generated_videos"
VIDEO_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

_WIKI_HEADERS = {"User-Agent": "VERITASVideoStudio/1.0 (mailto:research@veritas.local)"}

_PALETTES = {
    "crimson": ((14, 10, 26), (110, 20, 52), (244, 63, 94)),
    "ocean": ((6, 16, 36), (16, 62, 118), (56, 189, 248)),
    "emerald": ((6, 24, 24), (16, 86, 68), (52, 211, 153)),
    "cosmos": ((12, 8, 32), (68, 28, 120), (167, 139, 250)),
    "amber": ((24, 14, 10), (112, 52, 14), (251, 191, 36)),
}

_VIDEO_PROMPT_RE = re.compile(
    r"\b(generate|create|make|render|produce|build|animate|show me)\b.*\b(video|clip|reel|animation|movie)\b"
    r"|^\s*(?:video\s+(?:about|on|of|for)|/video)\b",
    flags=re.I,
)


def is_video_generation_request(query: str) -> bool:
    q = (query or "").strip()
    if not q:
        return False
    # Exclude informational questions like "what is a video codec"
    if re.match(r"^(what is|who invented|when was|how does)\b", q, flags=re.I) and "generate" not in q.lower():
        return False
    return bool(_VIDEO_PROMPT_RE.search(q))


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf"]
        if bold
        else [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf"]
    )
    for path in candidates:
        try:
            return ImageFont.truetype(path, size=size)
        except Exception:
            continue
    return ImageFont.load_default()


def _extract_topic_subject(query: str) -> str:
    cleaned = re.sub(
        r"^(?:please\s+)?(?:can you\s+)?(?:generate|create|make|render|produce|build|animate)\s+(?:a\s+|an\s+)?(?:short\s+)?(?:video|clip|reel|animation|movie)\s*(?:about|on|of|explaining|showing|for)?\s*",
        "",
        query.strip(),
        flags=re.I,
    ).strip(" .?!:")
    return cleaned or query.strip()


def generate_storyboard(
    query: str,
    sources: List[Dict[str, Any]],
    llm: LLMClient,
    ocr_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Use Gemini (or built-in fallback) to script a 4-scene cinematic video storyboard."""
    topic = _extract_topic_subject(query)
    if ocr_context and ocr_context.get("title_hint"):
        topic = f"{topic} ({ocr_context['title_hint']})"

    source_summary = "\n".join(
        f"- {s.get('title', 'Source')}: {(s.get('snippet') or '')[:220]}" for s in sources[:5]
    )

    if llm.is_generative_enabled:
        sys_prompt = (
            "You are VERITAS AI Video Director powered by Gemini. Create a tight, visually compelling 4-scene "
            "short explainer video storyboard for the user's topic. Respond ONLY with valid JSON containing:\n"
            "{\n"
            '  "video_title": str (max 55 chars),\n'
            '  "theme_palette": "crimson"|"ocean"|"emerald"|"cosmos"|"amber",\n'
            '  "narration_script": str (natural 45-70 word spoken voiceover),\n'
            '  "scenes": [\n'
            '    {"heading": str (max 36 chars), "caption": str (max 110 chars), '
            '"narration": str (1 crisp spoken sentence), "visual_keyword": str (2-4 word photo topic), '
            '"motion": "zoom_in"|"pan_left"|"pan_right"|"zoom_out"}\n'
            "  ]\n"
            "}"
        )
        user_prompt = f"User prompt: {query}\nFocus topic: {topic}\n\nGrounding facts:\n{source_summary or 'General knowledge'}"
        data = llm.generate_json(sys_prompt, user_prompt, temperature=0.4)
        if data and isinstance(data.get("scenes"), list) and len(data["scenes"]) >= 2:
            scenes = []
            motions = ["zoom_in", "pan_right", "pan_left", "zoom_out"]
            for idx, sc in enumerate(data["scenes"][:4]):
                if not isinstance(sc, dict):
                    continue
                scenes.append(
                    {
                        "heading": str(sc.get("heading") or f"Scene {idx + 1}")[:42],
                        "caption": str(sc.get("caption") or topic)[:120],
                        "narration": str(sc.get("narration") or sc.get("caption") or topic)[:180],
                        "visual_keyword": str(sc.get("visual_keyword") or topic)[:50],
                        "motion": sc.get("motion") if sc.get("motion") in motions else motions[idx % 4],
                    }
                )
            if scenes:
                palette = data.get("theme_palette", "cosmos")
                if palette not in _PALETTES:
                    palette = "cosmos"
                return {
                    "video_title": str(data.get("video_title") or topic.title())[:60],
                    "theme_palette": palette,
                    "narration_script": str(
                        data.get("narration_script") or " ".join(s["narration"] for s in scenes)
                    ).strip(),
                    "scenes": scenes,
                    "engine": f"{llm.provider.title()} ({llm.settings.gemini_model if llm.provider == 'gemini' else llm.provider}) + VERITAS Motion Engine",
                }

    # Built-in fallback storyboard grounded in retrieved sources
    fallback_captions = [
        (s.get("snippet") or "").split(".")[0].strip()[:115] for s in sources[:4] if (s.get("snippet") or "").strip()
    ]
    while len(fallback_captions) < 4:
        fallback_captions.append(f"Exploring key facts, visuals, and insights around {topic}.")

    scenes = [
        {
            "heading": f"01 · {topic[:28].title()}",
            "caption": fallback_captions[0],
            "narration": fallback_captions[0],
            "visual_keyword": topic[:40],
            "motion": "zoom_in",
        },
        {
            "heading": "02 · Core Mechanisms",
            "caption": fallback_captions[1],
            "narration": fallback_captions[1],
            "visual_keyword": topic[:40],
            "motion": "pan_right",
        },
        {
            "heading": "03 · Verified Evidence",
            "caption": fallback_captions[2],
            "narration": fallback_captions[2],
            "visual_keyword": topic[:40],
            "motion": "pan_left",
        },
        {
            "heading": "04 · Key Takeaway",
            "caption": fallback_captions[3],
            "narration": fallback_captions[3],
            "visual_keyword": topic[:40],
            "motion": "zoom_out",
        },
    ]
    return {
        "video_title": topic.title()[:60],
        "theme_palette": "ocean",
        "narration_script": " ".join(s["narration"] for s in scenes),
        "scenes": scenes,
        "engine": "VERITAS Storyboard + H.264 Motion Engine",
    }


def _fetch_image_from_url(url: str) -> Optional[Image.Image]:
    if not url or not url.startswith("http"):
        return None
    try:
        with httpx.Client(timeout=3.5, follow_redirects=True) as client:
            resp = client.get(url, headers=_WIKI_HEADERS)
            if resp.status_code != 200 or not resp.content:
                return None
            img = Image.open(BytesIO(resp.content)).convert("RGB")
            if img.width < 120 or img.height < 120:
                return None
            return img
    except Exception:
        return None


def _search_wikimedia_image(keyword: str) -> Optional[Image.Image]:
    try:
        with httpx.Client(timeout=3.5) as client:
            resp = client.get(
                "https://en.wikipedia.org/w/api.php",
                params={
                    "action": "query",
                    "generator": "search",
                    "gsrsearch": keyword,
                    "gsrlimit": 2,
                    "prop": "pageimages",
                    "pithumbsize": 1000,
                    "format": "json",
                },
                headers=_WIKI_HEADERS,
            )
            pages = ((resp.json().get("query") or {}).get("pages") or {}).values()
            for page in pages:
                src = (page.get("thumbnail") or {}).get("source")
                if src:
                    img = _fetch_image_from_url(src)
                    if img is not None:
                        return img
    except Exception:
        pass
    return None


def _decode_data_url_image(image_data_url: Optional[str]) -> Optional[Image.Image]:
    if not image_data_url:
        return None
    try:
        meta = inspect_image_metadata(image_data_url)
        raw = base64.b64decode(meta["b64"])
        return Image.open(BytesIO(raw)).convert("RGB")
    except Exception:
        return None


def _make_procedural_backdrop(width: int, height: int, palette_key: str, scene_idx: int) -> Image.Image:
    c1, c2, accent = _PALETTES.get(palette_key, _PALETTES["cosmos"])
    y_grad = np.linspace(0.0, 1.0, height)[:, None]
    x_grad = np.linspace(0.0, 1.0, width)[None, :]
    mix = 0.55 * y_grad + 0.45 * ((x_grad + 0.15 * scene_idx) % 1.0)

    arr = np.zeros((height, width, 3), dtype=np.uint8)
    for ch in range(3):
        arr[:, :, ch] = np.clip(c1[ch] * (1.0 - mix) + c2[ch] * mix, 0, 255).astype(np.uint8)

    img = Image.fromarray(arr, mode="RGB")
    draw = ImageDraw.Draw(img, "RGBA")

    # Ambient glowing light orbs
    cx = int(width * (0.25 + 0.2 * ((scene_idx + 1) % 3)))
    cy = int(height * (0.28 + 0.12 * (scene_idx % 2)))
    for rad, alpha in ((340, 42), (220, 65), (120, 95)):
        draw.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=(accent[0], accent[1], accent[2], alpha))

    # Subtle neural grid lines
    for gx in range(0, width, 96):
        draw.line([(gx, 0), (gx, height)], fill=(255, 255, 255, 14), width=1)
    for gy in range(0, height, 96):
        draw.line([(0, gy), (width, gy)], fill=(255, 255, 255, 14), width=1)

    return img.filter(ImageFilter.GaussianBlur(radius=1.2))


def _fit_cover(img: Image.Image, target_w: int, target_h: int) -> Image.Image:
    scale = max(target_w / img.width, target_h / img.height)
    nw = max(target_w, int(img.width * scale))
    nh = max(target_h, int(img.height * scale))
    resized = img.resize((nw, nh), Image.Resampling.BILINEAR)
    left = (nw - target_w) // 2
    top = (nh - target_h) // 2
    return resized.crop((left, top, left + target_w, top + target_h))


def _ken_burns_frame(base_hd: Image.Image, progress: float, motion: str, out_w: int = 1280, out_h: int = 720) -> Image.Image:
    # base_hd is slightly oversized (1440x810) so pan/zoom stays sharp
    bw, bh = base_hd.size
    if motion == "zoom_in":
        zoom = 1.0 + 0.12 * progress
        crop_w, crop_h = int(bw / zoom), int(bh / zoom)
        x0 = (bw - crop_w) // 2
        y0 = (bh - crop_h) // 2
    elif motion == "zoom_out":
        zoom = 1.12 - 0.12 * progress
        crop_w, crop_h = int(bw / zoom), int(bh / zoom)
        x0 = (bw - crop_w) // 2
        y0 = (bh - crop_h) // 2
    elif motion == "pan_right":
        crop_w, crop_h = int(bw * 0.88), int(bh * 0.88)
        x0 = int((bw - crop_w) * progress)
        y0 = (bh - crop_h) // 2
    else:  # pan_left
        crop_w, crop_h = int(bw * 0.88), int(bh * 0.88)
        x0 = int((bw - crop_w) * (1.0 - progress))
        y0 = (bh - crop_h) // 2

    cropped = base_hd.crop((x0, y0, x0 + crop_w, y0 + crop_h))
    return cropped.resize((out_w, out_h), Image.Resampling.BILINEAR)


def _draw_hud_overlay(
    frame: Image.Image,
    video_title: str,
    scene: Dict[str, Any],
    scene_idx: int,
    total_scenes: int,
    global_progress: float,
    palette_key: str,
    fonts: Dict[str, Any],
) -> Image.Image:
    _, _, accent = _PALETTES.get(palette_key, _PALETTES["cosmos"])
    w, h = frame.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Top vignette + lower-third cinematic gradient card
    draw.rectangle([(0, 0), (w, 84)], fill=(5, 8, 20, 145))
    draw.rounded_rectangle([(36, h - 220), (w - 36, h - 32)], radius=22, fill=(6, 10, 24, 210), outline=(255, 255, 255, 36), width=1)

    # Accent vertical rail inside lower card
    draw.rounded_rectangle([(56, h - 196), (63, h - 62)], radius=4, fill=(accent[0], accent[1], accent[2], 245))

    # Top badges
    draw.rounded_rectangle([(36, 20), (268, 56)], radius=14, fill=(accent[0], accent[1], accent[2], 55), outline=(accent[0], accent[1], accent[2], 160), width=1)
    draw.text((52, 27), "VERITAS  AI  VIDEO", font=fonts["badge"], fill=(255, 255, 255, 240))
    draw.text((284, 27), video_title[:46], font=fonts["sub"], fill=(210, 220, 240, 225))
    draw.text((w - 170, 27), f"SCENE 0{scene_idx + 1} / 0{total_scenes}", font=fonts["badge"], fill=(accent[0], accent[1], accent[2], 245))

    # Animated subtle waveform bars top-right
    for b_idx in range(8):
        amp = 6 + int(12 * abs(math.sin(global_progress * 26.0 + b_idx * 0.7)))
        bx = w - 246 + b_idx * 8
        draw.rectangle([(bx, 46 - amp), (bx + 4, 46)], fill=(accent[0], accent[1], accent[2], 210))

    # Scene title & wrapped caption
    draw.text((82, h - 198), scene["heading"], font=fonts["title"], fill=(255, 255, 255, 255))
    wrapped = textwrap.wrap(scene["caption"], width=74)[:2]
    for line_i, line_txt in enumerate(wrapped):
        draw.text((82, h - 142 + line_i * 34), line_txt, font=fonts["body"], fill=(226, 232, 240, 240))

    # Smooth timeline progress bar along bottom edge of card
    bar_x0, bar_x1, bar_y = 56, w - 56, h - 48
    draw.rounded_rectangle([(bar_x0, bar_y), (bar_x1, bar_y + 6)], radius=3, fill=(255, 255, 255, 35))
    fill_x = bar_x0 + int((bar_x1 - bar_x0) * max(0.02, min(1.0, global_progress)))
    draw.rounded_rectangle([(bar_x0, bar_y), (fill_x, bar_y + 6)], radius=3, fill=(accent[0], accent[1], accent[2], 250))

    combined = Image.alpha_composite(frame.convert("RGBA"), overlay)
    return combined.convert("RGB")


def generate_video_asset(
    query: str,
    sources: List[Dict[str, Any]],
    llm: LLMClient,
    image_data_url: Optional[str] = None,
    ocr_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Generate a real 720p H.264 MP4 explainer video grounded in Gemini storyboard & visuals."""
    storyboard = generate_storyboard(query=query, sources=sources, llm=llm, ocr_context=ocr_context)
    scenes = storyboard["scenes"]
    palette = storyboard["theme_palette"]

    # Gather real visual images in parallel (user upload + source images + Wikimedia)
    user_img = _decode_data_url_image(image_data_url)
    source_img_urls = [s.get("image_url") for s in sources if s.get("image_url")]

    scene_raw_imgs: List[Optional[Image.Image]] = [None] * len(scenes)
    if user_img is not None:
        scene_raw_imgs[0] = user_img

    def _resolve_scene_img(idx: int) -> Optional[Image.Image]:
        if idx == 0 and user_img is not None:
            return user_img
        if idx < len(source_img_urls):
            fetched = _fetch_image_from_url(source_img_urls[idx])
            if fetched is not None:
                return fetched
        kw = scenes[idx].get("visual_keyword") or query
        return _search_wikimedia_image(kw)

    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(_resolve_scene_img, i): i for i in range(len(scenes))}
        for fut, i in ((f, idx) for f, idx in futures.items()):
            try:
                scene_raw_imgs[i] = fut.result()
            except Exception:
                scene_raw_imgs[i] = None

    # Build oversized 1440x810 canvases for silky Ken Burns motion
    canvas_w, canvas_h = 1440, 810
    base_canvases: List[Image.Image] = []
    for idx in range(len(scenes)):
        raw_im = scene_raw_imgs[idx]
        if raw_im is not None:
            covered = _fit_cover(raw_im, canvas_w, canvas_h)
            # Darken slightly for readable typography contrast
            arr = (np.asarray(covered, dtype=np.float32) * 0.72).clip(0, 255).astype(np.uint8)
            base_canvases.append(Image.fromarray(arr, mode="RGB"))
        else:
            base_canvases.append(_make_procedural_backdrop(canvas_w, canvas_h, palette, idx))

    fonts = {
        "title": _load_font(40, bold=True),
        "body": _load_font(25, bold=False),
        "badge": _load_font(18, bold=True),
        "sub": _load_font(20, bold=False),
    }

    fps = 16
    sec_per_scene = 3
    frames_per_scene = fps * sec_per_scene  # 48 frames = 3s per scene
    total_frames = len(scenes) * frames_per_scene
    fade_frames = 6

    video_id = uuid.uuid4().hex[:12]
    filename = f"veritas_{video_id}.mp4"
    out_path = VIDEO_OUTPUT_DIR / filename

    writer = imageio.get_writer(
        str(out_path),
        fps=fps,
        codec="libx264",
        pixelformat="yuv420p",
        macro_block_size=None,
        ffmpeg_params=["-preset", "ultrafast", "-crf", "24"],
    )

    try:
        frame_counter = 0
        for s_idx, sc in enumerate(scenes):
            for f_idx in range(frames_per_scene):
                local_prog = f_idx / max(1, frames_per_scene - 1)
                global_prog = frame_counter / max(1, total_frames - 1)

                rgb_frame = _ken_burns_frame(base_canvases[s_idx], local_prog, sc["motion"])

                # Cross-fade from previous scene at scene boundary
                if s_idx > 0 and f_idx < fade_frames:
                    alpha = (f_idx + 1) / fade_frames
                    prev_frame = _ken_burns_frame(base_canvases[s_idx - 1], 1.0, scenes[s_idx - 1]["motion"])
                    rgb_frame = Image.blend(prev_frame, rgb_frame, alpha)

                hud_frame = _draw_hud_overlay(
                    frame=rgb_frame,
                    video_title=storyboard["video_title"],
                    scene=sc,
                    scene_idx=s_idx,
                    total_scenes=len(scenes),
                    global_progress=global_prog,
                    palette_key=palette,
                    fonts=fonts,
                )
                writer.append_data(np.asarray(hud_frame, dtype=np.uint8))
                frame_counter += 1
    finally:
        writer.close()

    return {
        "media_type": "video",
        "url": f"/api/ask/videos/{filename}",
        "title": storyboard["video_title"],
        "source_url": sources[0]["url"] if sources else "",
        "duration_sec": len(scenes) * sec_per_scene,
        "resolution": "1280x720",
        "engine": storyboard["engine"],
        "narration_script": storyboard["narration_script"],
        "scenes": scenes,
    }
