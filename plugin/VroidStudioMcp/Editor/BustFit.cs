using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;

namespace VroidStudioMcp;

// In bind space +Z faces the viewer. Moving in Z keeps each triangle's XY
// footprint fixed, so the skin depth can also constrain the panel interior.
internal sealed class BustFit
{
    const int Half = 112, Samples = 72;
    readonly float[,] skin = new float[2 * Half + 1, 2 * Half + 1];
    readonly Vector3 origin;
    readonly float span, step, center, under;

    internal BustFit(Vector3 chest, Vector3 upper, float center, float under)
    {
        origin = upper;
        span = upper.y - chest.y;
        step = span / Samples;
        this.center = center;
        this.under = under;
    }

    void Raster(Vector3 a, Vector3 b, Vector3 c, Action<int, int, float, float, float> visit)
    {
        a = (a - origin) / step;
        b = (b - origin) / step;
        c = (c - origin) / step;
        int Min(float x, float y, float z) => Math.Max(-Half, (int)MathF.Ceiling(MathF.Min(x, MathF.Min(y, z))));
        int Max(float x, float y, float z) => Math.Min(Half, (int)MathF.Floor(MathF.Max(x, MathF.Max(y, z))));
        int x0 = Min(a.x, b.x, c.x), x1 = Max(a.x, b.x, c.x);
        int y0 = Min(a.y, b.y, c.y), y1 = Max(a.y, b.y, c.y);
        b -= a;
        c -= a;
        float det = b.x * c.y - b.y * c.x;
        if (MathF.Abs(det) < 1e-6f) return;
        for (int y = y0; y <= y1; ++y)
        for (int x = x0; x <= x1; ++x)
        {
            float v = ((x - a.x) * c.y - (y - a.y) * c.x) / det;
            float w = ((y - a.y) * b.x - (x - a.x) * b.y) / det;
            float u = 1 - v - w;
            if (u >= 0 && v >= 0 && w >= 0) visit(x + Half, y + Half, u, v, w);
        }
    }

    internal void Include(Vector3[] points, int[] tris, Func<int, bool> protect)
    {
        var skip = Enumerable.Range(0, points.Length).Select(protect).ToArray();
        for (int i = 0; i < tris.Length; i += 3)
        {
            int j = tris[i], k = tris[i + 1], l = tris[i + 2];
            if (skip[j] || skip[k] || skip[l]) continue;
            var a = points[j];
            var b = points[k];
            var c = points[l];
            if (MathF.Max(a.z, MathF.Max(b.z, c.z)) <= origin.z) continue;
            Raster(a, b, c, (x, y, u, v, w) =>
                skin[x, y] = MathF.Max(skin[x, y], a.z * u + b.z * v + c.z * w - origin.z));
        }
    }

    static float Ramp(float t)
    {
        t = Math.Clamp(t, 0, 1);
        return t * t * (3 - 2 * t);
    }

    float Pull(Vector3 p)
    {
        var d = (p - origin) / span;
        float x = MathF.Abs(d.x);
        if (x >= 1 || d.y <= -1 || d.y >= .82f || d.z <= .25f) return 0;
        float mid = center * Ramp(1 - x / .65f) * Ramp((d.y + .82f) / .65f) * Ramp((.82f - d.y) / .67f);
        float low = under * Ramp((1 - x) / .48f) * Ramp((d.y + 1) / .38f) * Ramp(-d.y / .5f);
        if (mid + low <= 0) return 0;
        float depth = skin[Half + (int)MathF.Round(d.x * Samples), Half + (int)MathF.Round(d.y * Samples)];
        if (depth < .22f * span) return 0;
        float slack = p.z - origin.z - depth;
        float free = MathF.Max(0, slack - .045f * span);
        return mid * MathF.Min(free, .32f * span) + (1 - mid) * low * MathF.Min(free, .18f * span);
    }

    internal Vector3[] Fit(Vector3[] points, int[] tris, Func<int, bool> protect)
    {
        // UV splits share a displacement and the tightest clearance limit.
        var groups = new Dictionary<Vector3, int>();
        var group = new int[points.Length];
        var pull = new float[points.Length];
        for (int i = 0; i < points.Length; ++i)
        {
            if (groups.TryAdd(points[i], i)) pull[i] = Pull(points[i]);
            group[i] = groups[points[i]];
            if (pull[group[i]] > 0 && protect(i)) pull[group[i]] = 0;
        }
        // A coarse panel can cross the skin halfway along an edge even when
        // every vertex clears it. Limit all contributors to the sampled gap.
        var limit = (float[])pull.Clone();
        for (int i = 0; i < tris.Length; i += 3)
        {
            int a = group[tris[i]], b = group[tris[i + 1]], c = group[tris[i + 2]];
            if (pull[a] + pull[b] + pull[c] == 0) continue;
            // For Z-only movement the area vector is affine in the three pulls.
            // Bound the negative contributions even if a neighbour later stays put.
            var ab = points[b] - points[a];
            var ac = points[c] - points[a];
            var normal = Vector3.Cross(ab, ac);
            if (normal.sqrMagnitude > 1e-18f)
            {
                float Loss(int index, Vector3 edge) =>
                    MathF.Max(0, Vector3.Dot(normal, Vector3.Cross(Vector3.forward, edge)) * pull[index]);
                float loss = Loss(a, ab - ac) + Loss(b, ac) + Loss(c, -ab);
                float budget = .8f * normal.sqrMagnitude;
                if (loss > budget)
                {
                    float scale = budget / loss;
                    limit[a] = MathF.Min(limit[a], pull[a] * scale);
                    limit[b] = MathF.Min(limit[b], pull[b] * scale);
                    limit[c] = MathF.Min(limit[c], pull[c] * scale);
                }
            }
            Raster(points[a], points[b], points[c], (x, y, u, v, w) =>
            {
                if (skin[x, y] <= 0) return;
                float delta = u * pull[a] + v * pull[b] + w * pull[c];
                if (delta < 1e-7f) return;
                float gap = u * points[a].z + v * points[b].z + w * points[c].z - origin.z - skin[x, y];
                float ratio = MathF.Max(0, gap - .015f * span) / delta;
                if (ratio >= 1) return;
                if (u > 0) limit[a] = MathF.Min(limit[a], ratio * pull[a]);
                if (v > 0) limit[b] = MathF.Min(limit[b], ratio * pull[b]);
                if (w > 0) limit[c] = MathF.Min(limit[c], ratio * pull[c]);
            });
        }
        if (!limit.Any(v => v > 0)) return null;
        for (int i = 0; i < points.Length; ++i) points[i].z -= limit[group[i]];
        return points;
    }
}
