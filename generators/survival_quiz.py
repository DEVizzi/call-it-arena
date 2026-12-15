"""
Call It Arena — Survival Quiz (`generators/survival_quiz.py`).

Replaces historical year trivia in Slot A rotation:
- Picks a curated real-world emergency scenario (rotating through `used_items` to avoid repeats).
- Displays a dramatic stylized illustration from `assets/survival/<id>.jpg` (with subtle Ken Burns
  slow zoom and a crisp procedural fallback if an image file is missing).
- Presents the urgent question and 4 stacked full-width A/B/C/D options (deterministically shuffled
  per seed), positioned cleanly above the 3-2-1 countdown zone (`y = 1388..1616`).
- Shows a shrinking tension timer bar + subtle mid-round hint, then highlights the right choice
  in green, dims fatal options in crimson, and reveals a concise explanation of why you survive.
"""

import hashlib
import random
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from PIL import Image, ImageDraw

from common.audio import SfxEvent, mix_master_audio
from common.branding import (
    ACCENT_BLUE,
    ACCENT_GREEN,
    ACCENT_RED,
    ACCENT_YELLOW,
    BASE_DIR,
    BG_COLOR,
    OUTPUT_DIR,
    TEXT_MUTED,
    TEXT_WHITE,
    VIDEO_FPS,
    VIDEO_HEIGHT,
    VIDEO_WIDTH,
    get_font,
)
from common.render import (
    FFmpegFramePipe,
    add_countdown_and_reveal_sfx,
    apply_standard_hud,
    draw_centered_text,
)
from common.season_theme import SeasonTheme, blend_rgb, draw_beveled_panel, render_radial_backdrop
from common.tts import build_standard_voice_cues

SURVIVAL_ASSETS_DIR = BASE_DIR / "assets" / "survival"
OPTION_LABELS = ("A", "B", "C", "D")
OPTION_ACCENTS = (ACCENT_YELLOW, (64, 198, 255), (255, 132, 52), (186, 118, 255))

SURVIVAL_THEME = SeasonTheme(
    season=2,
    edition_key="survival_alert",
    edition_name="SURVIVAL ALERT",
    is_classic=False,
    bg_outer=(12, 8, 12),
    bg_center=(42, 16, 20),
    court_line=(64, 28, 32),
    court_accent=(126, 48, 52),
    panel_bg=(24, 14, 18),
    panel_bg_alt=(34, 20, 26),
    panel_win_row=(20, 68, 44),
    panel_border=(102, 46, 52),
    primary_accent=(255, 192, 48),
    secondary_accent=(238, 52, 62),
    win_accent=(38, 224, 138),
    text_muted=(206, 178, 182),
    marble_palette=(ACCENT_YELLOW, ACCENT_BLUE, ACCENT_GREEN, ACCENT_RED),
    obstacle_remap={},
    court_pattern="classic",
)

