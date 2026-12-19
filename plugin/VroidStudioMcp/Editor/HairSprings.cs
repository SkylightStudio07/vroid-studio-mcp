using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Numerics;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace VroidStudioMcp;

internal sealed class HairSprings
{
    const int Segments = 4, ChainLimit = 12;
    // The Blender generator wraps the scalp up to t = .53. glTF V runs from crown to tip.
    const float Anchor = .53f;
    readonly HairSpringFile file;
    readonly JsonNode root, skin;
    readonly JsonArray nodes, joints;
    readonly List<Matrix4x4> binds;
    readonly int head, headSlot;
    readonly bool legacy;
    readonly HairSpringFile.Memory<Vector2> uv;
    readonly HairSpringFile.Memory<Vector3> positions;
    readonly HairSpringFile.Memory<Vector4> weights;
    readonly HairSpringFile.Memory<Slots> slots;
    readonly int[] indices;

    readonly record struct Slots(ushort A, ushort B, ushort C, ushort D);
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

    internal static object Apply(string path, string mode)
    {
        try { return new HairSprings(path).Rig(path, mode); }
        catch (Exception e) { throw new InvalidDataException("VRM_EXPORT_HAIR: " + e.Message, e); }
    }

    HairSprings(string path)
    {
        file = new HairSpringFile(path);
        root = file.Root;
        nodes = root["nodes"].AsArray();
        legacy = root["extensions"]["VRM"] != null;
        var meshes = root["meshes"].AsArray();
        var hair = meshes.SelectMany(m => m["primitives"].AsArray()).Single(p =>
            ((string)root["materials"][(int)p["material"]]["name"])?.StartsWith("MCPHair_", StringComparison.Ordinal) == true);
        var primitives = hair.Parent.AsArray();
        int mesh = meshes.IndexOf(primitives.Parent);
        var body = nodes.Single(n => (int?)n["mesh"] == mesh);
        skin = root["skins"][(int)body["skin"]];
        joints = skin["joints"].AsArray();
        binds = file.ReadArray<Matrix4x4>(skin["inverseBindMatrices"], "MAT4", 5126).Span.ToArray().ToList();
        headSlot = Slot("C_Head");
        head = (int)joints[headSlot];
        if (binds.Count != joints.Count || joints.Count + ChainLimit * Segments > ushort.MaxValue)
            throw new InvalidDataException("Unexpected skin palette");
        var attr = hair["attributes"];
        uv = file.ReadArray<Vector2>(attr["TEXCOORD_0"], "VEC2", 5126);
        positions = file.ReadArray<Vector3>(attr["POSITION"], "VEC3", 5126);
        weights = file.ReadArray<Vector4>(attr["WEIGHTS_0"], "VEC4", 5126);
        slots = file.ReadArray<Slots>(attr["JOINTS_0"], "VEC4", 5123);
        indices = file.Indices(hair["indices"]);
        var used = indices.ToHashSet();
        if (indices.Length % 3 != 0 || used.Any(v => slots[v].A != headSlot || weights[v] != Vector4.UnitX))
            throw new InvalidDataException("Expected head-bound triangles");
        foreach (var p in primitives)
            if (p != hair && ((int)p["attributes"]["JOINTS_0"] == (int)attr["JOINTS_0"] ||
                (int)p["attributes"]["WEIGHTS_0"] == (int)attr["WEIGHTS_0"]) &&
                file.Indices(p["indices"]).Any(used.Contains))
                throw new InvalidDataException("Hair vertices shared with another material");
    }

    int Slot(string name) => Enumerable.Range(0, joints.Count).Single(i =>
        (string)nodes[(int)joints[i]]["name"] == "J_Bip_" + name);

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

    static JsonArray ArrayOf(JsonNode node, string name) => (node[name] ??= new JsonArray()).AsArray();
    static JsonNode Data(object value) => JsonSerializer.SerializeToNode(value);
    static float[] XYZ(Vector3 v) => new[] { v.X, v.Y, v.Z };

