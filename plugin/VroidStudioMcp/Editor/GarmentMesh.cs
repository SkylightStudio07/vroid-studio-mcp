using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using Il2CppInterop.Runtime.InteropTypes.Arrays;
using UnityEngine;
using VRoidCore.Editing;
using VRoidCore.Editing.History.Command;
using VRoidCore.Common.SpecificTypes;
using Object = UnityEngine.Object;

namespace VroidStudioMcp;

internal static class GarmentMesh
{
    internal const string Key = "com.kokokoshka.garment-mesh.v1";
    const int MaxBytes = 8 * 1024 * 1024;
    static readonly string[] Groups = { "Tops", "Bottoms", "Shoes" };

    // Input is an incremental edit of the displayed mesh. Only cumulative offsets from
    // the unpatched garment are stored, so repeated edits never stack on rebuild.
    public sealed class Patch
    {
        public string source { get; set; }
        public string session { get; set; }
        public int[] indices { get; set; }
        public float[][] offsets { get; set; }
    }

    static string[] Items(string group) =>
        ClothingColors.Active("TransferableGroupType.N00.Level1." + group).ToArray();

    static string Group(SkinnedMeshRenderer r)
    {
        if (!Guid.TryParseExact(r.name, "N", out _) || r.sharedMesh == null) return null;
        string mat = r.sharedMaterial?.name ?? "";
        return Groups.FirstOrDefault(g => mat.Contains("_" + g + "_"));
    }

    internal static string Fingerprint(Mesh mesh)
    {
        using var bytes = new MemoryStream();
        using var w = new BinaryWriter(bytes);
        w.Write(FaceBridgeRuntime.Topology(mesh));
        foreach (var p in mesh.vertices) { w.Write(p.x); w.Write(p.y); w.Write(p.z); }
        return FaceBridge.Hash(bytes.ToArray());
    }

    static float[] XYZ(Vector3 v) => new[] { v.x, v.y, v.z };

    static Patch Validate(Patch p)
    {
        if (p?.source?.Length != 64 || !p.source.All(Uri.IsHexDigit) ||
            p.indices == null || p.indices.Length is 0 or > 100000 ||
            p.offsets?.Length != p.indices.Length)
            throw new ArgumentException("GARMENT_FORMAT: expected source and paired indices/offsets");
        return p;
    }

    static Dictionary<int, Vector3> Offsets(Patch patch, int count)
    {
        var result = new Dictionary<int, Vector3>();
        for (int j = 0; j < patch.indices.Length; j++)
        {
            int i = patch.indices[j];
            var a = patch.offsets[j];
            if (i < 0 || i >= count || a?.Length != 3 || !a.All(float.IsFinite) ||
                !result.TryAdd(i, new Vector3(a[0], a[1], a[2])) || result[i].magnitude > .25f)
                throw new ArgumentException("GARMENT_RANGE: unique vertex indices, finite offsets <= 0.25 m");
        }
        return result;
    }

    internal static Dictionary<string, Patch> Read()
    {
        var result = new Dictionary<string, Patch>();
        var model = TextureEditor.Current().editingModel;
        foreach (var group in Groups)
        foreach (var id in Items(group))
        {
            var blobs = model._transferables[id].Collection.Blob.Blobs;
            if (!blobs.ContainsKey(Key)) continue;
            var bytes = blobs[Key];
            if (bytes.Length > MaxBytes) throw new ArgumentException("GARMENT_LIMIT");
            var data = bytes.ToArray();
            var patches = JsonSerializer.Deserialize<Patch[]>(data);
            if (patches == null || patches.Length > 64) throw new ArgumentException("GARMENT_FORMAT");
            foreach (var patch in patches)
                result.Add(group + ":" + Validate(patch).source, patch);
        }
        return result;
    }

    static void Deform(Mesh mesh, Patch patch, bool write)
    {
        var vertices = mesh.vertices;
        var offsets = Offsets(patch, vertices.Length);
        var moved = vertices.ToArray();
        foreach (var (i, delta) in offsets) moved[i] += delta;
        ApplyPositions(mesh, moved, write);
    }