SURVIVAL_SCENARIOS: List[Dict[str, Any]] = [
    {
        "id": "falling_elevator",
        "topic": "Falling Elevator",
        "category": "URBAN DANGER",
        "threat": "EXTREME",
        "question": "Your elevator cable snaps and it plunges. What do you do?",
        "options": [
            "Jump right before impact",
            "Lie flat on your back, cover your head",
            "Stand upright and lock your knees",
            "Crouch tightly in a corner",
        ],
        "correct_index": 1,
        "hint": "Focus on spreading the crash force across your body.",
        "why": "Lying flat distributes impact force evenly. You cannot out-jump fall speed and risk hitting the ceiling.",
        "spoken_hook": "Your elevator cable just snapped! What do you do?",
        "spoken_reveal": "Lie flat on your back and cover your head to spread the impact!",
    },
    {
        "id": "rip_current",
        "topic": "Rip Current",
        "category": "OCEAN HAZARD",
        "threat": "HIGH",
        "question": "A strong rip current pulls you out to sea. What do you do?",
        "options": [
            "Swim straight back toward shore",
            "Dive underwater and hold your breath",
            "Swim parallel to the shoreline",
            "Tread water and splash nonstop",
        ],
        "correct_index": 2,
        "hint": "Rip currents are fast, but usually very narrow.",
        "why": "Fighting it straight back drains your strength. Swim sideways out of the channel, then angle back to shore.",
        "spoken_hook": "A rip current drags you out to sea! What do you do?",
        "spoken_reveal": "Swim parallel to the shoreline to escape the narrow current!",
    },
    {
        "id": "sinking_car",
        "topic": "Sinking Car",
        "category": "WATER ESCAPE",
        "threat": "EXTREME",
        "question": "Your car plunges into deep water. What is your first move?",
        "options": [
            "Wait for the cabin to fill completely",
            "Kick out the front windshield",
            "Unbuckle and open or break a side window",
            "Call emergency services from inside",
        ],
        "correct_index": 2,
        "hint": "You only have about 30 to 60 seconds before pressure locks doors.",
        "why": "Unbuckle and escape through a side window immediately. Waiting risks drowning, and windshields are laminated.",
        "spoken_hook": "Your car just plunged into deep water! What do you do first?",
        "spoken_reveal": "Unbuckle and get out a side window right away!",
    },
    {
        "id": "grease_fire",
        "topic": "Grease Fire",
        "category": "HOME FIRE",
        "threat": "HIGH",
        "question": "A frying pan erupts in a fierce grease fire. What do you do?",
        "options": [
            "Splash a pot of water onto it",
            "Throw flour across the flames",
            "Carry the burning pan outside",
            "Turn off heat and slide a metal lid on",
        ],
        "correct_index": 3,
        "hint": "Think about cutting off oxygen without splashing hot oil.",
        "why": "A metal lid smothers the flames safely. Water boils instantly and blasts burning oil across the kitchen.",
        "spoken_hook": "A frying pan erupts in a grease fire! What do you do?",
        "spoken_reveal": "Turn off the heat and slide a metal lid on to cut off oxygen!",
    },
    {
        "id": "hair_standing_lightning",
        "topic": "Lightning Strike",
        "category": "STORM DANGER",
        "threat": "EXTREME",
        "question": "During a storm, your hair suddenly stands up. What do you do?",
        "options": [
            "Run under the nearest tall tree",
            "Lie completely flat on the ground",
            "Rush into a sturdy building or hard-top car",
            "Hold up an umbrella to block the strike",
        ],
        "correct_index": 2,
        "hint": "Standing hair means a strike is seconds away — no open spot is safe.",
        "why": "Get straight inside a fully enclosed building or hard-top metal car. Never shelter beneath trees or lie flat.",
        "spoken_hook": "Caught in a storm and your hair stands up! What do you do?",
        "spoken_reveal": "Rush straight into a sturdy building or hard-top car!",
    },
    {
        "id": "car_brakes_fail",
        "topic": "Brake Failure",
        "category": "ROAD CRISIS",
        "threat": "EXTREME",
        "question": "Your brakes fail completely going downhill. What do you do?",
        "options": [
            "Turn off the ignition key immediately",
            "Slam the gear straight into Park",
            "Downshift and pull the handbrake slowly",
            "Press the gas harder to steer faster",
        ],
        "correct_index": 2,
        "hint": "Use engine resistance without locking your steering wheel.",
        "why": "Downshifting slows you with engine braking, and easing the handbrake avoids a spinout. Keep the ignition on.",
        "spoken_hook": "Your brakes fail on a steep downhill road! What do you do?",
        "spoken_reveal": "Downshift to a lower gear and ease the handbrake slowly!",
    },
    {
        "id": "quicksand",
        "topic": "Quicksand Trap",
        "category": "WILDERNESS",
        "threat": "MEDIUM",
        "question": "You are sinking waist-deep in wet quicksand. What do you do?",
        "options": [
            "Lean back slowly to spread your weight",
            "Yank one leg straight up as hard as you can",
            "Jump repeatedly to break the suction",
            "Lean forward onto your hands and knees",
        ],
        "correct_index": 0,
        "hint": "Your body is actually less dense than quicksand.",
        "why": "You cannot drown easily in quicksand. Lean back to float and slowly wiggle one leg free at a time.",
        "spoken_hook": "You are sinking waist-deep in quicksand! What do you do?",
        "spoken_reveal": "Lean back slowly to float and gently wiggle your legs free!",
    },
    {
        "id": "grizzly_attack",
        "topic": "Grizzly Attack",
        "category": "WILDLIFE",
        "threat": "EXTREME",
        "question": "A defensive grizzly knocks you down. What do you do?",
        "options": [
            "Sprint downhill as soon as you can",
            "Lie flat on your stomach, protect your neck",
            "Climb the closest thin pine tree",
            "Roll onto your back and yell nonstop",
        ],
        "correct_index": 1,
        "hint": "A defensive grizzly wants to end a perceived threat, not hunt you.",
        "why": "Play dead face down with hands behind your neck and legs spread so it cannot flip you. Stay still until it leaves.",
        "spoken_hook": "A defensive grizzly bear knocks you down! What do you do?",
        "spoken_reveal": "Lie flat on your stomach and cover your neck until it leaves!",
    },
    {
        "id": "choking_alone",
        "topic": "Choking Alone",
        "category": "MEDICAL",
        "threat": "EXTREME",
        "question": "You are completely alone and choking hard. What do you do?",
        "options": [
            "Drink a tall glass of cold water",
            "Press your belly hard against a chair back",
            "Slap the back of your own neck",
            "Lie flat on the floor to calm down",
        ],
        "correct_index": 1,
        "hint": "You need sudden upward air pressure from beneath your ribs.",
        "why": "Thrust your upper abdomen inward and upward against a sturdy chair back or counter edge to force the object out.",
        "spoken_hook": "You are home alone and suddenly choking! What do you do?",
        "spoken_reveal": "Drive your upper belly hard against a sturdy chair back!",
    },
    {
        "id": "smoky_room_fire",
        "topic": "House Fire Smoke",
        "category": "HOME FIRE",
        "threat": "EXTREME",
        "question": "Thick black smoke fills the hall in a house fire. What do you do?",
        "options": [
            "Stand tall and sprint through fast",
            "Open every window you pass",
            "Stay low and crawl beneath the smoke",
            "Hide inside a closed bedroom closet",
        ],
        "correct_index": 2,
        "hint": "Hot air and toxic fumes always move in one direction.",
        "why": "Heat and deadly smoke rise first. Cooler, cleaner, more visible air stays close to the floor.",
        "spoken_hook": "Thick smoke fills your hallway during a fire! What do you do?",
        "spoken_reveal": "Stay low and crawl beneath the smoke to the exit!",
    },
    {
        "id": "earthquake_indoors",
        "topic": "Indoor Earthquake",
        "category": "DISASTER",
        "threat": "EXTREME",
        "question": "A violent earthquake hits while you are indoors. What do you do?",
        "options": [
            "Stand inside the nearest doorway",
            "Sprint outside into the street",
            "Take the elevator down right away",
            "Drop, cover under a sturdy table, hold on",
        ],
        "correct_index": 3,
        "hint": "Most injuries happen from falling glass and flying objects.",
        "why": "Drop to hands and knees, cover your head under sturdy furniture, and hold on. Doorways are not stronger.",
        "spoken_hook": "A violent earthquake hits while you are indoors! What do you do?",
        "spoken_reveal": "Drop, take cover under a sturdy table, and hold on!",
    },
    {
        "id": "shark_encounter",
        "topic": "Shark Encounter",
        "category": "OCEAN HAZARD",
        "threat": "HIGH",
        "question": "A shark circles close and swims toward you. What do you do?",
        "options": [
            "Splash hard and swim straight away",
            "Play dead and float face down",
            "Keep eye contact and back away calmly",
            "Dive straight down to the seabed",
        ],
        "correct_index": 2,
        "hint": "Fast splashing makes you look like an injured fish.",
        "why": "Sharks prefer surprise. Keep eye contact, stay vertical, back away slowly, and target eyes or gills only if bitten.",
        "spoken_hook": "A shark turns and swims straight at you! What do you do?",
        "spoken_reveal": "Keep eye contact and back away calmly without splashing!",
    },
    {
        "id": "gas_leak",
        "topic": "Home Gas Leak",
        "category": "HOME HAZARD",
        "threat": "EXTREME",
        "question": "You enter your home and smell strong rotten eggs. What do you do?",
        "options": [
            "Flip on a light switch to inspect",
            "Call for help right beside the stove",
            "Leave right away without touching switches",
            "Light a match to spot the leak",
        ],
        "correct_index": 2,
        "hint": "Rotten eggs means leaking gas — even a tiny spark is lethal.",
        "why": "Evacuate immediately without flipping switches, plugging devices, or calling indoors. Call from far outside.",
        "spoken_hook": "You walk home and smell a strong gas leak! What do you do?",
        "spoken_reveal": "Leave immediately without touching a single switch or flame!",
    },
    {
        "id": "downed_power_line",
        "topic": "Live Power Line",
        "category": "ELECTRICAL",
        "threat": "EXTREME",
        "question": "A snapped live power line falls onto your car. What do you do?",
        "options": [
            "Step out carefully, one foot first",
            "Stay inside and call emergency services",
            "Push the wire off with a wet stick",
            "Open the door and hop to the curb",
        ],
        "correct_index": 1,
        "hint": "Touching the car and the ground at once completes the circuit.",
        "why": "Unless the car catches fire, stay inside and wait for power shutoff. Stepping out risks lethal ground voltage.",
        "spoken_hook": "A live power line falls onto your car! What do you do?",
        "spoken_reveal": "Stay inside your car and call emergency services!",
    },
    {
        "id": "falling_through_ice",
        "topic": "Thin Ice Fall",
        "category": "COLD DANGER",
        "threat": "EXTREME",
        "question": "You plunge through thin ice into freezing water. What do you do?",
        "options": [
            "Push straight down on the ice edge",
            "Calm breath, kick flat, roll onto the ice",
            "Dive under to find a wider opening",
            "Take off all your wet clothes first",
        ],
        "correct_index": 1,
        "hint": "Face back the way you came — that ice already held you.",
        "why": "Control cold shock, kick horizontal to slide your chest onto the ice, then roll far away to spread your weight.",
        "spoken_hook": "You just fell through thin ice! What do you do?",
        "spoken_reveal": "Calm your breathing, kick flat to slide out, then roll away!",
    },
    {
        "id": "severe_bleeding",
        "topic": "Embedded Glass",
        "category": "FIRST AID",
        "threat": "HIGH",
        "question": "A sharp glass shard is stuck deep in a wound. What do you do?",
        "options": [
            "Pull the glass straight out quickly",
            "Scrub and rinse it with hot water",
            "Leave it in and press firmly around it",
            "Pack ice cubes straight inside the cut",
        ],
        "correct_index": 2,
        "hint": "That stuck object could be acting like a plug right now.",
        "why": "Pulling it out can trigger much worse bleeding. Leave it in place, press around the edges, and seek urgent care.",
        "spoken_hook": "A piece of glass is stuck deep in a cut! What do you do?",
        "spoken_reveal": "Leave it in place and apply firm pressure around the edges!",
    },
    {
        "id": "tsunami_receding",
        "topic": "Receding Ocean",
        "category": "DISASTER",
        "threat": "EXTREME",
        "question": "At the beach, the ocean suddenly pulls far back. What do you do?",
        "options": [
            "Walk out to film the dry seabed",
            "Swim past the first small ripple",
            "Move immediately to high ground inland",
            "Wait behind a wooden beach shack",
        ],
        "correct_index": 2,
        "hint": "A sudden vanished tide is one of nature's loudest warnings.",
        "why": "A rapidly receding ocean warns of an incoming tsunami. Do not wait for sirens — move uphill and inland fast.",
        "spoken_hook": "The ocean suddenly pulls far back from shore! What do you do?",
        "spoken_reveal": "Move immediately inland and up to high ground!",
    },
    {
        "id": "avalanche_buried",
        "topic": "Avalanche",
        "category": "ALPINE HAZARD",
        "threat": "EXTREME",
        "question": "An avalanche sweeps you up and starts to slow. What do you do?",
        "options": [
            "Pin both arms straight at your sides",
            "Cup a hand over your mouth for an air pocket",
            "Yell loudly to alert rescuers right away",
            "Stay limp and wait for it to stop",
        ],
        "correct_index": 1,
        "hint": "Moving snow freezes almost solid the second it stops.",
        "why": "Settled avalanche snow sets like concrete. Creating an air pocket around your mouth buys vital breathing time.",
        "spoken_hook": "An avalanche catches you and starts to stop! What do you do?",
        "spoken_reveal": "Cup a hand over your mouth to build a breathing air pocket!",
    },
    {
        "id": "lost_in_desert",
        "topic": "Desert Stranded",
        "category": "WILDERNESS",
        "threat": "HIGH",
        "question": "Stranded in a blazing desert with scarce water. What do you do?",
        "options": [
            "Refuse to drink even a single sip",
            "Drink your own urine to rehydrate",
            "Rest in shade by day, move at dawn or dusk",
            "Hike nonstop at noon to escape sooner",
        ],
        "correct_index": 2,
        "hint": "Preserve sweat first — midday heat drains water rapidly.",
        "why": "Stay shaded through peak heat, drink when thirsty, and travel in cooler hours. Urine worsens dehydration.",
        "spoken_hook": "You are stranded in a blazing hot desert! What do you do?",
        "spoken_reveal": "Rest in the shade by day and travel at dawn or dusk!",
    },
    {
        "id": "jellyfish_sting",
        "topic": "Box Jellyfish",
        "category": "OCEAN HAZARD",
        "threat": "HIGH",
        "question": "A box jellyfish stings your leg at the beach. What do you do?",
        "options": [
            "Pour fresh tap water over the sting",
            "Rub the skin hard with dry sand",
            "Rinse generously with vinegar, get help",
            "Have someone urinate on the skin",
        ],
        "correct_index": 2,
        "hint": "The goal is stopping unfired stingers from releasing more venom.",
        "why": "Vinegar deactivates unfired box jellyfish stingers. Fresh water, sand, and urine make them inject more venom.",
        "spoken_hook": "A box jellyfish just stung your leg! What do you do?",
        "spoken_reveal": "Rinse generously with vinegar and seek medical help!",
    },
    {
        "id": "snakebite_trail",
        "topic": "Venomous Bite",
        "category": "WILDLIFE",
        "threat": "HIGH",
        "question": "A venomous snake bites your leg on a trail. What do you do?",
        "options": [
            "Cut the bite and suck out the venom",
            "Tie a tight tourniquet above the wound",
            "Stay calm, keep the limb still, get help",
            "Sprint back to the trailhead nonstop",
        ],
        "correct_index": 2,
        "hint": "A racing heartbeat spreads venom much faster.",
        "why": "Stay calm and keep the bitten limb still while getting medical aid. Cutting, sucking, or tourniquets add harm.",
        "spoken_hook": "A venomous snake bites your leg on a hike! What do you do?",
        "spoken_reveal": "Stay calm, keep the limb still, and get medical help!",
    },
    {
        "id": "crowd_crush",
        "topic": "Crowd Crush",
        "category": "URBAN DANGER",
        "threat": "EXTREME",
        "question": "You are caught in a surging crowd crush. What do you do?",
        "options": [
            "Push straight backward against the flow",
            "Drop down and curl into a tight ball",
            "Hold a boxer's guard, drift diagonally out",
            "Bend down to grab your dropped phone",
        ],
        "correct_index": 2,
        "hint": "Protect your chest space so your lungs can still expand.",
        "why": "Keep your arms up in front of your ribs, stay on your feet, move with the surge, and angle toward an exit edge.",
        "spoken_hook": "You are trapped in a surging crowd crush! What do you do?",
        "spoken_reveal": "Hold a boxer's guard and move diagonally toward the edge!",
    },
    {
        "id": "bee_swarm",
        "topic": "Bee Swarm",
        "category": "WILDLIFE",
        "threat": "MEDIUM",
        "question": "An angry swarm of bees starts chasing you. What do you do?",
        "options": [
            "Jump underwater into a nearby pond",
            "Run in a straight line to enclosed shelter",
            "Freeze completely still until they go",
            "Swat wildly at the bees around your face",
        ],
        "correct_index": 1,
        "hint": "Bees release alarm scents when crushed and wait above water.",
        "why": "Cover your face and sprint straight into a building or car. Swatting angers more bees and ponds trap you.",
        "spoken_hook": "An angry swarm of bees is chasing you! What do you do?",
        "spoken_reveal": "Run in a straight line straight into an enclosed shelter!",
    },
    {
        "id": "flash_flood_road",
        "topic": "Flash Flood",
        "category": "ROAD CRISIS",
        "threat": "HIGH",
        "question": "Fast brown floodwater covers the road ahead. What do you do?",
        "options": [
            "Floor the gas and speed straight across",
            "Follow closely behind a pickup truck",
            "Turn around and take another route",
            "Deflate your tires for extra grip",
        ],
        "correct_index": 2,
        "hint": "Moving water is far heavier and stronger than it looks.",
        "why": "Just 12 inches of rushing water can float a car, and 2 feet can sweep away SUVs. Turn around, don't drown.",
        "spoken_hook": "Fast floodwater covers the road ahead! What do you do?",
        "spoken_reveal": "Turn around and find another route! Never drive through floods.",
    },
]


