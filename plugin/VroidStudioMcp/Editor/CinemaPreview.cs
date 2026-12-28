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
    static readonly Material[] layers = new Material[3];
    static readonly string[] groups = { "skin", "hair", "fabric" };
    static readonly int[] slots = new int[3];
    internal static bool IsToon(string mode) => mode=="toon" || Array.IndexOf(groups,mode)>=0;
    internal static bool ToonActive => Active && IsToon(look);
    static CameraEvent Event => ToonActive ? CameraEvent.AfterForwardOpaque : CameraEvent.AfterEverything;
    internal static string BundlePath => Path.Combine(BepInEx.Paths.PluginPath, "vertexcinema");
    internal static bool Active => pass != null;
    internal static object State(string hash) => new Dictionary<string, object> {
        ["active"]=Active, ["preset"]=look ?? "off", ["strength"]=amount, ["installed"]=File.Exists(BundlePath),
        ["camera"]=Active ? "NormalLayerCamera" : null, ["preview_hash"]=hash,
        ["slots"]=new Dictionary<string,int> { ["skin"]=slots[0], ["hair"]=slots[1], ["fabric"]=slots[2] }
    };

    static void BindToon(string preset, float strength)
    {
        var root=FaceBridgeRuntime.FindFace()?.transform.parent;
        if (!root) throw new InvalidOperationException("Missing avatar");
        var shader=bundle.LoadAsset("assets/vertextoonpreview.shader",
            Il2CppInterop.Runtime.Il2CppType.Of<Shader>())?.TryCast<Shader>();
        if (!shader || !shader.isSupported || shader.name!="Hidden/Skylight/VertexToonPreview")
            throw new InvalidOperationException("Install the Stage 45 vertexcinema bundle");
        for (int i=0;i<3;i++) {
            var m=layers[i]=new Material(shader);
            m.SetFloat("_Group",i);
            float weight = i==0 ? .78f : i==1 ? .82f : .88f;
            m.SetFloat("_Power",strength*(preset=="toon" ? weight : 1f));
            m.SetFloat("_Softness",1f);
            m.SetVector("_Key",new Vector4(-.53f,.7f,.68f,0f));
        }
        pass=new CommandBuffer {name="Vertex Toon preview"};
        foreach (var r in root.GetComponentsInChildren<SkinnedMeshRenderer>(true)) {
            if (!r.enabled || !r.gameObject.activeInHierarchy || !r.sharedMesh) continue;
            var list=r.sharedMaterials;
            for (int i=0;i<Math.Min(list.Length,r.sharedMesh.subMeshCount);i++) {
                var m=list[i];
                if (!m || m.renderQueue>2500) continue;
                var k=Skylight.VroidRuntime.VertexToonSlots.Group(m.name,r.name);
                if (k<0 || (preset!="toon" && preset!=groups[k])) continue;
                pass.DrawRenderer(r,layers[k],i,0);
                slots[k]++;
            }
        }
        if (slots[0]+slots[1]+slots[2]==0) throw new InvalidOperationException("No supported opaque "+preset+" surfaces");
        camera.AddCommandBuffer(Event,pass);
    }

    internal static void Apply(string preset, float strength)
    {
        var current = CameraApi.AvatarCamera();
        if (!current || current.name != "NormalLayerCamera" || !current.targetTexture ||
            !VroidState._modelReady || VroidState._modelUpdating)
            throw new InvalidOperationException("No ready NormalLayerCamera");
        if (Active && (camera != current || ToonActive || IsToon(preset))) Reset();
        try {
            if (!Active) {
                if (!File.Exists(BundlePath)) throw new FileNotFoundException("Install vertexcinema beside the plugin");
                bundle = AssetBundle.LoadFromFile(BundlePath);
                if (!bundle) throw new InvalidOperationException("Cannot load vertexcinema bundle");
                if (IsToon(preset)) {
                    camera=current;
                    look=preset;
                    amount=strength;
                    BindToon(preset,strength);
                    return;
                }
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
        if (pass != null && camera) camera.RemoveCommandBuffer(Event, pass);
        pass?.Release();
        pass=null;
        camera=null;
        if (material) Object.Destroy(material);
        material=null;
        for (int i=0;i<3;i++) {
            if (layers[i]) Object.Destroy(layers[i]);
            layers[i]=null;
            slots[i]=0;
        }
        if (bundle) bundle.Unload(true);
        bundle=null;
        look=null;
        amount=0;
    }
}
