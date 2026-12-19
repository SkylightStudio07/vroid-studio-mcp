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
using Material = UnityEngine.Material;
using Color = UnityEngine.Color;
using Object = UnityEngine.Object;

namespace VroidStudioMcp;

// One independent, multi-material garment in the Body renderer's bind space.
// Save triangle anchors rather than positional bone indices from an editor session.
internal static class Outfit
{
    internal const string Key = "com.kokokoshka.outfit.v1";
    const string Skin = "TransferableGroupType.N00.Level1.BodySkin";
    const int Limit = 24 * 1024 * 1024;

    public sealed class Part
    {
        public string png { get; set; }
        public string hem { get; set; }
        public int[] triangles { get; set; }
    }

    public sealed class Package
    {
        public string body { get; set; }
        public float[][] vertices { get; set; }
        public float[][] normals { get; set; }
        public float[][] uv { get; set; }
        public int[] anchors { get; set; }
        public float[][] bary { get; set; }
        public Part[] parts { get; set; }
        public int[] source_vertices { get; set; }
        public bool hide_covered { get; set; }
    }

    static string Carrier()
    {
        var ids = ClothingColors.Active(Skin).ToArray();
        if (ids.Length > 1) throw new ArgumentException("OUTFIT_CARRIER: ambiguous body skin");
        return ids.SingleOrDefault();
    }

    internal static byte[] Read(string key = Key)
    {
        var id = Carrier();
        if (id == null) return null;
        var blobs = TextureEditor.Current().editingModel._transferables[id].Collection.Blob.Blobs;
        if (!blobs.ContainsKey(key)) return null;
        if (blobs[key].Length > Limit) throw new ArgumentException("OUTFIT_LIMIT");
        return blobs[key].ToArray();
    }

    static SkinnedMeshRenderer Body(Transform root = null)
    {
        if (root == null) root = FaceBridgeRuntime.FindFace()?.transform.parent;
        if (root == null) throw new InvalidOperationException("OUTFIT_BODY: missing avatar");
        return root.GetComponentsInChildren<SkinnedMeshRenderer>(true)
            .Single(r => r.name == "Body" && r.sharedMesh != null);
    }

    internal static object Reference()
    {
        BodyShape.Tick();
        Tick();
        if (Carrier() == null) throw new InvalidOperationException("OUTFIT_CARRIER: no active body skin");
        var renderer = Body();
        var mesh = FullBody(renderer.sharedMesh);
        var body = GarmentMesh.Fingerprint(mesh);
        string path = GarmentMesh.NewPath(".json");
        Directory.CreateDirectory(Path.GetDirectoryName(path));
        using var file = new FileStream(path, FileMode.CreateNew, FileAccess.Write);
        JsonSerializer.Serialize(file, OutfitFit.Reference(renderer, mesh, body));
        var result = Status();
        result["path"] = path;
        result["body"] = body;
        return result;
    }

    static void Require(bool ok, string field)
    {
        if (!ok) throw new ArgumentException("OUTFIT_INVALID: " + field);
    }

    static Vector3 Vector(float[] v, float limit)
    {
        Require(v?.Length == 3 && v.All(x => float.IsFinite(x) && Math.Abs(x) <= limit), "vector");
        return new Vector3(v[0], v[1], v[2]);
    }

    static void Accumulate(Dictionary<int, float> weights, BoneWeight w, float factor)
    {
        void Add(int index, float weight)
        {
            if (weight <= 0) return;
            weights[index] = weights.GetValueOrDefault(index) + weight;
        }
        Add(w.boneIndex0, w.weight0 * factor);
        Add(w.boneIndex1, w.weight1 * factor);
        Add(w.boneIndex2, w.weight2 * factor);
        Add(w.boneIndex3, w.weight3 * factor);
    }

