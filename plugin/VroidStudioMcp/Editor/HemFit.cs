using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;
using Object = UnityEngine.Object;

namespace VroidStudioMcp;

// Fit the original fabric to the original skin. Both then pass through the same body field.
internal sealed class HemFit
{
    readonly Vector3 hip, knee;
    readonly float length, hem, amount;
    readonly HorizontalSurface surface;
    readonly float intercept, slope;
    internal float HemY(float x) => intercept + slope * MathF.Abs(x);
    internal float SaddleY { get; }

    HemFit(Mesh skin, Vector3 hip, Vector3 knee, float hem, float amount, bool cut,
        float intercept, float slope)
    {
        this.hip = hip;
        this.knee = knee;
        this.hem = hem;
        this.amount = amount;
        this.intercept = intercept;
        this.slope = slope;
        length = hip.y - knee.y;
        surface = new HorizontalSurface(skin, knee.y, cut ? hip.y + .3f * length : hip.y);
        if (cut)
            SaddleY = skin.vertices.ToArray().Where(p => MathF.Abs(p.x) < .004f * length && p.y > hip.y - .35f * length)
                .Select(p => p.y).DefaultIfEmpty(hip.y - .16f * length).Min();
    }

    // Stock shorts can be full-length pants cut out by texture alpha. Sample across
    // triangles, including the space between rings, to find the visible leg openings.
    internal static HemFit Create(SkinnedMeshRenderer renderer, Mesh skin, Vector3 hip, Vector3 knee, float amount,
        bool cut)
    {
        var mesh = renderer.sharedMesh;
        var material = renderer.sharedMaterial;
        if (mesh.subMeshCount != 1 || material == null || !material.name.Contains("_Bottoms_") ||
            material.mainTexture == null) return null;
        float length = hip.y - knee.y;
        var points = mesh.vertices.ToArray();
        var uv = mesh.uv.ToArray();
        if (uv.Length != points.Length) return null;
        var indices = mesh.triangles.ToArray();
        const int size = 256, bands = 32;
        var pixels = ReadAlpha(material.mainTexture, size);
        bool Opaque(Vector2 t)
        {
            int x = Math.Clamp((int)(t.x * size), 0, size - 1);
            int y = Math.Clamp((int)(t.y * size), 0, size - 1);
            return pixels[y * size + x].a >= 128;
        }
        int[] total = new int[bands + 2], visible = new int[bands + 2];
        for (int i = 0; i < indices.Length; i += 3)
        {
            int a = indices[i], b = indices[i + 1], c = indices[i + 2];
            for (int j = 0; j <= 6; ++j)
            for (int k = 0; k <= 6 - j; ++k)
            {
                float u = j / 6f, v = k / 6f, w = 1 - u - v;
                var p = points[a] * u + points[b] * v + points[c] * w;
                float down = (hip.y - p.y) / length;
                if (down < 0 || down >= (float)total.Length / bands) continue;
                // A continuous panel across the legs is a skirt, even with alpha trim.
                if (down > .42f && down < .68f && MathF.Abs(p.x) < .01f * length &&
                    MathF.Abs(p.z - hip.z) > .18f * length) return null;
                var t = uv[a] * u + uv[b] * v + uv[c] * w;
                int row = (int)(down * bands);
                total[row]++;
                if (Opaque(t)) visible[row]++;
            }
        }
        int last = Array.FindLastIndex(visible, n => n > 0);
        while (last >= 0 && visible[last] < .4f * total[last]) last--;
        if (last < 5 || last >= bands - 1) return null;
        float hem = (last + 1f) / bands;
        float intercept = hip.y - hem * length, slope = 0;
        if (cut)
        {
            // Resolve the stock cuff's tilt at sub-band precision. Pool both
            // legs so asymmetry in the texture cannot skew the new curve.
            var samples = new List<(float X, float Y)>();
            for (int i = 0; i < indices.Length; ++i)
            {
                int a = indices[i], b = indices[i % 3 == 2 ? i - 2 : i + 1];
                if (points[a].y >= points[b].y || points[b].y < intercept - .12f * length ||
                    points[a].y > intercept + .12f * length || Opaque(uv[a]) || !Opaque(uv[b])) continue;
                float lo = 0, hi = 1;
                for (int j = 0; j < 8; ++j)
                {
                    float mid = (lo + hi) / 2;
                    if (Opaque(Vector2.Lerp(uv[a], uv[b], mid))) hi = mid;
                    else lo = mid;
                }
                var p = Vector3.Lerp(points[a], points[b], hi);
                if (MathF.Abs(p.y - intercept) < .12f * length) samples.Add((MathF.Abs(p.x), p.y));
            }
            if (samples.Count >= 6)
            {
                float x = samples.Average(s => s.X), y = samples.Average(s => s.Y);
                float variance = samples.Sum(s => (s.X - x) * (s.X - x));
                if (variance > .01f * length * length)
                    slope = Math.Clamp(samples.Sum(s => (s.X - x) * (s.Y - y)) / variance, -.3f, .3f);
                intercept = y - x * slope;
            }
        }
        return new HemFit(skin, hip, knee, hem, amount, cut, intercept, slope);
    }

