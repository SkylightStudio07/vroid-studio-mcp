using System;
using System.Collections.Generic;
using System.Linq;
using Il2CppInterop.Runtime.InteropTypes.Arrays;
using VRoidCore.Common.SpecificTypes;
using VRoidCore.Editing;
using VRoidCore.Editing.History.Command;
using VRoidCore.Editing.Query;

namespace VroidStudioMcp;

public static class HairMaterials
{
    private static readonly List<Il2CppSystem.Action<BrushHairGroupParameterSet>> Callbacks = new();
    internal static string[] Ids() => HairAppearance.MaterialIds(
        new GetGlobalParametersQuery().Execute(TextureEditor.Current().editingModel));

    internal static BrushHairGroupPath Group(string groupId)
        => HairGeometry.FrontGroups(null).SingleOrDefault(g => g.HairGroupId == groupId)
           ?? throw new ArgumentException("Expected one current brush group ID");

    internal static string Assigned(BrushHairGroupPath group)
        => new GetBrushHairGroupParameterSetQuery(group).Execute(TextureEditor.Current().editingModel)
            .HairMaterialReference?.SharedHairMaterialId;

    internal static long Assign(BrushHairGroupPath group, string id)
    {
        if (Callbacks.Count >= 128) throw new InvalidOperationException("Restart before further material assignments");
        var context = TextureEditor.Current();
        var path = HairAppearance.Material(id);
        var callback = Il2CppInterop.Runtime.DelegateSupport.ConvertDelegate<Il2CppSystem.Action<BrushHairGroupParameterSet>>(
            (Action<BrushHairGroupParameterSet>)(p => p.HairMaterialReference = path.GetHairMaterialReference()));
        Callbacks.Add(callback);
        var command = new ModifyBrushHairGroupParameterSetCommand(Guid.NewGuid().ToString("N"),group,callback);
        Signals.Arm();
        context.ExecuteSyncCommand(command.Cast<ISyncCommand<Context.HistoryManagerContext,Model>>());
        context.FlushPendingHistory(false);
        return context._revision;
    }

    private static IntPtr _copyCommand;
    private static bool _outline, _blend;
    private static string[] _existing;
    private static string _error;
    private const string FringePrefix = "fringe-";
    private const int FringeQueue = 4001;

    internal static long Copy(string id, string mode)
    {
        var context = TextureEditor.Current();
        var command = new DuplicateMaterialCommand(HairAppearance.Material(id));
        _existing = Ids();
        _error = null;
        _blend = mode == "blend" || Blended(id);
        _outline = mode == "outline";
        _copyCommand = _blend || _outline ? command.Pointer : IntPtr.Zero;
        try
        {
            Signals.Arm();
            context.ExecuteSyncCommand(command.Cast<ISyncCommand<Context.HistoryManagerContext,Model>>());
            context.FlushPendingHistory(false);
        }
        finally { _copyCommand = IntPtr.Zero; _existing = null; }
        if (_error != null) throw new InvalidOperationException(_error);
        return context._revision;
    }

    // Customize only the new material inside the stock command's pending history snapshot.
    public static void OnDuplicate(DuplicateMaterialCommand __instance, SpecificCollection __3, bool __result)
    {
        if (_copyCommand == IntPtr.Zero || !__result || __instance.Pointer != _copyCommand) return;
        try
        {
            var common = __3.Common;
            var global = __3.Global;
            var id = HairAppearance.MaterialIds(global).Except(_existing).Single();
            var body = common.materials[global.HairMaterials[id].BodyMaterialId];
            if (_existing.Any(old => global.HairMaterials[old].BodyMaterialId == body.Id))
                throw new InvalidOperationException("Material body was not duplicated");
            if (_outline) HairTextures.AddOutline(__3,body);
            if (!_blend) return;
            var keys = body.ShaderKeywordsOverride ?? body.Asset.ShaderKeywords;
            var keywords = keys.Where(k => k != "_ALPHATEST_ON" && k != "_ALPHAPREMULTIPLY_ON")
                .Append("_ALPHABLEND_ON").Distinct().ToArray();
            var template = common.floats[body.floatOverrideParameters["NormalMapWeight"].OverrideWithDisableFlag.OverrideValueId];
            foreach (var (key,value) in new[] { ("BlendMode",3), ("SrcBlend",5), ("DstBlend",10),
                ("ZWrite",1), ("AlphaToMask",0) })
            {
                var number = template.CloneSpecificDeep();
                number.Id = (key == "BlendMode" ? FringePrefix : "") + Guid.NewGuid().ToString("N");
                number.Value = value;
                common.AddFloat(number);
                var parameter = new ParameterOverride();
                parameter.SetOverrideWithDisableFlag(number.Id,null);
                body.floatOverrideParameters[key] = parameter;
            }
            body.RenderQueueOverride = new Il2CppSystem.Nullable<int>(FringeQueue);
            body.ShaderKeywordsOverride = new Il2CppStringArray(keywords);
        }
        catch (Exception e) { _error = "Hair material copy failed: " + e.Message; }
    }

    // The graph otherwise takes queue 2450 from the hair asset even with a serialized override.
    public static void OnMaterialBuilt(VRoidCore.ModelGraph.Material __5,
        Il2CppSystem.Collections.Generic.IReadOnlyDictionary<string,CollectionAssociated<ParameterOverride>> __8)
    {
        try
        {
            if (__8 == null || !__8.ContainsKey("BlendMode")) return;
            var id = __8["BlendMode"].Data?.overrideWithDisableFlag?.OverrideValueId;
            if (id != null && id.StartsWith(FringePrefix,StringComparison.Ordinal))
                __5.RenderQueue = FringeQueue;
        }
        catch (Exception e) { PluginLog.LogError("Hair material queue: " + e.Message); }
    }

    internal static bool Blended(string id)
    {
        var model = TextureEditor.Current().editingModel;
        var material = new GetGlobalParametersQuery().Execute(model).HairMaterials[id];
        var body = model.BaseCollection.Common.materials[material.BodyMaterialId];
        var keywords = body.ShaderKeywordsOverride;
        return keywords != null && keywords.ToArray().Contains("_ALPHABLEND_ON") &&
            new GetMaterialFloatQuery(HairAppearance.Material(id),"BlendMode").Execute(model) == 3;
    }
}
