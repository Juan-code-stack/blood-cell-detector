<<<<<<< HEAD
"""
app.py — Streamlit web application for blood cell detection.

Uses the blood_detector_model.pt YOLO checkpoint to detect and classify
cells in peripheral blood smear images.

Deploy on Streamlit Cloud by pointing it at the GitHub repo.
"""

from __future__ import annotations

import streamlit as st
import numpy as np
from pathlib import Path
from collections import Counter
from PIL import Image, ImageDraw, ImageFont

# ── Paths ────────────────────────────────────────────────────────────────────
ROOT = Path(__file__).parent
MODEL_PATH = ROOT / "blood_detector_model.pt"
TEST_IMAGES_DIR = ROOT / "test_images"

# ── Constants ────────────────────────────────────────────────────────────────
WBC_SUBTYPES = {"Neutrophil", "Lymphocyte", "Monocyte", "Eosinophil", "Basophil"}

# RGB colors for PIL drawing (matching predict.py scheme)
COLORS_RGB = {
    "RBC":        (220,  50,  50),
    "Platelets":  ( 50, 200,  80),
    "Neutrophil": ( 60, 120, 255),
    "Lymphocyte": ( 60, 120, 255),
    "Monocyte":   ( 60, 120, 255),
    "Eosinophil": ( 60, 120, 255),
    "Basophil":   ( 60, 120, 255),
}

