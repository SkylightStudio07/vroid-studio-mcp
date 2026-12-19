using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;

namespace VroidStudioMcp;

internal static class OutfitFit
{
    static float[] Point(Vector3 p) => new[] { p.x, p.y, p.z };

    static Dictionary<string, object> Geometry(Mesh mesh)
    {
        var weights = mesh.boneWeights.ToArray();
        return new Dictionary<string, object> {
            ["vertices"] = mesh.vertices.Select(Point).ToArray(),
            ["triangles"] = mesh.triangles.ToArray(),
            ["joints"] = weights.Select(w => new[] {w.boneIndex0, w.boneIndex1, w.boneIndex2, w.boneIndex3}).ToArray(),
            ["weights"] = weights.Select(w => new[] {w.weight0, w.weight1, w.weight2, w.weight3}).ToArray()
        };
    }

    internal static object Reference(SkinnedMeshRenderer renderer, Mesh mesh, string body)
    {
        var bind = mesh.bindposes;
        var bones = renderer.bones.ToArray();
        var rig = bones.Select((bone, i) => new {
            name = bone?.name,
            pivot = Point(bind[i].inverse.MultiplyPoint3x4(Vector3.zero)),
            chain = Chain(bone)
        }).ToArray();
        var data = Geometry(mesh);
        data["body"] = body;
        data["rig"] = rig;
        data["uv"] = mesh.uv.Select(p => new[] {p.x, p.y}).ToArray();
        return data;
    }

    static string[] Chain(Transform t)
    {
        var names = new List<string>();
        for (; t != null; t = t.parent)
            if (t.name.StartsWith("J_Bip_", StringComparison.Ordinal)) names.Add(t.name);
        return names.ToArray();
    }

    internal static object Probe(Mesh outfit, int[] hidden) =>
        new { garment = Geometry(outfit), hidden_faces = hidden };

    // Match oriented body triangles, independent of split clothing UVs and material order.
    static (int, int, int) Key(int a, int b, int c) =>
        a < b && a < c ? (a,b,c) : b < c ? (b,c,a) : (c,a,b);

    internal static int[] Bind(Outfit.Package p, Vector3[] points, BoneWeight[] weights,
        Vector3[] source, BoneWeight[] skin, int[] triangles)
    {
        var ids = p.source_vertices;
        if (ids == null && !p.hide_covered) return Array.Empty<int>();
        if (ids == null || ids.Length != points.Length || ids.Any(i => i < -1 || i >= source.Length))
            throw new ArgumentException("OUTFIT_FIT: invalid source vertices");
        var faces = new Dictionary<(int,int,int), int>();
        for (int i = 0; i < triangles.Length; i += 3)
            faces[Key(triangles[i], triangles[i+1], triangles[i+2])] = i / 3;
        var covered = new HashSet<int>();
        for (int i = 0; i < ids.Length; i++)
        {
            int v = ids[i];
            if (v < 0) continue;
            if ((points[i] - source[v]).sqrMagnitude > .05f * .05f)
                throw new ArgumentException("OUTFIT_FIT: over 50 mm from source vertex");
            weights[i] = skin[v];
        }
        foreach (var part in p.parts)
        {
            var indices = part.triangles;
            for (int i = 0; i < indices.Length; i += 3)
            {
                int a = indices[i], b = indices[i+1], c = indices[i+2];
                int x = ids[a], y = ids[b], z = ids[c];
                if (x == -1 && y == -1 && z == -1) continue;
                if (!faces.TryGetValue(Key(x,y,z), out int face))
                    throw new ArgumentException("OUTFIT_FIT: source topology changed");
                if (!p.hide_covered) continue;
                var normal = Vector3.Cross(source[y] - source[x], source[z] - source[x]).normalized;
                bool Close(int n)
                {
                    var d = points[n] - source[ids[n]];
                    return d.sqrMagnitude <= .031f * .031f && Vector3.Dot(d, normal) > .00005f;
                }
                if (Close(a) && Close(b) && Close(c) &&
                    Vector3.Dot(Vector3.Cross(points[b]-points[a], points[c]-points[a]), normal) > 0)
                    covered.Add(face);
            }
        }
        if (!p.hide_covered) return Array.Empty<int>();
        if (covered.Count == 0) throw new ArgumentException("OUTFIT_FIT: no covered body faces");
        // Keep a ring at every cut. Use positions to include neighbors across UV seams.
        var edge = new HashSet<Vector3>();
        for (int i = 0; i < triangles.Length; i++)
            if (!covered.Contains(i / 3)) edge.Add(source[triangles[i]]);
        return covered.Where(i => !edge.Contains(source[triangles[i*3]]) &&
            !edge.Contains(source[triangles[i*3+1]]) && !edge.Contains(source[triangles[i*3+2]]))
            .OrderBy(i => i).ToArray();
    }

    internal static void Filter(Mesh body, Mesh target, int[] hidden)
    {
        int offset = 0;
        var cut = hidden.ToHashSet();
        for (int i = 0; i < body.subMeshCount; i++)
        {
            var indices = body.GetTriangles(i).ToArray();
            target.SetTriangles(indices.Where((_, k) => !cut.Contains(offset + k / 3)).ToArray(), i);
            offset += indices.Length / 3;
        }
    }
}
