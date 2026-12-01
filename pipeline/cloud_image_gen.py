#!/usr/bin/env python3
"""
클라우드 이미지 생성 + 공개 HTTPS URL 호스팅 모듈 (cloud_image_gen.py).
컴퓨터가 꺼져 있는 GitHub Actions 환경에서:
  1) GEMINI_API_KEY로 아린 모델 레퍼런스 + 넥스젠 실제 제품 사진을 조합해 4:5(1080x1350) 화보 생성
  2) CLOUDINARY_URL로 생성 이미지를 공개 HTTPS URL로 업로드 (Meta Graph API 필수 요구사항)
  3) daily_runs/latest_pending.json에 승인 대기 상태 저장
"""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import mimetypes
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
UPLOADER_DIR = PROJECT_ROOT / ".agent" / "skills" / "insta-uploader" / "scripts"
if str(UPLOADER_DIR) not in sys.path:
    sys.path.insert(0, str(UPLOADER_DIR))

from upload import load_dotenv  # type: ignore  # noqa: E402

PENDING_FILE = PROJECT_ROOT / "daily_runs" / "latest_pending.json"
GEMINI_MODELS = [
    "gemini-2.5-flash-image",
    "gemini-3.1-flash-image-preview",
]


def _crop_to_4x5(src_bytes: bytes, dst_path: Path) -> Path:
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        import io
        from PIL import Image

        im = Image.open(io.BytesIO(src_bytes)).convert("RGB")
        w, h = im.size
        target_ratio = 4 / 5
        if (w / h) > target_ratio:
            new_w = int(h * target_ratio)
            left = (w - new_w) // 2
            im = im.crop((left, 0, left + new_w, h))
        else:
            new_h = int(w / target_ratio)
            top = max(0, (h - new_h) // 2)
            im = im.crop((0, top, w, top + new_h))
        im = im.resize((1080, 1350), Image.Resampling.LANCZOS)
        im.save(dst_path, "JPEG", quality=94)
        return dst_path
    except ImportError:
        dst_path.write_bytes(src_bytes)
        return dst_path


def generate_image_with_gemini(
    api_key: str,
    prompt: str,
    anchor_paths: list[str],
    output_path: Path,
) -> Path:
    """Gemini REST API로 아린 + 넥스젠 제품 이미지를 생성합니다."""
    parts: list[dict[str, Any]] = []
    for raw_path in anchor_paths[:3]:
        p = Path(raw_path)
        if not p.is_file():
            continue
        mime = mimetypes.guess_type(str(p))[0] or "image/jpeg"
        b64 = base64.b64encode(p.read_bytes()).decode("ascii")
        parts.append({"inline_data": {"mime_type": mime, "data": b64}})

    parts.append({"text": prompt})
    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {"responseModalities": ["IMAGE", "TEXT"]},
    }
    body = json.dumps(payload).encode("utf-8")

    last_err: Exception | None = None
    for model in GEMINI_MODELS:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:generateContent?key={urllib.parse.quote(api_key)}"
        )
        req = urllib.request.Request(
            url, data=body, headers={"Content-Type": "application/json"}, method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            for cand in data.get("candidates", []):
                for part in cand.get("content", {}).get("parts", []):
                    inline = part.get("inlineData") or part.get("inline_data")
                    if inline and inline.get("data"):
                        img_bytes = base64.b64decode(inline["data"])
                        saved = _crop_to_4x5(img_bytes, output_path)
                        print(f"[클라우드 이미지] 생성 성공 ({model}) -> {saved}")
                        return saved
            last_err = RuntimeError(f"{model} 응답에 이미지 데이터가 없습니다.")
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")[:400]
            last_err = RuntimeError(f"HTTP {exc.code}: {err_body}")
            print(f"[클라우드 이미지] {model} 시도 실패 (HTTP {exc.code}): {err_body}")
            if exc.code == 429:
                time.sleep(8)
        except Exception as exc:
            last_err = exc
            print(f"[클라우드 이미지] {model} 시도 실패: {exc}")

    raise RuntimeError(f"Gemini 이미지 생성 실패: {last_err}")


def upload_to_cloudinary(image_path: Path, cloudinary_url: str) -> str:
    """CLOUDINARY_URL(cloudinary://api_key:api_secret@cloud_name)로 서명 업로드해 HTTPS URL 반환."""
    raw = cloudinary_url.strip()
    if raw.startswith("CLOUDINARY_URL="):
        raw = raw.split("=", 1)[1].strip().strip('"').strip("'")
    if "<your_api_secret>" in raw or "<" in raw:
        raise ValueError(
            "CLOUDINARY_URL에 '<your_api_secret>' 자리표시자가 그대로 들어 있습니다. "
            "Cloudinary API Keys 화면에서 눈(👁️) 아이콘을 눌러 실제 API Secret을 확인해 바꿔 넣어주세요."
        )
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme != "cloudinary" or not parsed.username or not parsed.password or not parsed.hostname:
        raise ValueError(
            "CLOUDINARY_URL 형식이 올바르지 않습니다. (예: cloudinary://API_KEY:API_SECRET@CLOUD_NAME)"
        )
    api_key = parsed.username
    api_secret = parsed.password
    cloud_name = parsed.hostname

    timestamp = str(int(time.time()))
    folder = "nexgen-arin-daily"
    to_sign = f"folder={folder}&timestamp={timestamp}{api_secret}"
    signature = hashlib.sha1(to_sign.encode("utf-8")).hexdigest()

    boundary = f"----ArinCloud{uuid.uuid4().hex}"
    fields = {
        "api_key": api_key,
        "folder": folder,
        "timestamp": timestamp,
        "signature": signature,
    }
    parts: list[bytes] = []
    for k, v in fields.items():
        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{k}"\r\n\r\n'
            f"{v}\r\n".encode("utf-8")
        )
    parts.append(
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{image_path.name}"\r\n'
        f"Content-Type: image/jpeg\r\n\r\n".encode("utf-8")
        + image_path.read_bytes()
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(parts)

    url = f"https://api.cloudinary.com/v1_1/{cloud_name}/image/upload"
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    secure_url = res.get("secure_url")
    if not secure_url:
        raise RuntimeError(f"Cloudinary 업로드 응답 오류: {res}")
    print(f"[Cloudinary] 공개 HTTPS URL 확보: {secure_url}")
    return str(secure_url)


def run_cloud_image_step(run_dir: Path) -> dict[str, Any]:
    load_dotenv(PROJECT_ROOT / ".env")
    pkg_path = run_dir / "03_arin_package.json"
    if not pkg_path.is_file():
        raise FileNotFoundError(f"패키지 없음: {pkg_path}")

    pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
    date_str = pkg["date"]

    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    cloudinary_url = os.getenv("CLOUDINARY_URL", "").strip()

    local_img_path: Path | None = None
    image_gen_error: str | None = None
    if pkg.get("image_file") and Path(pkg["image_file"]).is_file():
        local_img_path = Path(pkg["image_file"])
    elif gemini_key:
        dst = run_dir / f"arin_{date_str}_4x5.jpg"
        try:
            local_img_path = generate_image_with_gemini(
                api_key=gemini_key,
                prompt=pkg["image_prompt"],
                anchor_paths=pkg.get("anchor_images", []),
                output_path=dst,
            )
            pkg["image_file"] = str(local_img_path)
        except Exception as exc:
            image_gen_error = str(exc)
            print(f"[클라우드 이미지] 생성 건너뜀 (워크플로우는 정상 계속 진행): {exc}")
    else:
        print("[클라우드 이미지] GEMINI_API_KEY 미설정 -> 이미지 생성 건너뜀")

    # 2번 슬라이드 전용: 원본 누끼 대신 감각적인 럭셔리 에디토리얼 제품 화보를 Gemini로 새로 생성
    editorial_prod_path: Path | None = None
    prod_asset = pkg.get("product_asset") or {}
    prod_ref = prod_asset.get("product_file")
    if gemini_key and prod_ref and Path(prod_ref).is_file():
        prod_name = prod_asset.get("product_name") or "Nexgen Cosmetics skincare"
        editorial_prompt = (
            f"Hyper-sensory luxury Korean skincare editorial still-life photograph (4:5 vertical, 1080x1350) "
            f"featuring the EXACT real Nexgen Cosmetics product ('{prod_name}') from the reference image. "
            "Place the product as the artistic hero on warm travertine marble stone with soft golden morning sunlight "
            "casting gentle window-blind shadows, delicate fresh water droplets and subtle mist glow on the stone surface, "
            "draped sheer beige silk linen softly blurred in the background. "
            "Shot on 85mm macro luxury cosmetic campaign lens, Vogue / Kinfolk editorial aesthetic, crisp focus on the product. "
            "STRICT RULES: preserve the EXACT bottle/package shape, color, and original label design faithfully; "
            "ZERO watermarks, ZERO added promotional text, NO people."
        )
        try:
            editorial_prod_path = generate_image_with_gemini(
                api_key=gemini_key,
                prompt=editorial_prompt,
                anchor_paths=[prod_ref],
                output_path=run_dir / f"editorial_product_{date_str}_4x5.jpg",
            )
            pkg["editorial_product_file"] = str(editorial_prod_path)
        except Exception as exc:
            print(f"[에디토리얼 제품 화보] 생성 건너뜀: {exc}")

    # 매거진급 HTML/CSS 캐러셀 4장 생성
    carousel_files: list[str] = []
    if local_img_path and local_img_path.is_file():
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            from carousel_builder import build_carousel_slides

            strat_path = run_dir / "01_trend_strategy.json"
            topic = "스킨케어"
            if strat_path.is_file():
                topic = json.loads(strat_path.read_text(encoding="utf-8")).get("selection", {}).get("chosen_topic", "스킨케어")
            slides = build_carousel_slides(
                run_dir=run_dir,
                hero_image=local_img_path,
                pkg=pkg,
                topic=topic,
                editorial_product_image=editorial_prod_path,
            )
            carousel_files = [str(s) for s in slides]
            pkg["carousel_files"] = carousel_files
        except Exception as exc:
            image_gen_error = (image_gen_error + " / " if image_gen_error else "") + f"캐러셀 생성 오류: {exc}"
            print(f"[캐러셀] 생성 건너뜀: {exc}")

    public_url: str | None = pkg.get("public_image_url")
    public_urls: list[str] = []
    targets_to_upload = [Path(p) for p in carousel_files] if carousel_files else ([local_img_path] if local_img_path else [])
    if targets_to_upload and cloudinary_url:
        try:
            for t_path in targets_to_upload:
                u = upload_to_cloudinary(t_path, cloudinary_url)
                public_urls.append(u)
            if public_urls:
                public_url = public_urls[0]
                pkg["public_image_url"] = public_url
                pkg["public_image_urls"] = public_urls
        except Exception as exc:
            image_gen_error = (image_gen_error + " / " if image_gen_error else "") + f"Cloudinary 오류: {exc}"
            print(f"[Cloudinary] 업로드 건너뜀: {exc}")
    elif targets_to_upload and not cloudinary_url:
        print("[Cloudinary] CLOUDINARY_URL 미설정 -> 공개 URL 업로드 건너뜀")

    if image_gen_error:
        pkg["image_gen_error"] = image_gen_error
    pkg_path.write_text(json.dumps(pkg, ensure_ascii=False, indent=2), encoding="utf-8")

    # 승인 워커가 별도 GitHub Actions 실행에서 읽을 수 있도록 상태 파일 저장
    pending = {
        "date": date_str,
        "caption": pkg["caption"],
        "threads_text": pkg.get("threads_text", ""),
        "hashtags": pkg["hashtags"],
        "image_prompt": pkg.get("image_prompt", ""),
        "anchor_images": pkg.get("anchor_images", []),
        "product_asset": pkg.get("product_asset", {}),
        "public_image_url": public_url,
        "public_image_urls": public_urls,
        "recommended_upload_kst": pkg.get("recommended_upload_kst"),
        "safety_warnings": pkg.get("safety_warnings", []),
        "image_gen_error": image_gen_error,
        "status": "WAITING_APPROVAL",
    }
    PENDING_FILE.parent.mkdir(parents=True, exist_ok=True)
    PENDING_FILE.write_text(json.dumps(pending, ensure_ascii=False, indent=2), encoding="utf-8")
    return pending


if __name__ == "__main__":
    date_arg = sys.argv[1] if len(sys.argv) > 1 else dt.date.today().isoformat()
    res = run_cloud_image_step(PROJECT_ROOT / "daily_runs" / date_arg)
    print(json.dumps({"date": res["date"], "has_public_url": bool(res["public_image_url"])}, ensure_ascii=False))
