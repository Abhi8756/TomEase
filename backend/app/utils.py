import math
from typing import List

from .advice import ADVICE, get_advice


def get_recommendations(disease: str) -> List[str]:
    """Short action list for each disease."""
    recommendations = {
        "Healthy": [
            "No treatment needed",
            "Keep checking your plants every week",
            "Maintain proper watering and fertilisation",
        ],
        "Early_Blight": [
            "Remove and destroy infected leaves",
            "Apply a protectant fungicide such as chlorothalonil or copper",
            "Improve air circulation around plants",
            "Avoid overhead watering",
        ],
        "Late_Blight": [
            "Act immediately: this disease spreads very fast",
            "Remove and destroy infected plants",
            "Apply a protectant fungicide to healthy plants",
            "Tell your local extension officer and nearby growers",
        ],
        "Leaf_Mold": [
            "Reduce humidity around plants",
            "Improve ventilation",
            "Remove infected leaves",
            "Apply a fungicide labelled for leaf mold",
        ],
        "Septoria": [
            "Pick off spotted lower leaves",
            "Apply a protectant fungicide such as chlorothalonil or copper",
            "Mulch to stop soil splashing onto leaves",
            "Rotate crops",
        ],
        "TYLCV": [
            "No cure: remove infected plants",
            "Control whiteflies",
            "Use reflective mulch to repel whiteflies",
            "Plant tolerant varieties next season",
        ],
    }
    return recommendations.get(disease, ["Consult an agricultural expert"])


def augment_scan_details(scan: dict) -> dict:
    """Add the fields the clients expect to a stored scan."""
    disease = scan.get("disease") or "Healthy"
    scan["gradcam_url"] = f"/storage/gradcams/{scan['scan_id']}.jpg"
    scan["severity"] = scan.get("severity") or "Unknown"
    scan["recommendations"] = get_recommendations(disease)
    scan["image_uri"] = scan.get("image_url")
    if disease in ADVICE:
        scan.update(get_advice(disease))    # so saved scans show the same advice as new ones
    return scan


def calculate_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distance in km between two GPS coordinates (Haversine formula)."""
    if None in (lat1, lon1, lat2, lon2):
        return float("inf")

    radius = 6371.0
    lat1, lon1, lat2, lon2 = map(math.radians, (lat1, lon1, lat2, lon2))
    a = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * radius * math.atan2(math.sqrt(a), math.sqrt(1 - a))
