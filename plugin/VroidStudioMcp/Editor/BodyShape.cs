using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;
using VRoidCore.Common.SpecificTypes;
using VRoidCore.Editing;
using VRoidCore.Editing.History.Command;
using VRoidCore.Editing.Query;
using VRoidCore.ModelIR.Builder.Unity;
using Object = UnityEngine.Object;

namespace VroidStudioMcp;

public static class BodyShape
{
    const string Prefix = "com.kokokoshka.body-shape.v1.";
    const int Hem = 11, Top = 12, Cut = 13, Shape = 14, Center = 15, Under = 16;
    const int BustWidth = 17, BustProjection = 18;
    internal static float Minimum(int slot, bool extend) =>
        slot is Hem or Top or Cut or Center or Under or BustWidth or BustProjection ? 0 : extend && slot != Shape ? -2 : -1;
    internal static float Maximum(int slot, bool extend) => slot < Hem && extend ? 2 : 1;
    internal static readonly string[] Names = { "thigh_girth", "calf_girth", "hip_width", "hip_depth",
        "waist_width", "waist_depth", "waist_height", "waist_curve",
        "thigh_taper", "thigh_inner", "thigh_outer", "bottoms_hem_fit", "tops_fit",
        "bottoms_leg_cut", "bottoms_leg_cut_shape", "tops_center_fit", "tops_underbust_fit",
        "bust_width", "bust_projection" };
    static readonly List<Il2CppSystem.Action<Global>> Callbacks = new();

    internal static float[] Read()
    {
        var global = new GetGlobalParametersQuery().Execute(TextureEditor.Current().editingModel);
        var map = global.BoneTransformParameters;
        var values = new float[Names.Length];
        for (int i = 0; i < values.Length; ++i)
        {
            string key = Prefix + Names[i];
            if (map.ContainsKey(key) && float.IsFinite(map[key]))
                values[i] = Math.Clamp(map[key], Minimum(i, true), Maximum(i, true));
        }
        return values;
    }

    internal static void Set(int slot, float value)
    {
        var context = TextureEditor.Current();
        string key = Prefix + Names[slot];
        var callback = Il2CppInterop.Runtime.DelegateSupport.ConvertDelegate<Il2CppSystem.Action<Global>>(
            (Action<Global>)(global =>
            {
                if (value == 0) global.BoneTransformParameters.Remove(key);
                else global.BoneTransformParameters[key] = value;
            }));
        Callbacks.Add(callback);
        Signals.Arm();
        context.ExecuteSyncCommand(new ModifyGlobalParametersCommand(Guid.NewGuid().ToString("N"), callback)
            .Cast<ISyncCommand<Context.HistoryManagerContext, Model>>());
        context.FlushPendingHistory(false);
    }

    // Work in the common bind space, before joint rotations. Every surface uses the same field.
    sealed class Field
    {
        readonly Vector3 hip, knee, ankle, waist, chest, upper;
        readonly float[] values;
        readonly float length, waistline, ribs;
        readonly TopFit top;
        readonly BustFit bust;
        readonly HorizontalSurface shirt, torso;

        internal Field(SkinnedMeshRenderer body, float[] values, Mesh shirtMesh)
        {
            this.values = values;
            var bones = body.bones;
            var bind = body.sharedMesh.bindposes;
            var joints = new Dictionary<string, Vector3>();
            for (int i = 0; i < bones.Length; i++)
                if (bones[i] != null) joints[bones[i].name] = bind[i].inverse.MultiplyPoint3x4(Vector3.zero);
            Vector3 Pair(string name)
            {
                Vector3 Joint(string side) => joints.TryGetValue($"J_Adj_{side}_{name}1", out var v)
                    ? v : joints[$"J_Bip_{side}_{name}"];
                var a = Joint("L");
                var b = Joint("R");
                return new Vector3(MathF.Abs(a.x - b.x) / 2, (a.y + b.y) / 2, (a.z + b.z) / 2);
            }
            hip = Pair("UpperLeg");
            knee = Pair("LowerLeg");
            ankle = Pair("Foot");
            chest = joints["J_Adj_C_Chest"];
            waist = joints["J_Adj_C_Spine"];
            length = hip.y - knee.y;
            // On the stock rig the narrowest ring sits just below Chest, above Spine.
            waistline = chest.y - .20f * (chest.y - waist.y);
            upper = joints["J_Adj_C_UpperChest"];
            ribs = chest.y + .65f * (upper.y - chest.y);
            if (!(length > 0 && knee.y > ankle.y && waist.y > hip.y && chest.y > waist.y &&
                ribs > chest.y && hip.x > 0 && knee.x > 0 && ankle.x > 0))
                throw new InvalidOperationException("Incompatible body bind pose");
            if (values[Top] > 0) top = new TopFit(hip.y, waistline, ribs, length, values[Top]);
            if (values[Center] > 0 || values[Under] > 0)
                bust = new BustFit(chest, upper, values[Center], values[Under]);
            if (shirtMesh != null && values.Take(Hem).Any(v => v != 0))
            {
                float lower = hip.y - .25f * length;
                shirt = new HorizontalSurface(shirtMesh, lower, waistline, Map);
                torso = new HorizontalSurface(body.sharedMesh, lower, waistline, Map);
            }
        }

