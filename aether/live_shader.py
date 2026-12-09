"""Live GPU Enchant Shader Engine for Hyprland (0.57+ Lua eval).

Applies a real-time GLSL 300 ES post-processing shader directly through Hyprland's
compositor (`decoration.screen_shader`). Works INSTANTLY with ZERO restart in
EVERY game: Minecraft (VulkanMod & OpenGL), Genshin Impact, CS2, Steam, etc.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from aether.config import CONFIG_DIR

SHADER_A = CONFIG_DIR / "enchant_live_a.glsl"
SHADER_B = CONFIG_DIR / "enchant_live_b.glsl"
_toggle_slot = False


def _ensure_hypr_env() -> dict[str, str]:
    env = os.environ.copy()
    if not env.get("HYPRLAND_INSTANCE_SIGNATURE"):
        hypr_dir = Path(f"/run/user/{os.getuid()}/hypr")
        if hypr_dir.is_dir():
            for entry in sorted(hypr_dir.iterdir()):
                if entry.is_dir():
                    env["HYPRLAND_INSTANCE_SIGNATURE"] = entry.name
                    break
    return env


def build_glsl_shader(
    level: int = 2,
    sharpness: float = 0.45,
    vibrance: float = 0.25,
    preset: str = "universal",
    anti_aliasing: str = "smaa",
    tonemapping: bool = False,
    debanding: bool = False,
) -> str:
    """Generate a high-quality multi-layer GLSL 300 ES fragment shader."""
    lvl = max(1, min(5, int(level)))

    # Profile multipliers so Minecraft, Genshin (Anime), and Universal look distinctly tailored
    sharp_boost = 1.0
    vib_boost = 1.0
    contrast_amt = 0.0
    warmth = 0.0
    bloom_amt = 0.0

    if preset == "minecraft":
        sharp_boost = 1.15
        vib_boost = 1.25
        warmth = 0.025
    elif preset == "genshin":
        sharp_boost = 1.10
        vib_boost = 1.35
        warmth = 0.015

    # Progressive 5-level intensity scaling
    eff_sharp = max(0.0, min(1.25, sharpness * sharp_boost + (lvl - 1) * 0.10))
    eff_vib = max(0.0, min(1.10, (vibrance * vib_boost + (lvl - 1) * 0.09) if lvl >= 2 else 0.0))

    aa_enabled = 1 if (anti_aliasing != "off" or lvl >= 3) else 0
    aa_strength = 0.55 if anti_aliasing == "fxaa" else (0.80 if anti_aliasing in ("smaa", "smaa_cas", "dlaa") else 0.60)
    if lvl >= 3 and anti_aliasing == "off":
        aa_strength = 0.50

    do_tonemap = 1 if (tonemapping or lvl >= 4) else 0
    if do_tonemap:
        contrast_amt = 0.08 + (lvl - 3) * 0.04 if lvl >= 4 else 0.07

    do_bloom = 1 if lvl >= 5 else 0
    if do_bloom:
        bloom_amt = 0.14 if preset != "minecraft" else 0.18

    do_deband = 1 if (debanding or lvl >= 5) else 0

    return f"""#version 300 es
// Aether Live Enchant GPU Shader — Seviye {lvl} | Profil: {preset} | AA: {anti_aliasing}
precision highp float;

in vec2 v_texcoord;
uniform sampler2D tex;
out vec4 fragColor;

float luma(vec3 c) {{
    return dot(c, vec3(0.299, 0.587, 0.114));
}}