    internal static void ApplyPositions(Mesh mesh, Vector3[] moved, bool write)
    {
        var vertices = mesh.vertices.ToArray();
        var before = new Vector3[vertices.Length];
        var after = new Vector3[vertices.Length];
        var tris = mesh.triangles;
        for (int t = 0; t < tris.Length; t += 3)
        {
            int a = tris[t], b = tris[t + 1], c = tris[t + 2];
            var n = Vector3.Cross(vertices[b] - vertices[a], vertices[c] - vertices[a]);
            var m = Vector3.Cross(moved[b] - moved[a], moved[c] - moved[a]);
            if (n.sqrMagnitude > 1e-18f && (m.sqrMagnitude < n.sqrMagnitude * .0001f || Vector3.Dot(n, m) <= 0))
                throw new ArgumentException("GARMENT_TRIANGLE: collapsed or reversed face " + t / 3);
            before[a] += n; before[b] += n; before[c] += n;
            after[a] += m; after[b] += m; after[c] += m;
        }
        if (!write) return;
        // Rotate authored split normals and tangents with their local surface.
        var normals = mesh.normals;
        var tangents = mesh.tangents;
        for (int i = 0; i < before.Length; i++)
        {
            if (before[i].Equals(after[i]) || before[i].sqrMagnitude < 1e-18f || after[i].sqrMagnitude < 1e-18f) continue;
            var q = Quaternion.FromToRotation(before[i] / before[i].magnitude, after[i] / after[i].magnitude);
            if (i < normals.Length) normals[i] = q * normals[i];
            if (i < tangents.Length)
            {
                var t = tangents[i];
                var v = q * new Vector3(t.x, t.y, t.z);
                tangents[i] = new Vector4(v.x, v.y, v.z, t.w);
            }
        }
        mesh.vertices = moved;
        if (normals.Length != 0) mesh.normals = normals;
        if (tangents.Length != 0) mesh.tangents = tangents;
        mesh.RecalculateBounds();
    }

    internal static Mesh Edited(Mesh source, Patch patch)
    {
        var copy = Object.Instantiate(source);
        try { Deform(copy, patch, true); return copy; }
        catch { Object.Destroy(copy); throw; }
    }

    // Renderer IDs are regenerated and material names can repeat in a stack.
    // Address a layer by its unedited geometry, never by hierarchy order.
    static string GroupOf(string target) => target?.Split(':')[0];

    internal static SkinnedMeshRenderer Target(Transform root, string target, Func<SkinnedMeshRenderer, Mesh> original)
    {
        string group = GroupOf(target);
        var matches = root.GetComponentsInChildren<SkinnedMeshRenderer>(true)
            .Where(r => Group(r) == group && (target == group || target == group + ":" + Fingerprint(original(r)))).ToArray();
        if (matches.Length != 1) throw new ArgumentException("GARMENT_TARGET: missing or ambiguous layer " + target);
        return matches[0];
    }

    static Transform Root() => (FaceBridgeRuntime.FindFace() ?? throw new InvalidOperationException("GARMENT_NO_AVATAR")).transform.parent;

    internal static object List()
    {
        var revision = TextureEditor.Revision;
        BodyShape.Tick();
        var renderers = Root().GetComponentsInChildren<SkinnedMeshRenderer>(true);
        var patches = Read();
        var items = new List<object>();
        foreach (var group in Groups)
        {
            var layers = renderers.Where(r => Group(r) == group)
                .Select(r => (Renderer: r, Target: group + ":" + Fingerprint(BodyShape.BeforeGarment(r)))).ToArray();
            bool available = Items(group).Length > 0 && BodyShape.Error == null;
            foreach (var (r, target) in layers)
            {
                items.Add(new Dictionary<string, object> {
                    ["group"] = group, ["target"] = target, ["material"] = r.sharedMaterial.name,
                    ["vertices"] = r.sharedMesh.vertexCount, ["source"] = Fingerprint(r.sharedMesh),
                    ["editable"] = available && layers.Count(x => x.Target == target) == 1,
                    ["embedded"] = patches.ContainsKey(target)
                });
            }
        }
        return new Dictionary<string, object> { ["revision"] = revision, ["session"] = TextureEditor.Session, ["items"] = items,
            ["stored_targets"] = patches.Keys.ToArray(), ["error"] = BodyShape.Error };
    }

