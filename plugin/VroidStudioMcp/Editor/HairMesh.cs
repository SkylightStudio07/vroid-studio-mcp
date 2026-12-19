using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using UnityEngine;
using Object = UnityEngine.Object;

namespace VroidStudioMcp;

internal static class HairMesh
{
    internal const string Key = "com.kokokoshka.hair-mesh.v1";
    public sealed class Package
    {
        public string scalp { get; set; }
        public GarmentMesh.Patch[] edits { get; set; }
        public float[][] vertices { get; set; }
        public float[][] uv { get; set; }
        public int[] triangles { get; set; }
        public string png { get; set; }
    }

    static Layer saved, preview;
    static string savedHash, draft, error, exportError;
    static byte[] pending;
    static Package exporting;
    internal static bool HasGeneratedExport => exporting?.vertices != null;
    static readonly List<Layer> exports = new();
    static int version = -1;
    static bool booth;

    static Transform Root() => FaceBridgeRuntime.FindFace()?.transform.parent ??
        throw new InvalidOperationException("HAIR_MESH: missing avatar");

    static SkinnedMeshRenderer[] Hair(Transform root) =>
        root.GetComponentsInChildren<SkinnedMeshRenderer>(true).Where(r => r.sharedMesh != null &&
            (r.name == "BaseHair" || r.name.StartsWith("HairStrand-", StringComparison.Ordinal))).ToArray();

    static Mesh Original(SkinnedMeshRenderer r)
    {
        foreach (var layer in new[] { preview, saved })
            if (layer != null && layer.Changes.TryGetValue(r, out var e)) return e.Source;
        return r.sharedMesh;
    }

    static int Head(Mesh mesh, SkinnedMeshRenderer r)
    {
        var bones = r.bones;
        for (int i = 0; i < bones.Length; i++)
            if (bones[i]?.name == "J_Bip_C_Head" && i < mesh.bindposes.Length) return i;
        return -1;
    }

    static Matrix4x4 ToHead(Mesh mesh, SkinnedMeshRenderer r)
    {
        int head = Head(mesh, r);
        if (head >= 0) return mesh.bindposes[head];
        var joint = r.transform.root.GetComponentsInChildren<Transform>(true).First(t => t.name == "J_Bip_C_Head");
        return joint.worldToLocalMatrix * r.transform.localToWorldMatrix;
    }

    static float[] XYZ(Vector3 v) => new[] { v.x, v.y, v.z };
    static string Id(SkinnedMeshRenderer r) => GarmentMesh.Fingerprint(Original(r));

    internal static object Reference()
    {
        var result = Status();
        var hair = Hair(Root());
        var scalp = hair.SingleOrDefault(r => r.name == "BaseHair") ??
            throw new InvalidOperationException("HAIR_MESH: choose a Base Hair preset");
        var sources = hair.GroupBy(Id).Where(g => g.Count() == 1).Select(g => g.Single()).ToArray();
        if (sources.Sum(r => Original(r).vertexCount) > 300000) throw new ArgumentException("HAIR_MESH_LIMIT");
        object Data(SkinnedMeshRenderer r)
        {
            var mesh = Original(r);
            var matrix = ToHead(mesh, r);
            return new
            {
                id = Id(r),
                name = r.name,
                head = Head(mesh, r),
                bones = r.bones.Length,
                vertices = mesh.vertices.Select(v => XYZ(matrix.MultiplyPoint3x4(v))).ToArray(),
                triangles = mesh.triangles.ToArray(),
                uv = mesh.uv.Select(v => new[] { v.x, v.y }).ToArray()
            };
        }
        var face = FaceBridgeRuntime.FindFace();
        var head = face.bones.First(t => t != null && t.name == "J_Bip_C_Head");
        var baked = new Mesh();
        try
        {
            face.BakeMesh(baked);
            var matrix = head.worldToLocalMatrix * face.transform.localToWorldMatrix;
            var path = GarmentMesh.NewPath(".json");
            Directory.CreateDirectory(Path.GetDirectoryName(path));
            var data = pending ?? Outfit.Read(Key);
            using var file = new FileStream(path, FileMode.CreateNew, FileAccess.Write);
            JsonSerializer.Serialize(file, new
            {
                scalp = Id(scalp),
                layers = sources.Select(Data).ToArray(),
                face = new
                {
                    vertices = baked.vertices.Select(v => XYZ(matrix.MultiplyPoint3x4(v))).ToArray(),
                    triangles = baked.triangles.ToArray()
                },
                current = data == null || (error != null && pending == null) ? null : JsonSerializer.Deserialize<Package>(data)
            });
            result["path"] = path;
            result["omitted"] = hair.Length - sources.Length;
            return result;
        }
        finally { Object.Destroy(baked); }
    }