vec3 apply_aa(vec2 uv, vec2 px, vec3 center) {{
    vec3 n  = texture(tex, uv + vec2(0.0, -px.y)).rgb;
    vec3 s  = texture(tex, uv + vec2(0.0,  px.y)).rgb;
    vec3 e  = texture(tex, uv + vec2( px.x, 0.0)).rgb;
    vec3 w  = texture(tex, uv + vec2(-px.x, 0.0)).rgb;

    float lC = luma(center);
    float lN = luma(n);
    float lS = luma(s);
    float lE = luma(e);
    float lW = luma(w);

    float lMin = min(lC, min(min(lN, lS), min(lE, lW)));
    float lMax = max(lC, max(max(lN, lS), max(lE, lW)));
    float range = lMax - lMin;

    // Only smooth genuine high-contrast jagged edges
    if (range < max(0.06, lMax * 0.14)) {{
        return center;
    }}

    vec2 dir;
    dir.x = -((lN + lS) - 2.0 * lC);
    dir.y =  ((lE + lW) - 2.0 * lC);
    float dirLen = max(abs(dir.x), abs(dir.y)) + 1e-4;
    dir = clamp(dir / dirLen, vec2(-1.0), vec2(1.0)) * px * 0.75;

    vec3 avg = 0.5 * (texture(tex, uv + dir).rgb + texture(tex, uv - dir).rgb);
    float blend = clamp((range - 0.06) * 2.4, 0.0, 1.0) * {aa_strength:.3f};
    return mix(center, avg, blend);
}}

vec3 apply_cas(vec2 uv, vec2 px, vec3 c) {{
    vec3 n = texture(tex, uv + vec2(0.0, -px.y)).rgb;
    vec3 s = texture(tex, uv + vec2(0.0,  px.y)).rgb;
    vec3 e = texture(tex, uv + vec2( px.x, 0.0)).rgb;
    vec3 w = texture(tex, uv + vec2(-px.x, 0.0)).rgb;

    vec3 mn = min(c, min(min(n, s), min(e, w)));
    vec3 mx = max(c, max(max(n, s), max(e, w)));

    // Adaptive weight prevents harsh ringing/halos on bright edges
    vec3 amp = clamp(min(mn, 1.0 - mx) / max(mx, vec3(0.001)), 0.0, 1.0);
    amp = sqrt(amp);
    vec3 weight = -amp * ({eff_sharp:.3f} * 0.22);

    vec3 sharpened = (c + (n + s + e + w) * weight) / (1.0 + 4.0 * weight);
    return clamp(sharpened, 0.0, 1.0);
}}

vec3 apply_vibrance(vec3 c) {{
    float mx = max(c.r, max(c.g, c.b));
    float mn = min(c.r, min(c.g, c.b));
    float sat = mx - mn;
    float avg = luma(c);
    // Smart vibrance boosts dull colors more than already-saturated ones
    float boost = (1.0 - sat) * {eff_vib:.3f};
    vec3 res = mix(vec3(avg), c, 1.0 + boost);
    // Subtle scenic warmth
    res.r += {warmth:.4f} * (1.0 - res.r) * avg;
    res.b -= {warmth:.4f} * 0.45 * avg;
    return clamp(res, 0.0, 1.0);
}}

vec3 apply_tonemap(vec3 c) {{
    // Filmic S-curve local contrast + rich blacks & crisp highlights
    vec3 s_curve = c * c * (3.0 - 2.0 * c);
    vec3 res = mix(c, s_curve, {contrast_amt:.3f} * 2.2);
    // Mild exposure lift in midtones so dark caves stay readable
    res = pow(clamp(res, 0.0, 1.0), vec3(0.97));
    return clamp(res, 0.0, 1.0);
}}

vec3 apply_bloom(vec2 uv, vec2 px, vec3 c) {{
    vec2 o = px * 3.0;
    vec3 b = (
        texture(tex, uv + vec2( o.x,  o.y)).rgb +
        texture(tex, uv + vec2(-o.x,  o.y)).rgb +
        texture(tex, uv + vec2( o.x, -o.y)).rgb +
        texture(tex, uv + vec2(-o.x, -o.y)).rgb
    ) * 0.25;
    float bright = smoothstep(0.68, 1.0, luma(b));
    return clamp(c + b * bright * {bloom_amt:.3f}, 0.0, 1.0);
}}