    static BoneWeight Normalize(Dictionary<int, float> weights)
    {
        var top = weights.OrderByDescending(x => x.Value).ThenBy(x => x.Key).Take(4).ToArray();
        float sum = top.Sum(x => x.Value);
        Require(sum > 0 && float.IsFinite(sum), "empty skin");
        var x = top.ElementAtOrDefault(0);
        var y = top.ElementAtOrDefault(1);
        var z = top.ElementAtOrDefault(2);
        var w = top.ElementAtOrDefault(3);
        return new BoneWeight {
            boneIndex0 = x.Key, weight0 = x.Value / sum, boneIndex1 = y.Key, weight1 = y.Value / sum,
            boneIndex2 = z.Key, weight2 = z.Value / sum, boneIndex3 = w.Key, weight3 = w.Value / sum
        };
    }

    // A loose panel can cross a nearest-triangle boundary between the legs.
    // Diffuse weights across its own surface, welding split UV/normal corners.
    static void Smooth(Package p, Vector3[] points, BoneWeight[] weights, float[] gaps)
    {
        var first = new Dictionary<Vector3, int>();
        var ids = new int[points.Length];
        var adjacent = new Dictionary<int, HashSet<int>>();
        for (int i = 0; i < ids.Length; i++)
        {
            if (first.TryAdd(points[i], i)) adjacent[i] = new HashSet<int>();
            ids[i] = first[points[i]];
        }
        foreach (var part in p.parts)
        {
            var indices = part.triangles;
            for (int i = 0; i < indices.Length; i++)
            {
                int a = ids[indices[i]], b = ids[indices[i % 3 == 2 ? i - 2 : i + 1]];
                adjacent[a].Add(b);
                adjacent[b].Add(a);
            }
        }
        var next = new BoneWeight[points.Length];
        var sum = new Dictionary<int, float>();
        for (int pass = 0; pass < 6; pass++)
        {
            foreach (var (i, ring) in adjacent)
            {
                float amount = Math.Clamp((gaps[i] - .008f) * 10, 0, .76f);
                if (amount == 0 || ring.Count == 0) { next[i] = weights[i]; continue; }
                sum.Clear();
                Accumulate(sum, weights[i], 1 - amount);
                foreach (var j in ring) Accumulate(sum, weights[j], amount / ring.Count);
                next[i] = Normalize(sum);
            }
            for (int i = 0; i < ids.Length; i++) weights[i] = next[ids[i]];
        }
    }

    sealed class Layer
    {
        readonly List<Object> owned = new();
        internal SkinnedMeshRenderer Renderer;
        internal int Weighted;
        internal int Linked;
        internal int[] Hidden;
        internal Mesh Mask;
        internal bool Active => Renderer != null && Renderer.sharedMesh != null && Renderer.enabled;

        internal SkinnedMeshRenderer Host;
        internal Mesh Base, Combined;
        Material[] originalMaterials;

        internal void AttachExport(SkinnedMeshRenderer body)
        {
            Host = body;
            Base = body.sharedMesh;
            var extra = Renderer.sharedMesh;
            originalMaterials = body.sharedMaterials.ToArray();
            Require(Base.blendShapeCount == 0 && Base.subMeshCount == originalMaterials.Length, "body submeshes");
            Combined = new Mesh { name = Base.name };
            owned.Add(Combined);
            if (Base.vertexCount + extra.vertexCount > 65535)
                Combined.indexFormat = UnityEngine.Rendering.IndexFormat.UInt32;
            Combined.vertices = Base.vertices.Concat(extra.vertices).ToArray();
            Combined.normals = Base.normals.Concat(extra.normals).ToArray();
            Combined.uv = Base.uv.Concat(extra.uv).ToArray();
            Combined.boneWeights = Base.boneWeights.Concat(extra.boneWeights).ToArray();
            Combined.bindposes = Base.bindposes;
            Combined.subMeshCount = Base.subMeshCount + extra.subMeshCount;
            OutfitFit.Filter(Base, Combined, Hidden);
            for (int i = 0; i < extra.subMeshCount; i++)
                Combined.SetTriangles(extra.GetTriangles(i).Select(v => v + Base.vertexCount).ToArray(), Base.subMeshCount + i);
            Combined.RecalculateTangents();
            Combined.RecalculateBounds();
            Renderer.gameObject.SetActive(false);
            body.sharedMesh = Combined;
            body.sharedMaterials = originalMaterials.Concat(Renderer.sharedMaterials).ToArray();
        }

