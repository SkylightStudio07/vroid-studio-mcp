using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;
using VRoidCore.Editing.Query;
using VRoidCore.Common.SpecificTypes;
using Color = UnityEngine.Color;
using Material = UnityEngine.Material;
using Texture = UnityEngine.Texture;
using Object = UnityEngine.Object;

namespace VroidStudioMcp;

// A stock sock is composited into Body. Keep its local tint with the transferable
// and use the editable layer's alpha as coverage on a separate MToon shade map.
internal static class ClothingShade
{
    internal static EditableImageRasterLayerPath Layer(string item)
    {
        var model = TextureEditor.Current().editingModel;
        var paths = new GetEditableImagePathsForTransferableQuery(item).Execute(model);
        if (paths.Length != 1) return null;
        var layers = new GetEditableImageRasterLayersQuery(paths[0]).Execute(model);
        if (layers.Length != 1) return null;
        var settings = new GetEditableImageLayerTreeParameterSetQuery(layers[0]).Execute(model);
        return settings.Visibility && settings.Opacity == 1f ? layers[0] : null;
    }

    sealed record Mask(Color Tint, int Width, int Height, byte[] Pixels);
    static Mask Read()
    {
        foreach (var item in ClothingColors.Active(ClothingColors.Socks))
        {
            var tint = new ClothingColors.Slot(item, null, "ShadeColor").Read();
            if (tint == null) continue;
            var layer = Layer(item);
            if (layer == null) continue;
            var content = new GetRasterLayerContentQuery(layer).Execute(TextureEditor.Current().editingModel);
            return new Mask(tint.Value, content.size.x, content.size.y, content.rgbaBytes);
        }
        return null;
    }

    static void Blit(Texture source, Texture2D output)
    {
        var previous = RenderTexture.active;
        var rt = RenderTexture.GetTemporary(output.width, output.height, 0, RenderTextureFormat.ARGB32,
            RenderTextureReadWrite.sRGB);
        try
        {
            Graphics.Blit(source, rt);
            RenderTexture.active = rt;
            output.ReadPixels(new Rect(0, 0, output.width, output.height), 0, 0);
        }
        finally
        {
            RenderTexture.active = previous;
            RenderTexture.ReleaseTemporary(rt);
        }
    }

    sealed record Patch(Material Mat, Texture Original, Color Tint, Texture2D Map);
    static readonly List<Patch> Owned = new();
    static void Clear()
    {
        foreach (var p in Owned)
        {
            if (p.Mat != null && p.Mat.GetTexture("_ShadeTexture") == p.Map)
            {
                p.Mat.SetTexture("_ShadeTexture", p.Original);
                p.Mat.SetColor("_ShadeColor", p.Tint);
            }
            Object.Destroy(p.Map);
        }
        Owned.Clear();
    }

    static void Apply(Transform root, Mask mask)
    {
        var mat = root.GetComponentsInChildren<SkinnedMeshRenderer>(true)
            .First(r => r.name == "Body" && r.sharedMaterial != null).sharedMaterial;
        var original = mat.GetTexture("_ShadeTexture");
        if (original == null || !mat.HasProperty("_ShadeColor"))
            throw new InvalidOperationException("Missing body shade map");
        if (Owned.Any(p => p.Map == original)) return;
        var tint = mat.GetColor("_ShadeColor");
        var target = mask.Tint;
        var factor = new Color(MathF.Max(tint.r, target.r), MathF.Max(tint.g, target.g),
            MathF.Max(tint.b, target.b), tint.a);
        var map = new Texture2D(original.width, original.height, TextureFormat.RGBA32, original.mipmapCount > 1);
        Owned.Add(new Patch(mat, original, tint, map));
        map.name = "ClothingShade";
        map.wrapMode = original.wrapMode;
        map.filterMode = original.filterMode;
        Blit(original, map);
        var pixels = map.GetPixels32().ToArray();
        int width = map.width, height = map.height;
        static byte Channel(byte value, float a, float b, float max, float opacity) =>
            (byte)Math.Clamp((int)MathF.Round(value * (a + (b - a) * opacity) / MathF.Max(max, .0001f)), 0, 255);
        for (int y = 0; y < height; y++)
        for (int x = 0; x < width; x++)
        {
            int index = y * mask.Height / height * mask.Width + x * mask.Width / width;
            float a = mask.Pixels[4 * index + 3] / 255f;
            ref var p = ref pixels[y * width + x];
            p.r = Channel(p.r, tint.r, target.r, factor.r, a);
            p.g = Channel(p.g, tint.g, target.g, factor.g, a);
            p.b = Channel(p.b, tint.b, target.b, factor.b, a);
        }
        map.SetPixels32(pixels);
        map.Apply();
        mat.SetTexture("_ShadeTexture", map);
        mat.SetColor("_ShadeColor", factor);
    }

    static Mask exporting;
    static int seen = -1;
    internal static string Error { get; private set; }

    internal static void Tick()
    {
        if (exporting != null || !VroidState._inEdit || !VroidState._modelReady || VroidState._modelUpdating ||
            seen == Signals.ModelVersion) return;
        seen = Signals.ModelVersion;
        try
        {
            Clear();
            var mask = Read();
            if (mask != null) Apply(FaceBridgeRuntime.FindFace().transform.parent, mask);
            Error = null;
        }
        catch (Exception e)
        {
            Clear();
            Error = e.Message;
            PluginLog.LogError("Clothing shade: " + e.Message);
        }
    }

    internal static void BeginExport()
    {
        exporting = Read();
        Clear();
        seen = -1;
        Error = null;
    }

    internal static void Built(Transform root)
    {
        if (exporting == null) return;
        try { Apply(root, exporting); }
        catch (Exception e) { Error = e.Message; }
    }

    internal static void VerifyExport()
    {
        if (exporting != null && (Error != null || Owned.Count == 0))
            throw new InvalidOperationException("VRM_CLOTHING_SHADE: " + (Error ?? "no body built"));
    }

    internal static void Reset()
    {
        exporting = null;
        Clear();
        seen = -1;
        Error = null;
    }
}
