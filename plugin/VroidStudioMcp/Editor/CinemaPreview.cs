using System;
using System.IO;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;
using Object = UnityEngine.Object;

namespace VroidStudioMcp;

internal static class CinemaPreview
{
    static Camera camera;
    static AssetBundle bundle;
    static Material material;
    static CommandBuffer pass;
    static string look;
    static float amount;
    internal static string BundlePath => Path.Combine(BepInEx.Paths.PluginPath, "vertexcinema");
    internal static bool Active => pass != null;
    internal static object State(string hash) => new Dictionary<string, object> {
        ["active"]=Active, ["preset"]=look ?? "off", ["strength"]=amount, ["installed"]=File.Exists(BundlePath),
        ["camera"]=Active ? "NormalLayerCamera" : null, ["preview_hash"]=hash
    };

    internal static void Apply(string preset, float strength)
    {
        var current = CameraApi.AvatarCamera();
        if (!current || current.name != "NormalLayerCamera" || !current.targetTexture ||
            !VroidState._modelReady || VroidState._modelUpdating)
            throw new InvalidOperationException("No ready NormalLayerCamera");
        if (Active && camera != current) Reset();
        try {
            if (!Active) {
                if (!File.Exists(BundlePath)) throw new FileNotFoundException("Install vertexcinema beside the plugin");
                bundle = AssetBundle.LoadFromFile(BundlePath);
                if (!bundle) throw new InvalidOperationException("Cannot load vertexcinema bundle");
                var shader = bundle.LoadAsset("assets/vertexcinemapreview.shader",
                    Il2CppInterop.Runtime.Il2CppType.Of<Shader>())?.TryCast<Shader>();
                if (!shader || !shader.isSupported || shader.name != "Hidden/Skylight/VertexCinemaPreview")
                    throw new InvalidOperationException("Unsupported VertexCinema shader");
                material = new Material(shader);
                camera = current;
                pass = new CommandBuffer { name = "Vertex Cinema preview" };
                int copy = Shader.PropertyToID("_VertexPreviewCopy");
                var target = new RenderTargetIdentifier(BuiltinRenderTextureType.CameraTarget);
                var scratch = new RenderTargetIdentifier(copy);
                pass.GetTemporaryRT(copy, -1, -1, 0, FilterMode.Bilinear, RenderTextureFormat.ARGB32);
                pass.Blit(target, scratch);
                pass.Blit(scratch, target, material, 0);
                pass.ReleaseTemporaryRT(copy);
                camera.AddCommandBuffer(CameraEvent.AfterEverything, pass);
            }
            material.SetFloat("_Mode", preset=="dusk" ? 1 : preset=="night" ? 2 : 0);
            material.SetFloat("_Amount", strength);
            amount=strength;
            look=preset;
        } catch {
            Reset();
            throw;
        }
    }

    internal static void Reset()
    {
        if (pass != null && camera) camera.RemoveCommandBuffer(CameraEvent.AfterEverything, pass);
        pass?.Release();
        pass=null;
        camera=null;
        if (material) Object.Destroy(material);
        material=null;
        if (bundle) bundle.Unload(true);
        bundle=null;
        look=null;
        amount=0;
    }
}