    // A clothing stack shares a history carrier. Keep using it until that stack is replaced.
    static string Carrier(string target)
    {
        string group = GroupOf(target);
        if (!Groups.Contains(group)) throw new ArgumentException("GARMENT_GROUP: Tops, Bottoms or Shoes");
        var ids = Items(group);
        var model = TextureEditor.Current().editingModel;
        if (ids.Length == 0) throw new ArgumentException("GARMENT_TARGET: no active clothing item");
        return ids.SingleOrDefault(id => model._transferables[id].Collection.Blob.Blobs.ContainsKey(Key))
            ?? ids.OrderBy(id => id, StringComparer.Ordinal).First();
    }

    internal static string NewPath(string extension) =>
        Path.ChangeExtension(TextureEditor.AllowedPath("garments/" + Guid.NewGuid().ToString("N") + ".png"), extension);

    internal static object Export(string group)
    {
        var revision = TextureEditor.Revision;
        BodyShape.Tick();
        if (BodyShape.Error != null) throw new ArgumentException("GARMENT_INACTIVE: " + BodyShape.Error);
        Carrier(group);
        var root = Root();
        var renderer = Target(root, group, BodyShape.BeforeGarment);
        group = GroupOf(group) + ":" + Fingerprint(BodyShape.BeforeGarment(renderer));
        var mesh = renderer.sharedMesh;
        string source = Fingerprint(mesh);
        var path = NewPath(".json");
        Directory.CreateDirectory(Path.GetDirectoryName(path));
        var body = Outfit.FullBody(root.GetComponentsInChildren<SkinnedMeshRenderer>(true).FirstOrDefault(r => r.name == "Body")?.sharedMesh);
        object Geometry(Mesh m) => new { vertices = m.vertices.Select(XYZ).ToArray(),
            uv = m.uv.Select(p => new[] { p.x, p.y }).ToArray(), triangles = m.triangles.ToArray() };
        using var stream = new FileStream(path, FileMode.CreateNew, FileAccess.Write);
        JsonSerializer.Serialize(stream, new { group, source, revision, session = TextureEditor.Session, mesh = Geometry(mesh), body = body == null ? null : Geometry(body) });
        return new Dictionary<string,object> { ["path"] = path, ["session"] = TextureEditor.Session, ["revision"] = revision, ["group"] = group, ["source"] = source, ["vertices"] = mesh.vertexCount };
    }

    internal static string Resolve(string target, bool restore)
    {
        Carrier(target);
        if (restore)
        {
            var stored = Read();
            if (stored.ContainsKey(target)) return target;
            if (!stored.Keys.Any(k => GroupOf(k) == GroupOf(target))) throw new ArgumentException("GARMENT_NOT_EDITED");
        }
        var renderer = Target(Root(), target, BodyShape.BeforeGarment);
        return GroupOf(target) + ":" + Fingerprint(BodyShape.BeforeGarment(renderer));
    }

    internal static Patch Input(string input)
    {
        if (string.IsNullOrWhiteSpace(input)) throw new ArgumentException("GARMENT_INPUT: input_path required");
        var file = TextureEditor.AllowedPath(input + ".png")[..^4];
        if (Path.GetExtension(file) != ".json" || !FileOps.IsRegularFile(file) ||
            (File.GetAttributes(file) & FileAttributes.ReparsePoint) != 0 || new FileInfo(file).Length > MaxBytes)
            throw new ArgumentException("GARMENT_INPUT: regular workspace JSON up to 8 MiB required");
        using var stream = File.OpenRead(file);
        if (stream.Length > MaxBytes) throw new ArgumentException("GARMENT_LIMIT");
        return Validate(JsonSerializer.Deserialize<Patch>(stream));
    }