def _seed_to_int(seed_str: str) -> int:
    return int(hashlib.sha256(seed_str.encode("utf-8")).hexdigest()[:12], 16)


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> List[str]:
    words = text.split()
    lines: List[str] = []
    cur = ""
    for w in words:
        test = f"{cur} {w}".strip()
        bb = draw.textbbox((0, 0), test, font=font)
        if (bb[2] - bb[0]) <= max_width or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _fit_wrapped(
    draw: ImageDraw.ImageDraw,
    text: str,
    max_width: int,
    max_lines: int,
    sizes: Sequence[int],
    bold: bool = True,
) -> Tuple[Any, List[str]]:
    for sz in sizes:
        fnt = get_font(sz, bold=bold)
        lines = _wrap_text(draw, text, fnt, max_width)
        if len(lines) <= max_lines:
            return fnt, lines
    fnt = get_font(sizes[-1], bold=bold)
    lines = _wrap_text(draw, text, fnt, max_width)[:max_lines]
    return fnt, lines


def _render_fallback_scene(scenario: Dict[str, Any], size: Tuple[int, int] = (960, 540)) -> Image.Image:
    """Crisp offline fallback artwork used only if `assets/survival/<id>.jpg` is missing."""
    w, h = size
    img = render_radial_backdrop(SURVIVAL_THEME, w, h, focus_xy=(w * 0.5, h * 0.45))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([18, 18, w - 18, h - 18], radius=24, outline=ACCENT_YELLOW, width=5)
    # Warning triangle emblem
    cx, cy = w // 2, h // 2 - 48
    tri = [(cx, cy - 82), (cx - 94, cy + 74), (cx + 94, cy + 74)]
    draw.polygon(tri, fill=ACCENT_YELLOW, outline=TEXT_WHITE, width=4)
    draw.rectangle([cx - 10, cy - 34, cx + 10, cy + 20], fill=(22, 12, 14))
    draw.ellipse([cx - 11, cy + 32, cx + 11, cy + 54], fill=(22, 12, 14))
    draw_centered_text(draw, scenario["category"].upper(), cx, cy + 98, get_font(34, bold=True), fill=ACCENT_YELLOW)
    draw_centered_text(draw, scenario["topic"].upper(), cx, cy + 142, get_font(56, title=True), fill=TEXT_WHITE)
    return img


