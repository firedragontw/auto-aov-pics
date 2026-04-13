"""
Auto OCR — 傳說對決造型偵測器
==============================
丟入帳號截圖，框選右下角造型區，自動辨識造型名稱並去重，
輸出可貼回主程式「文字自動偵測」框的純文字或 JSON。
"""

import streamlit as st
from PIL import Image, ImageEnhance, ImageDraw
import numpy as np
import json
from pathlib import Path

st.set_page_config(page_title="Auto OCR — AOV 造型偵測", layout="wide")
st.title("🔍 Auto OCR — 傳說對決造型偵測")
st.caption("上傳截圖 → 框選造型區 → 自動辨識 + 去重 → 複製結果貼回主程式")


# ── EasyOCR ───────────────────────────────────────────────────
@st.cache_resource(show_spinner="載入 OCR 模型（第一次約 1~2 分鐘）…")
def get_reader():
    import easyocr
    return easyocr.Reader(["ch_tra", "en"], gpu=False)


# ── 圖片增強 ──────────────────────────────────────────────────
def enhance(img: Image.Image, contrast, brightness, sharpness) -> Image.Image:
    img = img.convert("RGB")
    if contrast   != 1.0: img = ImageEnhance.Contrast(img).enhance(contrast)
    if brightness != 1.0: img = ImageEnhance.Brightness(img).enhance(brightness)
    if sharpness  != 1.0: img = ImageEnhance.Sharpness(img).enhance(sharpness)
    return img


# ── OCR ───────────────────────────────────────────────────────
_IGNORE = {
    "已擁有", "限時獲得", "立即獲得", "前往獲得",
    "購買", "預購", "確認", "取消", "返回",
    "造型", "英雄", "道具", "幻化", "背包",
    "商店", "活動", "全部", "覺醒",
    "坦克", "戰士", "刺客", "法師", "射手", "輔助",
    "推薦", "其他", "史詩", "傳說", "限定",
}

def is_noise(text: str) -> bool:
    if text in _IGNORE:                           return True
    if len(text) < 2:                             return True
    if text.isdigit():                            return True
    if text.isascii() and len(text) <= 2:         return True
    return False

def run_ocr(img: Image.Image, conf_threshold: float) -> list:
    arr     = np.array(img)
    results = get_reader().readtext(arr, detail=1, paragraph=False)
    out = []
    for _, text, conf in results:
        t = text.strip()
        if conf >= conf_threshold and t and not is_noise(t):
            out.append((t, round(conf, 2)))
    return out


# ── 裁切（百分比） ────────────────────────────────────────────
def crop_pct(img: Image.Image, x1, y1, x2, y2) -> Image.Image:
    w, h = img.size
    return img.crop((int(w*x1/100), int(h*y1/100),
                     int(w*x2/100), int(h*y2/100)))

def draw_box(img: Image.Image, x1, y1, x2, y2) -> Image.Image:
    vis  = img.copy().convert("RGB")
    draw = ImageDraw.Draw(vis)
    w, h = vis.size
    draw.rectangle(
        [int(w*x1/100), int(h*y1/100), int(w*x2/100), int(h*y2/100)],
        outline="red", width=4
    )
    return vis


# ═══════════════════════════════════════════════════════════════
# 側邊欄
# ═══════════════════════════════════════════════════════════════
st.sidebar.header("⚙️ 設定")

st.sidebar.subheader("📌 框選造型區（%）")
st.sidebar.caption("Point 1 = 左上角，Point 2 = 右下角")

col_p1, col_p2 = st.sidebar.columns(2)
with col_p1:
    st.markdown("**Point 1（左上）**")
    x1 = st.slider("X1", 0, 100, 12, key="x1")
    y1 = st.slider("Y1", 0, 100, 17, key="y1")
with col_p2:
    st.markdown("**Point 2（右下）**")
    x2 = st.slider("X2", 0, 100, 100, key="x2")
    y2 = st.slider("Y2", 0, 100, 100, key="y2")

# 確保 Point1 < Point2
x1, x2 = min(x1, x2), max(x1, x2)
y1, y2 = min(y1, y2), max(y1, y2)

st.sidebar.subheader("🎛️ 圖片增強")
contrast   = st.sidebar.slider("對比度",  0.5, 3.0, 1.3, 0.1)
brightness = st.sidebar.slider("亮度",    0.5, 2.0, 1.0, 0.1)
sharpness  = st.sidebar.slider("銳利度",  0.5, 3.0, 1.8, 0.1)