    static Vector3 Vector(float[] p)
    {
        if (p?.Length != 3 || !p.All(float.IsFinite)) throw new ArgumentException("HAIR_MESH_VECTOR");
        return new Vector3(p[0], p[1], p[2]);
    }

    sealed class Layer
    {
        internal readonly Dictionary<SkinnedMeshRenderer, (Mesh Source, Mesh Copy)> Changes = new();
        readonly List<Object> owned = new();
        internal SkinnedMeshRenderer Scalp;
        Material[] materials;
        Material added;
        internal int Edits, Generated;
        internal bool Active => Changes.Count > 0 && Changes.All(e => e.Key != null && e.Key.sharedMesh == e.Value.Copy);

        internal void Show(bool on)
        {
            foreach (var (r, e) in Changes)
            {
                if (r == null || r.sharedMesh != (on ? e.Source : e.Copy)) continue;
                r.sharedMesh = on ? e.Copy : e.Source;
                if (r == Scalp && added != null)
                    r.sharedMaterials = on ? materials.Append(added).ToArray() : materials;
            }
        }

        internal void Clear()
        {
            Show(false);
            foreach (var obj in owned) if (obj != null) Object.Destroy(obj);
            owned.Clear();
            Changes.Clear();
        }

        internal void Build(Transform root, Package p)
        {
            var hair = Hair(root);
            Scalp = hair.SingleOrDefault(r => r.name == "BaseHair");
            if (p == null || Scalp == null || p.scalp != Id(Scalp)) throw new ArgumentException("HAIR_MESH_SCALP: base changed");
            var lookup = hair.ToLookup(Id);
            if (p.edits == null || p.edits.Length > hair.Length) throw new ArgumentException("HAIR_MESH_EDITS");
            foreach (var patch in p.edits)
            {
                if (patch?.source == null || patch.indices == null || patch.indices.Length == 0 ||
                    patch.indices.Length != patch.offsets?.Length)
                    throw new ArgumentException("HAIR_MESH_EDITS: expected source and paired offsets");
                var r = lookup[patch.source].SingleOrDefault();
                if (r == null || Changes.ContainsKey(r) || patch.indices.Length > Original(r).vertexCount)
                    throw new ArgumentException("HAIR_MESH_SOURCE: missing or repeated strand");
                var mesh = Original(r);
                var inverse = ToHead(mesh, r).inverse;
                var local = new GarmentMesh.Patch
                {
                    indices = patch.indices,
                    offsets = patch.offsets.Select(v => XYZ(inverse.MultiplyVector(Vector(v)))).ToArray()
                };
                var copy = GarmentMesh.Edited(mesh, local);
                owned.Add(copy);
                Changes.Add(r, (mesh, copy));
                Edits++;
            }
            if (p.vertices != null) AddLocks(p);
            if (Changes.Count == 0) throw new ArgumentException("HAIR_MESH_EMPTY");
        }

