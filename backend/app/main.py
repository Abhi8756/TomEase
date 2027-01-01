"""
TomEase API: leaf disease detection with a heatmap, advice, scan history,
plots, alerts and a small community board.
"""
import asyncio
import os
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Dict, List, Optional

from dotenv import load_dotenv

# Local development reads backend/.env. In production the host sets the variables.
load_dotenv()

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .advice import get_advice
from .auth import get_current_user, router as auth_router
from .community import router as community_router
from .database import database
from .models import InvalidImageError, ModelService
from .plots import router as plots_router
from .storage import DatabaseStorage
from .utils import augment_scan_details, calculate_distance, get_recommendations

MAX_UPLOAD_BYTES = 15 * 1024 * 1024
ALERT_RADIUS_KM = 10.0

model_service = ModelService()
storage = DatabaseStorage()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await database.connect()
    model_service.load()    # fail the deploy, not the first user, if the model is missing
    yield
    await database.disconnect()


app = FastAPI(
    title="TomEase API",
    description="Tomato leaf disease detection with Grad-CAM heatmaps",
    version="2.0.0",
    redirect_slashes=False,
    lifespan=lifespan,
)

frontend_origins = [o.strip().rstrip("/") for o in os.getenv("FRONTEND_ORIGINS", "").split(",") if o.strip()]
frontend_origins += ["https://tom-ease-five.vercel.app", "http://localhost:5173", "http://127.0.0.1:5173"]

# Sign-in uses a bearer token, not cookies, so credentialed CORS is not needed.
app.add_middleware(
    CORSMiddleware,
    allow_origins=frontend_origins,
    allow_origin_regex=r"https://tom-ease[a-z0-9-]*\.vercel\.app",
    allow_methods=["*"],
    allow_headers=["*"],
    max_age=3600,
)

app.include_router(auth_router)
app.include_router(plots_router)
app.include_router(community_router)


class PredictionResponse(BaseModel):
    scan_id: str
    disease: str
    confidence: float
    confidence_calibrated: float
    gradcam_url: str
    severity: str
    recommendations: List[str]
    cause: str
    prevention: List[str]
    remedy: str
    remedy_natural: List[str]
    remedy_chemical: List[str]
    sources: List[Dict]
    confidence_note: str
    requires_human_review: bool
    is_reliable: bool
    warning: Optional[str] = None
    timestamp: str
    image_uri: str


@app.api_route("/", methods=["GET", "HEAD"])
async def root():
    return {"service": "TomEase API", "status": "healthy", "model_version": model_service.get_version()}


# Uptime monitors call this every few minutes. Keep it free of database queries,
# otherwise they would stop the free database from ever going to sleep.
@app.api_route("/health", methods=["GET", "HEAD"])
async def health_check():
    return {
        "status": "healthy",
        "model_loaded": model_service.is_loaded(),
        "model_version": model_service.get_version(),
        "database": "connected" if database.is_connected() else "disconnected",
    }


async def trigger_regional_alerts(disease: str, source_plot_id: str):
    """Warn owners of plots near a plot where disease was detected."""
    plots = await database.get_all_plots()
    source = next((p for p in plots if p["id"] == source_plot_id), None)
    if not source or source["latitude"] is None:
        return

    for plot in plots:
        if plot["id"] == source_plot_id or plot["latitude"] is None:
            continue
        distance = calculate_distance(source["latitude"], source["longitude"], plot["latitude"], plot["longitude"])
        if distance <= ALERT_RADIUS_KM:
            message = (f"⚠️ Alert: {disease.replace('_', ' ')} has been detected within "
                       f"{distance:.1f}km of your plot '{plot['name']}'.")
            alert_type = "danger" if disease in ["Late_Blight", "TYLCV"] else "warning"
            await database.create_alert(plot["user_id"], message, source_plot_id, alert_type)


@app.post("/predict", response_model=PredictionResponse)
async def predict_disease(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    plot_id: Optional[str] = Form(None),
    current_user: dict = Depends(get_current_user),
):
    """Diagnose one tomato leaf photo (JPEG, PNG or WebP)."""
    if plot_id and not await database.get_plot_by_id(plot_id, current_user["id"]):
        raise HTTPException(404, "Plot not found")

    image_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(image_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Image is too large. The limit is 15 MB.")

    try:
        result = await model_service.predict(image_bytes)
    except InvalidImageError as e:
        raise HTTPException(400, str(e))

    is_reliable, warning = model_service.check_reliability(result)
    scan_id = str(uuid.uuid4())
    gradcam_url = await storage.upload_gradcam(result["gradcam"], scan_id)
    image_url = await storage.upload_image(result["image"], scan_id)

    await database.save_prediction(
        scan_id=scan_id,
        disease=result["disease"],
        confidence=result["confidence_calibrated"],
        confidence_calibrated=result["confidence_calibrated"],
        model_version=model_service.get_version(),
        plot_id=plot_id,
        user_id=current_user["id"],
        image_url=image_url,
        is_reliable=is_reliable,
        warning=warning,
        severity=result["severity"],
    )
    if plot_id and is_reliable and result["disease"] != "Healthy":
        background_tasks.add_task(trigger_regional_alerts, result["disease"], plot_id)

    advice = get_advice(result["disease"])
    return PredictionResponse(
        scan_id=scan_id,
        disease=result["disease"],
        # Both fields carry the calibrated value: clients show whichever they read.
        confidence=result["confidence_calibrated"],
        confidence_calibrated=result["confidence_calibrated"],
        gradcam_url=gradcam_url,
        severity=result["severity"],
        recommendations=get_recommendations(result["disease"]),
        cause=advice["cause"],
        prevention=advice["prevention"],
        remedy=advice["remedy"],
        remedy_natural=advice["remedy_natural"],
        remedy_chemical=advice["remedy_chemical"],
        sources=advice["sources"],
        confidence_note=advice["confidence_note"],
        requires_human_review=advice["requires_human_review"],
        is_reliable=is_reliable,
        warning=warning,
        timestamp=datetime.utcnow().isoformat() + "Z",
        image_uri=image_url,
    )


@app.get("/storage/{kind}/{name}")
async def get_stored_file(kind: str, name: str):
    """Scan photos and heatmaps. The random scan id in the name keeps them unguessable."""
    data = await asyncio.to_thread(storage.read, kind, name)
    if data is None:
        raise HTTPException(404, "File not found")
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=31536000, immutable"})


@app.get("/model/info")
async def get_model_info():
    meta = model_service.meta
    return {
        "version": model_service.get_version(),
        "uploaded_at": "initial",
        "accuracy_field": meta.get("accuracy_field"),
        "field_test_images": meta.get("field_test_images"),
        "total_scans": await database.get_total_scans(),
    }


@app.get("/analytics/recent-scans")
async def get_recent_scans(limit: int = 50, current_user: dict = Depends(get_current_user)):
    """The signed-in user's own scans, newest first."""
    scans = await database.get_recent_scans(current_user["id"], max(1, min(limit, 200)))
    return {"scans": [augment_scan_details(scan) for scan in scans]}


@app.get("/alerts")
async def get_alerts(current_user: dict = Depends(get_current_user)):
    return await database.get_user_alerts(current_user["id"])


@app.post("/alerts/{alert_id}/read")
async def mark_alert_read(alert_id: int, current_user: dict = Depends(get_current_user)):
    if not await database.mark_alert_read(alert_id, current_user["id"]):
        raise HTTPException(404, "Alert not found")
    return {"status": "success"}