    static Color32[] ReadAlpha(Texture texture, int size)
    {
        var previous = RenderTexture.active;
        var target = RenderTexture.GetTemporary(size, size, 0, RenderTextureFormat.ARGB32, RenderTextureReadWrite.Linear);
        var copy = new Texture2D(size, size, TextureFormat.RGBA32, false);
        try
        {
            Graphics.Blit(texture, target);
            RenderTexture.active = target;
            copy.ReadPixels(new Rect(0, 0, size, size), 0, 0);
            return copy.GetPixels32().ToArray();
        }
        finally
        {
            RenderTexture.active = previous;
            RenderTexture.ReleaseTemporary(target);
            Object.Destroy(copy);
        }
    }

    internal Vector3 Apply(Vector3 p)
    {
        float down = (hip.y - p.y) / length;
        float start = MathF.Max(.02f, hem - .4f);
        float end = MathF.Min(1, hem + .32f);
        if (down <= start || down >= end || MathF.Abs(p.x) < .0001f) return p;
        var origin = Vector3.Lerp(hip, knee, down);
        origin.x *= MathF.Sign(p.x);
        origin.y = p.y;
        var ray = p - origin;
        float radius = ray.magnitude;
        if (radius < .001f) return p;
        var direction = ray / radius;
        // The straight panels between coarse cuff vertices cut inside a fitted ring.
        // Leave extra room across the broad front and rear panels.
        float clearance = (.018f + .005f * direction.z * direction.z) * length;
        float slack = radius - surface.Radius(origin, direction) - clearance;
        if (slack <= 0) return p;
        float t = MathF.Min(1, down < hem ? (down - start) / (.75f * (hem - start))
            : (end - down) / (.75f * (end - hem)));
        t = MathF.Min(t, MathF.Abs(p.x) / (.009f * length));
        return p - direction * (slack * amount * t * t * (3 - 2 * t));
    }

    static float Smooth(float f)
    {
        f = Math.Clamp(f, 0, 1);
        return f * f * (3 - 2 * f);
    }

    internal float Lift(Vector3 p, float saddle, float cut)
    {
        float lift = MathF.Max(0, SaddleY - saddle - .032f * length);
        return lift * cut * Smooth(1 - MathF.Abs(p.x) / (.24f * length))
            * Smooth(1 - (p.y - saddle) / (.38f * length));
    }

    internal Vector3 FitOpening(Vector3 p, float distance, float cut, float saddle)
    {
        float blend = Smooth(12 * cut) * Smooth(1 - distance / (.25f * length));
        var standard = amount > 0 ? Apply(p) : p;
        if (blend == 0) return standard;
        // Close some of the drop between the trouser saddle and the body before
        // projecting the new edge. Keep the centre seam below the skin.
        float x = MathF.Abs(p.x);
        p.y += Lift(p, saddle, cut);
        var origin = Vector3.Lerp(hip, knee, (hip.y - p.y) / length);
        origin.y = p.y;
        origin.x *= MathF.Sign(p.x);
        var ray = p - origin;
        float radius = ray.magnitude;
        if (radius > .001f)
        {
            var direction = ray / radius;
            float slack = radius - surface.Radius(origin, direction) - .012f * length;
            if (slack > 0) p -= direction * (slack * Smooth(x / (.08f * length)));
        }
        return Vector3.Lerp(standard, p, blend);
    }
}

internal sealed class HorizontalSurface
{
    readonly List<(Vector3 A, Vector3 B, Vector3 C)> surface = new();

    internal HorizontalSurface(Mesh mesh, float lower, float upper, Func<Vector3, Vector3> map = null)
    {
        var vertices = mesh.vertices.ToArray();
        if (map != null)
            for (int i = 0; i < vertices.Length; ++i) vertices[i] = map(vertices[i]);
        var indices = mesh.triangles.ToArray();
        for (int i = 0; i < indices.Length; i += 3)
        {
            var a = vertices[indices[i]];
            var b = vertices[indices[i + 1]];
            var c = vertices[indices[i + 2]];
            if (MathF.Min(a.y, MathF.Min(b.y, c.y)) < upper &&
                MathF.Max(a.y, MathF.Max(b.y, c.y)) > lower) surface.Add((a, b, c));
        }
    }

    // Nearest positive ray hit at the garment vertex's height.
    internal float Radius(Vector3 origin, Vector3 direction)
    {
        float nearest = float.PositiveInfinity;
        foreach (var (a, b, c) in surface)
        {
            if (a.y > origin.y && b.y > origin.y && c.y > origin.y ||
                a.y < origin.y && b.y < origin.y && c.y < origin.y) continue;
            var e = b - a;
            var f = c - a;
            var h = Vector3.Cross(direction, f);
            float det = Vector3.Dot(e, h);
            if (MathF.Abs(det) < 1e-10f) continue;
            var s = origin - a;
            float u = Vector3.Dot(s, h) / det;
            if (u < 0 || u > 1) continue;
            var q = Vector3.Cross(s, e);
            float v = Vector3.Dot(direction, q) / det;
            if (v < 0 || u + v > 1) continue;
            float distance = Vector3.Dot(f, q) / det;
            if (distance > 0 && distance < nearest) nearest = distance;
        }
        return nearest;
    }
}
