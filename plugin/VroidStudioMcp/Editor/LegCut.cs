using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;
using Object = UnityEngine.Object;

namespace VroidStudioMcp;

// Refine and clip in neutral garment space, before the shared body field and skinning.
internal static class LegCut
{
    // Projected opening vertices can be much denser than the parent panels. Shade the
    // front as one rounded panel so individual clipped triangles don't flip toon bands.
    static void SmoothPanel(Mesh mesh, Vector3 hip, float width, float length, float cut)
    {
        var points = mesh.vertices;
        var normals = mesh.normals;
        float depth = points.Max(p => p.z) - hip.z;
        if (depth <= .01f * length) return;
        for (int i = 0; i < points.Length; i++)
        {
            var p = points[i];
            float forward = (p.z - hip.z) / depth;
            float blend = Mathf.SmoothStep(0, 1, (forward - .16f) / .44f)
                * Mathf.SmoothStep(0, 1, (hip.y + .17f * length - p.y) / (.15f * length))
                * Mathf.SmoothStep(0, 1, cut * 2);
            if (blend <= 0) continue;
            float slope = Math.Clamp((p.y - hip.y) / length, -.18f, .14f);
            var panel = new Vector3(p.x * depth / (width * width), slope, forward).normalized;
            normals[i] = Vector3.Lerp(normals[i], panel, blend).normalized;
        }
        mesh.normals = normals;
    }

    static BoneWeight Blend(BoneWeight a, BoneWeight b, float t)
    {
        var weights = new Dictionary<int, float>();
        void Add(int bone, float weight)
        {
            if (weight > 0) weights[bone] = weights.GetValueOrDefault(bone) + weight;
        }
        void Include(BoneWeight v, float scale)
        {
            Add(v.boneIndex0, v.weight0 * scale);
            Add(v.boneIndex1, v.weight1 * scale);
            Add(v.boneIndex2, v.weight2 * scale);
            Add(v.boneIndex3, v.weight3 * scale);
        }
        Include(a, 1 - t);
        Include(b, t);
        var sorted = weights.OrderByDescending(pair => pair.Value).Take(4).ToArray();
        float sum = sorted.Sum(pair => pair.Value);
        if (!(sum > 0)) throw new InvalidOperationException("Unweighted shorts edge");
        Array.Resize(ref sorted, 4);
        return new BoneWeight
        {
            boneIndex0 = sorted[0].Key, weight0 = sorted[0].Value / sum,
            boneIndex1 = sorted[1].Key, weight1 = sorted[1].Value / sum,
            boneIndex2 = sorted[2].Key, weight2 = sorted[2].Value / sum,
            boneIndex3 = sorted[3].Key, weight3 = sorted[3].Value / sum
        };
    }