def load_scenario_image(scenario: Dict[str, Any], assets_dir: Path = SURVIVAL_ASSETS_DIR) -> Tuple[Image.Image, bool]:
    """Loads `assets/survival/<id>.jpg` (or `.png`), returning `(rgb_image, is_illustrated)`."""
    sid = str(scenario["id"])
    for ext in (".jpg", ".jpeg", ".png", ".webp"):
        path = assets_dir / f"{sid}{ext}"
        if path.exists():
            try:
                return Image.open(path).convert("RGB"), True
            except Exception:
                continue
    return _render_fallback_scene(scenario), False


def _crop_ken_burns(src: Image.Image, target_w: int, target_h: int, progress: float, max_zoom: float = 1.09) -> Image.Image:
    """Center-crops `src` to `target_w x target_h` aspect ratio with a smooth slow zoom."""
    sw, sh = src.size
    zoom = 1.0 + (max_zoom - 1.0) * max(0.0, min(1.0, progress))
    target_ratio = target_w / float(target_h)
    if sw / float(sh) >= target_ratio:
        crop_h = sh / zoom
        crop_w = crop_h * target_ratio
    else:
        crop_w = sw / zoom
        crop_h = crop_w / target_ratio
    left = (sw - crop_w) * 0.5
    top = (sh - crop_h) * 0.5
    return src.crop((left, top, left + crop_w, top + crop_h)).resize((target_w, target_h), Image.Resampling.BILINEAR)


