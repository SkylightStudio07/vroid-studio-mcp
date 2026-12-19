using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Numerics;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace VroidStudioMcp;

internal sealed class HairSprings : SpringRig
{
    const int ChainLimit = 12;
    // The Blender generator wraps the scalp up to t = .53. glTF V runs from crown to tip.
    const float Anchor = .53f;
    readonly int head, headSlot;
    sealed record Lock(int[] Vertices, Vector3[] Path);

    internal static object Report(string mode, int locks = 0, int chains = 0, int colliders = 0) =>
        new Dictionary<string, object>
        {
            ["mode"] = mode,
            ["rigged_locks"] = locks,
            ["chains"] = chains,
            ["weighted_bones"] = chains * Segments,
            ["added_colliders"] = colliders
        };

    internal static object Apply(SpringFile file, string mode)
    {
        try { return new HairSprings(file).Rig(mode); }
        catch (Exception e) { throw new InvalidDataException("VRM_EXPORT_HAIR: " + e.Message, e); }
    }

    HairSprings(SpringFile file) : base(file, "MCPHair_0")
    {
        headSlot = Slot("C_Head");
        head = (int)joints[headSlot];
        if (indices.Any(v => slots[v].A != headSlot || weights[v] != Vector4.UnitX))
            throw new InvalidDataException("Expected head-bound triangles");
    }

    IEnumerable<Lock> Locks()
    {
        var parent = Enumerable.Range(0, positions.Span.Length).ToArray();
        int Find(int v)
        {
            while (parent[v] != v) v = parent[v] = parent[parent[v]];
            return v;
        }
        for (int i = 0; i < indices.Length; i += 3)
        {
            int a = Find(indices[i]);
            parent[Find(indices[i + 1])] = a;
            parent[Find(indices[i + 2])] = a;
        }
        foreach (var group in indices.Distinct().OrderBy(v => v).GroupBy(Find))
        {
            var rings = group.GroupBy(v => MathF.Round(uv[v].Y, 5)).OrderBy(g => g.Key).ToArray();
            if (rings.Length < 9 || rings[0].Key != 0 || rings[^1].Key != 1 ||
                rings.Any(g => g.Count() < 5 || g.Count() != rings[0].Count() ||
                    g.Count(v => uv[v].X == 1) != 1 || g.Count(v => uv[v].X == 0) != 1)) continue;
            var centers = rings.Select(g => Average(g.Where(v => uv[v].X != 1).Select(v => positions[v]))).ToArray();
            var points = new Vector3[Segments + 1];
            for (int i = 0; i <= Segments; i++)
            {
                float t = Anchor + (1 - Anchor) * i / Segments;
                int b = Array.FindIndex(rings, r => r.Key >= t);
                points[i] = Vector3.Lerp(centers[b - 1], centers[b], (t - rings[b - 1].Key) / (rings[b].Key - rings[b - 1].Key));
            }
            if (Vector3.Distance(points[0], points[^1]) >= .09f) yield return new Lock(group.ToArray(), points);
        }
    }

    static Vector3 Average(IEnumerable<Vector3> points)
    {
        Vector3 sum = default;
        int count = 0;
        foreach (var p in points) { sum += p; count++; }
        return sum / count;
    }

    // Farthest-first sampling covers separated side locks even when most locks are at the back.
    static IEnumerable<Lock[]> Cluster(Lock[] locks)
    {
        var distances = Enumerable.Repeat(float.PositiveInfinity, locks.Length).ToArray();
        var labels = new int[locks.Length];
        int next = 0;
        for (int k = 0; k < Math.Min(ChainLimit, locks.Length); k++)
        {
            var seed = locks[next].Path;
            for (int i = 0; i < locks.Length; i++)
            {
                float d = 0;
                for (int j = 0; j <= Segments; j++) d += Vector3.DistanceSquared(seed[j], locks[i].Path[j]);
                if (d < distances[i]) { labels[i] = k; distances[i] = d; }
            }
            next = Array.IndexOf(distances, distances.Max());
            if (distances[next] < .022f * .022f * (Segments + 1)) break;
        }
        return locks.Select((l, i) => (l, i)).GroupBy(x => labels[x.i], x => x.l).Select(g => g.ToArray());
    }

    List<int> Colliders(JsonNode physics, out int added)
    {
        var groups = ArrayOf(physics, "colliderGroups");
        var colliders = legacy ? null : ArrayOf(physics, "colliders");
        var ids = new List<int>();
        int neck = (int)joints[Slot("C_Neck")];
        bool AtHead(int node) => node == head || node == neck;
        for (int i = 0; i < groups.Count; i++)
        {
            var g = groups[i];
            if (legacy ? AtHead((int)g["node"]) :
                g["colliders"].AsArray().Any(c => AtHead((int)colliders[(int)c]["node"]))) ids.Add(i);
        }

        int left = Slot("L_UpperArm"), right = Slot("R_UpperArm");
        float scale = Math.Clamp(Vector3.Distance(Origin(left), Origin(right)) / .217f, .6f, 1.6f);
        int count = 0;
        void Add(int slot, float r, params Vector3[] offsets)
        {
            AddSpheres(physics, ids, "MCPHair_", slot, scale * r, offsets.Select(d => d * scale).ToArray());
            count += offsets.Length;
        }
        float back = legacy ? 1 : -1;
        Add(left, .049f, new Vector3(0, -.008f, .008f * back));
        Add(right, .049f, new Vector3(0, -.008f, .008f * back));
        Add(Slot("C_UpperChest"), .064f, new(-.048f, .051f, .026f * back), new(.048f, .051f, .026f * back));
        Add(Slot("C_Chest"), .066f, new(-.038f, .055f, .025f * back), new(.038f, .055f, .025f * back));
        added = count;
        return ids;
    }

    int[] Bind(string name, Lock[] cluster)
    {
        int first = joints.Count;
        var path = Enumerable.Range(0, Segments + 1).Select(i => Average(cluster.Select(l => l.Path[i]))).ToArray();
        var chain = Chain(name, headSlot, path);
        foreach (var strand in cluster)
            foreach (int v in strand.Vertices)
            {
                float t = (uv[v].Y - Anchor) * Segments / (1 - Anchor);
                if (t <= 0) continue;
                // Center transitions on each joint, with a half-width fade at the fixed root.
                t = t < .5f ? 2 * t : t + .5f;
                int n = Math.Min((int)t, Segments - 1);
                float f = MathF.Min(t - n, 1);
                int a = n == 0 ? headSlot : first + n - 1, b = first + n;
                if (f > .5f) { (a, b) = (b, a); f = 1 - f; }
                if (f == 0) b = 0;
                slots[v] = new Slots((ushort)a, (ushort)b, 0, 0);
                weights[v] = new Vector4(1 - f, f, 0, 0);
            }
        return chain;
    }

    object Rig(string mode)
    {
        var locks = Locks().ToArray();
        if (locks.Length == 0) return Report(mode);
        var physics = Physics();
        var colliderGroups = Colliders(physics, out int added);
        var (stiffness, dragForce) = mode switch { "soft" => (.75f, .32f), "firm" => (2.8f, .55f), _ => (1.45f, .42f) };
        const float hitRadius = .009f, gravityPower = .075f;
        int chains = 0;
        foreach (var cluster in Cluster(locks))
        {
            string name = $"MCPHairSpring_{chains++:D2}";
            var chain = Bind(name, cluster);
            AddSpring(physics, name, chain, colliderGroups, stiffness, dragForce, hitRadius, gravityPower);
        }
        return Report(mode, locks.Length, chains, added);
    }
}
