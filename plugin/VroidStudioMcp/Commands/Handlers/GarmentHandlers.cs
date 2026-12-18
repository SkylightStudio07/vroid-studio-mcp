using System;
using System.Collections;
using System.IO;
using System.Globalization;
using System.Collections.Generic;

namespace VroidStudioMcp;

internal static class GarmentHandlers
{
    internal static IEnumerator Change(CommandDispatcher.Context ctx, bool restore)
    {
        string group = CommandUtil.Arg(ctx, 0);
        if (!long.TryParse(CommandUtil.Arg(ctx, 1), out long revision) || revision != TextureEditor.Revision)
            throw new ArgumentException("STALE_GARMENT_REVISION");
        BodyShape.Tick();
        group = GarmentMesh.Resolve(group, restore);
        GarmentMesh.Patch patch = null;
        if (ctx.Method == "garment_brush")
        {
            float Number(int index) => float.Parse(CommandUtil.Arg(ctx, index), CultureInfo.InvariantCulture);
            patch = GarmentMesh.Brush(group, CommandUtil.Arg(ctx, 2), CommandUtil.Arg(ctx, 3),
                int.Parse(CommandUtil.Arg(ctx, 4)), Number(5), new UnityEngine.Vector3(Number(6), Number(7), Number(8)));
        }
        else if (!restore) patch = GarmentMesh.Input(CommandUtil.Arg(ctx, 2));
        var data = GarmentMesh.Prepare(group, patch);
        string checkpoint = GarmentMesh.NewPath(".vroid");
        Directory.CreateDirectory(Path.GetDirectoryName(checkpoint));
        var save = new CommandDispatcher.Context { Args = new[] { checkpoint } };
        yield return SessionHandlers.Save(save);
        if (save.Error != null) { ctx.Error = save.Error; yield break; }
        int version = Signals.ModelVersion;
        try { GarmentMesh.Store(group, revision, data); }
        catch (Exception e) { ctx.Error = e.Message + "; checkpoint: " + checkpoint; yield break; }
        bool Ready() => Signals.ModelVersion != version && VroidState._modelReady && !VroidState._modelUpdating;
        yield return CommandUtil.WaitUntil(Ready, 30);
        if (!Ready()) { ctx.Error = "GARMENT_TIMEOUT; checkpoint: " + checkpoint; yield break; }
        BodyShape.Tick();
        string hash = null;
        yield return CommandUtil.StablePreview(value => hash = value);
        if (hash == null || BodyShape.Error != null || GarmentMesh.Read().ContainsKey(group) == restore)
        {
            ctx.Error = "GARMENT_VERIFY: " + (BodyShape.Error ?? "check preview and embedded edit") + "; checkpoint: " + checkpoint;
            yield break;
        }
        ctx.Result = new Dictionary<string, object> { ["revision"] = TextureEditor.Revision,
            ["vertices_changed"] = patch?.indices.Length, ["checkpoint_path"] = checkpoint, ["stable_preview_hash"] = hash, ["embedded"] = !restore, ["group"] = group };
    }
}
