using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;

namespace VroidStudioMcp;

// Drives the stock export: the closure the app hands to its save-file dialog, called with a path.
// Mesh/material reduction and atlas options are whatever the export screen currently holds.
public static class VrmExport
{
    const BindingFlags Any=BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.Instance|BindingFlags.Static;
    static object _task;
    static Il2CppSystem.Action _callback;
    internal static bool CallbackFired;

    static object Booth()=>Interop.RealObj(Interop.Get(VroidState._editRootVm,"obsoleteLegacyPhotoBoothViewModel"))
        ??throw new InvalidOperationException("VRM_EXPORT_UNAVAILABLE: export view model not found");

    static object ActiveScreen()=>Interop.Get(Interop.Get(Interop.Get(VroidState._editRootVm,"GlobalBus"),"ScreenNavigation"),"ActiveScreen");
    internal static string ActiveScreenName=>Interop.TypeName(ActiveScreen());
    internal static bool OnExportScreen=>(ActiveScreenName??"").EndsWith("VRMExportScreen.ViewModel",StringComparison.Ordinal);
    internal static bool BoothActive=>Interop.Get(Booth(),"IsActive") is true;
    internal static void Enter()
    {
        if(OnExportScreen)return;
        var edit=Interop.RealObj(VroidState._editRootVm);
        var method=edit.GetType().GetMethod("EnterToVRMExport",Any)??throw new InvalidOperationException("VRM_EXPORT_UNAVAILABLE: export screen entry not found");
        method.Invoke(edit,null);
    }
    internal static void Leave()
    {
        if(!OnExportScreen)return;
        var screen=Interop.RealObj(ActiveScreen());
        screen.GetType().GetMethod("PopScreen",Any).Invoke(screen,null);
    }

    internal static string CheckPath(string path)
    {
        if(string.IsNullOrWhiteSpace(path))throw new ArgumentException("VRM_EXPORT_PATH: output_path is required");
        string full=Path.GetFullPath(WinePaths.ToDos(path));
        if(Path.GetExtension(full).ToLowerInvariant()!=".vrm")throw new ArgumentException("VRM_EXPORT_PATH: output_path must end in .vrm");
        if(Directory.Exists(full)||!Directory.Exists(Path.GetDirectoryName(full)))throw new ArgumentException("VRM_EXPORT_PATH: parent directory must exist");
        return full;
    }

    internal static void Begin(string full,bool vrm1,string title,string author)
    {
        var booth=Booth();
        var util=Interop.FindType("VRoidStudio.Exporter.VRoidStudioExportUtil")??throw new InvalidOperationException("VRM_EXPORT_UNAVAILABLE: export utility type not found");
        var meta=util.GetMethod(vrm1?"BuildDefaultVRM10MetaData":"BuildDefaultVRM0MetaData",Any).Invoke(null,null);
        void Put(string member,object value)
        {
            if(!Interop.Set(meta,member,value)||!Equals(Interop.Get(meta,member)?.ToString(),value?.ToString()))
                throw new InvalidOperationException("VRM_EXPORT_META: could not set "+member+" on "+Interop.TypeName(meta));
        }
        if(vrm1)
        {
            if(title!=null)Put("Name",title);
            if(author!=null)
            {
                var authors=Interop.Get(meta,"Authors")??throw new InvalidOperationException("VRM_EXPORT_META: Authors list missing");
                Interop.Invoke(authors,"Clear");Interop.Invoke(authors,"Add",author);
            }
        }
        else
        {
            if(title!=null)Put("title",title);
            if(author!=null)Put("author",author);
        }
        string entry=vrm1?"_ExportVRM1Logic_b__0":"_ExportVRM0Logic_b__0";
        var closureType=booth.GetType().GetNestedTypes(Any).FirstOrDefault(t=>t.GetMethod(entry,Any)!=null)
            ??throw new InvalidOperationException("VRM_EXPORT_UNAVAILABLE: export entry not found in this app build");
        var closure=Activator.CreateInstance(closureType);
        CallbackFired=false;
        _callback=Il2CppInterop.Runtime.DelegateSupport.ConvertDelegate<Il2CppSystem.Action>((Action)(()=>CallbackFired=true));
        if(!Interop.Set(closure,"__4__this",booth)||!Interop.Set(closure,"meta",meta)||!Interop.Set(closure,"callback",_callback))
            throw new InvalidOperationException("VRM_EXPORT_UNAVAILABLE: export closure layout changed");
        _task=closureType.GetMethod(entry,Any).Invoke(closure,new object[]{full})
            ??throw new InvalidOperationException("VRM_EXPORT_FAILED: export did not start");
    }

    static string Describe(object error)
    {
        var parts=new List<string>();
        for(int depth=0;error!=null&&depth<4;depth++)
        {
            parts.Add(Interop.TypeName(error)+": "+Interop.Get(error,"Message")+" @ "+(Interop.Get(error,"StackTrace")?.ToString()??"").Replace("\r","").Replace("\n"," | "));
            error=Interop.Get(error,"InnerException");
        }
        return string.Join(" <- ",parts);
    }
    internal static bool Completed=>_task==null||Interop.Get(_task,"IsCompleted") is true;
    internal static Dictionary<string,object> Finish(string full, string hairPhysics, string outfitPhysics)
    {
        var task=_task;_task=null;
        if(task==null)throw new InvalidOperationException("VRM_EXPORT_FAILED: no export in progress");
        if(Interop.Get(task,"IsCompleted") is not true)throw new TimeoutException("VRM_EXPORT_TIMEOUT: export did not finish; the app may still be writing");
        if(Interop.Get(task,"IsFaulted") is true)throw new InvalidOperationException("VRM_EXPORT_FAILED: "+Describe(Interop.Get(task,"Exception")));
        bool ok=Interop.Get(task,"Result") is true;
        var file=new FileInfo(full);
        if(!ok||!file.Exists||file.Length<12)throw new InvalidOperationException($"VRM_EXPORT_FAILED: engine reported {ok}, file present {file.Exists}");
        using var stream=file.OpenRead();var head=new byte[4];stream.Read(head,0,4);
        if(head[0]!='g'||head[1]!='l'||head[2]!='T'||head[3]!='F')throw new InvalidOperationException("VRM_EXPORT_FAILED: output is not a binary glTF container");
        Outfit.VerifyFile(stream);
        HairMesh.VerifyFile(stream);
        stream.Dispose();
        bool hair = HairMesh.HasGeneratedExport && hairPhysics != "off";
        var parts = Outfit.ExportParts;
        bool cloth = outfitPhysics != "off" && parts?.Any(p => !string.IsNullOrEmpty(p.hem)) == true;
        var rig = hair || cloth ? new SpringFile(full) : null;
        var physics = hair ? HairSprings.Apply(rig, hairPhysics) : HairSprings.Report(hairPhysics);
        var outfit = ClothSprings.Apply(rig, outfitPhysics, parts);
        rig?.Write(full);
        file.Refresh();
        return new Dictionary<string,object>{["path"]=WinePaths.ToHost(full),["bytes"]=file.Length,["callback_fired"]=CallbackFired,
            ["hair_physics"]=physics, ["outfit_physics"]=outfit,
            ["face_package_included"]=false,["face_package_active"]=FaceBridgeRuntime.Active};
    }
}
