import sys
import json
import os
import hashlib
import math
import subprocess

from PIL import Image
import numpy as np

IRIS_VERSION = "11"


def get_cache_key(path, dark, glass):
    try:
        st = os.stat(path)
        raw = f"{IRIS_VERSION}|{path}|{st.st_mtime}|{st.st_size}|{dark}|{glass}"
    except Exception:
        raw = f"{IRIS_VERSION}|{path}|{dark}|{glass}"
    return hashlib.md5(raw.encode()).hexdigest()[:16]


def check_cache(key):
    f = os.path.expanduser(f"~/.cache/wallpaper-colors/{key}.json")
    try:
        with open(f) as fh:
            return fh.read().strip()
    except Exception:
        return None


def write_cache(key, data):
    d = os.path.expanduser("~/.cache/wallpaper-colors")
    os.makedirs(d, exist_ok=True)
    try:
        with open(f"{d}/{key}.json", "w") as fh:
            fh.write(data)
    except Exception:
        pass


def resolve_path(path):
    try:
        r = os.path.realpath(path)
        return r if os.path.exists(r) else path
    except Exception:
        return path


def find_thumb(resolved):
    base = os.path.expanduser("~/.cache/wallpaper-thumbs")
    t = os.path.join(base, os.path.basename(resolved) + ".thumb.jpg")
    return t if os.path.exists(t) else None


def extract_video_frame(path):
    cache = os.path.expanduser("~/.cache/wallpaper-colors/frames")
    os.makedirs(cache, exist_ok=True)
    try:
        st = os.stat(path)
        key = hashlib.md5(f"{path}|{st.st_size}|{int(st.st_mtime)}".encode()).hexdigest()[:16]
    except Exception:
        key = hashlib.md5(path.encode()).hexdigest()[:16]
    out = os.path.join(cache, key + ".jpg")
    if os.path.exists(out) and os.path.getsize(out) > 0:
        return out
    tmp = out + f".{os.getpid()}.tmp.jpg"
    try:
        for ss in ("1", "0"):
            r = subprocess.run(
                ["ffmpeg", "-y", "-loglevel", "error", "-ss", ss, "-i", path,
                 "-frames:v", "1", "-vf", "scale=320:-1", "-q:v", "3", tmp],
                capture_output=True, timeout=8)
            if r.returncode == 0 and os.path.exists(tmp) and os.path.getsize(tmp) > 0:
                os.replace(tmp, out)
                return out
    except Exception:
        pass
    try:
        if os.path.exists(tmp):
            os.unlink(tmp)
    except OSError:
        pass
    return None


def load_image(path):
    resolved = resolve_path(path)
    source = find_thumb(resolved) or resolved
    ext = os.path.splitext(source)[1].lower()
    if ext in (".mp4", ".webm", ".mkv"):
        frame = extract_video_frame(source)
        if frame:
            source = frame
    try:
        img = Image.open(source).convert("RGB")
    except Exception:
        # Last resort for videos/gifs: try extracting a frame from original.
        frame = extract_video_frame(resolved)
        if not frame:
            raise
        img = Image.open(frame).convert("RGB")
    img.thumbnail((160, 160), Image.LANCZOS)
    return img


# ── color math ──────────────────────────────────────────────────────────────

def clamp01(x):
    return max(0.0, min(1.0, x))


def srgb_to_lin(c):
    c = c / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def lin_to_srgb(c):
    c = np.clip(c, 0.0, 1.0)
    out = np.where(c <= 0.0031308, 12.92 * c, 1.055 * (c ** (1.0 / 2.4)) - 0.055)
    return np.clip(out, 0.0, 1.0)


def rgb_to_oklab(rgb01):
    # rgb01: (..., 3) linear sRGB
    r, g, b = rgb01[..., 0], rgb01[..., 1], rgb01[..., 2]
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_ = np.cbrt(l)
    m_ = np.cbrt(m)
    s_ = np.cbrt(s)
    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    A = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    B = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    return np.stack([L, A, B], axis=-1)


def oklab_to_rgb(lab):
    L, A, B = lab[..., 0], lab[..., 1], lab[..., 2]
    l_ = L + 0.3963377774 * A + 0.2158037573 * B
    m_ = L - 0.1055613458 * A - 0.0638541728 * B
    s_ = L - 0.0894841775 * A - 1.2914855480 * B
    l = l_ * l_ * l_
    m = m_ * m_ * m_
    s = s_ * s_ * s_
    r = +4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s
    g = -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s
    b = -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s
    return np.stack([r, g, b], axis=-1)


def oklab_to_oklch(lab):
    L, A, B = lab[..., 0], lab[..., 1], lab[..., 2]
    C = np.sqrt(A * A + B * B)
    H = (np.degrees(np.arctan2(B, A)) + 360.0) % 360.0
    return np.stack([L, C, H], axis=-1)