    internal static Mesh Build(Mesh source, HemFit fit, Vector3 hip, Vector3 knee, float cut,
        float shape, Func<Vector3, Vector3> map)
    {
        var points = source.vertices.ToList();
        var uv = source.uv.ToList();
        var weights = source.boneWeights.ToList();
        float length = hip.y - knee.y;
        float saddle = points.Where(p => MathF.Abs(p.x) < .001f * length && p.y > hip.y - .36f * length)
            .Select(p => p.y).DefaultIfEmpty(hip.y).Min();
        float width = points.Where(p => MathF.Abs(p.y - hip.y) < .12f * length)
            .Select(p => MathF.Abs(p.x)).DefaultIfEmpty().Max();
        if (saddle >= hip.y || width < hip.x || width <= .035f * length || weights.Count != points.Count)
            return null;

        float inner = MathF.Max(saddle - .027f * length, fit.SaddleY - .059f * length);
        float outer = hip.y + (-.091f + (shape < 0 ? .085f : .16f) * shape) * length;
        float Distance(Vector3 p)
        {
            float x = Math.Clamp((MathF.Abs(p.x) - .035f * length) / (width - .035f * length), 0, 1);
            float back = Math.Clamp(.5f - (p.z - hip.z) / (.32f * length), 0, 1);
            back *= back * (3 - 2 * back);
            // Delay the rise at the rear and keep a continuous strip across the saddle.
            float rise = MathF.Pow(x, 1.38f + .70f * back - .22f * shape);
            float target = inner + (outer - inner) * rise;
            float start = MathF.Min(fit.HemY(p.x), target);
            return p.y + fit.Lift(p, saddle, cut) - ((1 - cut) * start + cut * target);
        }

        var distances = points.Select(Distance).ToList();
        var midpoints = new Dictionary<(int, int), int>();
        var cuts = new Dictionary<(int, int), int>();
        var faces = new List<int>();
        int Split(int a, int b, bool clip)
        {
            if (a > b) (a, b) = (b, a);
            var cache = clip ? cuts : midpoints;
            if (cache.TryGetValue((a, b), out int found)) return found;
            float t = clip ? distances[a] / (distances[a] - distances[b]) : .5f;
            if (t <= .00001f) return a;
            if (t >= .99999f) return b;
            int i = points.Count;
            var p = Vector3.Lerp(points[a], points[b], t);
            points.Add(p);
            uv.Add(Vector2.Lerp(uv[a], uv[b], t));
            weights.Add(Blend(weights[a], weights[b], t));
            distances.Add(clip ? 0 : Distance(p));
            cache.Add((a, b), i);
            return i;
        }

        void Emit(int a, int b, int c)
        {
            if (a == b || b == c || c == a) return;
            faces.Add(a);
            faces.Add(b);
            faces.Add(c);
        }

        // Every edge has the same refinement criterion in both triangles, including
        // at UV seams. Split the longest eligible edge first to avoid long slivers.
        float Score(int a, int b)
        {
            float low = MathF.Min(distances[a], distances[b]);
            float high = MathF.Max(distances[a], distances[b]);
            if (low > .25f * length || high < -.08f * length) return 0;
            float size = low < .04f * length && high > -.04f * length ? .019f : .05f;
            float span = (points[a] - points[b]).sqrMagnitude;
            return span > size * size * length * length ? span : 0;
        }

        void Triangle(int a, int b, int c, int depth = 0)
        {
            if (depth > 32 || points.Count > 65535)
                throw new InvalidOperationException("Shorts refinement exceeds stock mesh limits");
            float ab = Score(a, b), bc = Score(b, c), ca = Score(c, a);
            if (ab > 0 || bc > 0 || ca > 0)
            {
                if (bc >= ab && bc >= ca) (a, b, c) = (b, c, a);
                else if (ca >= ab) (a, b, c) = (c, a, b);
                int m = Split(a, b, false);
                Triangle(a, m, c, depth + 1);
                Triangle(m, b, c, depth + 1);
                return;
            }
            bool u = distances[a] >= 0, v = distances[b] >= 0, w = distances[c] >= 0;
            if (u == v && v == w)
            {
                if (u) Emit(a, b, c);
                return;
            }
            if (u == v) (a, b, c) = (c, a, b);
            else if (u == w) (a, b, c) = (b, c, a);
            int e = Split(a, b, true), f = Split(a, c, true);
            if (distances[a] >= 0) Emit(a, e, f);
            else
            {
                Emit(e, b, c);
                Emit(e, c, f);
            }
        }

        var indices = source.triangles.ToArray();
        for (int i = 0; i < indices.Length; i += 3)
            Triangle(indices[i], indices[i + 1], indices[i + 2]);
        var used = faces.Distinct().ToArray();
        var remap = new int[points.Count];
        for (int i = 0; i < used.Length; i++) remap[used[i]] = i;
        var result = new Mesh { name = source.name };
        try
        {
            result.vertices = used.Select(i => map(fit.FitOpening(points[i], distances[i], cut, saddle))).ToArray();
            result.uv = used.Select(i => uv[i]).ToArray();
            result.boneWeights = used.Select(i => weights[i]).ToArray();
            result.bindposes = source.bindposes;
            result.SetTriangles(faces.Select(i => remap[i]).ToArray(), 0);
            result.RecalculateNormals();
            SmoothPanel(result, hip, width, length, cut);
            result.RecalculateTangents();
            result.RecalculateBounds();
            return result;
        }
        catch
        {
            Object.Destroy(result);
            throw;
        }
    }
}