        static float Ramp(float x)
        {
            x = Math.Clamp(x, 0f, 1f);
            return x * x * (3 - 2 * x);
        }

        static float Bell(float y, float start, float peak, float end) =>
            y < peak ? Ramp((y - start) / (peak - start)) : Ramp((end - y) / (end - peak));

        Vector3 BustEnvelope(Vector3 p)
        {
            if (values[BustWidth] == 0 && values[BustProjection] == 0) return p;
            float span = upper.y - chest.y;
            var d = (p - upper) / span;
            float x = MathF.Abs(d.x);
            float band = Ramp((d.y + 1f) / .43f) * Ramp((1.05f - d.y) / .72f)
                * Ramp((d.z - .25f) / .65f) * Ramp((2.25f - x) / .9f);
            if (band == 0) return p;
            // Keep center plackets narrow and share the same displacement across layers.
            p.x += .25f * values[BustWidth] * band * Ramp((x - .14f) / .58f) * (p.x - upper.x);
            p.z += .14f * values[BustProjection] * band * span;
            return p;
        }

        Vector3 Map(Vector3 p)
        {
            float x = p.x, y = p.y;
            float side = Ramp((1.23f - MathF.Abs(x) / length) / .58f);
            if (y <= ankle.y || y >= ribs || side == 0) return p;
            float thigh = .15f * values[0] * Bell(y, knee.y, hip.y - .23f * length, hip.y + .18f * length);
            float down = (hip.y - y) / length;
            thigh += .20f * values[8] * Bell(down, -.24f, .16f, .80f);
            float shin = knee.y - ankle.y;
            float calf = .16f * values[1] * Bell(y, ankle.y + .07f * shin, knee.y - .32f * shin, knee.y);
            float pelvis = .10f * Bell(y, hip.y - .49f * length, hip.y, waist.y + .16f * (chest.y - waist.y));
            float torso = .10f * Bell(y, hip.y, waist.y, chest.y);
            var leg = y >= knee.y ? Vector3.Lerp(knee, hip, (y - knee.y) / length)
                : Vector3.Lerp(ankle, knee, (y - ankle.y) / (knee.y - ankle.y));
            // Smooth odd extension across the midline, including on skirts spanning both legs.
            float radial = x - leg.x * MathF.Tanh(2 * x / leg.x);
            p.x += side * ((thigh + calf) * radial + x * (pelvis * values[2] + torso * values[4]));
            if (values[9] != 0)
            {
                // Compress the remaining gap, with a fixed midline even in overdrive.
                float medial = Ramp(1 - MathF.Abs(x) / leg.x);
                float inner = Bell(down, .01f, .25f, .56f);
                p.x *= 1 - .94f * MathF.Tanh(1.15f * values[9]) * inner * medial;
            }
            if (values[10] != 0)
            {
                float lateral = Ramp(MathF.Abs(x) / leg.x - 1);
                float outer = Bell(down, -.27f, .17f, .65f);
                p.x += MathF.Sign(x) * side * .046f * length * values[10] * lateral * outer;
            }
            p.z += side * ((thigh + calf) * (p.z - leg.z) + pelvis * values[3] * (p.z - hip.z)
                + torso * values[5] * (p.z - waist.z));
            if (y > hip.y && (values[6] != 0 || values[7] != 0))
            {
                float band = side * Bell(y, hip.y, waistline, ribs);
                // Move the actual rings, including fitted garments. The peak slope of
                // smoothstep is 1.5, so 0.28 * 2 keeps vertical order even in overdrive.
                float span = values[6] > 0 ? ribs - waistline : waistline - hip.y;
                p.y += .28f * span * values[6] * band;
                // Straight garments can slide vertically with almost no silhouette
                // change. Give the moving ring a shallow taper, shared by all layers.
                float taper = .08f * MathF.Min(1, MathF.Abs(values[6])) * band;
                p.x -= x * (.15f * values[7] + taper) * band;
            }
            return p;
        }

