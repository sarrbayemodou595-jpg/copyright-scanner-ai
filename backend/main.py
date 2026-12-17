import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

import requests
from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

app = FastAPI(title="Copyright Scanner AI API")

# Autorise ton interface GitHub Pages à appeler ce serveur
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

AUDD_API_TOKEN = os.getenv("AUDD_API_TOKEN", "").strip()


def format_duration(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    mins, secs = divmod(total, 60)
    hours, mins = divmod(mins, 60)
    if hours > 0:
        return f"{hours:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def safe_stem(filename: str) -> str:
    stem = Path(filename or "video.mp4").stem
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", stem).strip("_")
    return cleaned or "video"


def save_upload(upload: UploadFile, target: Path) -> None:
    """Écrit le fichier par morceaux pour éviter de saturer la RAM sur les longues vidéos."""
    with target.open("wb") as buffer:
        shutil.copyfileobj(upload.file, buffer)


def probe_video(video_path: Path) -> dict:
    cmd = [
        "ffprobe",
        "-v", "error",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        str(video_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise HTTPException(
            status_code=400,
            detail=f"Impossible de lire la vidéo : {res.stderr.strip()}",
        )

    info = json.loads(res.stdout)
    fmt = info.get("format", {})
    streams = info.get("streams", [])

    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not video_stream:
        raise HTTPException(status_code=400, detail="Aucune piste vidéo trouvée.")

    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    duration = float(fmt.get("duration") or video_stream.get("duration") or 0.0)

    return {
        "duration_seconds": round(duration, 2),
        "duration_formatted": format_duration(duration),
        "width": int(video_stream.get("width", 0)),
        "height": int(video_stream.get("height", 0)),
        "has_audio": has_audio,
        "metadata_tags": fmt.get("tags", {}),
    }


def scan_audio_sample(audio_path: Path) -> Optional[dict]:
    """Envoie un extrait audio à l'API AudD si AUDD_API_TOKEN est configuré."""
    if not AUDD_API_TOKEN:
        return None
    try:
        with audio_path.open("rb") as f:
            resp = requests.post(
                "https://api.audd.io/",
                data={"api_token": AUDD_API_TOKEN},
                files={"file": f},
                timeout=30,
            )
        if resp.status_code != 200:
            return {"error": f"HTTP {resp.status_code}"}
        payload = resp.json()
        if payload.get("status") == "success" and payload.get("result"):
            r = payload["result"]
            return {
                "title": r.get("title"),
                "artist": r.get("artist"),
                "album": r.get("album"),
                "label": r.get("label"),
                "release_date": r.get("release_date"),
            }
        return None
    except requests.RequestException as exc:
        return {"error": str(exc)}


@app.get("/")
def health():
    return {
        "status": "ok",
        "service": "Copyright Scanner AI Backend",
        "audio_api_configured": bool(AUDD_API_TOKEN),
    }


@app.post("/scan")
async def scan_video(video: UploadFile = File(...)):
    work_dir = Path(tempfile.mkdtemp(prefix="csai_scan_"))
    try:
        input_path = work_dir / f"input{Path(video.filename or 'video.mp4').suffix or '.mp4'}"
        save_upload(video, input_path)

        meta = probe_video(input_path)
        duration = meta["duration_seconds"]
        detections = []

        # Échantillonne jusqu'à 3 passages (début, milieu, fin) pour les vidéos longues
        if meta["has_audio"] and AUDD_API_TOKEN:
            if duration > 60:
                sample_points = [5, duration * 0.45, max(0, duration - 25)]
            elif duration > 20:
                sample_points = [0, duration * 0.5]
            else:
                sample_points = [0]

            for idx, start in enumerate(sample_points):
                clip_path = work_dir / f"sample_{idx}.mp3"
                cmd = [
                    "ffmpeg", "-y",
                    "-ss", str(round(start, 2)),
                    "-t", "15",
                    "-i", str(input_path),
                    "-vn",
                    "-acodec", "libmp3lame",
                    "-ar", "44100",
                    "-ac", "1",
                    str(clip_path),
                ]
                proc = subprocess.run(cmd, capture_output=True, text=True)
                if proc.returncode == 0 and clip_path.exists():
                    match = scan_audio_sample(clip_path)
                    if match and "title" in match:
                        detections.append({
                            "timestamp": format_duration(start),
                            "type": "audio",
                            "match": match,
                        })

        return {
            "filename": video.filename,
            "duration_seconds": duration,
            "duration_formatted": meta["duration_formatted"],
            "resolution": f"{meta['width']}x{meta['height']}",
            "has_audio": meta["has_audio"],
            "metadata_tags_count": len(meta["metadata_tags"]),
            "audio_api_configured": bool(AUDD_API_TOKEN),
            "detections": detections,
        }
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


@app.post("/fix")
async def fix_video(
    background_tasks: BackgroundTasks,
    video: UploadFile = File(...),
    mode: str = Form("auto"),
    strip_metadata: bool = Form(True),
    mute_audio: bool = Form(False),
    remove_logo: bool = Form(False),
    logo_x: int = Form(0),
    logo_y: int = Form(0),
    logo_w: int = Form(0),
    logo_h: int = Form(0),
    replacement_audio: Optional[UploadFile] = File(None),
):
    work_dir = Path(tempfile.mkdtemp(prefix="csai_fix_"))
    try:
        input_path = work_dir / f"input{Path(video.filename or 'video.mp4').suffix or '.mp4'}"
        save_upload(video, input_path)
        meta = probe_video(input_path)

        width, height = meta["width"], meta["height"]
        output_name = f"copyright-fixed-{safe_stem(video.filename)}.mp4"
        output_path = work_dir / output_name

        cmd = ["ffmpeg", "-y", "-i", str(input_path)]

        # Gestion de l'audio
        if replacement_audio is not None and replacement_audio.filename:
            audio_ext = Path(replacement_audio.filename).suffix or ".mp3"
            audio_path = work_dir / f"replacement{audio_ext}"
            save_upload(replacement_audio, audio_path)
            # Boucle la piste de remplacement si elle est plus courte que la vidéo (ex: 5 min)
            cmd += ["-stream_loop", "-1", "-i", str(audio_path)]
            map_args = ["-map", "0:v:0", "-map", "1:a:0", "-shortest", "-c:a", "aac", "-b:a", "192k"]
        elif mute_audio or (mode == "auto" and not replacement_audio):
            map_args = ["-map", "0:v:0", "-an"]
        else:
            map_args = ["-map", "0:v:0", "-map", "0:a?", "-c:a", "aac", "-b:a", "192k"]

        cmd += map_args

        # Suppression de logo/texte fixe (filtre FFmpeg delogo)
        if remove_logo and width > 10 and height > 10:
            if logo_w <= 0 or logo_h <= 0:
                # Par défaut : coin supérieur droit (18 % largeur, 10 % hauteur)
                w = max(2, int(width * 0.18))
                h = max(2, int(height * 0.10))
                x = max(1, width - w - 10)
                y = max(1, 10)
            else:
                x = max(1, min(logo_x, width - 3))
                y = max(1, min(logo_y, height - 3))
                w = max(1, min(logo_w, width - x - 1))
                h = max(1, min(logo_h, height - y - 1))

            cmd += [
                "-vf", f"delogo=x={x}:y={y}:w={w}:h={h}",
                "-c:v", "libx264",
                "-preset", "veryfast",
                "-crf", "23",
                "-pix_fmt", "yuv420p",
            ]
        else:
            # Copie directe du flux vidéo : très rapide même sur 5 minutes
            cmd += ["-c:v", "copy"]

        # Suppression des métadonnées et chapitres d'origine
        if strip_metadata:
            cmd += ["-map_metadata", "-1", "-map_chapters", "-1"]

        cmd += ["-movflags", "+faststart", str(output_path)]

        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0 or not output_path.exists():
            raise HTTPException(
                status_code=500,
                detail=f"Échec du traitement FFmpeg : {proc.stderr[-500:]}",
            )

        # Supprime les fichiers temporaires après la fin du téléchargement
        background_tasks.add_task(shutil.rmtree, work_dir, True)
        return FileResponse(
            path=str(output_path),
            media_type="video/mp4",
            filename=output_name,
        )
    except Exception:
        shutil.rmtree(work_dir, ignore_errors=True)
        raise