        void AddLocks(Package p)
        {
            var source = Original(Scalp);
            // The displayed draft or saved layer can already have an appended material.
            materials = preview?.Scalp == Scalp && preview.materials != null ? preview.materials :
                saved?.Scalp == Scalp && saved.materials != null ? saved.materials : Scalp.sharedMaterials.ToArray();
            int head = Head(source, Scalp), count = p.vertices.Length;
            var indices = p.triangles;
            if (head < 0 || count < 3 || count > 60000 || p.uv?.Length != count || indices == null || p.png == null ||
                indices.Length == 0 || indices.Length % 3 != 0 || indices.Length > 360000 || indices.Any(i => i < 0 || i >= count) ||
                source.blendShapeCount != 0 || source.subMeshCount != materials.Length)
                throw new ArgumentException("HAIR_MESH_DIMENSIONS");
            var matrix = source.bindposes[head].inverse;
            var vertices = p.vertices.Select(Vector).ToArray();
            if (vertices.Any(v => v.sqrMagnitude > 4) || p.uv.Any(v => v?.Length != 2 || v.Any(x => !float.IsFinite(x) || Math.Abs(x) > 16)))
                throw new ArgumentException("HAIR_MESH_RANGE");
            for (int i = 0; i < indices.Length; i += 3)
            {
                var a = vertices[indices[i]];
                if (Vector3.Cross(vertices[indices[i + 1]] - a, vertices[indices[i + 2]] - a).sqrMagnitude < 1e-20f)
                    throw new ArgumentException("HAIR_MESH_TRIANGLE");
            }
            var mesh = Changes.TryGetValue(Scalp, out var edit) ? edit.Copy : Object.Instantiate(source);
            if (edit.Copy == null) { owned.Add(mesh); Changes.Add(Scalp, (source, mesh)); }
            var n = mesh.vertexCount;
            if (n + count > 65535) throw new ArgumentException("HAIR_MESH_LIMIT");
            var normals = mesh.normals.ToArray();
            var uv = mesh.uv.ToArray();
            var weights = mesh.boneWeights.ToArray();
            mesh.vertices = mesh.vertices.Concat(vertices.Select(v => matrix.MultiplyPoint3x4(v))).ToArray();
            mesh.uv = uv.Concat(p.uv.Select(v => new Vector2(v[0], v[1]))).ToArray();
            mesh.boneWeights = weights.Concat(Enumerable.Repeat(new BoneWeight { boneIndex0 = head, weight0 = 1 }, count)).ToArray();
            mesh.subMeshCount = source.subMeshCount + 1;
            mesh.SetTriangles(indices.Select(i => i + n).ToArray(), source.subMeshCount);
            mesh.RecalculateNormals();
            mesh.normals = normals.Concat(mesh.normals.Skip(n)).ToArray();
            mesh.RecalculateTangents();
            mesh.RecalculateBounds();
            var tex = TextureEditor.Decode(Convert.FromBase64String(p.png));
            owned.Add(tex);
            tex.name = "MCPHairTexture";
            added = new Material(materials[0]);
            owned.Add(added);
            added.name = "MCPHair_0";
            added.mainTexture = tex;
            added.SetTexture("_ShadeTexture", tex);
            added.SetTexture("_EmissionMap", null);
            added.SetTexture("_BumpMap", null);
            added.SetColor("_Color", Color.white);
            added.SetColor("_ShadeColor", new Color(.65f, .65f, .75f, 1));
            added.SetColor("_EmissionColor", Color.black);
            added.SetFloat("_OutlineWidth", 0);
            added.SetFloat("_CullMode", 0);
            added.DisableKeyword("_EMISSION");
            added.DisableKeyword("_NORMALMAP");
            Generated = count;
        }
    }

    static Layer Build(Transform root, Package p)
    {
        var layer = new Layer();
        try { layer.Build(root, p); return layer; }
        catch { layer.Clear(); throw; }
    }

