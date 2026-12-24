"""Headset deformation in VRM bind coordinates. All distances here are millimeters."""

import numpy as np


def ease(t):
    u = np.clip(t, 0, 1)
    return u * u * (3 - 2 * u)


def bell(t):
    return np.exp(-t * t)


def jaw_field(p, strength):
    """Fill the two hollows beside the tip, fading before the mouth and neck."""
    x, y, z = p.T
    r = np.abs(x)
    rim = np.maximum(-12, 20.7 - 0.015 * r * r)
    depth = ease((z - rim) / 17)
    cap = 1436 + 32 * ease((r - 12) / 47)
    weight = depth * ease((cap - y) / 16) * ease((72 - r) / 18) * strength
    dx = 0.064 * x * ease((65 - r) / 34)
    dy = 0.63 * bell(x / 10) - 2.28 * bell((r - 34) / 17.8) * ease(r / 20)
    return np.stack([dx, dy, np.zeros_like(x)], axis=1) * weight[:, None]


def contour(p, trim, drop):
    """Refine the oblique cheek while supporting the frontal jaw at the neck."""
    x, y, z = p.T
    r = np.abs(x)
    # Roll the falloff toward the ear to avoid a second silhouette below the eye.
    cap = 1482 + 35 * ease((43 - z) / 19)
    cheek = (
        ease((cap - y) / (23 + 19 * ease((42 - z) / 19)))
        * ease((y - 1432) / 32)
        * ease((r - 43) / 20)
        * ease((z + 12) / 25)
        * ease((57 - z) / 26)
    )
    rim = np.maximum(-12, 20.7 - 0.015 * r * r)
    mask = (
        ease((z - rim) / 14)
        * ease((66 - r) / 22)
        * ease((1437 + 14 * ease((r - 14) / 23) - y) / 17)
    )
    chin = (0.42 + 0.58 * bell(r / 19) + 0.56 * ease((43 - z) / 16)) * mask
    lower = (
        ease((z - 36) / 14)
        * ease((1440 - y) / 14)
        * ease((r - 10) / 15)
        * ease((51 - r) / 19)
    )
    dx = -np.sign(x) * trim * cheek
    dy = -drop * chin + 0.6 * cheek + 0.57 * lower
    dz = -1.25 * cheek
    return np.stack([dx, dy, dz], axis=1)


def smile(p, shift, lift, tilt):
    """Shape the closed seam and inner wall together in bind space."""
    x, y, z = p.T
    weight = (
        ease((40 - abs(x)) / 14)
        * ease((y - 1428) / 12)
        * ease((1460 - y) / 8)
        * ease((z - 43) / 14)
    )
    corner = ease(abs(x) / 15.5)
    dx = shift + 0.015 * x
    dy = lift * (1 - corner) + tilt * np.clip(x / 12, -1, 1) - 0.16 * corner
    dz = -0.21 * bell((y - 1440) / 3) * bell(x / 9)
    return np.stack([dx, dy, dz], axis=1) * weight[:, None]


def rear_cheek(points, pull):
    """Fit both sides of the face/body join with the same lateral offset in mm."""
    x, y, z = points.T
    r = abs(x)
    mask = (
        ease((r - 30) / 31) * ease((93 - r) / 16)
        * ease((y - 1416) / 28) * ease((1504 - y) / 43)
        * ease((z + 60) / 36) * ease((29 - z) / 11)
    )
    # Tuck the ridge behind the ear, supporting the hollow just ahead of it.
    ridge = (6.0 + 2.25 * bell((y - 1455) / 14)) * ease((8 - z) / 19)
    hollow = 1.4 * bell((z - 6) / 13) * bell((y - 1453) / 16)
    new = points.copy()
    new[:, 0] -= np.sign(x) * (ridge + 1.2 * ease((14 - z) / 21) - hollow) * mask * pull
    return new


def _cheek_masks(points):
    x, y, z = points.T
    r = abs(x)
    rim = np.maximum(-12, 18 - 0.016 * r * r)
    front = ease((z - rim) / 15) * ease((y - 1384) / 19) * ease((1438 - y) / 17)
    side = ease((y - 1408) / 12) * ease((1472 - y) / 29) * ease((z + 38) / 38)
    # Keep the lip corners fixed even for a wide mouth viewed from below.
    side *= np.maximum(ease((r - 20) / 14), ease((1439 - y) / 15))
    side *= 1 - ease((z - 36) / 20) * ease((y - 1417) / 21)
    return front, side