st.sidebar.subheader("🎯 OCR 信心門檻")
conf_thresh = st.sidebar.slider("最低信心值", 0.10, 0.90, 0.25, 0.05)

st.sidebar.markdown("---")
output_fmt = st.sidebar.radio("輸出格式", ["純文字（空格分隔）", "JSON 陣列"], index=0)


# ═══════════════════════════════════════════════════════════════
# 上傳
# ═══════════════════════════════════════════════════════════════
uploaded = st.file_uploader(
    "上傳截圖（可多張，相同框選設定套用全部）",
    type=["png", "jpg", "jpeg"],
    accept_multiple_files=True
)

if not uploaded:
    st.info("請上傳一張或多張帳號截圖。")
    st.stop()


# ── 紅框預覽 ──────────────────────────────────────────────────
st.markdown("### 🔲 框選預覽")
st.caption("確認紅框有蓋住所有造型名字再按辨識。只需對好第一張，其他張版面相同就會一起套用。")

preview_file = uploaded[0]
preview_file.seek(0)
preview_orig = Image.open(preview_file)
st.image(draw_box(preview_orig, x1, y1, x2, y2), use_container_width=True)


# ═══════════════════════════════════════════════════════════════
# 辨識
# ═══════════════════════════════════════════════════════════════
st.markdown("---")
run_btn = st.button("🚀 開始辨識全部圖片", type="primary", use_container_width=True)

if "ocr_results" not in st.session_state:
    st.session_state.ocr_results = []   # list of (fname, [(text, conf)])

if run_btn:
    if x1 >= x2 or y1 >= y2:
        st.error("框選範圍無效，請確認 X1 < X2 且 Y1 < Y2。")
    else:
        st.session_state.ocr_results = []
        prog = st.progress(0, text="辨識中…")

        for idx, uf in enumerate(uploaded):
            prog.progress(idx / len(uploaded), text=f"{uf.name} ({idx+1}/{len(uploaded)})")
            uf.seek(0)
            orig     = Image.open(uf)
            cropped  = crop_pct(orig, x1, y1, x2, y2)
            enhanced = enhance(cropped, contrast, brightness, sharpness)
            results  = run_ocr(enhanced, conf_thresh)
            st.session_state.ocr_results.append((uf.name, enhanced, results))

        prog.progress(1.0, text=f"完成！共處理 {len(uploaded)} 張")


# ═══════════════════════════════════════════════════════════════
# 顯示結果
# ═══════════════════════════════════════════════════════════════
if st.session_state.ocr_results:
    st.markdown("### 📄 各張結果")

    all_texts = []   # 全部（含重複）

    for fname, enhanced_img, results in st.session_state.ocr_results:
        texts = [t for t, _ in results]
        all_texts.extend(texts)

        with st.expander(f"{fname}  —  {len(texts)} 個", expanded=False):
            col_img, col_txt = st.columns([1, 1])
            with col_img:
                st.image(enhanced_img, caption="裁切 + 增強後", use_container_width=True)
            with col_txt:
                if results:
                    for text, conf in results:
                        st.markdown(f"- `{text}` （{conf}）")
                else:
                    st.warning("未偵測到文字，請嘗試調整增強參數或降低信心門檻。")

    # ── 去重彙總 ──────────────────────────────────────────────
    st.markdown("---")
    st.subheader("📋 彙總輸出（已自動去重）")

    seen   = set()
    unique = []
    for t in all_texts:
        if t not in seen:
            seen.add(t)
            unique.append(t)

    st.caption(f"全部 {len(all_texts)} 筆 → 去重後 **{len(unique)}** 筆")

    if output_fmt == "JSON 陣列":
        out_str = json.dumps(unique, ensure_ascii=False)
    else:
        out_str = " ".join(unique)

    st.code(out_str, language=None)
    st.caption("複製後貼到主程式「③ 文字自動偵測」框，點「自動勾選」即可")

    st.download_button(
        "⬇ 下載結果（.txt）",
        data=out_str.encode("utf-8"),
        file_name="ocr_result.txt",
        mime="text/plain",
    )

    with st.expander("💡 結果不準？調整建議"):
        st.markdown("""
**紅框沒蓋到所有名字**
→ 調整 Point 1/2 的 X、Y，讓紅框完整包住造型卡文字區

**辨識到奇怪雜字（已擁有、商店…）**
→ 提高「最低信心值」（試 0.35~0.5）

**漏掉正確的造型名**
→ 降低「最低信心值」或提高「對比度 + 銳利度」

**很多重複**
→ 正常，去重已自動處理，不影響結果
        """)
