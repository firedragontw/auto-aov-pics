"""
整理圖片工具（EasyOCR 免費版）
- 用 EasyOCR 讀取每張圖片底部的造型名稱
- 統一裁切為 163×300 px
- 以造型名稱重新命名檔案
"""

import sys
import os
import json
from pathlib import Path

# 確保工作目錄是腳本所在資料夾
os.chdir(Path(__file__).parent)
from PIL import Image, ImageOps
import numpy as np

# ── 設定 ───────────────────────────────────────────────────────
SKINS_DB  = Path("skins_db")
LOG_FILE  = Path("整理進度.json")
TARGET_W  = 163
TARGET_H  = 300
IMG_EXTS  = {".png", ".jpg", ".jpeg", ".webp"}

# ── 進度記錄 ──────────────────────────────────────────────────
def load_progress():
    if LOG_FILE.exists():
        return json.loads(LOG_FILE.read_text(encoding="utf-8"))
    return {}

def save_progress(data):
    LOG_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

# ── 圖片處理 ──────────────────────────────────────────────────
def resize_crop(src: Path, dest: Path):
    img = Image.open(src).convert("RGB")
    img = ImageOps.fit(img, (TARGET_W, TARGET_H), Image.LANCZOS)
    dest.parent.mkdir(parents=True, exist_ok=True)
    img.save(dest, format="PNG", optimize=True)

def safe_name(name: str) -> str:
    for ch in r'\/:*?"<>|':
        name = name.replace(ch, "")
    return name.strip() or "unnamed"

def unique_dest(hero_dir: Path, skin_name: str) -> Path:
    base = safe_name(skin_name)
    dest = hero_dir / f"{base}.png"
    n = 1
    while dest.exists():
        dest = hero_dir / f"{base}_{n}.png"
        n += 1
    return dest

# ── OCR 取得造型名稱 ──────────────────────────────────────────
def extract_skin_name(reader, img_path: Path) -> str:
    """
    造型卡底部結構（由下往上）：
      已擁有 / 限時獲得
      造型名稱   ← 我們要這行
      英雄名稱
    策略：取圖片下半部做 OCR，找最後一個非「已擁有/限時獲得」的文字行
    """
    img = Image.open(img_path).convert("RGB")
    w, h = img.size

    # 只掃下半部（文字區大約在 55%~88% 高度）
    crop = img.crop((0, int(h * 0.55), w, int(h * 0.88)))
    arr  = np.array(crop)

    results = reader.readtext(arr, detail=1, paragraph=False)

    # 過濾掉按鈕文字
    IGNORE = {"已擁有", "限時獲得", "立即獲得", "前往獲得", "購買", "已擁有"}

    # 依 y 座標排序（由上到下），取最後一個有效文字
    results_sorted = sorted(results, key=lambda r: r[0][0][1])
    candidates = [text.strip() for _, text, conf in results_sorted
                  if conf > 0.3 and text.strip() not in IGNORE and len(text.strip()) >= 2]

    if not candidates:
        # fallback：掃全圖，取倒數第二行（英雄名在最後，造型名在倒數第二）
        full = reader.readtext(np.array(img), detail=1, paragraph=False)
        full_sorted = sorted(full, key=lambda r: r[0][0][1])
        valid = [t.strip() for _, t, c in full_sorted if c > 0.3 and t.strip() not in IGNORE and len(t.strip()) >= 2]
        return valid[-2] if len(valid) >= 2 else (valid[-1] if valid else "unknown")

    # 造型名通常是最下面那行（英雄名在它上面）
    return candidates[-1]


# ── 主流程 ────────────────────────────────────────────────────
def main():
    print("載入 EasyOCR（第一次需下載模型，約 1~2 分鐘）...")
    import easyocr
    reader = easyocr.Reader(["ch_tra", "en"], gpu=False)
    print("OCR 載入完成！\n")

    all_imgs = sorted([
        f for f in SKINS_DB.rglob("*")
        if f.suffix.lower() in IMG_EXTS and f.parent.parent == SKINS_DB
    ])
    total    = len(all_imgs)
    progress = load_progress()
    errors   = []

    print(f"共 {total} 張圖片，已完成 {len(progress)} 張\n")

    for i, img_path in enumerate(all_imgs, 1):
        key = str(img_path)

        if key in progress:
            print(f"[{i}/{total}] 跳過：{img_path.parent.name}/{img_path.name}")
            continue

        print(f"[{i}/{total}] {img_path.parent.name}/{img_path.name}", end="  →  ", flush=True)

        # OCR
        try:
            skin_name = extract_skin_name(reader, img_path)
            print(skin_name, end="  ", flush=True)
        except Exception as e:
            print(f"❌ OCR 錯誤：{e}")
            errors.append(key)
            continue

        # 裁切 + 重新命名
        hero_dir  = img_path.parent
        dest_path = unique_dest(hero_dir, skin_name)
        try:
            resize_crop(img_path, dest_path)
        except Exception as e:
            print(f"❌ 圖片錯誤：{e}")
            errors.append(key)
            continue

        if img_path.resolve() != dest_path.resolve():
            img_path.unlink()

        progress[key] = skin_name
        save_progress(progress)
        print(f"→ {dest_path.name}")

    print(f"\n完成！成功 {len(progress)} 張，失敗 {len(errors)} 張")
    if errors:
        print("失敗清單：")
        for e in errors:
            print(f"  {e}")
    input("\n按 Enter 關閉...")


if __name__ == "__main__":
    main()