def round_cheek(points, strength):
    x = points[:, 0]
    r = abs(x)
    front, side = _cheek_masks(points)
    blend = (1 - bell(x / 22)) * bell((r - 33) / 28) * side
    dy = 2 * bell(x / 17) * front - 2.65 * blend
    dx = 0.029 * x * side * ease((r - 6) / 20) * ease((71 - r) / 26)
    return points + strength * np.column_stack([dx, dy, np.zeros_like(x)])


def sculpt_edge(points, strength):
    """Keep the corner by the mouth while tapering the underside toward the tip."""
    x, y, z = points.T
    r = abs(x)
    front, side = _cheek_masks(points)
    tip = -(3.04 * bell(x / 21) + 0.88 * bell(x / 6)) * front
    under = ease((43 - z) / 14) * ease(r / 12)
    cut = side * (
        2.0 * bell((r - 40) / 20) * ease(r / 20)
        + under * (1.79 * bell((r - 16) / 7) + 1.85 * bell((r - 40) / 15))
    )
    # Roll the upper falloff behind the eye so the far cheek stays smooth in profile.
    inset = (
        ease((y - 1420) / 46) * ease((1499 - y) / 29)
        * ease((r - 42) / 16) * ease((z + 63) / 43) * ease((66 - z) / 22)
        * (1 - ease((z - 25) / 11) * ease((y - 1471) / 11))
    )
    rear = 0.14 * inset * ease((10 - z) / 25)
    corner = bell((r - 53) / 10) * side
    taper = 0.25 * ease(r / 22) * side * bell((r - 25) / 14)
    cheek = inset * (0.5 + 1.6 * ease((z - 21) / 29))
    dx = -np.sign(x) * (cheek + rear + taper - 0.14 * corner)
    dy = tip + cut + 0.94 * corner
    return points + strength * np.column_stack([dx, dy, -0.37 * inset * ease((z + 5) / 30)])


def neon_face(points, strength=1.0):
    p = np.array(points, dtype=float, copy=True)
    x, y, z = p[:, 0], p[:, 1], p[:, 2]
    ax, sx = np.abs(x), np.sign(x)
    mouth_k = 1.0 - (1.0 - ease((ax - 22.0) / 8.0)) * ease((y - 1430.0) / 8.0)
    eye_k = 1.0 - ease((y - 1472.0) / 10.0)
    cloth_k = ease((y - 1370.0) / 24.0)
    # Keep the collar fixed and protect wide vowels in low views.
    cloth_k *= np.maximum(ease((y - 1414.0) / 8.0), ease((z - 23.0) / 8.0))
    corner_k = 1.0 - ease((z - 36.0) / 20.0) * ease((y - 1417.0) / 21.0)
    mask = corner_k * mouth_k * eye_k * cloth_k * ease((z + 15.0) / 18.0)
    chin_lift = bell(ax / 54.0) * bell((y - 1411.0) / 22.0)
    tip = bell(ax / 15.0) * bell((y - 1410.0) / 15.0) * ease((z - 22.0) / 22.0)
    cheek = bell((ax - 54.0) / 28.0) * bell((y - 1448.0) / 26.0) * ease((ax - 16.0) / 28.0)
    dx = (2.6 * cheek - 0.7 * tip * ease(ax / 5.0)) * sx
    dy = 2.8 * chin_lift
    dz = 0.9 * tip + 1.4 * cheek
    d = np.stack((dx, dy, dz), axis=1) * mask[:, None]
    mag = np.linalg.norm(d, axis=1, keepdims=True)
    d *= np.minimum(1.0, 5.0 / np.maximum(mag, 1e-6))
    return points + d * strength