        internal void Display(bool on)
        {
            if (Renderer != null) Renderer.enabled = on;
            if (Mask == null || Host == null) return;
            if (on && Host.sharedMesh == Base) Host.sharedMesh = Mask;
            if (!on && Host.sharedMesh == Mask) Host.sharedMesh = Base;
        }

        internal void Clear()
        {
            Display(false);
            if (Host != null && Combined != null && Host.sharedMesh == Combined)
            {
                Host.sharedMesh = Base;
                Host.sharedMaterials = originalMaterials;
            }
            if (Renderer != null) Renderer.gameObject.SetActive(false);
            foreach (var obj in owned) if (obj != null) Object.Destroy(obj);
            owned.Clear();
            Renderer = null;
        }

        internal void Build(SkinnedMeshRenderer body, Package p)
        {
            var skin = FullBody(body.sharedMesh);
            Require(p != null && p.body == GarmentMesh.Fingerprint(skin), "body fingerprint");
            int n = p.vertices?.Length ?? 0;
            Require(n >= 3 && n <= 65000 && p.uv?.Length == n && p.normals?.Length == n &&
                p.anchors?.Length == n && p.bary?.Length == n && p.parts?.Length is >= 1 and <= 16, "dimensions");
            var source = skin.vertices.ToArray();
            var skinning = skin.boneWeights.ToArray();
            var faces = skin.triangles.ToArray();
            var poses = skin.bindposes;
            Require(skinning.Length == source.Length && poses.Length == body.bones.Length, "rig");
            var vertices = new Vector3[n];
            var normals = new Vector3[n];
            var uv = new Vector2[n];
            var weights = new BoneWeight[n];
            var gaps = new float[n];
            var mix = new Dictionary<int, float>();
            for (int i = 0; i < n; ++i)
            {
                vertices[i] = Vector(p.vertices[i], 5);
                normals[i] = Vector(p.normals[i], 1.001f).normalized;
                Require(normals[i].sqrMagnitude > .99f, "normal");
                var u = p.uv[i];
                Require(u?.Length == 2 && u.All(x => float.IsFinite(x) && Math.Abs(x) <= 128), "UV");
                uv[i] = new Vector2(u[0], u[1]);
                int anchor = p.anchors[i];
                Require(anchor >= 0 && anchor < faces.Length / 3, "anchor");
                var t = Vector(p.bary[i], 1.001f);
                Require(t.x >= 0 && t.y >= 0 && t.z >= 0 && Math.Abs(t.x + t.y + t.z - 1) < .0001f, "barycentric");
                int a = faces[3 * anchor], b = faces[3 * anchor + 1], c = faces[3 * anchor + 2];
                var origin = source[a] * t.x + source[b] * t.y + source[c] * t.z;
                Require((vertices[i] - origin).sqrMagnitude <= 1, "over 1 m from body");
                gaps[i] = (vertices[i] - origin).magnitude;
                mix.Clear();
                Accumulate(mix, skinning[a], t.x);
                Accumulate(mix, skinning[b], t.y);
                Accumulate(mix, skinning[c], t.z);
                Require(mix.Keys.All(k => k >= 0 && k < poses.Length), "bone");
                weights[i] = Normalize(mix);
            }
            int total = 0;
            foreach (var part in p.parts)
            {
                Require(part?.hem is null or "" or "skirt" or "coat", "hem type");
                var indices = part?.triangles;
                Require(indices != null && indices.Length > 0 && indices.Length % 3 == 0 &&
                    (total += indices.Length) <= 600000 && indices.All(i => i >= 0 && i < n), "triangles");
                for (int i = 0; i < indices.Length; i += 3)
                {
                    var a = vertices[indices[i]];
                    Require(Vector3.Cross(vertices[indices[i + 1]] - a, vertices[indices[i + 2]] - a).sqrMagnitude > 1e-20f, "zero area");
                }
            }
            if (p.source_vertices == null || p.source_vertices.Contains(-1))
                Smooth(p, vertices, weights, gaps);
            Hidden = OutfitFit.Bind(p, vertices, weights, source, skinning, faces);
            Linked = p.source_vertices?.Count(v => v >= 0) ?? 0;
            if (Hidden.Length > 0 && !booth)
            {
                Host = body;
                Base = skin;
                Mask = Object.Instantiate(skin);
                owned.Add(Mask);
                OutfitFit.Filter(skin, Mask, Hidden);
            }
            Weighted = weights.Count(w => w.weight1 > 0);
            var mesh = new Mesh { name = "MCPOutfit" };
            owned.Add(mesh);
            mesh.vertices = vertices;
            mesh.normals = normals;
            mesh.uv = uv;
            mesh.bindposes = poses;
            mesh.boneWeights = weights;
            mesh.subMeshCount = p.parts.Length;
            var mats = new Material[p.parts.Length];
            long pixels = 0;
            for (int i = 0; i < mats.Length; i++)
            {
                mesh.SetTriangles(p.parts[i].triangles, i);
                var texture = TextureEditor.Decode(Convert.FromBase64String(p.parts[i].png));
                owned.Add(texture);
                pixels += (long)texture.width * texture.height;
                Require(pixels <= 16777216, "texture budget");
                texture.name = "OutfitTexture" + i;
                texture.wrapMode = TextureWrapMode.Repeat;
                var m = new Material(body.sharedMaterial);
                owned.Add(m);
                mats[i] = m;
                m.name = "MCPOutfit_" + i;
                m.mainTexture = texture;
                m.SetTexture("_ShadeTexture", texture);
                // The Body material has a skin-specific normal map in its own UV layout.
                m.SetTexture("_BumpMap", null);
                m.SetFloat("_BumpScale", 0);
                m.DisableKeyword("_NORMALMAP");
                m.SetTexture("_EmissionMap", null);
                m.SetTexture("_SphereAdd", null);
                m.SetColor("_Color", Color.white);
                m.SetColor("_ShadeColor", new Color(.76f, .76f, .85f, 1));
                m.SetColor("_EmissionColor", Color.black);
                m.DisableKeyword("_EMISSION");
                m.SetFloat("_OutlineWidth", 0);
                m.SetFloat("_CullMode", 2);
                m.SetFloat("_BlendMode", 0);
                m.SetFloat("_SrcBlend", 1); m.SetFloat("_DstBlend", 0); m.SetFloat("_ZWrite", 1);
                m.DisableKeyword("_ALPHATEST_ON"); m.DisableKeyword("_ALPHABLEND_ON");
                m.DisableKeyword("_ALPHAPREMULTIPLY_ON");
                m.renderQueue = 2000;
            }
            mesh.RecalculateBounds();
            mesh.RecalculateTangents();
            var go = new GameObject("MCPOutfit");
            owned.Insert(0, go);
            go.layer = body.gameObject.layer;
            go.transform.SetParent(body.transform.parent, false);
            go.transform.localPosition = body.transform.localPosition;
            go.transform.localRotation = body.transform.localRotation;
            go.transform.localScale = body.transform.localScale;
            Renderer = go.AddComponent<SkinnedMeshRenderer>();
            Renderer.bones = body.bones;
            Renderer.rootBone = body.rootBone;
            Renderer.sharedMaterials = mats;
            Renderer.sharedMesh = mesh;
            Renderer.updateWhenOffscreen = true;
        }
    }

