using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Text.Json;
using System.Security.Cryptography;
using Il2CppInterop.Runtime.InteropTypes.Arrays;
using UnityEngine;
using VRoidCore.Common.TransferableTypes;
using VRoidCore.Common.SpecificTypes;
using VRoidCore.Editing;
using VRoidCore.Editing.History.Command;

namespace VroidStudioMcp;

public static class FaceBridge
{
    internal const string BlobKey="com.kokokoshka.face-bridge.v1";
    const string BindKey="com.kokokoshka.accessory-bind.v1";
    internal static int Kept;
    public static void KeepBlob(GarbageCollector __instance)
    {
        try
        {
            var blobs=__instance.collection?.Blob?.Blobs;
            if(blobs==null)return;
            if(blobs.ContainsKey(ClothingColors.ShadeKey))__instance.visitedBlobs.Add(ClothingColors.ShadeKey);
            if(blobs.ContainsKey(GarmentMesh.Key))__instance.visitedBlobs.Add(GarmentMesh.Key);
            if(blobs.ContainsKey(Outfit.Key))__instance.visitedBlobs.Add(Outfit.Key);
            if(blobs.ContainsKey(HairMesh.Key))__instance.visitedBlobs.Add(HairMesh.Key);
            if(!blobs.ContainsKey(BlobKey))return;
            if(__instance.visitedBlobs.Add(BlobKey))Kept++;
            if(blobs.ContainsKey(BindKey))__instance.visitedBlobs.Add(BindKey);
        }
        catch(Exception e){PluginLog.LogError("face bridge keep: "+e.Message);}
    }
    const string PaintGroup="TransferableGroupType.N00.Level1.FacePaint",SkinGroup="TransferableGroupType.N00.Level1.FaceSkin";
    static byte[] Held;
    internal static byte[] Binding {get;private set;}
    static string HeldId;
    static IntPtr HeldContext;
    internal static int Carried;
    static Transferable Leaf(Func<TransferableInfo,Transferable,bool> match)=>Leaf(match,out _);
    static Transferable Leaf(Func<TransferableInfo,Transferable,bool> match,out string id)
    {
        id=null;
        var context=TextureEditor.Current();
        var entries=context.editingModel.GetActiveLeafTransferables();
        var values=new Il2CppReferenceArray<TransferableInfo>(entries.Count);entries.Values.CopyTo(values,0);
        for(int i=0;i<values.Length;i++)
        {
            var transferable=context.editingModel._transferables[values[i].Id];
            if(match(values[i],transferable)){id=values[i].Id;return transferable;}
        }
        return null;
    }
    static Transferable Holder(out string id)=>Leaf((info,t)=>t.Collection?.Blob?.Blobs!=null&&t.Collection.Blob.Blobs.ContainsKey(BlobKey),out id);
    static Transferable Holder()=>Holder(out _);
    static Transferable Fallback(out string id)=>Leaf((info,t)=>info.GroupType==PaintGroup,out id)??Leaf((info,t)=>info.GroupType==SkinGroup,out id);
    internal static Transferable Carrier()=>Holder()??Fallback(out _);
    internal static void Forget(){Held=null;Binding=null;HeldId=null;HeldContext=IntPtr.Zero;}
    internal static void RememberBinding(byte[] data)
    {
        Holder().Collection.Blob.Blobs[BindKey]=new Il2CppStructArray<byte>(data);
        Binding=data;
    }
    // A preset change replaces the carrier with one that has no package. The package belongs to
    // the model, so move it to the replacement in place: no history entry, undo stays intact.
    // A carrier that is still active without the package means removal or undo; respect that.
    internal static byte[] Carry()
    {
        if(Held==null)return null;
        if(HeldContext!=TextureEditor.Current().Pointer||Leaf((info,t)=>info.Id==HeldId)!=null){Forget();return null;}
        var target=Fallback(out var id);if(target==null)return null;
        target.Collection.Blob.Blobs[BlobKey]=new Il2CppStructArray<byte>(Held);
        if(Binding!=null)target.Collection.Blob.Blobs[BindKey]=new Il2CppStructArray<byte>(Binding);
        else target.Collection.Blob.Blobs.Remove(BindKey);
        HeldId=id;Carried++;
        PluginLog.LogInfo("face bridge: package carried to replacement "+HeldId);
        return Held;
    }
    internal static byte[] Stored()
    {
        var carrier=Holder(out var id);if(carrier==null)return null;
        var blobs=carrier.Collection.Blob.Blobs;
        var native=blobs[BlobKey];
        if(native.Length>32*1024*1024) throw new ArgumentException("FACE_PACKAGE_LIMIT: maximum 32 MiB");
        var bytes=new byte[native.Length];for(int i=0;i<bytes.Length;i++) bytes[i]=native[i];
        Binding=null;
        if(blobs.ContainsKey(BindKey))
        {
            var bind=blobs[BindKey];
            if(bind.Length>4096)throw new ArgumentException("FACE_RIG_MISMATCH: oversized accessory binding");
            Binding=new byte[bind.Length];for(int i=0;i<bind.Length;i++)Binding[i]=bind[i];
        }
        Held=bytes;HeldId=id;HeldContext=TextureEditor.Current().Pointer;
        return bytes;
    }
    internal static string Hash(byte[] bytes)=>Convert.ToHexString(SHA256.HashData(bytes)).ToLowerInvariant();
    internal static object Status()
    {
        var bytes=Stored();
        return new Dictionary<string,object>{["stored"]=bytes!=null,["sha256"]=bytes==null?null:Hash(bytes),
            ["bytes"]=bytes?.Length??0,["revision"]=TextureEditor.Revision,["plugin_required"]=true,
            ["active"]=FaceBridgeRuntime.Active,["active_sha256"]=FaceBridgeRuntime.ActiveHash,["runtime_error"]=FaceBridgeRuntime.Error,["added_vertices"]=FaceBridgeRuntime.AddedVertices,["sweeps_survived"]=Kept,["carried"]=Carried};
    }
    internal static byte[] ReadInput(string path,long expected)
    {
        if(expected!=TextureEditor.Revision) throw new ArgumentException("STALE_FACE_TARGET: expected_revision must match current revision");
        if(Path.GetExtension(path)!=".json") throw new ArgumentException("FACE_PACKAGE_PATH: JSON required");
        string checkedPath=TextureEditor.AllowedPath(path+".png");checkedPath=checkedPath.Substring(0,checkedPath.Length-4);
        var file=new FileInfo(checkedPath);
        if(!FileOps.IsRegularFile(checkedPath)||(File.GetAttributes(checkedPath)&FileAttributes.ReparsePoint)!=0||file.Length>32*1024*1024) throw new ArgumentException("FACE_PACKAGE_LIMIT: regular JSON file up to 32 MiB required");
        var bytes=File.ReadAllBytes(checkedPath);
        if(bytes.Length>32*1024*1024)throw new ArgumentException("FACE_PACKAGE_LIMIT: maximum 32 MiB");
        FaceBridgeRuntime.ValidateTarget(FaceBridgeRuntime.Parse(bytes));
        if(Carrier()==null)throw new InvalidOperationException("FACE_TARGET_MISSING: no face item can hold the package");
        return bytes;
    }
    internal static long Store(byte[] bytes,long expected)
    {
        if(expected!=TextureEditor.Revision)throw new ArgumentException("STALE_FACE_TARGET: expected_revision must match current revision");
        var ctx=TextureEditor.Current();var carrier=Carrier()??throw new InvalidOperationException("FACE_TARGET_MISSING: no face item can hold the package");var transfer=carrier.CloneSpecificDeep();
        transfer.Collection.Blob.Blobs[BlobKey]=new Il2CppStructArray<byte>(bytes);
        transfer.Collection.Blob.Blobs.Remove(BindKey);
        Signals.Arm();
        ctx.ExecuteSyncCommand(new ReplaceTransferableCommand(transfer).Cast<ISyncCommand<Context.HistoryManagerContext,Model>>());
        ctx.FlushPendingHistory(false);
        return ctx._revision;
    }
    internal static long Remove(long expected)
    {
        if(expected!=TextureEditor.Revision)throw new ArgumentException("STALE_FACE_TARGET: expected_revision must match current revision");
        var ctx=TextureEditor.Current();var carrier=Holder()??throw new InvalidOperationException("FACE_TARGET_MISSING");
        var transfer=carrier.CloneSpecificDeep();transfer.Collection.Blob.Blobs.Remove(BlobKey);
        transfer.Collection.Blob.Blobs.Remove(BindKey);Forget();
        Signals.Arm();ctx.ExecuteSyncCommand(new ReplaceTransferableCommand(transfer).Cast<ISyncCommand<Context.HistoryManagerContext,Model>>());ctx.FlushPendingHistory(false);return ctx._revision;
    }
    internal static object ExportStored()
    {
        var bytes=Stored()??throw new InvalidOperationException("FACE_PACKAGE_MISSING: the open model embeds no face package");
        string hash=Hash(bytes),path=Path.Combine(TextureEditor.Workspace,"face-bridge","exported",hash+".json");
        Directory.CreateDirectory(Path.GetDirectoryName(path));
        if(!File.Exists(path)||new FileInfo(path).Length!=bytes.Length)File.WriteAllBytes(path,bytes);
        return new Dictionary<string,object>{["package_path"]=path,["sha256"]=hash,["bytes"]=bytes.Length,["revision"]=TextureEditor.Revision};
    }
    internal static object Probe()
    {
        var ctx = TextureEditor.Current();
        var items = new List<object>();
        foreach (var r in UnityEngine.Object.FindObjectsOfType<SkinnedMeshRenderer>())
        {
            if (!r.enabled || !r.gameObject.activeInHierarchy || r.sharedMesh == null || (r.name != "Face" && r.name != "Head" && r.name!="MCPFaceBridge.Details")) continue;
            var mesh = r.sharedMesh;
            var baked = new Mesh();
            try
            {
                r.BakeMesh(baked);
                var vertices = new List<object>(); var world = new List<object>(); var uv = new List<object>();
                var weights = new List<object>(); var bones = new List<string>(); var shapes = new List<object>();
                foreach (var v in mesh.vertices) vertices.Add(new[] {v.x,v.y,v.z});
                foreach (var v in baked.vertices) { var p = r.transform.TransformPoint(v); world.Add(new[] {p.x,p.y,p.z}); }
                foreach (var v in mesh.uv) uv.Add(new[] {v.x,v.y});
                foreach (var w in mesh.boneWeights) weights.Add(new object[] {new[] {w.boneIndex0,w.boneIndex1,w.boneIndex2,w.boneIndex3},new[] {w.weight0,w.weight1,w.weight2,w.weight3}});
                foreach (var b in r.bones) bones.Add(b == null ? null : b.name);
                for (int i=0;i<mesh.blendShapeCount;i++) shapes.Add(new {name=mesh.GetBlendShapeName(i),weight=r.GetBlendShapeWeight(i),frames=mesh.GetBlendShapeFrameCount(i)});
                var materials = new List<string>(); foreach(var m in r.sharedMaterials) materials.Add(m?.name);
                items.Add(new {name=r.name,mesh=mesh.name,vertices,world_vertices=world,uv,weights,bones,shapes,materials});
            }
            finally { UnityEngine.Object.Destroy(baked); }
        }
        var joints = new Dictionary<string,object>();
        var face = FaceBridgeRuntime.FindFace();
        if (face != null)
            foreach (var t in face.transform.root.GetComponentsInChildren<Transform>(true))
                if (t.name.StartsWith("J_", StringComparison.Ordinal) && !joints.ContainsKey(t.name))
                    joints[t.name] = new { position = new[] {t.position.x,t.position.y,t.position.z}, rotation = new[] {t.rotation.x,t.rotation.y,t.rotation.z,t.rotation.w} };
        string path = Path.Combine(TextureEditor.Workspace,"face-bridge","probe-"+Guid.NewGuid().ToString("N")+".json");
        Directory.CreateDirectory(Path.GetDirectoryName(path));
        var probe=new Dictionary<string,object> { ["renderers"]=items, ["joints"]=joints, ["model_path"]=FileOps.CurrentModelPath(),["revision"]=ctx._revision };
        if(FaceBridgeRuntime.Active && FaceBridgeRuntime.AccessoryBinding is { } binding)
            probe["accessory_binding"]=binding;
        File.WriteAllText(path,JsonSerializer.Serialize(probe));
        return new Dictionary<string,object>{["probe_path"]=path,["renderers"]=items.Count};
    }
}