def upper_cheek(points, strength):
    p = points.astype(float, copy=True)
    if strength == 0:
        return p
    x, y, z = points.T
    ax = np.abs(x)
    sx = np.sign(x)

    m_x = ease((ax - 38.0) / 10.0)
    m_y_lo = ease((y - 1440.0) / 18.0)
    m_y_hi = ease((1508.0 - y) / 18.0)
    m_z_lo = ease((z + 38.0) / 24.0)
    base = m_x * m_y_lo * m_y_hi * m_z_lo

    m_lat_z = ease((35.0 - z) / 16.0)
    w_lat = base * m_lat_z * bell((y - 1471.0) / 14.0) * bell((z - 10.0) / 28.0)

    m_obl_y = ease((1482.0 - y) / 10.0)
    m_obl_z = ease((50.0 - z) / 8.0)
    w_obl = base * m_obl_y * m_obl_z * bell((y - 1472.0) / 13.0) * bell((z - 35.0) / 16.0)

    m_hiz_x = ease((ax - 40.0) / 8.0)
    m_hiz_lo = ease((z - 45.0) / 7.0)
    m_hiz_hi = ease((68.0 - z) / 10.0)
    w_hi_z = base * m_obl_y * m_hiz_x * m_hiz_lo * m_hiz_hi * bell((y - 1463.0) / 17.0)

    w_x = 1.15 * w_lat + 0.95 * w_obl * (1.0 - 0.35 * w_lat) - 0.45 * w_hi_z
    w_z = 0.25 * w_lat + 0.40 * w_obl * (1.0 - 0.25 * w_lat) - 0.45 * w_hi_z

    p[:, 0] = x + sx * strength * w_x
    p[:, 2] = z + strength * w_z
    # Residual offsets in mm fitted to the 25e silhouette at 13 yaw angles.
    mask = m_x * ease((y - 1440) / 12) * m_y_hi * m_z_lo
    mask *= 1 - ease((z - 22) / 13) * ease((y - 1471) / 11)
    heights = np.array([bell((y - h) / 12) for h in (1452, 1465, 1478, 1490)])
    for center, span, depth, offsets in (
        (7, 22, 0.1, [0.62, -2.34, -0.81, 0.67]),
        (33, 15, 0.4, [0.10, -0.14, -1.33, -0.17]),
        (51, 14, 0.9, [-0.25, -0.20, 0.65, 0.23]),
    ):
        shift = strength * mask * bell((z - center) / span) * (offsets @ heights)
        p[:, 0] += sx * shift
        p[:, 2] += depth * shift
    p[:, 0] += strength * sx * mask * bell((y - 1475) / 15) * (
        1.35 * bell((z - 26) / 7) - 0.67 * bell((z - 37) / 8)
    )
    return p


def mandible(p, taper, tuck):
    """Narrow the jaw behind the smile and lift the underside toward the neck."""
    x, y, z = p.T
    r = abs(x)
    rim = np.maximum(-12, 20.7 - 0.015 * r * r)
    weight = (
        ease((z - rim) / 16)
        * ease((74 - r) / 18)
        * ease((1481 - y) / 32)
        * (1 - ease((y - 1426) / 10) * ease((41 - r) / 15))
    )
    flank = ease((r - 12) / 42) * ease((65 - z) / 27)
    under = bell((z - 29) / 17) * ease((1449 - y) / 24)
    tip = bell(x / 7) * ease((1428 - y) / 16) * ease((z - 32) / 16)
    dx = -np.sign(x) * taper * flank
    dy = tuck * under * 0.25 + 0.65 * tip - 0.65 * bell(x / 24) * ease((1430 - y) / 16)
    dz = 1.6 * bell(x / 22) * ease((1431 - y) / 17) * ease((z - 36) / 19) - 1.1 * flank
    return np.column_stack([dx, dy, dz]) * weight[:, None]


def low_jaw(p, degrees):
    """Counter-rotate the visible chin about the neck for the low camera."""
    x, y, z = p.T
    r = abs(x)
    depth = np.maximum(0, z - np.maximum(-10, 20.7 - 0.010 * r * r))
    lateral = ease((r - 18) / 26)
    mask = (
        ease(depth / 16)
        * ease((75 - r) / 23)
        * ease((1437 + 38 * lateral - y) / (21 + 10 * lateral))
    )
    angle = np.deg2rad(degrees)
    reach = depth * (1 - 0.88 * ease(r / 55))
    rise = y - 1415 - 0.45 * r
    dx = -0.047 * x * ease(r / 36) * ease((depth - 6) / 20)
    dy = (np.cos(angle) - 1) * rise - np.sin(angle) * reach
    dz = np.sin(angle) * np.minimum(0, rise) + (np.cos(angle) - 1) * reach
    return np.column_stack([dx, dy, dz]) * mask[:, None]