    internal static Patch Brush(string group, string session, string source, int vertex, float radius, Vector3 move)
    {
        var points = Target(Root(), group, BodyShape.BeforeGarment).sharedMesh.vertices;
        if (vertex < 0 || vertex >= points.Length || !(radius > 0 && radius <= 1) || !(move.magnitude > 0 && move.magnitude <= .25f))
            throw new ArgumentException("GARMENT_BRUSH_RANGE");
        var center = points[vertex];
        var indices = new List<int>();
        var offsets = new List<float[]>();
        for (int i = 0; i < points.Length; i++)
        {
            float t = 1 - (points[i] - center).magnitude / radius;
            if (t <= 0) continue;
            indices.Add(i);
            offsets.Add(XYZ(move * (t * t * (3 - 2 * t))));
        }
        return Validate(new Patch { source = source, session = session, indices = indices.ToArray(), offsets = offsets.ToArray() });
    }

    internal static byte[] Prepare(string group, Patch patch)
    {
        string prefix = GroupOf(group) + ":";
        var stack = Read().Where(x => x.Key.StartsWith(prefix, StringComparison.Ordinal))
            .ToDictionary(x => x.Key, x => x.Value);
        if (patch == null)
        {
            if (!stack.Remove(group)) throw new ArgumentException("GARMENT_NOT_EDITED");
            return stack.Count == 0 ? null : JsonSerializer.SerializeToUtf8Bytes(stack.Values);
        }
        if (BodyShape.Error != null) throw new ArgumentException("GARMENT_INACTIVE: " + BodyShape.Error);
        if (patch.session != TextureEditor.Session) throw new ArgumentException("STALE_GARMENT_SESSION");
        var renderer = Target(Root(), group, BodyShape.BeforeGarment);
        var mesh = renderer.sharedMesh;
        if (Fingerprint(mesh) != patch.source) throw new ArgumentException("GARMENT_SOURCE: re-export the current mesh");
        var delta = Offsets(patch, mesh.vertexCount);
        if (delta.Values.All(v => v.sqrMagnitude == 0)) throw new ArgumentException("GARMENT_NO_CHANGE");
        var original = BodyShape.BeforeGarment(renderer);
        if (stack.TryGetValue(group, out var previous))
        {
            if (previous.source != Fingerprint(original)) throw new ArgumentException("GARMENT_SOURCE: stale base");
            foreach (var (i, v) in Offsets(previous, mesh.vertexCount)) delta[i] = v + delta.GetValueOrDefault(i);
        }
        var combined = new Patch { source = Fingerprint(original), indices = delta.Keys.ToArray(),
            offsets = delta.Values.Select(XYZ).ToArray() };
        Validate(combined);
        Deform(original, combined, false);
        stack[group] = combined;
        if (stack.Count > 64) throw new ArgumentException("GARMENT_LIMIT");
        var data = JsonSerializer.SerializeToUtf8Bytes(stack.Values);
        if (data.Length > MaxBytes) throw new ArgumentException("GARMENT_LIMIT");
        return data;
    }

    internal static void Store(string group, long revision, byte[] data)
    {
        var ctx = TextureEditor.Current();
        if (ctx._revision != revision) throw new ArgumentException("STALE_GARMENT_REVISION");
        var copy = ctx.editingModel._transferables[Carrier(group)].CloneSpecificDeep();
        var blobs = copy.Collection.Blob.Blobs;
        if (data == null) blobs.Remove(Key);
        else blobs[Key] = new Il2CppStructArray<byte>(data);
        Signals.Arm();
        ctx.ExecuteSyncCommand(new ReplaceTransferableCommand(copy).Cast<ISyncCommand<Context.HistoryManagerContext, Model>>());
        ctx.FlushPendingHistory(false);
    }
}