        // The stock bind pose has lowered arms. The wrists can be level with the
        // waist and share the same renderer as the torso, unlike the hands.
        static bool ArmBone(string name) =>
            name.Contains("Arm") || name.Contains("Hand") || name.Contains("Shoulder");

        // Even a loose tee can cut across a shaped waistband between its rings.
        // Leave the zero-fit shirt intact and use only available slack in the inner layer.
        Vector3 GuardWaistband(Vector3 p)
        {
            if (p.y < hip.y - .25f * length || p.y > waistline) return p;
            var origin = new Vector3(0, p.y, hip.z);
            float radius = (p - origin).magnitude;
            if (radius < .1f * length) return p;
            var ray = (p - origin) / radius;
            float limit = shirt.Radius(origin, ray) - .006f * length;
            if (radius <= limit || radius - limit > .04f * length) return p;
            float inner = torso.Radius(origin, ray) + .012f * length;
            return inner >= radius ? p : origin + ray * MathF.Max(inner, limit);
        }

        internal Mesh Copy(SkinnedMeshRenderer renderer, Mesh bodyMesh, bool isTop, bool isBottom)
        {
            var source = renderer.sharedMesh;
            var fit = isBottom && (values[Hem] > 0 || values[Cut] > 0)
                ? HemFit.Create(renderer, bodyMesh, hip, knee, values[Hem], values[Cut] > 0) : null;
            Vector3 MapLayer(Vector3 cloth)
            {
                var mapped = Map(cloth);
                if (isBottom && shirt != null && (mapped.x != cloth.x || mapped.y != cloth.y || mapped.z != cloth.z))
                    return GuardWaistband(mapped);
                return isTop && top != null ? top.Apply(mapped, cloth.y) : mapped;
            }
            Vector3 Deform(Vector3 point) => BustEnvelope(MapLayer(fit == null || values[Hem] == 0 ? point : fit.Apply(point)));
            var protect = renderer.bones.Select(b => b != null && ArmBone(b.name)).ToArray();
            var weights = source.boneWeights;
            bool Protected(int i)
            {
                if (i >= weights.Length) return false;
                var skin = weights[i];
                return skin.weight0 > 0 && protect[skin.boneIndex0] || skin.weight1 > 0 && protect[skin.boneIndex1] ||
                    skin.weight2 > 0 && protect[skin.boneIndex2] || skin.weight3 > 0 && protect[skin.boneIndex3];
            }
            var vertices = source.vertices;
            var normals = source.normals;
            var tangents = source.tangents;
            bool changed = false;
            const float h = .0002f;
            for (int i = 0; i < vertices.Length; ++i)
            {
                var p = vertices[i];
                // Tiny shoulder influences also occur on the front panel. Excluding every
                // such vertex tears the transition between the cup and the sleeve.
                bool shared = Protected(i);
                if (shared && (values[BustWidth] == 0 && values[BustProjection] == 0 ||
                    protect[weights[i].boneIndex0])) continue;
                Vector3 TransformPoint(Vector3 point) => shared ? BustEnvelope(point) : Deform(point);
                var q = TransformPoint(p);
                if (q.x == p.x && q.y == p.y && q.z == p.z) continue;
                vertices[i] = q;
                changed = true;
                // Tangents transform by J, normals by its inverse transpose. Preserve split normals.
                if (normals.Length == 0 && tangents.Length == 0) continue;
                Vector3 Derivative(Vector3 d) => (TransformPoint(p + d * h) - TransformPoint(p - d * h)) / (2 * h);
                var u = Derivative(Vector3.right);
                var v = Derivative(Vector3.up);
                var w = Derivative(Vector3.forward);
                if (i < normals.Length)
                {
                    var n = normals[i];
                    normals[i] = (Vector3.Cross(v, w) * n.x + Vector3.Cross(w, u) * n.y + Vector3.Cross(u, v) * n.z).normalized;
                }
                if (i < tangents.Length)
                {
                    var t = tangents[i];
                    var dir = (u * t.x + v * t.y + w * t.z).normalized;
                    tangents[i] = new Vector4(dir.x, dir.y, dir.z, t.w);
                }
            }
            if (top != null && (source == bodyMesh || isBottom))
                top.Include(vertices.ToArray(), source.triangles.ToArray(), Protected);
            if (bust != null && source == bodyMesh)
                bust.Include(vertices.ToArray(), source.triangles.ToArray(), Protected);
            // Keep the same shirt support even where the new opening removes fabric.
            if (fit != null && values[Cut] > 0)
            {
                var cut = LegCut.Build(source, fit, hip, knee, values[Cut], values[Shape], MapLayer);
                if (cut != null) return cut;
            }
            var fitted = isTop ? bust?.Fit(vertices.ToArray(), source.triangles.ToArray(), Protected) : null;
            if (!changed && fitted == null) return null;
            var copy = Object.Instantiate(source);
            try
            {
                copy.vertices = vertices;
                if (normals.Length != 0) copy.normals = normals;
                if (tangents.Length != 0) copy.tangents = tangents;
                if (fitted != null) GarmentMesh.ApplyPositions(copy, fitted, true);
                else copy.RecalculateBounds();
                return copy;
            }
            catch { Object.Destroy(copy); throw; }
        }
    }