def field(p, cfg):
    if "jawTaper" in cfg:
        return mandible(p, cfg["jawTaper"], cfg["underLift"])
    if "lipShift" in cfg:
        return smile(p, cfg["lipShift"], cfg["centerLift"], cfg["cornerTilt"])
    if "cheekTrim" in cfg:
        return contour(p, cfg["cheekTrim"], cfg["chinDrop"])
    if "jawFill" in cfg:
        return jaw_field(p, cfg["jawFill"])
    x, y, z = p.T
    r = np.abs(x)
    # Fade to the unchanged neck ring, pinnae, scalp and back of the skull.
    # Follow the curved neck join so the lower cheek never hits a flat cutoff.
    rim = np.maximum(-12, 20.7 - 0.015 * r * r)
    lateral = ease((1480 - y) / 25) * ease(r / 30)
    depth = lateral * ease((z - rim) / 18) + (1 - lateral) * ease((z - 20) / 19)
    front = depth * ease((92 - r) / 16) * ease((1614 - y) / 58)
    jaw = bell((y - 1443) / 32) * ease((r - 16) / 37)
    under = ease((1450 - y) / 32) * ease((69 - z) / 28)
    tip = bell((y - 1406) / 22) * bell(x / 38)
    mid = bell((y - 1473) / 19) * bell((r - 49) / 25)
    dx = -np.sign(x) * (cfg["cheek"] * jaw + 0.75 * under * ease(r / 37))
    dy = cfg["chin"] * tip + 1.8 * under * (1 - tip) + 0.42 * jaw + 1.1 * mid
    dz = 1.32 * mid - 0.9 * tip - 0.85 * jaw
    # A common function moves all layers of the orbit and all lip surfaces.
    orbit = ease((r - 3) / 15) * ease((y - 1464) / 18) * ease((1557 - y) / 27)
    dx -= np.sign(x) * cfg["inset"] * orbit
    dy -= (
        cfg["lid"]
        * orbit
        * ease((y - 1491) / 18)
        * ease((1530 - y) / 18)
        * ease((82 - r) / 23)
    )
    dz += 0.94 * orbit * bell((y - 1529) / 19)
    nose = bell(x / 10) * ease((z - 57) / 20)
    dz += nose * (-cfg["nose"] * bell((y - 1466) / 6) + 1.05 * bell((y - 1479) / 9))
    lips = bell((y - 1444) / 15) * ease((37 - r) / 16)
    dx -= cfg["mouth"] * x * lips
    dy += lips * (0.28 + 0.52 * ease(r / 13))
    dz += lips * (0.34 + 0.82 * bell((y - 1448) / 5))
    return np.stack([dx, dy, dz], axis=1) * front[:, None]


def transform(p, n, cfg):
    # Carry hand-painted normal directions through the same smooth deformation.
    basis = np.eye(3)
    grad = np.stack(
        [(field(p + 0.02 * b, cfg) - field(p - 0.02 * b, cfg)) / 0.04 for b in basis],
        axis=1,
    )
    jac = grad + basis
    if np.min(np.linalg.det(jac)) < 0.35:
        raise ValueError("Collapsed deformation")
    normal = np.linalg.solve(jac, n[..., None])[..., 0]
    if "jawTaper" in cfg:
        normal = 0.75 * n + 0.25 * normal
    if "cheekTrim" in cfg:
        # Retain the painted cheek plane, leaving the new silhouette normals at the rim.
        keep = (ease((p[:, 2] - 19) / 17) * ease((p[:, 1] - 1435) / 21))[:, None]
        normal += keep * (n - normal)
    initial = np.linalg.norm(n, axis=1, keepdims=True)
    normal *= initial / np.maximum(1e-12, np.linalg.norm(normal, axis=1, keepdims=True))
    return p + field(p, cfg), normal
