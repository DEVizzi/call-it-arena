"""
Call It Arena — Real Newtonian Compressive-Stress Physics Engine & Anti-Stall QA (`common/stress_physics.py`).

Enforces true physical laws + engine-level anti-stall reliability for every container-break mechanism:
- Fixed physics substep `PHYSICS_SUB_DT = 1/240s` so fast headless pre-render validation
  matches full 60 FPS renders cleanly.
- A ball NEVER splits from a free single open-air bounce or while resting on a static anvil (`ANVIL_CTYPE`).
- ONLY moving `KINEMATIC` crushers (`TOOL_CTYPE_BASE+`) register `pinch_tool` & `tool_imp`.
- `AntiStallWatchdog` monitors spawn cadence & rolling average velocity every `0.25s`, firing
  targeted upward/inward unstick impulses + brief mechanism torque reversal if balls stall in dead pockets.
- `validate_sim_qa` enforces strict pre-render acceptance criteria (real shatter, max stall <= 3.0s,
  final ball count >= threshold, zero escapes, runtime inside target window).
"""

from dataclasses import dataclass, field
import math
import random
from typing import Any, Dict, List, Optional, Tuple

import pymunk

BALL_CTYPE = 10
WALL_CTYPE = 11
ANVIL_CTYPE = 12
TABLE_CTYPE = 13
TOOL_CTYPE_BASE = 20

CAT_BALL = 1 << 0
CAT_WALL = 1 << 1
CAT_TOOL = 1 << 2
CAT_TABLE = 1 << 3
CAT_DEBRIS = 1 << 4

# Unified fixed substep so headless 30 FPS pre-pass (8 substeps) and 60 FPS render (4 substeps)
# integrate identically!
PHYSICS_HZ = 240
PHYSICS_SUB_DT = 1.0 / float(PHYSICS_HZ)


@dataclass
class StressBall:
    body: pymunk.Body
    shape: pymunk.Circle
    team: int  # -1 = white starter, 0..N-1 = colour/style index
    radius: float
    stress: float = 0.0
    visual_stress: float = 0.0  # 0..1 glow/squash indicator
    last_split_t: float = -5.0
    # Per-frame arbiter accumulators
    sum_j: float = 0.0
    net_jx: float = 0.0
    net_jy: float = 0.0
    pinch_tool: int = -1
    tool_imp: float = 0.0
    touched_wall: bool = False
    wall_imp: float = 0.0
    contact_x: float = 0.0
    contact_y: float = 0.0