    static Layer saved, preview;
    static readonly List<Layer> exports = new();
    static int version = -1;
    static string savedHash, previewHash, error, exportError;
    static byte[] pending;
    static Package exporting;
    internal static Part[] ExportParts => exporting?.parts;
    static bool booth;

    internal static Mesh FullBody(Mesh mesh)
    {
        if (mesh != null && preview?.Mask == mesh) return preview.Base;
        if (mesh != null && saved?.Mask == mesh) return saved.Base;
        return mesh;
    }

    internal static object Probe()
    {
        var layer = preview ?? saved;
        if (layer?.Active != true) throw new InvalidOperationException("OUTFIT_STATE: no active garment");
        var path = GarmentMesh.NewPath(".json");
        Directory.CreateDirectory(Path.GetDirectoryName(path));
        using var file = new FileStream(path, FileMode.CreateNew, FileAccess.Write);
        JsonSerializer.Serialize(file, OutfitFit.Probe(layer.Renderer.sharedMesh, layer.Hidden));
        return new Dictionary<string,object> {
            ["path"] = path, ["body"] = GarmentMesh.Fingerprint(FullBody(Body().sharedMesh))
        };
    }

    static Layer Create(SkinnedMeshRenderer body, Package p)
    {
        var layer = new Layer();
        try { layer.Build(body, p); return layer; }
        catch { layer.Clear(); throw; }
    }