void main() {{
    vec2 texSize = vec2(textureSize(tex, 0));
    vec2 px = 1.0 / max(texSize, vec2(1.0));
    vec4 src = texture(tex, v_texcoord);
    vec3 col = src.rgb;

    // Layer 3: Anti-Aliasing
    if ({aa_enabled} == 1) {{
        col = apply_aa(v_texcoord, px, col);
    }}

    // Layer 1: CAS Sharpening
    col = apply_cas(v_texcoord, px, col);

    // Layer 2: Smart Vibrance
    if ({eff_vib:.3f} > 0.001) {{
        col = apply_vibrance(col);
    }}

    // Layer 4: Cinematic Tonemapping & Contrast
    if ({do_tonemap} == 1) {{
        col = apply_tonemap(col);
    }}

    // Layer 5: Subtle Bloom Glow
    if ({do_bloom} == 1) {{
        col = apply_bloom(v_texcoord, px, col);
    }}

    // De-banding micro-dither
    if ({do_deband} == 1) {{
        float n = fract(sin(dot(v_texcoord * texSize, vec2(12.9898, 78.233))) * 43758.5453);
        col = clamp(col + (n - 0.5) / 255.0, 0.0, 1.0);
    }}

    fragColor = vec4(col, src.a);
}}
"""


def _hypr_set_shader(path_str: str) -> tuple[bool, str]:
    env = _ensure_hypr_env()
    # 1. Try standard Hyprland (`hyprctl keyword decoration:screen_shader ...`)
    # and Hyprland Lua (`hyprctl eval ...`) seamlessly.
    lua_code = f'hl.config({{ decoration = {{ screen_shader = "{path_str}" }} }})'
    try:
        res = subprocess.run(
            ["hyprctl", "eval", lua_code],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=2.5,
        )
        out = (res.stdout or res.stderr or "").strip()
        if res.returncode == 0 and "ok" in out.lower():
            return True, out
    except Exception:
        pass

    try:
        val = path_str if path_str else "[[EMPTY]]"
        res2 = subprocess.run(
            ["hyprctl", "keyword", "decoration:screen_shader", val],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=2.5,
        )
        out2 = (res2.stdout or res2.stderr or "").strip()
        if res2.returncode == 0 and ("ok" in out2.lower() or not out2):
            return True, out2 or "ok"
        return False, out2 or "hyprctl shader komutu başarısız"
    except Exception as e:
        return False, str(e)


def apply_live_enchant_shader(
    enabled: bool,
    level: int = 2,
    sharpness: float = 0.45,
    vibrance: float = 0.25,
    preset: str = "universal",
    anti_aliasing: str = "smaa",
    tonemapping: bool = False,
    debanding: bool = False,
) -> tuple[bool, str]:
    """Immediately activate, update, or disable the live GPU Enchant shader on Hyprland,
    or report clean vkBasalt/DXVK status on KDE Plasma."""
    global _toggle_slot
    from aether.desktop import get_desktop_env

    if get_desktop_env() != "hyprland":
        if not enabled:
            return True, "Enchant kapatıldı"
        return True, f"Enchant aktif (Seviye {level} • Oyun başlatmada uygulanır)"

    if not enabled:
        ok, msg = _hypr_set_shader("")
        return ok, ("Canlı Enchant Shader kapatıldı" if ok else f"Shader kapatma hatası: {msg}")

    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    # Alternate A/B filenames so Hyprland always forces an immediate live shader reload!
    _toggle_slot = not _toggle_slot
    target = SHADER_A if _toggle_slot else SHADER_B
    shader_src = build_glsl_shader(
        level=level,
        sharpness=sharpness,
        vibrance=vibrance,
        preset=preset,
        anti_aliasing=anti_aliasing,
        tonemapping=tonemapping,
        debanding=debanding,
    )
    target.write_text(shader_src, encoding="utf-8")
    ok, msg = _hypr_set_shader(str(target))
    if ok:
        return True, f"Canlı GPU Enchant aktif (Seviye {level} • {preset})"
    return False, f"Hyprland shader hatası: {msg}"
