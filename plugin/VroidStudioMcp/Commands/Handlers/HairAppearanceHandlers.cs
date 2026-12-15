using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;

namespace VroidStudioMcp;

public static class HairAppearanceHandlers
{
    public static IEnumerator State(CommandDispatcher.Context ctx)
    {
        ctx.Result = HairAppearance.State();
        yield break;
    }

    private static IEnumerator Edit(CommandDispatcher.Context ctx, bool same, Func<long> apply, Func<bool> verify,
        Dictionary<string,object> result)
    {
        long revision = HairGeometry.Revision;
        if (same)
        {
            ctx.Result = new Dictionary<string,object> { ["changed"] = false, ["revision"] = revision };
            yield break;
        }
        string file = Path.ChangeExtension(TextureEditor.AllowedPath("hair-checkpoints/" + Guid.NewGuid().ToString("N") + ".png"),".vroid");
        Directory.CreateDirectory(Path.GetDirectoryName(file));
        var save = new CommandDispatcher.Context { Args = new[] {file} };
        yield return SessionHandlers.Save(save);
        if (save.Error != null) { ctx.Error = save.Error; yield break; }
        if (HairGeometry.Revision != revision) { ctx.Error = "Concurrent edit during checkpoint; edit refused"; yield break; }
        int signal = Signals.ModelVersion;
        try { revision = apply(); }
        catch (Exception e) { ctx.Error = e.Message + "; recover checkpoint: " + file; yield break; }
        bool Done() => Signals.ModelVersion != signal && VroidState._modelReady && !VroidState._modelUpdating;
        yield return CommandUtil.WaitUntil(Done,30f);
        if (!Done()) { ctx.Error = "Hair rebuild timed out; recover checkpoint: " + file; yield break; }
        try
        {
            if (HairGeometry.Revision != revision || !verify())
                throw new InvalidOperationException("Hair edit verification failed");
        }
        catch (Exception e) { ctx.Error = e.Message + "; recover checkpoint: " + file; yield break; }
        string render = null;
        yield return CommandUtil.StablePreview(hash => render = hash);
        if (render == null || HairGeometry.Revision != revision)
        { ctx.Error = "Hair render verification failed; recover checkpoint: " + file; yield break; }
        result["changed"] = true;
        result["revision"] = revision;
        result["checkpoint_path"] = file;
        result["stable_preview_hash"] = render;
        ctx.Result = result;
    }

    private static float Unit(string value)
    {
        if (!ParamCodec.TryParseFinite(value,out float number) || number < 0 || number > 1)
            throw new ArgumentException("Value must be finite and in 0..1");
        return number;
    }

    public static IEnumerator Outline(CommandDispatcher.Context ctx)
    {
        HairGeometry.CheckRevision(CommandUtil.Arg(ctx,1));
        float width = Unit(CommandUtil.Arg(ctx,0));
        float before = HairAppearance.Width();
        return Edit(ctx,before == width,() => HairAppearance.SetWidth(width),
            () => Math.Abs(HairAppearance.Width()-width) <= 0.00001f,
            new() { ["before"] = before, ["outline_width"] = width });
    }

    public static IEnumerator Color(CommandDispatcher.Context ctx)
        => Set(ctx,CommandUtil.Arg(ctx,0),"OutlineColor",CommandUtil.Arg(ctx,1),CommandUtil.Arg(ctx,2));

    public static IEnumerator Parameter(CommandDispatcher.Context ctx)
        => Set(ctx,CommandUtil.Arg(ctx,0),CommandUtil.Arg(ctx,1),CommandUtil.Arg(ctx,2),CommandUtil.Arg(ctx,3));

    private static IEnumerator Set(CommandDispatcher.Context ctx, string id, string key, string value, string expected)
    {
        HairGeometry.CheckRevision(expected);
        var result = new Dictionary<string,object> { ["material_id"] = id, ["key"] = key };
        if (key == "NormalMapWeight")
        {
            float weight = Unit(value);
            float old = HairAppearance.NormalWeight(id);
            result["before"] = old;
            result["value"] = weight;
            return Edit(ctx,old == weight,() => HairAppearance.SetNormalWeight(id,weight),
                () => HairAppearance.NormalWeight(id) == weight,result);
        }
        if (key != "Color" && key != "ShadeColor" && key != "OutlineColor")
            throw new ArgumentException("Expected Color, ShadeColor, OutlineColor or NormalMapWeight");
        if (!ParamCodec.TryParseColor(value,out var color))
            throw new ArgumentException("Color must be #RRGGBB or r,g,b in 0..1");
        var before = HairAppearance.GetColor(id,key);
        result["before"] = ParamCodec.Hex(before);
        result["color"] = ParamCodec.Hex(color);
        return Edit(ctx,before.Equals(color),() => HairAppearance.SetColor(id,key,color),
            () => HairAppearance.GetColor(id,key).Equals(color),result);
    }

    public static IEnumerator Prepare(CommandDispatcher.Context ctx)
    {
        HairGeometry.CheckRevision(CommandUtil.Arg(ctx,1));
        string id = CommandUtil.Arg(ctx,0);
        HairAppearance.Material(id);
        var slots = HairTextures.Slots(id).ToArray();
        if (slots.Length == 0) throw new ArgumentException("No hair texture slots");
        var result = new Dictionary<string,object> { ["material_id"] = id };
        return Edit(ctx,HairTextures.Editable(id).Any(),() => HairTextures.Prepare(id),() => {
            TextureEditor.Invalidate();
            var keys = HairTextures.Editable(id).SelectMany(p => p.Keys).ToArray();
            result["editable_keys"] = keys;
            return keys.Contains("MainTexture");
        },result);
    }

    public static IEnumerator Copy(CommandDispatcher.Context ctx)
    {
        HairGeometry.CheckRevision(CommandUtil.Arg(ctx,2));
        string id = CommandUtil.Arg(ctx,0), mode = CommandUtil.Arg(ctx,1);
        HairAppearance.Material(id);
        if (mode != "keep" && mode != "blend" && mode != "outline")
            throw new ArgumentException("Mode must be keep, blend or outline");
        if (mode == "outline" && (!HairTextures.Slots(id).Any(s => s.Key == "EmissionMapTexture" && s.Editable)
            || HairTextures.Slots(id).Any(s => s.Key == "OutlineWidthTexture")))
            throw new ArgumentException("Outline requires a prepared emission map and no existing outline map");
        bool blend = mode == "blend" || HairMaterials.Blended(id);
        string[] before = HairMaterials.Ids();
        var result = new Dictionary<string,object> { ["source_id"] = id, ["mode"] = mode };
        return Edit(ctx,false,() => HairMaterials.Copy(id,mode),() => {
            TextureEditor.Invalidate();
            string added = HairMaterials.Ids().Except(before).Single();
            result["material_id"] = added;
            return HairMaterials.Blended(added) == blend && (mode != "outline" ||
                HairTextures.Editable(added).Any(p => p.Keys.Contains("OutlineWidthTexture")));
        },result);
    }

    public static IEnumerator Assign(CommandDispatcher.Context ctx)
    {
        HairGeometry.CheckRevision(CommandUtil.Arg(ctx,2));
        string groupId = CommandUtil.Arg(ctx,0), id = CommandUtil.Arg(ctx,1);
        HairAppearance.Material(id);
        var group = HairMaterials.Group(groupId);
        string before = HairMaterials.Assigned(group);
        return Edit(ctx,before == id,() => HairMaterials.Assign(group,id),
            () => HairMaterials.Assigned(group) == id,
            new() { ["group_id"] = groupId, ["before"] = before, ["material_id"] = id });
    }
}