    static void DropPreview()
    {
        preview?.Clear();
        preview = null;
        previewHash = null;
        pending = null;
        saved?.Display(true);
    }

    internal static void Reset()
    {
        DropPreview();
        saved?.Clear();
        saved = null;
        savedHash = error = null;
        version = -1;
    }

    internal static void Tick()
    {
        if (booth || !VroidState._inEdit || !VroidState._modelReady || VroidState._modelUpdating ||
            version == Signals.ModelVersion) return;
        Reset();
        try
        {
            var data = Read();
            if (data != null)
            {
                savedHash = FaceBridge.Hash(data);
                saved = Create(Body(), JsonSerializer.Deserialize<Package>(data));
                saved.Display(true);
            }
        }
        catch (Exception e) { error = e.Message; PluginLog.LogError("Outfit: " + error); }
        version = Signals.ModelVersion;
    }

    internal static Dictionary<string, object> Status()
    {
        var revision = TextureEditor.Revision;
        BodyShape.Tick();
        Tick();
        var layer = preview ?? saved;
        return new Dictionary<string, object> {
            ["session"] = TextureEditor.Session, ["revision"] = revision, ["saved"] = savedHash,
            ["preview"] = previewHash, ["active"] = layer?.Active == true, ["error"] = error,
            ["linked_vertices"] = layer?.Linked ?? 0, ["hidden_faces"] = layer?.Hidden.Length ?? 0,
            ["vertices"] = layer?.Renderer?.sharedMesh?.vertexCount ?? 0, ["multi_weight"] = layer?.Weighted ?? 0
        };
    }

    internal static void Guard(string session, long revision, string hash)
    {
        Status();
        if (session != TextureEditor.Session || revision != TextureEditor.Revision || booth)
            throw new ArgumentException("STALE_OUTFIT_SESSION");
        if (hash != (previewHash ?? "none")) throw new ArgumentException("STALE_OUTFIT_PREVIEW");
    }

    internal static byte[] ReadPackage(string path)
    {
        var file = TextureEditor.AllowedPath(path + ".png")[..^4];
        Require(Path.GetExtension(file) == ".json" && FileOps.IsRegularFile(file) &&
            (File.GetAttributes(file) & FileAttributes.ReparsePoint) == 0, "workspace JSON");
        byte[] data;
        using (var stream = File.OpenRead(file))
        {
            Require(stream.Length > 0 && stream.Length <= Limit, "file size");
            data = new byte[stream.Length];
            int pos = 0;
            while (pos < data.Length)
            {
                int got = stream.Read(data, pos, data.Length - pos);
                if (got == 0) throw new EndOfStreamException();
                pos += got;
            }
        }
        return data;
    }

    internal static object Preview(string path)
    {
        var data = ReadPackage(path);
        var hash = FaceBridge.Hash(data);
        if (hash == previewHash && preview?.Active == true) return Status();
        var layer = Create(Body(), JsonSerializer.Deserialize<Package>(data));
        DropPreview();
        saved?.Display(false);
        preview = layer;
        preview.Display(true);
        previewHash = hash;
        pending = data;
        return Status();
    }

    internal static object Cancel() { DropPreview(); return Status(); }

    internal static void CheckCommit(bool remove)
    {
        if (remove ? savedHash == null || pending != null : pending == null || preview?.Active != true)
            throw new InvalidOperationException("OUTFIT_STATE: commit a live preview or remove a saved outfit with no preview");
    }