    sealed class Layer
    {
        readonly List<(SkinnedMeshRenderer Renderer, Mesh Original, Mesh Copy)> owned = new();

        readonly List<(SkinnedMeshRenderer Renderer, Mesh Original, Mesh Copy)> garments = new();
        internal Mesh Before(SkinnedMeshRenderer r) =>
            garments.FirstOrDefault(x => x.Renderer == r && r.sharedMesh == x.Copy).Original ?? r.sharedMesh;

        internal void ClearGarments()
        {
            foreach (var edit in garments)
            {
                if (edit.Renderer != null && edit.Renderer.sharedMesh == edit.Copy)
                    edit.Renderer.sharedMesh = edit.Original;
                if (edit.Copy != null) Object.Destroy(edit.Copy);
            }
            garments.Clear();
        }

        internal void Clear()
        {
            ClearGarments();
            foreach (var item in owned)
            {
                if (item.Renderer != null && item.Renderer.sharedMesh == item.Copy)
                    item.Renderer.sharedMesh = item.Original;
                if (item.Copy != null) Object.Destroy(item.Copy);
            }
            owned.Clear();
        }

        internal bool Fit(Transform root, float[] values)
        {
            var renderers = root.GetComponentsInChildren<SkinnedMeshRenderer>(true);
            var body = renderers.FirstOrDefault(r => r.name == "Body" && r.sharedMesh != null);
            if (body == null) return false;
            var skin = body.sharedMesh;
            bool applied = false;
            // Build the shirt envelope from the final skin and bottoms, independent of hierarchy order.
            var layers = renderers.Where(r => r.sharedMesh != null && (r == body || Guid.TryParseExact(r.name, "N", out _)))
                .Select(r =>
                {
                    string name = r.sharedMaterial != null ? r.sharedMaterial.name : "";
                    return (Renderer: r, IsTop: r.sharedMesh.subMeshCount == 1 && name.Contains("_Tops_"),
                        IsBottom: name.Contains("_Bottoms_"));
                }).OrderBy(item => item.IsTop).ToArray();
            var outer = layers.FirstOrDefault(item => item.IsTop).Renderer;
            var field = new Field(body, values, outer != null && layers.Any(item => item.IsBottom) ? outer.sharedMesh : null);
            foreach (var (r, isTop, isBottom) in layers)
            {
                var original = r.sharedMesh;
                if (Outfit.Attached(original) || owned.Any(e => e.Copy == original) || garments.Any(e => e.Copy == original)) continue;
                var copy = field.Copy(r, skin, isTop, isBottom);
                if (copy == null) continue;
                owned.Add((r, original, copy));
                r.sharedMesh = copy;
                applied |= r == body;
            }
            // Garment controls can be dormant on outfits without a matching mesh.
            return applied || values.Take(Hem).All(v => v == 0);
        }