# ── Page configuration ───────────────────────────────────────────────────────
st.set_page_config(
    page_title="Blood Cell Detector",
    page_icon="🔬",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Custom CSS ───────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');

html, body, [class*="css"] { font-family: 'Inter', sans-serif; }

.main-header {
    background: linear-gradient(135deg, #1a1a2e 0%, #16213e 50%, #0f3460 100%);
    padding: 2rem 2.5rem;
    border-radius: 16px;
    margin-bottom: 2rem;
    border: 1px solid rgba(255,255,255,0.05);
    box-shadow: 0 8px 32px rgba(0,0,0,0.3);
}
.main-header h1 {
    color: #e0e0ff; font-size: 2.2rem; font-weight: 700;
    margin: 0 0 0.3rem 0; letter-spacing: -0.5px;
}
.main-header p {
    color: #8892b0; font-size: 1.05rem; margin: 0; font-weight: 300;
}

.stat-card {
    background: linear-gradient(135deg, #1e1e30 0%, #252545 100%);
    border: 1px solid rgba(255,255,255,0.06);
    border-radius: 12px; padding: 1.2rem 1.5rem;
    text-align: center;
    box-shadow: 0 4px 15px rgba(0,0,0,0.2);
    transition: transform 0.2s ease;
}
.stat-card:hover { transform: translateY(-2px); }
.stat-card .stat-value {
    font-size: 2.2rem; font-weight: 700; margin: 0; line-height: 1.2;
}
.stat-card .stat-label {
    font-size: 0.85rem; color: #8892b0; margin: 0.3rem 0 0 0;
    font-weight: 400; text-transform: uppercase; letter-spacing: 1px;
}
.stat-rbc .stat-value      { color: #dc3232; }
.stat-platelets .stat-value { color: #32c850; }
.stat-wbc .stat-value       { color: #3c78ff; }
.stat-total .stat-value     { color: #e0e0ff; }

.legend-item { display:flex; align-items:center; gap:10px; padding:6px 0; }
.legend-dot  { width:14px; height:14px; border-radius:50%; flex-shrink:0; }

.custom-divider {
    height: 1px;
    background: linear-gradient(90deg, transparent, rgba(255,255,255,0.1), transparent);
    margin: 1.5rem 0;
}

.empty-state {
    text-align: center; padding: 3rem 1rem; color: #8892b0;
}
.empty-state .icon  { font-size: 3rem; margin-bottom: 0.5rem; }
.empty-state .label { font-size: 1.1rem; }

section[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #0d1117 0%, #161b22 100%);
}
</style>
""", unsafe_allow_html=True)


# ── Helpers ──────────────────────────────────────────────────────────────────
@st.cache_resource
def load_model():
    """Load the YOLO model once and cache it across reruns."""
    from ultralytics import YOLO
    return YOLO(str(MODEL_PATH))


def _get_font(size: int = 14) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Try system TrueType fonts, fall back to PIL default."""
    for fp in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arial.ttf",
    ):
        try:
            return ImageFont.truetype(fp, size)
        except (OSError, IOError):
            continue
    return ImageFont.load_default()


def annotate_image(pil_img: Image.Image, results) -> Image.Image:
    """Draw bounding boxes and labels on a copy of *pil_img*."""
    annotated = pil_img.copy()
    draw = ImageDraw.Draw(annotated)
    font = _get_font(12)

    r = results[0]
    boxes   = r.boxes.xyxy.cpu().numpy()
    classes = r.boxes.cls.cpu().numpy().astype(int)
    confs   = r.boxes.conf.cpu().numpy()
    names   = r.names

    for (x1, y1, x2, y2), cls_id, conf in zip(boxes, classes, confs):
        name  = names[cls_id]
        color = COLORS_RGB.get(name, (200, 200, 200))

        # Bounding box
        draw.rectangle([x1, y1, x2, y2], outline=color, width=2)

        # Label background + text
        label = f"{name} {conf:.0%}"
        bbox  = draw.textbbox((0, 0), label, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        ly = y1 - th - 6
        if ly < 0:
            ly = y1 + 4
        draw.rectangle([x1, ly, x1 + tw + 8, ly + th + 4], fill=color)
        draw.text((x1 + 4, ly + 1), label, fill=(255, 255, 255), font=font)

    return annotated


def compute_stats(results) -> dict:
    """Return a summary dict from YOLO results."""
    r = results[0]
    classes = r.boxes.cls.cpu().numpy().astype(int)
    confs   = r.boxes.conf.cpu().numpy()
    names   = r.names

    counts = Counter(names[c] for c in classes)

    rbc      = counts.get("RBC", 0)
    platelet = counts.get("Platelets", 0)
    wbc      = sum(counts.get(s, 0) for s in WBC_SUBTYPES)
    wbc_bk   = {s: counts[s] for s in WBC_SUBTYPES if counts.get(s, 0) > 0}

    return dict(
        total=len(classes),
        rbc=rbc,
        platelets=platelet,
        wbc_total=wbc,
        wbc_breakdown=wbc_bk,
        avg_conf=float(np.mean(confs)) if len(confs) else 0.0,
    )


def _stat_card(value, label, css_class):
    st.markdown(
        f'<div class="stat-card {css_class}">'
        f'<p class="stat-value">{value}</p>'
        f'<p class="stat-label">{label}</p></div>',
        unsafe_allow_html=True,
    )


# ── Sidebar ──────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("### ⚙️ Detection Settings")
    conf_threshold = st.slider(
        "Confidence threshold", 0.05, 0.80, 0.25, 0.05,
        help="Lower → more detections (may include false positives). Recommended 0.20–0.35.",
    )
    iou_threshold = st.slider(
        "IoU threshold (NMS)", 0.30, 0.90, 0.70, 0.05,
        help="Controls overlap suppression between boxes.",
    )

    st.markdown('<div class="custom-divider"></div>', unsafe_allow_html=True)
    st.markdown("### 🎨 Color Legend")
    st.markdown(
        '<div class="legend-item"><div class="legend-dot" style="background:#dc3232"></div>'
        "<span>RBC (Red Blood Cells)</span></div>"
        '<div class="legend-item"><div class="legend-dot" style="background:#32c850"></div>'
        "<span>Platelets</span></div>"
        '<div class="legend-item"><div class="legend-dot" style="background:#3c78ff"></div>'
        "<span>WBC (White Blood Cells)</span></div>",
        unsafe_allow_html=True,
    )

    st.markdown('<div class="custom-divider"></div>', unsafe_allow_html=True)
    st.markdown("### ℹ️ About")
    st.markdown(
        "**Model:** YOLO26m  \n"
        "**Classes:** 7 (RBC, Platelets, 5 WBC subtypes)  \n"
        "**Input:** 640 × 640  \n"
        "**mAP@50:** 0.875"
    )
    st.caption("⚠️ For research use only. Not validated for clinical diagnosis.")


# ── Header ───────────────────────────────────────────────────────────────────
st.markdown(
    '<div class="main-header">'
    "<h1>🔬 Blood Cell Detector</h1>"
    "<p>AI-powered detection and classification of cells in peripheral blood smear images</p>"
    "</div>",
    unsafe_allow_html=True,
)

# ── Image input ──────────────────────────────────────────────────────────────
uploaded_file = st.file_uploader(
    "Upload a blood smear image",
    type=["png", "jpg", "jpeg"],
    help="Supported: PNG, JPG, JPEG. Best results with Giemsa-stained brightfield smears.",
)

# Example images (shown only when nothing is uploaded)
use_example = False
example_path = None

if uploaded_file is None and TEST_IMAGES_DIR.exists():
    example_images = sorted(TEST_IMAGES_DIR.glob("*.png"))
    if example_images:
        st.markdown("**Or try an example image:**")
        cols = st.columns(min(len(example_images), 6))
        for i, img_path in enumerate(example_images):
            with cols[i]:
                st.image(
                    Image.open(img_path),
                    caption=img_path.stem.replace("_", " ").title(),
                    use_container_width=True,
                )
                if st.button("Use this", key=f"example_{i}"):
                    use_example = True
                    example_path = img_path

# ── Resolve the image to process ────────────────────────────────────────────
img_to_process: Image.Image | None = None
if uploaded_file is not None:
    img_to_process = Image.open(uploaded_file).convert("RGB")
elif use_example and example_path is not None:
    img_to_process = Image.open(example_path).convert("RGB")

# ── Run detection ────────────────────────────────────────────────────────────
if img_to_process is not None:
    st.markdown('<div class="custom-divider"></div>', unsafe_allow_html=True)

    with st.spinner("🔍 Analyzing blood smear…"):
        model = load_model()
        results = model.predict(
            source=np.array(img_to_process),
            conf=conf_threshold,
            iou=iou_threshold,
            imgsz=640,
            save=False,
            verbose=False,
        )
        annotated_img = annotate_image(img_to_process, results)
        stats = compute_stats(results)

    # ── Stat cards ───────────────────────────────────────────────────────────
    st.markdown("### 📊 Detection Results")
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        _stat_card(stats["total"], "Total Cells", "stat-total")
    with c2:
        _stat_card(stats["rbc"], "Red Blood Cells", "stat-rbc")
    with c3:
        _stat_card(stats["wbc_total"], "White Blood Cells", "stat-wbc")
    with c4:
        _stat_card(stats["platelets"], "Platelets", "stat-platelets")

    st.markdown("")

    # ── Side-by-side images ──────────────────────────────────────────────────
    col_l, col_r = st.columns(2)
    with col_l:
        st.markdown("**Original Image**")
        st.image(img_to_process, use_container_width=True)
    with col_r:
        st.markdown("**Detected Cells**")
        st.image(annotated_img, use_container_width=True)

    # ── WBC differential breakdown ──────────────────────────────────────────
    if stats["wbc_breakdown"]:
        st.markdown("#### 🔬 WBC Differential")
        sorted_wbc = sorted(stats["wbc_breakdown"].items(), key=lambda x: -x[1])
        wbc_cols = st.columns(len(sorted_wbc))
        for i, (subtype, count) in enumerate(sorted_wbc):
            with wbc_cols[i]:
                st.metric(subtype, count)

    # ── Footer info ──────────────────────────────────────────────────────────
    st.markdown(
        f'<div style="text-align:center;color:#8892b0;margin-top:1rem;font-size:0.85rem;">'
        f"Average confidence: <strong>{stats['avg_conf']:.1%}</strong> · "
        f"Threshold: <strong>{conf_threshold:.0%}</strong> · "
        f"IoU: <strong>{iou_threshold:.2f}</strong>"
        f"</div>",
        unsafe_allow_html=True,
    )
else:
    # Empty state
    st.markdown(
        '<div class="empty-state">'
        '<p class="icon">🩸</p>'
        '<p class="label">Upload a blood smear image or select an example above to begin analysis</p>'
        "</div>",
        unsafe_allow_html=True,
    )
=======
import streamlit as st
import cv2
import numpy as np
from PIL import Image
from collections import Counter
from ultralytics import YOLO

# Page config
st.set_page_config(page_title="Blood Cell Detector", layout="wide", page_icon="🩸")

st.title("🩸 Blood Cell Detector")
st.write("Upload a peripheral blood smear image to detect and classify cells.")

# Constants
PT_PATH = "blood_detector_model.pt"
WBC_SUBTYPES = {"Neutrophil", "Lymphocyte", "Monocyte", "Eosinophil", "Basophil"}
COLOR_RBC = (0, 0, 255) # BGR
COLOR_PLATELETS = (0, 200, 0) # BGR
COLOR_WBC = (255, 80, 0) # BGR

@st.cache_resource
def load_model():
    return YOLO(PT_PATH)

def color_for(name: str) -> tuple[int, int, int]:
    if name == "RBC":
        return COLOR_RBC
    if name == "Platelets":
        return COLOR_PLATELETS
    if name in WBC_SUBTYPES:
        return COLOR_WBC
    return (200, 200, 200)

def annotate(img, boxes_xyxy, classes, names):
    font = cv2.FONT_HERSHEY_SIMPLEX
    fs, ft, bt = 0.4, 1, 1
    for (x1, y1, x2, y2), c in zip(boxes_xyxy, classes):
        name = names[int(c)]
        col = color_for(name)
        x1, y1, x2, y2 = map(int, (x1, y1, x2, y2))
        cv2.rectangle(img, (x1, y1), (x2, y2), col, bt)
        (tw, th), _ = cv2.getTextSize(name, font, fs, ft)
        ly = y1 - 2
        if ly - th - 2 < 0:
            ly = y1 + th + 4
        cv2.rectangle(img, (x1, ly - th - 2), (x1 + tw + 2, ly + 1), col, -1)
        cv2.putText(img, name, (x1 + 1, ly - 1), font, fs,
                    (255, 255, 255), ft, cv2.LINE_AA)
    return img

try:
    model = load_model()
except Exception as e:
    st.error(f"Failed to load model: {e}")
    st.stop()

# Sidebar for controls
st.sidebar.header("Inference Settings")
conf_threshold = st.sidebar.slider("Confidence Threshold", 0.0, 1.0, 0.15, 0.05)
iou_threshold = st.sidebar.slider("IOU Threshold", 0.0, 1.0, 0.70, 0.05)

st.sidebar.markdown("---")
st.sidebar.markdown("**Note:** Adjust the confidence threshold to filter out false positives. Default is 0.15.")

uploaded_file = st.file_uploader("Choose an image...", type=["jpg", "jpeg", "png"])

if uploaded_file is not None:
    # Convert uploaded file to OpenCV image
    file_bytes = np.asarray(bytearray(uploaded_file.read()), dtype=np.uint8)
    img_bgr = cv2.imdecode(file_bytes, 1)
    
    if img_bgr is None:
        st.error("Failed to read image")
    else:
        st.subheader("Results")
        col1, col2 = st.columns([2, 1])
        
        with st.spinner("Analyzing image..."):
            results = model.predict(
                source=img_bgr,
                conf=conf_threshold,
                iou=iou_threshold,
                imgsz=640,
                save=False,
                verbose=False
            )
            r = results[0]
            boxes = r.boxes.xyxy.cpu().numpy()
            classes = r.boxes.cls.cpu().numpy().astype(int)
            names = r.names
            
            img_annotated = img_bgr.copy()
            annotate(img_annotated, boxes, classes, names)
            
            # Convert BGR to RGB for Streamlit displaying
            img_rgb = cv2.cvtColor(img_annotated, cv2.COLOR_BGR2RGB)
            
            # Count the detections
            counts = Counter(names[int(c)] for c in classes)
            
        with col1:
            st.image(img_rgb, caption="Annotated Image", use_container_width=True)
            
        with col2:
            st.write("### Detection Counts")
            if not counts:
                st.write("No cells detected.")
            else:
                for cls_name in sorted(counts.keys()):
                    st.metric(label=cls_name, value=counts[cls_name])
            
            st.markdown("---")
            st.write(f"**Total Objects Detected:** {len(boxes)}")
>>>>>>> 9f711b7951f8dc22d56157039d65da61c4d49e7d
