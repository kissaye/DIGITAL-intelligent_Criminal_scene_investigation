"""Pure Open3D plane geometry functions, isolated from database/worker imports."""
import math


def canonical_plane(model: list[float], origin) -> tuple[list[float], float]:
    n = [float(model[0]), float(model[1]), float(model[2])]
    length = math.sqrt(sum(v * v for v in n))
    if not math.isfinite(length) or length <= 0:
        raise RuntimeError("Open3D produced an invalid plane")
    n = [v / length for v in n]
    d = float(model[3]) / length - sum(n[i] * float(origin[i]) for i in range(3))
    pivot = max(range(3), key=lambda i: (abs(n[i]), -i))
    if n[pivot] < 0:
        n, d = [-v for v in n], -d
    return n, d


def plane_boundary(points, normal, d):
    """Finite in-plane rectangle from inlier extents; deliberately not an AABB."""
    import numpy as np
    n = np.asarray(normal, dtype=float)
    helper = np.array([1.0, 0.0, 0.0]) if abs(n[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
    u = np.cross(n, helper); u = u / np.linalg.norm(u)
    v = np.cross(n, u)
    base = -float(d) * n
    values = np.asarray(points, dtype=float)
    pu = (values - base) @ u; pv = (values - base) @ v
    min_u, max_u, min_v, max_v = float(pu.min()), float(pu.max()), float(pv.min()), float(pv.max())
    if (max_u - min_u) * (max_v - min_v) <= 1e-12:
        raise ValueError("Degenerate plane inliers do not define a finite surface")
    polygon = [base + u * a + v * b for a, b in ((min_u, min_v), (max_u, min_v), (max_u, max_v), (min_u, max_v))]
    minimum, maximum = values.min(axis=0), values.max(axis=0)
    return ([{"x": float(p[0]), "y": float(p[1]), "z": float(p[2])} for p in polygon], {"min": [float(x) for x in minimum], "max": [float(x) for x in maximum]})


def analyse_planes(points: list[tuple[float, float, float]], parameters: dict) -> list[dict]:
    try:
        import numpy as np
        import open3d as o3d
    except Exception as exc:
        raise RuntimeError(f"Open3D is unavailable: {exc}") from exc
    if len(points) < parameters["minInliers"]:
        return []
    original = np.asarray(points, dtype=float)
    origin = original.mean(axis=0)
    remaining = original - origin
    result = []
    for _ in range(parameters["maxPlanes"]):
        if len(remaining) < parameters["minInliers"]:
            break
        cloud = o3d.geometry.PointCloud(o3d.utility.Vector3dVector(remaining))
        model, indexes = cloud.segment_plane(parameters["distanceThreshold"], 3, parameters["numIterations"])
        if len(indexes) < parameters["minInliers"]:
            break
        inliers = remaining[indexes] + origin
        normal, d = canonical_plane(model, origin)
        try:
            polygon, bounds = plane_boundary(inliers, normal, d)
        except ValueError:
            polygon = bounds = None
        if polygon is not None:
            result.append({"sequence": len(result) + 1, "equation": {"a": normal[0], "b": normal[1], "c": normal[2], "d": d}, "inlier_count": len(indexes), "inlier_ratio": len(indexes) / len(points), "boundary_polygon": polygon, "bounds": bounds})
        mask = [True] * len(remaining)
        for index in indexes:
            mask[index] = False
        remaining = remaining[mask]
    return result