    internal static void Reset()
    {
        preview?.Clear();
        saved?.Clear();
        preview = saved = null;
        pending = null;
        draft = savedHash = error = null;
        version = -1;
    }

    internal static void Tick()
    {
        if (booth || !VroidState._inEdit || !VroidState._modelReady || VroidState._modelUpdating ||
            version == Signals.ModelVersion) return;
        Reset();
        try
        {
            var data = Outfit.Read(Key);
            if (data != null)
            {
                savedHash = FaceBridge.Hash(data);
                saved = Build(Root(), JsonSerializer.Deserialize<Package>(data));
                saved.Show(true);
            }
        }
        catch (Exception e) { error = e.Message; PluginLog.LogError("Hair mesh: " + error); }
        version = Signals.ModelVersion;
    }

    internal static Dictionary<string, object> Status()
    {
        var revision = TextureEditor.Revision;
        Tick();
        var layer = preview ?? saved;
        return new Dictionary<string, object>
        {
            ["session"] = TextureEditor.Session,
            ["revision"] = revision,
            ["saved"] = savedHash,
            ["preview"] = draft,
            ["active"] = layer?.Active == true,
            ["error"] = error,
            ["edited_layers"] = layer?.Edits ?? 0,
            ["generated_vertices"] = layer?.Generated ?? 0
        };
    }

    internal static void Guard(string session, long revision, string hash)
    {
        Status();
        if (session != TextureEditor.Session || revision != TextureEditor.Revision || booth)
            throw new ArgumentException("STALE_HAIR_MESH_SESSION");
        if (hash != (draft ?? "none")) throw new ArgumentException("STALE_HAIR_MESH_PREVIEW");
    }

    internal static object Preview(string path)
    {
        var data = Outfit.ReadPackage(path);
        var hash = FaceBridge.Hash(data);
        if (draft == hash && preview?.Active == true) return Status();
        var layer = Build(Root(), JsonSerializer.Deserialize<Package>(data));
        preview?.Clear();
        saved?.Show(false);
        preview = layer;
        preview.Show(true);
        draft = hash;
        pending = data;
        return Status();
    }

    internal static object Cancel()
    {
        preview?.Clear();
        preview = null;
        saved?.Show(true);
        draft = null;
        pending = null;
        return Status();
    }

    internal static void CheckCommit(bool remove)
    {
        if (remove ? savedHash == null || pending != null : pending == null || preview?.Active != true)
            throw new ArgumentException("HAIR_MESH_STATE: commit a preview or remove saved edits");
    }

    internal static void Store(bool remove)
    {
        CheckCommit(remove);
        Outfit.StoreBlob(Key, remove ? null : pending);
    }

    internal static void BeginExport()
    {
        Tick();
        if (pending != null || error != null) throw new InvalidOperationException("HAIR_MESH_EXPORT: resolve pending preview or error");
        var data = Outfit.Read(Key);
        exporting = data == null ? null : JsonSerializer.Deserialize<Package>(data);
        booth = true;
        exportError = null;
        Reset();
    }

    internal static void Built(Transform root)
    {
        if (exporting == null) return;
        try
        {
            if (exports.Any(l => l.Active && l.Scalp.transform.IsChildOf(root))) return;
            var layer = Build(root, exporting);
            exports.Add(layer);
            layer.Show(true);
        }
        catch (Exception e) { exportError = e.Message; }
    }

    internal static void VerifyFile(Stream stream)
    {
        if (exporting == null) return;
        if (exports.Count == 0 || exportError != null)
            throw new InvalidOperationException("HAIR_MESH_EXPORT: " + (exportError ?? "no avatar built"));
        if (exporting.vertices != null)
            Outfit.VerifyParts(stream, "MCPHair_", new[] { exporting.triangles.Length });
    }

    internal static void EndExport()
    {
        foreach (var layer in exports) layer.Clear();
        exports.Clear();
        exporting = null;
        booth = false;
    }
}
