using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Numerics;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace VroidStudioMcp;

internal abstract class SpringRig
{
    protected const int Segments = 4;
    protected readonly JsonNode root, skin;
    protected readonly JsonArray nodes, joints;
    protected readonly List<Matrix4x4> binds;
    protected readonly JsonNode material;
    protected readonly bool legacy;
    protected readonly SpringFile.Memory<Vector2> uv;
    protected readonly SpringFile.Memory<Vector3> positions;
    protected readonly SpringFile.Memory<Vector4> weights;
    protected readonly SpringFile.Memory<Slots> slots;
    protected readonly int[] indices;

    protected readonly record struct Slots(ushort A, ushort B, ushort C, ushort D);

    protected SpringRig(SpringFile file, string part)
    {
        root = file.Root;
        nodes = root["nodes"].AsArray();
        legacy = root["extensions"]["VRM"] != null;
        var meshes = root["meshes"].AsArray();
        var target = meshes.SelectMany(m => m["primitives"].AsArray()).Single(p =>
            ((string)root["materials"][(int)p["material"]]["name"])?.Split(' ')[0] == part);
        material = root["materials"][(int)target["material"]];
        var primitives = target.Parent.AsArray();
        int mesh = meshes.IndexOf(primitives.Parent);
        var body = nodes.Single(n => (int?)n["mesh"] == mesh);
        skin = root["skins"][(int)body["skin"]];
        joints = skin["joints"].AsArray();
        binds = file.Palette(skin);
        if (binds.Count != joints.Count || joints.Count + 16 * Segments > ushort.MaxValue)
            throw new InvalidDataException("Unexpected skin palette");
        var attr = target["attributes"];
        uv = file.ReadArray<Vector2>(attr["TEXCOORD_0"], "VEC2", 5126);
        positions = file.ReadArray<Vector3>(attr["POSITION"], "VEC3", 5126);
        weights = file.ReadArray<Vector4>(attr["WEIGHTS_0"], "VEC4", 5126);
        slots = file.ReadArray<Slots>(attr["JOINTS_0"], "VEC4", 5123);
        indices = file.Indices(target["indices"]);
        var used = indices.ToHashSet();
        if (indices.Length % 3 != 0)
            throw new InvalidDataException("Expected triangles");
        foreach (var p in primitives)
            if (p != target && ((int)p["attributes"]["JOINTS_0"] == (int)attr["JOINTS_0"] ||
                (int)p["attributes"]["WEIGHTS_0"] == (int)attr["WEIGHTS_0"]) &&
                file.Indices(p["indices"]).Any(used.Contains))
                throw new InvalidDataException("Spring vertices shared with another material");
    }

    protected int Slot(string name) => Enumerable.Range(0, joints.Count).Single(i =>
        (string)nodes[(int)joints[i]]["name"] == "J_Bip_" + name);

    protected static JsonArray ArrayOf(JsonNode node, string name) => (node[name] ??= new JsonArray()).AsArray();
    protected static JsonNode Data(object value) => JsonSerializer.SerializeToNode(value);
    protected static float[] XYZ(Vector3 v) => new[] { v.X, v.Y, v.Z };

    protected Vector3 Origin(int slot)
    {
        if (!Matrix4x4.Invert(binds[slot], out var rest)) throw new InvalidDataException("Singular bind matrix");
        return rest.Translation;
    }

    protected void AddSpheres(JsonNode physics, List<int> ids, string prefix, int slot, float radius, params Vector3[] offsets)
    {
        var groups = ArrayOf(physics, "colliderGroups");
        var colliders = legacy ? null : ArrayOf(physics, "colliders");
        int node = (int)joints[slot];
        var entries = new JsonArray();
        foreach (var delta in offsets)
        {
            // VRM 0.x stores collider offsets in Unity coordinates, unlike node translations.
            var local = Vector3.TransformNormal(delta, binds[slot]);
            if (legacy)
                entries.Add(Data(new { offset = new { x = local.X, y = local.Y, z = -local.Z }, radius }));
            else
            {
                entries.Add(colliders.Count);
                colliders.Add(Data(new { node, shape = new { sphere = new { offset = XYZ(local), radius } } }));
            }
        }
        ids.Add(groups.Count);
        var group = new JsonObject { ["colliders"] = entries };
        if (legacy) group["node"] = node;
        else group["name"] = prefix + (string)nodes[node]["name"];
        groups.Add(group);
    }
    protected int[] Chain(string name, int parentSlot, Vector3[] path)
    {
        int parent = (int)joints[parentSlot];
        var chain = new int[Segments + 1];
        var inverse = binds[parentSlot];
        var previous = Vector3.Zero;
        for (int i = 0; i <= Segments; i++)
        {
            var point = path[i];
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

        return chain;
    }

    protected JsonNode Physics()
    {
        var ext = root["extensions"];
        JsonNode physics;
        if (legacy) physics = ext["VRM"]["secondaryAnimation"] ??= new JsonObject();
        else
        {
            physics = ext["VRMC_springBone"] ??= Data(new { specVersion = "1.0" });
            var used = ArrayOf(root, "extensionsUsed");
            if (!used.Any(x => (string)x == "VRMC_springBone")) used.Add("VRMC_springBone");
        }
        return physics;
    }

    protected void AddSpring(JsonNode physics, string name, int[] chain, List<int> colliderGroups,
        float stiffness, float dragForce, float hitRadius, float gravityPower)
    {
        var springs = ArrayOf(physics, legacy ? "boneGroups" : "springs");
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
}