def pick_survival_scenario(seed: str, used_items: Optional[List[str]] = None) -> Dict[str, Any]:
    """Deterministically picks a survival scenario, exhausting all entries before repeating."""
    rng = random.Random(_seed_to_int(seed))
    used_survival = [str(u) for u in (used_items or []) if str(u).startswith("survival_")]
    keep_recent = max(0, len(SURVIVAL_SCENARIOS) - 1)
    recent = set(used_survival[-keep_recent:]) if keep_recent else set()
    available = [s for s in SURVIVAL_SCENARIOS if f"survival_{s['id']}" not in recent] or list(SURVIVAL_SCENARIOS)
    return rng.choice(available)


def generate_survival_quiz_video(
    seed: str,
    output_dir: Path = OUTPUT_DIR,
    used_items: Optional[List[str]] = None,
    wildcard: Optional[Dict[str, str]] = None,
    scenario_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Renders a 23-second (1080x1920 @ 30fps) Survival Quiz video with an illustrated scenario,
    4 stacked A/B/C/D options, mid-round hint, 3-2-1 countdown, and survival explanation reveal.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(_seed_to_int(f"{seed}|opts"))

    if scenario_id:
        matches = [s for s in SURVIVAL_SCENARIOS if s["id"] == scenario_id]
        if not matches:
            raise ValueError(f"Unknown survival scenario_id: {scenario_id}")
        scenario = matches[0]
    else:
        scenario = pick_survival_scenario(seed, used_items)

    # Shuffle option order deterministically so the right answer moves across A/B/C/D
    indexed_opts = list(enumerate(scenario["options"]))
    rng.shuffle(indexed_opts)
    shuffled_texts = [txt for _, txt in indexed_opts]
    correct_idx = next(i for i, (orig_i, _) in enumerate(indexed_opts) if orig_i == int(scenario["correct_index"]))
    correct_letter = OPTION_LABELS[correct_idx]
    correct_text = shuffled_texts[correct_idx]

    total_duration = 23.0
    total_frames = int(total_duration * VIDEO_FPS)
    hint_start_sec = 8.0
    countdown_start_sec = 14.5
    reveal_start_sec = 17.5
    outro_start_sec = 21.0

    sfx_events: List[SfxEvent] = [
        SfxEvent(timestamp_sec=hint_start_sec, kind="tick", gain=0.65, pitch_shift=1.12),
    ]
    add_countdown_and_reveal_sfx(sfx_events, countdown_start_sec, reveal_start_sec)

    voice_cues = build_standard_voice_cues(
        hook_text=str(scenario["spoken_hook"]),
        countdown_time=countdown_start_sec,
        reveal_time=reveal_start_sec,
        reveal_text=f"Option {correct_letter}! {scenario['spoken_reveal']}",
        outro_time=outro_start_sec,
        output_dir=output_dir / "tts_cache",
        outro_text="Did you survive? Comment A, B, C, or D!",
    )

    audio_wav_path = output_dir / f"survival_quiz_{seed}.wav"
    mix_master_audio(
        duration_sec=total_duration,
        output_wav_path=audio_wav_path,
        sfx_events=sfx_events,
        voice_cues=voice_cues,
        bgm_track_name="quiz_tension_cc0.wav",
        bgm_volume=0.16,
    )

    output_mp4_path = output_dir / f"survival_quiz_{seed}.mp4"
    wildcard_tuple = (
        (wildcard["country_label"], wildcard["username"])
        if wildcard and wildcard.get("country_label") and wildcard.get("username")
        else None
    )

    base_bg = render_radial_backdrop(SURVIVAL_THEME, VIDEO_WIDTH, VIDEO_HEIGHT, focus_xy=(540.0, 620.0))
    src_img, _is_illus = load_scenario_image(scenario)
    img_w, img_h = 880, 420
    img_x, img_y = (VIDEO_WIDTH - img_w) // 2, 362
    cx = VIDEO_WIDTH // 2
    threat = str(scenario.get("threat", "HIGH")).upper()
    threat_col = ACCENT_RED if threat == "EXTREME" else (ACCENT_YELLOW if threat == "HIGH" else (64, 198, 255))

    # Pre-compute wrapped text layouts once
    probe_draw = ImageDraw.Draw(base_bg.copy())
    q_font, q_lines = _fit_wrapped(probe_draw, str(scenario["question"]), 860, 2, (46, 42, 38, 34, 30), bold=True)
    opt_layouts = [
        _fit_wrapped(probe_draw, txt, 760, 2, (38, 34, 31, 28, 25), bold=True)
        for txt in shuffled_texts
    ]
    hint_font, hint_lines = _fit_wrapped(probe_draw, f"HINT: {scenario['hint']}", 840, 2, (32, 28, 25), bold=True)
    why_font, why_lines = _fit_wrapped(probe_draw, str(scenario["why"]), 840, 3, (34, 30, 27), bold=False)

    with FFmpegFramePipe(output_mp4_path, audio_wav_path) as pipe:
        for f_idx in range(total_frames):
            t_sec = f_idx / float(VIDEO_FPS)
            revealed = t_sec >= reveal_start_sec
            in_countdown = countdown_start_sec <= t_sec < reveal_start_sec

            frame = base_bg.copy()
            draw = ImageDraw.Draw(frame)

            # 1. Scenario image frame (y = 354..790) with smooth slow Ken Burns zoom
            border_col = ACCENT_GREEN if revealed else (ACCENT_RED if in_countdown else SURVIVAL_THEME.primary_accent)
            draw_beveled_panel(
                draw,
                (img_x - 10, img_y - 10, img_x + img_w + 10, img_y + img_h + 10),
                radius=24,
                fill=SURVIVAL_THEME.panel_bg,
                outer_border=border_col,
                outer_width=5,
                inner_border=SURVIVAL_THEME.panel_border,
            )
            zoom_prog = min(1.0, t_sec / reveal_start_sec)
            crop = _crop_ken_burns(src_img, img_w, img_h, zoom_prog)
            frame.paste(crop, (img_x, img_y))

            # Threat badge tucked inside top-left corner of scenario frame
            badge_txt = f"THREAT: {threat}" if not revealed else f"SAFE CHOICE: {correct_letter}"
            badge_fill = ACCENT_GREEN if revealed else threat_col
            bfnt = get_font(22, bold=True)
            bbb = draw.textbbox((0, 0), badge_txt, font=bfnt)
            bw = (bbb[2] - bbb[0]) + 28
            draw.rounded_rectangle([img_x + 14, img_y + 14, img_x + 14 + bw, img_y + 50], radius=10, fill=badge_fill)
            draw_centered_text(draw, badge_txt, img_x + 14 + bw // 2, img_y + 19, bfnt, fill=(14, 12, 16))

            # 2. Urgent question panel (y = 798..934)
            draw_beveled_panel(
                draw,
                (70, 798, VIDEO_WIDTH - 70, 934),
                radius=20,
                fill=SURVIVAL_THEME.panel_bg,
                outer_border=SURVIVAL_THEME.secondary_accent if not revealed else ACCENT_GREEN,
                outer_width=3,
                inner_border=SURVIVAL_THEME.panel_border,
            )
            q_line_h = q_font.size + 10
            q_start_y = 866 - (len(q_lines) * q_line_h) // 2
            for li, ln in enumerate(q_lines):
                draw_centered_text(draw, ln, cx, q_start_y + li * q_line_h, q_font, fill=TEXT_WHITE)

            # 3. Four stacked full-width A/B/C/D option cards (y = 950..1365 — strictly above countdown at y = 1388)
            card_x0, card_x1 = 70, VIDEO_WIDTH - 70
            card_h = 94
            card_gap = 13
            top_y = 950
            for idx in range(4):
                oy = top_y + idx * (card_h + card_gap)
                is_win = revealed and idx == correct_idx
                is_wrong = revealed and idx != correct_idx
                if is_win:
                    bg_c = (18, 78, 46)
                    bd_c = ACCENT_GREEN
                    pill_c = ACCENT_GREEN
                    txt_c = TEXT_WHITE
                elif is_wrong:
                    bg_c = (32, 14, 18)
                    bd_c = (96, 36, 42)
                    pill_c = (118, 40, 46)
                    txt_c = (156, 132, 136)
                else:
                    bg_c = SURVIVAL_THEME.panel_bg_alt
                    bd_c = OPTION_ACCENTS[idx]
                    pill_c = OPTION_ACCENTS[idx]
                    txt_c = TEXT_WHITE

                draw.rounded_rectangle([card_x0, oy, card_x1, oy + card_h], radius=18, fill=bg_c, outline=bd_c, width=4 if is_win else 3)
                # Letter pill
                px0, py0, px1, py1 = card_x0 + 16, oy + 14, card_x0 + 84, oy + card_h - 14
                draw.rounded_rectangle([px0, py0, px1, py1], radius=12, fill=pill_c)
                lfnt = get_font(44, title=True)
                lbb = draw.textbbox((0, 0), OPTION_LABELS[idx], font=lfnt)
                draw_centered_text(draw, OPTION_LABELS[idx], (px0 + px1) // 2,
                                   (py0 + py1) // 2 - (lbb[3] - lbb[1]) // 2 - lbb[1], lfnt, fill=BG_COLOR)

                # Option text (vertically centered, 1-2 lines)
                ofnt, olines = opt_layouts[idx]
                olh = ofnt.size + 6
                oy_txt = oy + card_h // 2 - (len(olines) * olh) // 2
                for li, ln in enumerate(olines):
                    draw.text((card_x0 + 106, oy_txt + li * olh), ln, font=ofnt, fill=txt_c)

                # Drawn vector checkmark on winning row / small X on wrong rows after reveal
                if is_win:
                    mx, my = card_x1 - 44, oy + card_h // 2
                    draw.ellipse([mx - 20, my - 20, mx + 20, my + 20], fill=ACCENT_GREEN)
                    draw.line([(mx - 9, my + 1), (mx - 2, my + 8), (mx + 10, my - 7)], fill=BG_COLOR, width=5)
                elif is_wrong:
                    mx, my = card_x1 - 44, oy + card_h // 2
                    draw.line([(mx - 9, my - 9), (mx + 9, my + 9)], fill=(158, 56, 62), width=4)
                    draw.line([(mx - 9, my + 9), (mx + 9, my - 9)], fill=(158, 56, 62), width=4)

            # 4. Lower zone (y = 1388..1616): tension/hint bar before countdown, explanation card after reveal
            if revealed:
                draw_beveled_panel(
                    draw,
                    (70, 1390, VIDEO_WIDTH - 70, 1612),
                    radius=22,
                    fill=(18, 44, 34),
                    outer_border=ACCENT_GREEN,
                    outer_width=4,
                    inner_border=(42, 112, 78),
                    top_accent=ACCENT_GREEN,
                )
                draw_centered_text(
                    draw,
                    f"SURVIVAL ANSWER: OPTION {correct_letter}",
                    cx,
                    1408,
                    get_font(44, title=True),
                    fill=ACCENT_YELLOW,
                )
                wlh = why_font.size + 9
                wy_start = 1528 - (len(why_lines) * wlh) // 2
                for li, ln in enumerate(why_lines):
                    draw_centered_text(draw, ln, cx, wy_start + li * wlh, why_font, fill=TEXT_WHITE)
            elif not in_countdown:
                # Tension progress bar + hint (y = 1394..1498 — safely above 0..2s CTA banner at y = 1518)
                draw.rounded_rectangle([70, 1394, VIDEO_WIDTH - 70, 1498], radius=18,
                                       fill=SURVIVAL_THEME.panel_bg, outline=SURVIVAL_THEME.panel_border, width=2)
                if t_sec >= hint_start_sec:
                    hlh = hint_font.size + 6
                    hy_start = 1446 - (len(hint_lines) * hlh) // 2
                    for li, ln in enumerate(hint_lines):
                        draw_centered_text(draw, ln, cx, hy_start + li * hlh, hint_font, fill=ACCENT_YELLOW)
                else:
                    rem_frac = max(0.0, 1.0 - (t_sec / countdown_start_sec))
                    draw_centered_text(draw, "THINK FAST  •  TIME TO DECIDE", cx, 1410,
                                       get_font(24, bold=True), fill=TEXT_MUTED)
                    bx0, bx1 = 114, VIDEO_WIDTH - 114
                    draw.rounded_rectangle([bx0, 1450, bx1, 1474], radius=12, fill=(42, 22, 26))
                    fill_w = max(16, int((bx1 - bx0) * rem_frac))
                    bar_col = blend_rgb(ACCENT_RED, ACCENT_YELLOW, rem_frac)
                    draw.rounded_rectangle([bx0, 1450, bx0 + fill_w, 1474], radius=12, fill=bar_col)

            apply_standard_hud(
                frame=frame,
                t_sec=t_sec,
                total_duration=total_duration,
                series_badge=f"SURVIVAL TEST · {scenario['category']}",
                hook_title="WOULD YOU SURVIVE?",
                subtitle_line="Comment A, B, C, or D before 0!",
                countdown_start_sec=countdown_start_sec,
                reveal_start_sec=reveal_start_sec,
                wildcard_info=wildcard_tuple,
                voice_cues=voice_cues,
                footer_credit="Stylized illustration • General emergency safety info",
                theme=SURVIVAL_THEME,
            )
            pipe.write_frame(frame)

    if audio_wav_path.exists():
        audio_wav_path.unlink()

    return {
        "format": "survival_quiz",
        "seed": seed,
        "video_path": output_mp4_path,
        "duration_sec": total_duration,
        "winner": f"Option {correct_letter}: {correct_text}",
        "correct_letter": correct_letter,
        "scenario_id": scenario["id"],
        "topic_short": scenario["topic"],
        "category": scenario["category"],
        "question": scenario["question"],
        "quiz_item_id": f"survival_{scenario['id']}",
        "series_short": "Survival Quiz",
        "reveal_timestamp_sec": reveal_start_sec,
        "comment_question": (
            f"Did you survive? Comment A, B, C, or D — would you really have picked {correct_letter}? 👇"
        ),
    }