    Vector3 Origin(int slot)
    {
        if (!Matrix4x4.Invert(binds[slot], out var rest)) throw new InvalidDataException("Singular bind matrix");
        return rest.Translation;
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
            int node = (int)joints[slot];
            float radius = scale * r;
            var entries = new JsonArray();
            foreach (var delta in offsets)
            {
                // VRM 0.x stores collider offsets in Unity coordinates, unlike node translations.
                var local = Vector3.TransformNormal(delta * scale, binds[slot]);
                if (legacy)
                    entries.Add(Data(new { offset = new { x = local.X, y = local.Y, z = -local.Z }, radius }));
                else
                {
                    entries.Add(colliders.Count);
                    colliders.Add(Data(new { node, shape = new { sphere = new { offset = XYZ(local), radius } } }));
                }
                count++;
            }
            ids.Add(groups.Count);
            var group = new JsonObject { ["colliders"] = entries };
            if (legacy) group["node"] = node;
            else group["name"] = "MCPHair_" + (string)nodes[node]["name"];
            groups.Add(group);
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
        int first = joints.Count, parent = head;
        var chain = new int[Segments + 1];
        var inverse = binds[headSlot];
        var previous = Vector3.Zero;
        for (int i = 0; i <= Segments; i++)
        {
            var point = Average(cluster.Select(l => l.Path[i]));
            var local = Vector3.Transform(point, inverse);
            if (i > 0 && Vector3.Distance(local, previous) < .001f)
                throw new InvalidDataException("Degenerate spring segment");
            int id = chain[i] = nodes.Count;
            nodes.Add(Data(new { name = name + "_" + i, translation = XYZ(local - previous) }));
            ArrayOf(nodes[parent], "children").Add(id);
            previous = local;
            parent = id;
            if (i == Segments) break;
            joints.Add(id);
            // glTF column-major matrices map to System.Numerics row-vector transforms.
            binds.Add(inverse * Matrix4x4.CreateTranslation(-local));
        }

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

    object Rig(string path, string mode)
    {
        var locks = Locks().ToArray();
        if (locks.Length == 0) return Report(mode);
        var ext = root["extensions"];
        JsonNode physics;
        if (legacy) physics = ext["VRM"]["secondaryAnimation"] ??= new JsonObject();
        else
        {
            physics = ext["VRMC_springBone"] ??= Data(new { specVersion = "1.0" });
            var used = ArrayOf(root, "extensionsUsed");
            if (!used.Any(x => (string)x == "VRMC_springBone")) used.Add("VRMC_springBone");
        }
        var springs = ArrayOf(physics, legacy ? "boneGroups" : "springs");
        var colliderGroups = Colliders(physics, out int added);
        var (stiffness, dragForce) = mode switch { "soft" => (.75f, .32f), "firm" => (2.8f, .55f), _ => (1.45f, .42f) };
        const float hitRadius = .009f, gravityPower = .075f;
        int chains = 0;
        foreach (var cluster in Cluster(locks))
        {
            string name = $"MCPHairSpring_{chains++:D2}";
            var chain = Bind(name, cluster);
            if (legacy)
                springs.Add(Data(new
                {
                    comment = name,
                    bones = new[] { chain[0] },
                    center = -1,
                    colliderGroups,
                    stiffiness = stiffness,
                    gravityDir = new { x = 0, y = -1, z = 0 },
                    gravityPower,
                    dragForce,
                    hitRadius
                }));
            else
            {
                var links = chain.Take(Segments).Select(node => Data(new
                {
                    node,
                    stiffness,
                    gravityPower,
                    gravityDir = new[] { 0, -1, 0 },
                    dragForce,
                    hitRadius
                })).ToList();
                links.Add(Data(new { node = chain[^1] }));
                springs.Add(Data(new { name, joints = links, colliderGroups }));
            }
        }
        file.Write(path, skin, binds.ToArray());
        return Report(mode, locks.Length, chains, added);
    }
}
