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


def field(p, cfg):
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
    initial = np.linalg.norm(n, axis=1, keepdims=True)
    normal *= initial / np.maximum(1e-12, np.linalg.norm(normal, axis=1, keepdims=True))
    return p + field(p, cfg), normal