@dataclass
class AntiStallWatchdog:
    """
    Engine-level runtime watchdog preventing dead-pocket softlocks on any container/mechanism rig.
    Checks every `check_interval` (0.25s) whether ball count has stalled (`> stall_trigger_s`)
    or rolling average ball speed dropped below `min_avg_speed` while `fill_ratio < 0.90`.
    """
    stall_trigger_s: float = 2.2
    min_avg_speed: float = 42.0
    check_interval: float = 0.25
    last_spawn_t: float = 0.0
    last_check_t: float = 0.0
    last_ball_count: int = 0
    current_stall_s: float = 0.0
    max_stall_s: float = 0.0
    total_stall_s: float = 0.0
    unstick_count: int = 0
    reverse_until_t: float = -1.0
    _speed_samples: List[float] = field(default_factory=list)

    def reset(self, initial_count: int) -> None:
        self.last_spawn_t = 0.0
        self.last_check_t = 0.0
        self.last_ball_count = initial_count
        self.current_stall_s = 0.0
        self.max_stall_s = 0.0
        self.total_stall_s = 0.0
        self.unstick_count = 0
        self.reverse_until_t = -1.0
        self._speed_samples.clear()

    def is_reversed(self, t_sec: float) -> bool:
        return t_sec < self.reverse_until_t

    def update(
        self,
        t_sec: float,
        balls: List[StressBall],
        fill_ratio: float,
        cx: float,
        cy: float,
        rng: random.Random,
    ) -> bool:
        """
        Returns True if an unstick agitation impulse was applied this step.
        """
        n_balls = len(balls)
        if n_balls > self.last_ball_count:
            self.last_ball_count = n_balls
            self.last_spawn_t = t_sec
            self.current_stall_s = 0.0

        if (t_sec - self.last_check_t) < self.check_interval:
            return False
        step_dt = t_sec - self.last_check_t
        self.last_check_t = t_sec

        if fill_ratio >= 0.90 or n_balls == 0:
            self.current_stall_s = 0.0
            return False

        avg_spd = sum(float(b.body.velocity.length) for b in balls) / float(n_balls)
        self._speed_samples.append(avg_spd)
        if len(self._speed_samples) > 4:
            self._speed_samples.pop(0)
        rolling_spd = sum(self._speed_samples) / float(len(self._speed_samples))

        since_spawn = t_sec - self.last_spawn_t
        if since_spawn > 1.25:
            self.current_stall_s = since_spawn
            if since_spawn > self.max_stall_s:
                self.max_stall_s = since_spawn
        if since_spawn > self.stall_trigger_s:
            self.total_stall_s += step_dt

        needs_unstick = (since_spawn >= self.stall_trigger_s) or (
            t_sec >= 1.2 and rolling_spd < self.min_avg_speed and since_spawn >= 1.2
        )
        if not needs_unstick:
            return False

        # Targeted unstick: kick stagnant / bottom-pocket balls upward & inward toward active crush zone
        self.unstick_count += 1
        self.reverse_until_t = t_sec + 0.85
        for b in balls:
            spd = float(b.body.velocity.length)
            bx, by = float(b.body.position.x), float(b.body.position.y)
            if spd < 110.0 or by > cy + 120.0:
                dx = cx - bx
                dy = (cy - 40.0) - by
                dist = max(1.0, math.hypot(dx, dy))
                kick = rng.uniform(340.0, 520.0)
                b.body.velocity = (
                    float(b.body.velocity.x) + (dx / dist) * kick * 0.72 + rng.uniform(-110.0, 110.0),
                    min(-220.0, float(b.body.velocity.y) - rng.uniform(320.0, 480.0)),
                )
        return True


def validate_sim_qa(
    sim: Dict[str, Any],
    min_valid_balls: int = 150,
    min_total_duration: float = 20.5,
    max_total_duration: float = 34.0,
    max_allowed_stall: float = 3.0,
) -> Tuple[bool, List[str]]:
    """
    Pre-render QA validator for fast headless physics dry-runs.
    Rejects stalled, un-shattered, under-filled, or out-of-window simulations before rendering.
    """
    reasons: List[str] = []
    if not sim.get("valid_shatter", False):
        reasons.append("never_reached_shatter_threshold")
    total_dur = float(sim.get("total_duration", 0.0))
    if total_dur < min_total_duration:
        reasons.append(f"too_short:{total_dur:.1f}s")
    if total_dur > max_total_duration:
        reasons.append(f"too_long:{total_dur:.1f}s")
    final_b = int(sim.get("final_balls", 0))
    fill_b = int(sim.get("fill_balls", min_valid_balls))
    req_b = max(min_valid_balls, int(fill_b * 0.92))
    if final_b < req_b:
        reasons.append(f"underfilled:{final_b}<{req_b}")
    max_stall = float(sim.get("max_stall_s", 0.0))
    total_stall = float(sim.get("total_stall_s", 0.0))
    if total_stall > max_allowed_stall:
        reasons.append(f"stall_exceeded:total={total_stall:.2f}s(max={max_stall:.2f}s)")
    if int(sim.get("escaped", 0)) > 0:
        reasons.append(f"escaped:{sim.get('escaped')}")
    return (len(reasons) == 0), reasons