def oklch_to_oklab(lch):
    L, C, H = lch[..., 0], lch[..., 1], lch[..., 2]
    hr = np.radians(H)
    A = C * np.cos(hr)
    B = C * np.sin(hr)
    return np.stack([L, A, B], axis=-1)


def oklch_to_srgb255(lch):
    lab = oklch_to_oklab(np.array(lch, dtype=np.float64))
    rgb = lin_to_srgb(oklab_to_rgb(lab))
    return tuple(int(round(float(x) * 255)) for x in np.clip(rgb, 0, 1))


def srgb255_to_oklch(rgb):
    arr = np.array(rgb, dtype=np.float64)
    lin = srgb_to_lin(arr)
    lab = rgb_to_oklab(lin)
    lch = oklab_to_oklch(lab)
    return float(lch[0]), float(lch[1]), float(lch[2])


def to_hex(rgb):
    r, g, b = [max(0, min(255, int(round(v)))) for v in rgb]
    return f"#{r:02x}{g:02x}{b:02x}"


def lum_srgb(rgb255):
    r, g, b = rgb255
    def lin(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def contrast(rgb1, rgb2):
    l1, l2 = lum_srgb(rgb1), lum_srgb(rgb2)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def hue_dist(a, b):
    d = abs(a - b) % 360.0
    return d if d <= 180.0 else 360.0 - d


def hue_mean(hues, weights):
    # Circular mean.
    h = np.radians(np.array(hues, dtype=np.float64))
    w = np.array(weights, dtype=np.float64)
    s = np.sum(w * np.sin(h))
    c = np.sum(w * np.cos(h))
    if abs(s) < 1e-9 and abs(c) < 1e-9:
        return float(hues[0])
    return (math.degrees(math.atan2(s, c)) + 360.0) % 360.0


def clamp_lch(L, C, H):
    # Reduce chroma until in-gamut (sRGB).
    L = clamp01(L)
    H = H % 360.0
    C = max(0.0, C)
    for _ in range(40):
        rgb = oklab_to_rgb(oklch_to_oklab(np.array([L, C, H], dtype=np.float64)))
        if np.all(rgb >= -0.002) and np.all(rgb <= 1.002):
            break
        C *= 0.92
    # Final clip-safe
    rgb = oklab_to_rgb(oklch_to_oklab(np.array([L, C, H], dtype=np.float64)))
    if np.any(rgb < -0.01) or np.any(rgb > 1.01):
        C *= 0.85
    return L, max(0.0, C), H

def ensure_contrast(lch, bg_rgb, min_cr, lighten=True, max_steps=90):
    L, C, H = lch
    for _ in range(max_steps):
        rgb = oklch_to_srgb255((L, C, H))
        if contrast(rgb, bg_rgb) >= min_cr:
            return (L, C, H)
        if lighten:
            L += 0.01
            if L > 0.995:
                L = 0.995
                C *= 0.96
        else:
            L -= 0.01
            if L < 0.02:
                L = 0.02
                C *= 0.96
        L = clamp01(L)
        C = max(0.0, C)
    return (L, C, H)


def ensure_contrast_range(lch, bg_rgb, min_cr, prefer='auto'):
    L, C, H = lch
    # pick direction by current relation and preference
    bg_L = srgb255_to_oklch(bg_rgb)[0]
    if prefer == 'lighten':
        lighten = True
    elif prefer == 'darken':
        lighten = False
    else:
        lighten = L >= bg_L
    res = ensure_contrast((L, C, H), bg_rgb, min_cr, lighten=lighten)
    rgb = oklch_to_srgb255(res)
    if contrast(rgb, bg_rgb) >= min_cr:
        return res
    # try opposite; if neither direction reaches the target, keep the
    # one with the higher actual contrast (never the washed-out option).
    res2 = ensure_contrast((L, C, H), bg_rgb, min_cr, lighten=not lighten)
    cr1 = contrast(oklch_to_srgb255(res), bg_rgb)
    cr2 = contrast(oklch_to_srgb255(res2), bg_rgb)
    return res if cr1 >= cr2 else res2


def sample_image(img):
    arr = np.asarray(img.convert('RGB'), dtype=np.float32)
    h, w, _ = arr.shape
    px = arr.reshape(-1, 3)
    lin = srgb_to_lin(px)
    lab = rgb_to_oklab(lin)
    lch = oklab_to_oklch(lab)

    # center weighting (mild)
    ys = np.repeat(np.arange(h, dtype=np.float32), w)
    xs = np.tile(np.arange(w, dtype=np.float32), h)
    cx = np.abs((xs + 0.5) / w - 0.5) * 2.0
    cy = np.abs((ys + 0.5) / h - 0.5) * 2.0
    radial = np.sqrt(cx * cx + cy * cy) / math.sqrt(2.0)
    center_w = 1.0 - radial * 0.20

    return px, lab, lch, center_w


def edge_color_sample(img):
    """Sample the border region of the image.

    For wallpapers that are a solid field with a subject in the middle, the
    border *is* the wallpaper's background color. Averaging the whole image
    (or the chromatic clusters) instead picks the subject's color.
    """
    arr = np.asarray(img.convert('RGB'), dtype=np.float32)
    h, w, _ = arr.shape
    k = max(2, int(min(h, w) * 0.12))
    mask = np.zeros((h, w), dtype=bool)
    mask[:k, :] = True
    mask[-k:, :] = True
    mask[:, :k] = True
    mask[:, -k:] = True

    epx = arr[mask]
    lab = rgb_to_oklab(srgb_to_lin(epx))
    lch = oklab_to_oklch(lab)
    L, C, H = lch[:, 0], lch[:, 1], lch[:, 2]

    # Robust center: median in cartesian Lab avoids hue-wrap problems.
    med_lch = oklab_to_oklch(np.median(lab, axis=0))
    Lm, Cm, Hm = float(med_lch[0]), float(med_lch[1]), float(med_lch[2])

    # If the border actually has color, use a proper circular mean for hue.
    sel = C > 0.025
    if int(np.sum(sel)) > 8:
        Hm = hue_mean(H[sel], np.clip(C[sel], 0.0, 0.2))

    # Low spread => flat/solid field rather than a gradient or a scene.
    spread_L = float(np.median(np.abs(L - np.median(L))))
    spread_C = float(np.median(np.abs(C - np.median(C))))
    solid = spread_L < 0.030 and spread_C < 0.018

    return {
        'L': Lm, 'C': Cm, 'H': Hm,
        'spread_L': spread_L, 'spread_C': spread_C,
        'solid': solid,
    }


def image_stats(px, lch):
    L = lch[:, 0]
    C = lch[:, 1]
    H = lch[:, 2]
    total = float(len(px))
    avg_l = float(np.mean(L))
    med_l = float(np.median(L))
    avg_c = float(np.mean(C))
    dark_ratio = float(np.mean(L < 0.42))
    light_ratio = float(np.mean(L > 0.70))
    very_dark_ratio = float(np.mean(L < 0.18))
    very_light_ratio = float(np.mean(L > 0.88))
    true_black_ratio = float(np.mean(L < 0.08))
    true_white_ratio = float(np.mean(L > 0.96))
    gray_ratio = float(np.mean(C < 0.03))

    # Monochrome line art / manga: lightness is bimodal (dark ink + bright
    # paper). The global median tracks how much ink is on the page, not the
    # paper color we want for the background. Estimate the bright mode.
    p60 = float(np.percentile(L, 60))
    upper = L[L >= p60]
    paper_l = float(np.median(upper)) if upper.size else med_l
    mono_paper = bool((gray_ratio > 0.70 or avg_c < 0.03)
                      and (paper_l - med_l > 0.07) and paper_l > 0.55)
    ref_l = paper_l if mono_paper else med_l

    chroma_mask = C > 0.04
    if np.any(chroma_mask):
        hw = np.ones_like(H)
        hw = hw * (0.5 + np.clip(C, 0, 0.2) * 2.0)
        warm_mask = chroma_mask & ((H < 70) | (H > 300))
        cool_mask = chroma_mask & ((H > 140) & (H < 290))
        warm_w = float(np.sum(hw[warm_mask]))
        cool_w = float(np.sum(hw[cool_mask]))
        warm_ratio = warm_w / (warm_w + cool_w + 1e-9)
    else:
        warm_ratio = 0.5

    return {
        'avg_l': avg_l, 'med_l': med_l, 'avg_c': avg_c,
        'dark_ratio': dark_ratio, 'light_ratio': light_ratio,
        'very_dark_ratio': very_dark_ratio, 'very_light_ratio': very_light_ratio,
        'true_black_ratio': true_black_ratio, 'true_white_ratio': true_white_ratio,
        'gray_ratio': gray_ratio, 'warm_ratio': warm_ratio,
        'paper_l': paper_l, 'mono_paper': mono_paper, 'ref_l': ref_l,
        'total': total,
    }


def kmeans_lab(lab, weights, k=12, iters=14, seed=42):
    rng = np.random.default_rng(seed)
    n = len(lab)
    if n <= k:
        idx = np.arange(n)
    else:
        # weighted-ish random init
        w = np.clip(weights, 1e-6, None)
        probs = w / w.sum()
        idx = rng.choice(n, size=k, replace=False, p=probs)
    centers = lab[idx].copy()
    assign = np.zeros(n, dtype=np.int32)

    for _ in range(iters):
        d = ((lab[:, None, :] - centers[None, :, :]) ** 2).sum(axis=2)
        new_assign = np.argmin(d, axis=1)
        if np.array_equal(new_assign, assign):
            break
        assign = new_assign
        for i in range(k):
            m = assign == i
            if not np.any(m):
                # re-seed empty cluster
                j = int(rng.integers(0, n))
                centers[i] = lab[j]
                continue
            ww = weights[m]
            s = ww.sum()
            if s <= 1e-9:
                centers[i] = lab[m].mean(axis=0)
            else:
                centers[i] = (lab[m] * ww[:, None]).sum(axis=0) / s

    clusters = []
    for i in range(k):
        m = assign == i
        if not np.any(m):
            continue
        ww = weights[m]
        mass = float(ww.sum())
        if mass <= 1e-6:
            continue
        mean_lab = (lab[m] * ww[:, None]).sum(axis=0) / mass
        lch = oklab_to_oklch(mean_lab)
        L, C, H = float(lch[0]), float(lch[1]), float(lch[2])
        # chroma in cluster
        px_lch = oklab_to_oklch(lab[m])
        C_mean = float(np.average(px_lch[:, 1], weights=ww))
        L_mean = float(np.average(px_lch[:, 0], weights=ww))
        clusters.append({
            'lab': mean_lab,
            'L': L_mean,
            'C': C_mean,
            'H': H,
            'mass': mass,
        })
    total = sum(c['mass'] for c in clusters) or 1.0
    for c in clusters:
        c['frac'] = c['mass'] / total
    clusters.sort(key=lambda c: c['mass'], reverse=True)
    return clusters

def decide_dark(stats, forced):
    if forced == 1:
        return True
    if forced == 0:
        return False
    if stats['dark_ratio'] > 0.52:
        return True
    if stats['light_ratio'] > 0.52:
        return False
    return stats['avg_l'] < 0.50


def pick_mood_cluster(clusters, is_dark):
    # Prefer large clusters with moderate/low chroma that fit the mode.
    best = None
    best_score = -1e9
    for c in clusters:
        L = c['L']
        C = c['C']
        frac = c['frac']
        mode_fit = 1.0
        if is_dark:
            # dark wallpapers: mood often in lower-mid tones
            mode_fit = math.exp(-((L - 0.35) ** 2) / (2 * 0.22 * 0.22))
        else:
            mode_fit = math.exp(-((L - 0.78) ** 2) / (2 * 0.22 * 0.22))
        neutral_bonus = 1.0 - min(C / 0.12, 1.0) * 0.35
        score = frac * 0.75 + mode_fit * 0.15 + neutral_bonus * 0.10
        # Penalize tiny clusters
        if frac < 0.01:
            score *= 0.2
        if score > best_score:
            best_score = score
            best = c
    if best is None:
        best = clusters[0]
    return best


def pick_accent_cluster(clusters, bg_lch, is_dark):
    bg_L, bg_C, bg_H = bg_lch
    candidates = []
    for c in clusters:
        L, C, H, frac = c['L'], c['C'], c['H'], c['frac']
        if C < 0.03:
            continue
        # Small accents matter: sublinear mass
        presence = (frac ** 0.35)
        distinct = min(hue_dist(H, bg_H) / 110.0, 1.0)
        # prefer accents that aren't too close to bg lightness in muddy way
        light_fit = 1.0
        if is_dark:
            light_fit = 1.0 - abs(L - 0.72) * 0.35
        else:
            light_fit = 1.0 - abs(L - 0.48) * 0.35
        light_fit = max(0.4, min(1.2, light_fit))
        score = (C / 0.18) * 0.45 + presence * 0.25 + distinct * 0.20 + light_fit * 0.10
        candidates.append((score, c))
    if not candidates:
        # fallback: most chromatic cluster
        c = max(clusters, key=lambda x: x['C'])
        return c
    candidates.sort(key=lambda x: x[0], reverse=True)
    return candidates[0][1]


def mood_hue(clusters, stats):
    # Circular mean of chromatic clusters = wallpaper temperature/mood.
    hues = []
    weights = []
    for c in clusters:
        if c['C'] < 0.015:
            continue
        w = c['frac'] * (0.3 + min(c['C'] / 0.12, 1.0))
        hues.append(c['H'])
        weights.append(w)
    if not hues:
        return 250.0, 0.0
    H = hue_mean(hues, weights)
    # Mood chroma: how colorful the wallpaper actually is.
    C = sum(c['C'] * c['frac'] for c in clusters)
    return H, C


def choose_bg(stats, clusters, is_dark, glass, edge=None):
    mood = pick_mood_cluster(clusters, is_dark)
    H, mood_C = mood_hue(clusters, stats)
    # Keep wallpaper temperature but avoid muddy/screaming bg.
    colorful = any(c['C'] >= 0.04 and c['frac'] >= 0.02 for c in clusters)
    if not colorful and stats['avg_c'] < 0.018:
        H = 0.0
        mood_C = 0.0
    if stats['mono_paper']:
        # Paper/ink wallpapers have no meaningful hue: keep the stage neutral.
        H = 0.0
        mood_C = min(mood_C, 0.006)

    avg_l = stats['avg_l']
    med_l = stats['med_l']
    ref_l = stats['ref_l']
    tone = med_l * 0.6 + avg_l * 0.4

    # Wallpapers that are a solid field with a subject in the middle: the
    # background should be that solid field, not the subject's color and not
    # the generic theme skeleton (which is often lighter than the field).
    if edge is not None and edge['solid']:
        eL = edge['L']
        mode_ok = (eL < 0.45) if is_dark else (eL > 0.50)
        if mode_ok:
            if is_dark:
                L = max(0.04, min(eL, 0.34))
                C = min(max(edge['C'], 0.004), 0.035)
            else:
                # Same brightness or a touch darker than the wallpaper field,
                # but never brighter than the wallpaper's own paper tone.
                L = max(0.55, min(eL - 0.01, ref_l - 0.01, 0.985))
                C = min(max(edge['C'], 0.004), 0.030)
            H = edge['H']
            if stats['mono_paper']:
                H = 0.0
                C = min(C, 0.010)
            elif not colorful and stats['avg_c'] < 0.018:
                C = min(C, 0.012)
            if glass:
                L = max(0.04, L - 0.01) if is_dark else min(0.985, L + 0.005)
            L, C, H = clamp_lch(L, C, H)
            return (L, C, H), mood

    if is_dark:
        # Stable "designed theme" base (like Catppuccin/Nord/Everforest),
        # with only a small nudge from wallpaper tone.
        base = 0.245
        nudge = max(-0.035, min((tone - 0.42) * 0.06, 0.035))
        L = base + nudge
        # Truly dark/noir wallpapers get a darker stage.
        if stats['true_black_ratio'] > 0.40 or (tone < 0.10 and stats['dark_ratio'] > 0.78):
            L = max(0.04, 0.04 + tone * 0.35)
        elif tone < 0.22 and stats['dark_ratio'] > 0.60:
            L = min(L, 0.18)
        elif tone < 0.30:
            L = min(L, 0.22)
        L = max(0.04, min(L, 0.30))

        # Low chroma tint: mood, not paint.
        C = min(max(mood_C * 0.35, 0.006), 0.028)
        if stats['true_black_ratio'] > 0.40 or (not colorful and stats['avg_c'] < 0.018):
            C = min(C, 0.012)
        if glass:
            L = max(0.055, L - 0.015)
    else:
        # Light themes: airy but not blinding white.
        base = 0.955
        nudge = max(-0.03, min((tone - 0.75) * 0.05, 0.02))
        L = base + nudge
        if stats['true_white_ratio'] > 0.45:
            L = 0.985
        L = max(0.90, min(L, 0.985))

        C = min(max(mood_C * 0.20, 0.003), 0.018)
        if stats['true_white_ratio'] > 0.45 or (not colorful and stats['avg_c'] < 0.018):
            C = min(C, 0.008)
        if glass:
            L = min(0.985, L + 0.01)

    # Pastel / generally light wallpapers: a near-white skeleton looks wrong
    # because it is *brighter* than the wallpaper. Keep bg at the same
    # brightness or slightly darker than the wallpaper's tone. For monochrome
    # line art, ref_l is the bright paper mode rather than the ink-pulled
    # median. Colorful mid-tone walls keep the stable light-stage look.
    if not is_dark and (stats['mono_paper'] or med_l > 0.68):
        L = max(0.55, min(L, ref_l - 0.015))

    # If wallpaper is colorful, keep a hint of hue even when mood_C is tiny.
    if C < 0.006 and colorful and stats['avg_c'] > 0.02:
        C = 0.008

    L, C, H = clamp_lch(L, C, H)
    return (L, C, H), mood


def choose_surface(bg_lch, is_dark):
    L, C, H = bg_lch
    if is_dark:
        L2 = min(L + 0.055, 0.34)
        C2 = C * 0.95
    else:
        L2 = max(L - 0.045, 0.15)
        C2 = C * 0.95
    return clamp_lch(L2, C2, H)


def choose_fg(bg_lch, clusters, is_dark, stats):
    bg_rgb = oklch_to_srgb255(bg_lch)
    # Prefer lightest/darkest neutral-ish cluster for hue hint.
    if is_dark:
        source = max(clusters, key=lambda c: c['L'] * 0.7 + (1 - min(c['C'], 0.1) / 0.1) * 0.3)
        L = 0.90
        C = min(max(source['C'] * 0.20, 0.005), 0.03)
        H = source['H'] if source['C'] > 0.01 else bg_lch[2]
        lch = ensure_contrast_range((L, C, H), bg_rgb, 7.0, prefer='lighten')
        # keep very readable but not pure white unless near-monochrome light content
        L, C, H = lch
        L = min(L, 0.96)
    else:
        source = min(clusters, key=lambda c: c['L'])
        L = 0.24
        C = min(max(source['C'] * 0.18, 0.005), 0.035)
        H = source['H'] if source['C'] > 0.01 else bg_lch[2]
        lch = ensure_contrast_range((L, C, H), bg_rgb, 7.5, prefer='darken')
        L, C, H = lch
        L = max(L, 0.04)
    colorful = any(c['C'] >= 0.04 and c['frac'] >= 0.02 for c in clusters)
    if not colorful and stats['avg_c'] < 0.018:
        C = min(C, 0.008)
    return clamp_lch(L, C, H)


def choose_dim(bg_lch, fg_lch, is_dark):
    bg_L, bg_C, bg_H = bg_lch
    fg_L = fg_lch[0]
    bg_rgb = oklch_to_srgb255(bg_lch)
    # midpoint, then enforce readability.
    L = bg_L + (fg_L - bg_L) * (0.52 if is_dark else 0.48)
    C = min(bg_C * 0.8, 0.03)
    H = bg_H
    min_cr = 3.35
    lch = ensure_contrast_range((L, C, H), bg_rgb, min_cr, prefer='lighten' if is_dark else 'darken')
    L, C, H = lch
    # don't drift too close to fg
    if is_dark:
        L = min(L, fg_L - 0.12)
    else:
        L = max(L, fg_L + 0.10)
    # re-check after clamp
    lch = ensure_contrast_range((L, C, H), bg_rgb, min_cr, prefer='lighten' if is_dark else 'darken')
    return clamp_lch(*lch)


def choose_accent(clusters, bg_lch, is_dark, stats):
    bg_rgb = oklch_to_srgb255(bg_lch)
    acc = pick_accent_cluster(clusters, bg_lch, is_dark)
    L, C, H = acc['L'], acc['C'], acc['H']

    # Normalize accent for role use.
    colorful = any(c['C'] >= 0.04 and c['frac'] >= 0.02 for c in clusters)
    if not colorful and stats['avg_c'] < 0.018:
        # grayscale wallpaper: tasteful fixed accent
        H = 220.0
        C = 0.08 if is_dark else 0.10
        L = 0.74 if is_dark else 0.52
    else:
        if is_dark:
            L = max(0.68, min(L, 0.82))
            C = max(0.09, min(C * 1.05, 0.16))
        else:
            L = max(0.42, min(L, 0.62))
            C = max(0.10, min(C * 1.05, 0.18))

    lch = ensure_contrast_range((L, C, H), bg_rgb, 3.0, prefer='lighten' if is_dark else 'darken')
    L, C, H = lch
    # keep accent punchy
    if C < 0.07 and stats['avg_c'] > 0.025:
        C = 0.07
    return clamp_lch(L, C, H)

def pick_semantic_source(clusters, target_h, max_dist=40):
    best = None
    best_d = 999.0
    for c in clusters:
        if c['C'] < 0.04:
            continue
        d = hue_dist(c['H'], target_h)
        if d < max_dist and d < best_d:
            best_d = d
            best = c
    return best, best_d


def choose_semantic(target_h, clusters, bg_lch, is_dark, stats, name=None):
    bg_rgb = oklch_to_srgb255(bg_lch)
    src, d = pick_semantic_source(clusters, target_h, max_dist=42)

    colorful = any(c['C'] >= 0.04 and c['frac'] >= 0.02 for c in clusters)
    if not colorful and stats['avg_c'] < 0.018:
        # No real color in wallpaper: use clean semantic colors.
        H = target_h
        C = 0.11 if is_dark else 0.14
        L = 0.74 if is_dark else 0.56
    elif src is not None:
        # Borrow a little, but keep identity.
        t = min(1.0, max(0.0, (d / 42.0)))
        # move toward target: if close, keep much of src hue; if far, mostly target
        hue_keep = 0.65 * (1.0 - t)
        # circular blend
        dh = ((target_h - src['H'] + 540.0) % 360.0) - 180.0
        H = (src['H'] + dh * (1.0 - hue_keep)) % 360.0
        C = max(src['C'], 0.10 if is_dark else 0.13)
        C = min(C, 0.17)
        L = src['L']
    else:
        H = target_h
        C = 0.12 if is_dark else 0.15
        L = 0.74 if is_dark else 0.56

    # Role-specific tuning for readability/identity
    if name == 'red':
        if is_dark:
            L = max(0.68, min(L, 0.80))
            C = max(C, 0.11)
        else:
            L = max(0.50, min(L, 0.62))
            C = max(C, 0.13)
    elif name == 'green':
        if is_dark:
            L = max(0.72, min(L, 0.84))
            C = max(C, 0.10)
        else:
            L = max(0.52, min(L, 0.66))
            C = max(C, 0.12)
    elif name == 'yellow':
        if is_dark:
            L = max(0.78, min(L, 0.88))
            C = max(C, 0.10)
        else:
            L = max(0.62, min(L, 0.76))
            C = max(C, 0.11)

    min_cr = 3.8 if is_dark else 4.5
    lch = ensure_contrast_range((L, C, H), bg_rgb, min_cr, prefer='lighten' if is_dark else 'darken')
    L, C, H = lch
    # Don't let semantics become neon-white/black blobs
    if is_dark:
        L = min(L, 0.90)
    else:
        L = max(L, 0.38)
    return clamp_lch(L, C, H)


def choose_syntax(clusters, bg_lch, accent_lch, is_dark, stats):
    # Keep nvim feel: colorful, readable, distinct. Reuse accent/mood hues where possible.
    bg_rgb = oklch_to_srgb255(bg_lch)
    role_names = [
        "syntax_keyword", "syntax_string", "syntax_func",
        "syntax_type", "syntax_const", "syntax_param", "syntax_operator",
    ]

    colorful = any(c['C'] >= 0.04 and c['frac'] >= 0.02 for c in clusters)
    if not colorful and stats['avg_c'] < 0.018:
        if is_dark:
            hues = [290, 35, 220, 170, 25, 200, 255]
            C = 0.09
            L = 0.76
        else:
            hues = [290, 30, 220, 170, 20, 200, 255]
            C = 0.12
            L = 0.52
        out = {}
        for name, H in zip(role_names, hues):
            lch = ensure_contrast_range((L, C, H), bg_rgb, 4.5 if is_dark else 5.0, prefer='lighten' if is_dark else 'darken')
            out[name] = to_hex(oklch_to_srgb255(clamp_lch(*lch)))
        comment = ensure_contrast_range((0.62 if is_dark else 0.56, 0.01, bg_lch[2]), bg_rgb, 2.8, prefer='lighten' if is_dark else 'darken')
        out['syntax_comment'] = to_hex(oklch_to_srgb255(clamp_lch(*comment)))
        return out

    # Build a hue pool from colorful clusters + accent.
    pool = []
    for c in sorted(clusters, key=lambda x: (x['C'] * (x['frac'] ** 0.35)), reverse=True):
        if c['C'] >= 0.035:
            pool.append((c['H'], c['C']))
    if not pool:
        pool = [(accent_lch[2], accent_lch[1])]

    def pick_hue(target, used, min_sep=28):
        # first try pool
        best = None
        best_score = -1e9
        for H, C in pool:
            d = hue_dist(H, target)
            if any(hue_dist(H, u) < min_sep for u in used):
                continue
            score = (1.0 - d / 180.0) * 0.7 + min(C / 0.2, 1.0) * 0.3
            if score > best_score:
                best_score = score
                best = H
        if best is not None:
            return best
        # fallback rotate target
        H = target
        for _ in range(36):
            if not any(hue_dist(H, u) < min_sep for u in used):
                return H
            H = (H + 19) % 360
        return target

    # Targets spread around wheel for variety (pleasant for code)
    if is_dark:
        targets = [290, 35, 220, 170, 55, 200, 255]
        base_L, base_C = 0.78, 0.12
        min_cr = 4.6
    else:
        targets = [290, 25, 225, 170, 45, 200, 260]
        base_L, base_C = 0.56, 0.14
        min_cr = 5.0

    out = {}
    used = []
    for name, target in zip(role_names, targets):
        H = pick_hue(target, used, min_sep=30)
        used.append(H)
        # pull a bit of chroma from nearest pool entry
        nearest = min(pool, key=lambda hc: hue_dist(hc[0], H))
        C = max(base_C, min(nearest[1] * 1.05, 0.17))
        L = base_L
        lch = ensure_contrast_range((L, C, H), bg_rgb, min_cr, prefer='lighten' if is_dark else 'darken')
        Lc, Cc, Hc = lch
        if is_dark:
            Lc = min(Lc, 0.90)
        else:
            Lc = max(0.40, min(Lc, 0.68))
        out[name] = to_hex(oklch_to_srgb255(clamp_lch(Lc, Cc, Hc)))

    comment_L = 0.62 if is_dark else 0.56
    comment_C = min(bg_lch[1] * 0.5, 0.02)
    comment = ensure_contrast_range((comment_L, comment_C, bg_lch[2]), bg_rgb, 2.8, prefer='lighten' if is_dark else 'darken')
    out['syntax_comment'] = to_hex(oklch_to_srgb255(clamp_lch(*comment)))
    return out

def build_theme(img, forced_dark, glass, debug):
    px, lab, lch, center_w = sample_image(img)
    stats = image_stats(px, lch)

    # accent-aware weights for clustering
    C = lch[:, 1]
    L = lch[:, 0]
    accent_w = center_w * (0.55 + np.clip(C / 0.18, 0.0, 1.0) * 0.65)
    # downweight extreme noisy pixels a bit
    accent_w = accent_w * (0.85 + 0.15 * (1.0 - np.abs(L - 0.55)))
    clusters = kmeans_lab(lab, accent_w, k=12, iters=14, seed=42)
    if not clusters:
        clusters = [{'lab': lab.mean(axis=0), 'L': float(np.mean(L)), 'C': float(np.mean(C)),
                     'H': 30.0, 'mass': 1.0, 'frac': 1.0}]

    edge = edge_color_sample(img)

    is_dark = decide_dark(stats, forced_dark)
    bg_lch, mood = choose_bg(stats, clusters, is_dark, glass, edge)
    bg_rgb = oklch_to_srgb255(bg_lch)

    surface_lch = choose_surface(bg_lch, is_dark)
    fg_lch = choose_fg(bg_lch, clusters, is_dark, stats)
    dim_lch = choose_dim(bg_lch, fg_lch, is_dark)
    accent_lch = choose_accent(clusters, bg_lch, is_dark, stats)

    red_lch = choose_semantic(12.0, clusters, bg_lch, is_dark, stats, name='red')
    green_lch = choose_semantic(145.0, clusters, bg_lch, is_dark, stats, name='green')
    yellow_lch = choose_semantic(95.0, clusters, bg_lch, is_dark, stats, name='yellow')

    syntax = choose_syntax(clusters, bg_lch, accent_lch, is_dark, stats)

    if debug:
        print(f"IRIS_VERSION={IRIS_VERSION}", file=sys.stderr)
        print(f"is_dark={is_dark} tone(avg/med)={stats['avg_l']:.3f}/{stats['med_l']:.3f} avg_c={stats['avg_c']:.3f}", file=sys.stderr)
        print(f"dark_ratio={stats['dark_ratio']:.3f} light_ratio={stats['light_ratio']:.3f} gray={stats['gray_ratio']:.3f}", file=sys.stderr)
        print(f"true_black={stats['true_black_ratio']:.3f} true_white={stats['true_white_ratio']:.3f}", file=sys.stderr)
        print(f"edge solid={edge['solid']} L={edge['L']:.3f} C={edge['C']:.3f} H={edge['H']:.0f} spreadL={edge['spread_L']:.3f}", file=sys.stderr)
        print(f"mono_paper={stats['mono_paper']} paperL={stats['paper_l']:.3f} refL={stats['ref_l']:.3f}", file=sys.stderr)
        print(f"bg  LCH={bg_lch} {to_hex(bg_rgb)}", file=sys.stderr)
        print(f"fg  LCH={fg_lch} {to_hex(oklch_to_srgb255(fg_lch))}", file=sys.stderr)
        print(f"acc LCH={accent_lch} {to_hex(oklch_to_srgb255(accent_lch))}", file=sys.stderr)
        print("clusters:", file=sys.stderr)
        for c in clusters[:8]:
            print(f"  L={c['L']:.3f} C={c['C']:.3f} H={c['H']:.1f} frac={c['frac']:.3f}", file=sys.stderr)

    return {
        "bg":      to_hex(oklch_to_srgb255(bg_lch)),
        "surface": to_hex(oklch_to_srgb255(surface_lch)),
        "fg":      to_hex(oklch_to_srgb255(fg_lch)),
        "dim":     to_hex(oklch_to_srgb255(dim_lch)),
        "accent":  to_hex(oklch_to_srgb255(accent_lch)),
        "red":     to_hex(oklch_to_srgb255(red_lch)),
        "green":   to_hex(oklch_to_srgb255(green_lch)),
        "yellow":  to_hex(oklch_to_srgb255(yellow_lch)),
        "dark":    is_dark,
        "tone_l":  round(float(stats['avg_l']), 3),
        **syntax,
    }


def fallback(is_dark):
    # Keep the familiar pleasant fallbacks.
    if is_dark:
        return {
            "bg":              "#2d3a2e",
            "surface":         "#38483a",
            "fg":              "#c8d5b9",
            "dim":             "#8ea08d",
            "accent":          "#e8b84a",
            "red":             "#d48787",
            "green":           "#86c8a4",
            "yellow":          "#e0c070",
            "syntax_keyword":  "#c888c8",
            "syntax_string":   "#c8a068",
            "syntax_func":     "#80b0d8",
            "syntax_type":     "#70c0b8",
            "syntax_const":    "#d0a078",
            "syntax_comment":  "#7a9480",
            "syntax_param":    "#80b8c8",
            "syntax_operator": "#88b8d0",
            "dark":            True,
            "tone_l":          0.25,
        }
    return {
        "bg":              "#e8ede0",
        "surface":         "#d8e0cc",
        "fg":              "#2e3828",
        "dim":             "#5e6a58",
        "accent":          "#8b6914",
        "red":             "#b04840",
        "green":           "#3f7a58",
        "yellow":          "#9a7028",
        "syntax_keyword":  "#7c2878",
        "syntax_string":   "#7c4010",
        "syntax_func":     "#204888",
        "syntax_type":     "#1a6060",
        "syntax_const":    "#803010",
        "syntax_comment":  "#6e7a62",
        "syntax_param":    "#1a5868",
        "syntax_operator": "#204870",
        "dark":            False,
        "tone_l":          0.82,
    }


def generate(wallpaper_path, dark_mode=-1, glass=False, debug=False):
    try:
        img = load_image(wallpaper_path)
    except Exception as e:
        if debug:
            print(f"load error: {e}", file=sys.stderr)
        return fallback(dark_mode == 1)

    try:
        theme = build_theme(img, dark_mode, 1 if glass else 0, debug)
    except Exception as e:
        if debug:
            import traceback
            traceback.print_exc()
        return fallback(dark_mode == 1)

    return theme
