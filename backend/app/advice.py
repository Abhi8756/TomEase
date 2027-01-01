"""
Pre-written disease advice, one entry per class the model can predict.

Every statement was checked against the documents in
backend/storage/docs/tomato_rag on 2027-01-01. Pesticide doses are left out on
purpose: users should follow the product label and local extension advice.
If you edit a line, check it against the cited source.
"""
from typing import Any, Dict, List


def _source(sid: str, citation: str, page: str) -> Dict[str, str]:
    return {"id": sid, "citation": citation, "page": page}


def _cornell_guide(sid: str, page: str) -> Dict[str, str]:
    return _source(sid, "McGrath, Managing Tomato Diseases Successfully, Cornell University (updated 2021)", page)


def _early_septoria(sid: str, page: str) -> Dict[str, str]:
    return _source(sid, "Cornell Cooperative Extension, Early Blight and Septoria Leaf Spot of Tomato", page)


ADVICE: Dict[str, Dict[str, Any]] = {
    "Early_Blight": {
        "cause": (
            "Early blight is caused by the fungus Alternaria solani. It starts as small dark spots on the "
            "oldest, lowest leaves. Spots grow with rings like a target, often with a thin yellow halo. It is "
            "favoured by 75-85 F (24-29 C) and high humidity. The fungus survives for at least a year in old "
            "vines and spreads when rain or irrigation splashes spores."
        ),
        "prevention": [
            "Rotate: do not grow tomatoes in the same field for at least 2 years.",
            "Keep leaves dry: use drip irrigation, trellis plants and line rows up with the prevailing wind.",
            "Space plants for good air flow and control weeds.",
            "Check plants at least once a week, starting with the lowest leaves.",
            "Destroy crop debris promptly after harvest.",
        ],
        "remedy_natural": [
            "Remove diseased and fallen leaves.",
            "Organic options include copper products and Bacillus subtilis products.",
        ],
        "remedy_chemical": [
            "Fungicides work best when started before or at the first symptoms and repeated weekly.",
            "Protectants such as chlorothalonil or mancozeb are commonly used; alternate between FRAC groups "
            "to slow resistance.",
        ],
        "sources": [_early_septoria("S1", "1-2"), _cornell_guide("S2", "1-6")],
    },
    "Late_Blight": {
        "cause": (
            "Late blight is caused by Phytophthora infestans, a water mould. It makes dark lesions on leaves "
            "and stems, with white fuzz in damp weather. It thrives with wet leaves at 60-70 F (15-21 C), can "
            "travel several miles on the wind and can destroy a whole field. It is an emergency."
        ),
        "prevention": [
            "Plant resistant varieties where available. In trials in Bengaluru, Arka Abhed (Ph-2 and Ph-3 "
            "genes) showed much less late blight.",
            "Bury or destroy infected fruit and potato tubers; do not leave cull piles.",
            "Rotate away from tomato, potato and related crops for 3 years.",
            "Keep leaves dry with drip irrigation, trellising and wind-aligned rows.",
            "Scout low, shaded and hedgerow areas first, and follow local late blight alerts.",
        ],
        "remedy_natural": [
            "If it is limited to a few spots, remove those plants and their healthy neighbours at once.",
            "Report suspected late blight to your local extension officer.",
            "Organic options such as copper work as protection, not as a cure.",
        ],
        "remedy_chemical": [
            "Start a preventive fungicide programme early; this disease is extremely hard to control once it "
            "is detected.",
            "Ask your extension officer which products are registered locally. Targeted late blight "
            "fungicides are usually mixed with a protectant.",
        ],
        "sources": [
            _source("S1", "Cornell CALS, Tomato and Potato Late Blight factsheet", "1-2"),
            _cornell_guide("S2", "2, 5-6"),
            _source("S3", "Sandeep Kumar et al., Journal of Horticultural Sciences 17(2), 2022", "411-416"),
        ],
    },
    "Septoria": {
        "cause": (
            "Septoria leaf spot is caused by the fungus Septoria lycopersici. It makes many small round spots "
            "with dark edges and grey or tan centres, usually first on older leaves near the ground after "
            "fruit set. It can strip as many leaves as early blight. Nightshade, horse nettle and Jimson weed "
            "also carry it."
        ),
        "prevention": [
            "Rotate away from tomatoes for at least 2 years.",
            "Remove nightshade-family weeds around the crop.",
            "Keep leaves dry: drip irrigation, or water early so foliage dries fast.",
            "Use clean transplants and space plants for good air flow.",
            "Destroy crop debris after harvest.",
        ],
        "remedy_natural": [
            "Pick off spotted leaves early, but never more than a third of the plant's leaves.",
            "Copper sprays are the main organic option.",
        ],
        "remedy_chemical": [
            "Apply a protectant such as chlorothalonil or mancozeb before the disease spreads.",
            "Alternate between FRAC groups to slow resistance.",
        ],
        "sources": [
            _early_septoria("S1", "2"),
            _cornell_guide("S2", "5-6"),
            _source("S3", "University of Minnesota Extension, Tomato leaf spot diseases", "2"),
        ],
    },
    "Leaf_Mold": {
        "cause": (
            "Leaf mold is caused by the fungus Passalora fulva (also called Fulvia fulva or Cladosporium "
            "fulvum). Pale yellow spots appear on top of the leaf with olive-brown velvety mould underneath, "
            "oldest leaves first. It is mainly a problem in greenhouses and high tunnels, where humidity "
            "above 85% favours it."
        ),
        "prevention": [
            "Lower humidity: ventilate greenhouses and tunnels, and keep nights warm enough to avoid dew.",
            "Use drip irrigation and avoid wetting leaves.",
            "Space, stake and prune plants so air moves through them.",
            "Try resistant varieties on a small scale first; resistance does not cover every strain.",
            "Disinfect stakes and structures, and remove crop residue at the end of the season.",
        ],
        "remedy_natural": [
            "Improve air flow and reduce humidity straight away.",
            "Copper products labelled for organic use give some control.",
        ],
        "remedy_chemical": [
            "Fungicides work best before infection; repeat as the label directs and alternate chemical "
            "families.",
            "Check that the product label allows use in greenhouses or tunnels.",
        ],
        "sources": [
            _source("S1", "University of Minnesota Extension, Tomato leaf mold", "1-4"),
            _cornell_guide("S2", "6"),
        ],
    },
    "TYLCV": {
        "cause": (
            "Tomato yellow leaf curl virus is spread by the sweetpotato whitefly (Bemisia tabaci). A whitefly "
            "that picks up the virus can pass it on for the rest of its life. Infected plants cannot be cured."
        ),
        "prevention": [
            "Use virus-free transplants and tolerant varieties; tolerant does not mean immune.",
            "Cover nursery beds with insect-proof netting (50 mesh).",
            "Use silver (metalized) mulch to repel whiteflies; it works less well when whiteflies are very "
            "numerous.",
            "Clear crop residue promptly after harvest, and control weeds that host whiteflies.",
        ],
        "remedy_natural": [
            "Remove and destroy infected plants.",
            "Yellow sticky traps help you monitor and trap whiteflies.",
        ],
        "remedy_chemical": [
            "Insecticides target the whitefly, not the virus.",
            "Rotate insecticide groups: resistance to some, including imidacloprid, has been recorded.",
            "Ask your extension officer which whitefly products are registered locally.",
        ],
        "sources": [
            _source("S1", "Smith and De Marchi, UF/IFAS Extension ENY2111, 2024", "3-5"),
            _source("S2", "Parameshwari et al., Plant Science Today 12(2), 2025 (a related leaf curl virus)", "3"),
            _source("S3", "Shanmugam et al., Horticulturae 10, 766, 2024 (a related leaf curl virus)", "6"),
        ],
    },
    "Healthy": {
        "cause": "No sign of the five diseases this app checks for was found. Keep monitoring your plants.",
        "prevention": [
            "Check plants at least once a week, especially the lowest leaves.",
            "Keep leaves dry with drip irrigation and wind-aligned rows.",
            "Rotate tomatoes with unrelated crops, leaving at least 2 years.",
            "Destroy crop debris after harvest.",
            "Keep a record of which diseases have occurred on your farm.",
        ],
        "remedy_natural": [],
        "remedy_chemical": [],
        "sources": [_cornell_guide("S1", "1-2")],
    },
}

CONFIDENCE_NOTE = "General guidance from university extension and research sources. Not a substitute for local advice."


def get_advice(disease: str) -> Dict[str, Any]:
    """Advice fields for one class, in the shape the API returns."""
    entry = ADVICE[disease]
    chemicals: List[str] = entry["remedy_chemical"]
    return {
        **entry,
        "remedy": " ".join(entry["remedy_natural"]),
        "confidence_note": CONFIDENCE_NOTE,
        "requires_human_review": bool(chemicals),
    }