        internal void ApplyGarments(Transform root, Dictionary<string, GarmentMesh.Patch> edits)
        {
            foreach (var (group, patch) in edits)
            {
                var r = GarmentMesh.Target(root, group, Before);
                if (garments.Any(e => e.Copy == r.sharedMesh)) continue;
                var edited = GarmentMesh.Edited(r.sharedMesh, patch);
                garments.Add((r, r.sharedMesh, edited));
                r.sharedMesh = edited;
            }
        }
    }

    static readonly Layer Preview = new(), Export = new();
    internal static Mesh BeforeGarment(SkinnedMeshRenderer r) => Preview.Before(r);
    static Dictionary<string, GarmentMesh.Patch> exportEdits;
    static int seen = -1;
    internal static string Error { get; private set; }
    internal static void Invalidate()
    {
        EndExport();
        HairMesh.Reset();
        Outfit.Reset();
        Preview.Clear();
        Callbacks.Clear();
        seen = -1;
        Error = null;
    }

    internal static void Tick()
    {
        if (exporting != null || !VroidState._inEdit || !VroidState._modelReady || VroidState._modelUpdating ||
            seen == Signals.ModelVersion) return;
        bool fitted = false;
        Outfit.Reset();
        try
        {
            Preview.Clear();
            var values = Read();
            var edits = GarmentMesh.Read();
            if (values.Any(v => v != 0) || edits.Count != 0)
            {
                var face = FaceBridgeRuntime.FindFace();
                if (face == null || (values.Any(v => v != 0) && !Preview.Fit(face.transform.parent, values)))
                    throw new InvalidOperationException("No active body mesh");
                fitted = true;
                Preview.ApplyGarments(face.transform.parent, edits);
            }
            Error = null;
        }
        catch (Exception e)
        {
            // A stale garment must not undo a valid body fit.
            if (fitted) Preview.ClearGarments();
            else Preview.Clear();
            Error = e.Message;
            PluginLog.LogError("Body shape: " + e.Message);
        }
        seen = Signals.ModelVersion;
    }

    static float[] exporting;
    static bool built;
    static string exportError;
    internal static void BeginExport()
    {
        Tick();
        if (Error != null) throw new InvalidOperationException("VRM_BODY_SHAPE: " + Error);
        CinemaPreview.Reset();
        Outfit.BeginExport();
        HairMesh.BeginExport();
        ClothingShade.BeginExport();
        var values = Read();
        exportEdits = GarmentMesh.Read();
        if (!values.Any(v => v != 0) && exportEdits.Count == 0) return;
        // The booth fires the same rebuild events as the editor. Only the builder may
        // apply the field there, or the export gets the displacement twice.
        built = false;
        exportError = null;
        exporting = values;
        Preview.Clear();
        seen = -1;
    }
    internal static void VerifyExport()
    {
        Outfit.VerifyExport();
        ClothingShade.VerifyExport();
        if (exporting != null && (!built || exportError != null))
            throw new InvalidOperationException("VRM_BODY_SHAPE: " + (exportError ?? "no body built during export"));
    }

    internal static void EndExport()
    {
        Outfit.EndExport();
        HairMesh.EndExport();
        ClothingShade.Reset();
        exporting = null;
        exportEdits = null;
        Export.Clear();
    }

    public static void OnBuilt(UnityAvatarBuilder __instance)
    {
        ClothingShade.Built(__instance.targetTransform);
        HairMesh.Built(__instance.targetTransform);
        if (exporting == null) { Outfit.Built(__instance.targetTransform); return; }
        try
        {
            var root = __instance.targetTransform;
            if (exporting.Any(v => v != 0) && !Export.Fit(root, exporting)) return;
            Export.ApplyGarments(root, exportEdits);
            Outfit.Built(root);
            built = true;
        }
        catch (Exception e) { exportError = e.Message; }
    }
}