    internal static void Store(bool remove)
    {
        CheckCommit(remove);
        StoreBlob(Key, remove ? null : pending);
    }

    internal static void StoreBlob(string key, byte[] bytes)
    {
        var ctx = TextureEditor.Current();
        var copy = ctx.editingModel._transferables[Carrier()].CloneSpecificDeep();
        var blobs = copy.Collection.Blob.Blobs;
        if (bytes == null) blobs.Remove(key);
        else blobs[key] = new Il2CppStructArray<byte>(bytes);
        Signals.Arm();
        ctx.ExecuteSyncCommand(new ReplaceTransferableCommand(copy).Cast<ISyncCommand<Context.HistoryManagerContext, Model>>());
        ctx.FlushPendingHistory(false);
    }

    internal static void BeginExport()
    {
        Tick();
        if (pending != null || error != null) throw new InvalidOperationException("OUTFIT_EXPORT: commit or cancel preview and resolve errors first");
        var data = Read();
        exporting = data == null ? null : JsonSerializer.Deserialize<Package>(data);
        booth = true;
        exportError = null;
        Reset();
    }

    internal static bool Attached(Mesh mesh) => exports.Any(x => x.Combined == mesh);

    internal static void Built(Transform root)
    {
        if (exporting == null) return;
        try
        {
            var body = Body(root);
            if (Attached(body.sharedMesh)) return;
            var layer = Create(body, exporting);
            exports.Add(layer);
            layer.AttachExport(body);
        }
        catch (Exception e) { exportError = e.Message; }
    }

    internal static void VerifyExport()
    {
        if (exporting != null && (exports.Count == 0 || exportError != null))
            throw new InvalidOperationException("OUTFIT_EXPORT: " + (exportError ?? "no avatar built"));
    }

    // The native exporter can silently skip an unregistered renderer.
    internal static void VerifyFile(Stream stream)
    {
        if (exporting == null) return;
        VerifyParts(stream, "MCPOutfit_", exporting.parts.Select(p=>p.triangles.Length).ToArray());
    }

    internal static void VerifyParts(Stream stream, string prefix, int[] expected)
    {
        stream.Position = 12;
        using var reader = new BinaryReader(stream, System.Text.Encoding.UTF8, true);
        int length = reader.ReadInt32();
        if (length <= 0 || length > stream.Length - 20 || reader.ReadUInt32() != 0x4E4F534A)
            throw new InvalidDataException("OUTFIT_EXPORT: missing GLB JSON");
        using var doc = JsonDocument.Parse(reader.ReadBytes(length));
        var root = doc.RootElement;
        var materials = root.GetProperty("materials");
        var counts = new Dictionary<string, int>();
        foreach (var mesh in root.GetProperty("meshes").EnumerateArray())
        foreach (var primitive in mesh.GetProperty("primitives").EnumerateArray())
        {
            if (!primitive.TryGetProperty("material", out var index) ||
                !materials[index.GetInt32()].TryGetProperty("name", out var name)) continue;
            var key = name.GetString().Split(' ')[0];
            if (!key.StartsWith(prefix, StringComparison.Ordinal)) continue;
            var attributes = primitive.GetProperty("attributes");
            if (!attributes.TryGetProperty("JOINTS_0", out _) || !attributes.TryGetProperty("WEIGHTS_0", out _) ||
                !attributes.TryGetProperty("TEXCOORD_0", out _)) throw new InvalidDataException("OUTFIT_EXPORT: missing attributes");
            int accessor = primitive.GetProperty("indices").GetInt32();
            counts[key] = counts.GetValueOrDefault(key) + root.GetProperty("accessors")[accessor].GetProperty("count").GetInt32();
        }
        for (int i = 0; i < expected.Length; i++)
            if (counts.GetValueOrDefault(prefix + i) != expected[i])
                throw new InvalidDataException("VRM_EXPORT: missing or incomplete part " + prefix + i);
    }

    internal static void EndExport()
    {
        foreach (var layer in exports) layer.Clear();
        exports.Clear();
        exporting = null;
        booth = false;
    }
}