def attach_global_stress_handler(
    space: pymunk.Space,
    shape_to_ball: Dict[pymunk.Shape, StressBall],
) -> None:
    """
    Version-agnostic Pymunk 6/7 post-solve contact observer that measures exact
    per-ball impulse magnitudes and opposing-force vector sums.
    ONLY moving KINEMATIC crushers (`TOOL_CTYPE_BASE+`) can register `pinch_tool` & `tool_imp`;
    static walls (`WALL_CTYPE`) and static anvils/troughs (`ANVIL_CTYPE`) only supply opposing
    reaction forces and can NEVER spontaneously trigger a crush on their own!
    """
    def _post_solve(arbiter: pymunk.Arbiter, _space: pymunk.Space, _data: Any) -> None:
        sa, sb = arbiter.shapes
        imp = arbiter.total_impulse
        mag = float(imp.length)
        if mag < 1.0:
            return
        pt = arbiter.contact_point_set.points[0].point_a if arbiter.contact_point_set.points else None

        for sh, other, sign in ((sa, sb, -1.0), (sb, sa, 1.0)):
            rec = shape_to_ball.get(sh)
            if rec is None:
                continue
            rec.sum_j += mag
            rec.net_jx += float(imp.x) * sign
            rec.net_jy += float(imp.y) * sign
            octype = other.collision_type
            if octype >= TOOL_CTYPE_BASE and other.body is not None and other.body.body_type == pymunk.Body.KINEMATIC:
                rec.pinch_tool = octype - TOOL_CTYPE_BASE
                rec.tool_imp += mag
                if pt is not None:
                    rec.contact_x, rec.contact_y = float(pt.x), float(pt.y)
            elif octype in (WALL_CTYPE, ANVIL_CTYPE):
                rec.touched_wall = True
                if mag > rec.wall_imp:
                    rec.wall_imp = mag

    if hasattr(space, "on_collision"):
        space.on_collision(None, None, post_solve=_post_solve)
    else:
        h = space.add_default_collision_handler()
        h.post_solve = _post_solve


def build_seamless_glass_wall(
    space: pymunk.Space,
    cx: float,
    cy: float,
    inner_r: float,
    segments: int = 96,
    thickness: float = 40.0,
    elasticity: float = 0.72,
    friction: float = 0.18,
) -> List[pymunk.Segment]:
    """
    Builds a thick seamless 96-segment containment ring whose inner face sits at `inner_r`.
    40px thickness eliminates tunneling even under extreme mechanical crush impulses.
    """
    wall_shapes: List[pymunk.Segment] = []
    seal_r = inner_r + thickness
    for i in range(segments):
        a1 = (2.0 * math.pi * i) / segments
        a2 = (2.0 * math.pi * (i + 1)) / segments
        p1 = (cx + math.cos(a1) * seal_r, cy + math.sin(a1) * seal_r)
        p2 = (cx + math.cos(a2) * seal_r, cy + math.sin(a2) * seal_r)
        seg = pymunk.Segment(space.static_body, p1, p2, thickness)
        seg.elasticity = elasticity
        seg.friction = friction
        seg.collision_type = WALL_CTYPE
        seg.filter = pymunk.ShapeFilter(categories=CAT_WALL, mask=CAT_BALL)
        space.add(seg)
        wall_shapes.append(seg)
    return wall_shapes


def enforce_glass_containment(
    balls: List[StressBall],
    cx: float,
    cy: float,
    inner_r: float,
    outer_r: float,
) -> int:
    """
    Keeps every ball strictly inside the intact glass wall and counts any ball that
    tried to tunnel beyond `outer_r` (should always be 0).
    """
    escaped = 0
    for b in balls:
        dx = float(b.body.position.x) - cx
        dy = float(b.body.position.y) - cy
        d = math.hypot(dx, dy)
        limit = inner_r - b.radius
        if d > limit + 1.5:
            if d > outer_r:
                escaped += 1
            nx, ny = dx / max(1e-4, d), dy / max(1e-4, d)
            b.body.position = (cx + nx * (limit - 0.5), cy + ny * (limit - 0.5))
            vn = float(b.body.velocity.x) * nx + float(b.body.velocity.y) * ny
            if vn > 0.0:
                b.body.velocity = (
                    float(b.body.velocity.x) - 1.45 * vn * nx,
                    float(b.body.velocity.y) - 1.45 * vn * ny,
                )
    return escaped
