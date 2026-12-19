using System;
using System.Collections;
using System.IO;

namespace VroidStudioMcp;

internal static class OutfitHandlers
{
    internal static IEnumerator Change(CommandDispatcher.Context ctx)
    {
        string session = CommandUtil.Arg(ctx, 0), token = CommandUtil.Arg(ctx, 2);
        if (!long.TryParse(CommandUtil.Arg(ctx, 1), out long revision)) throw new ArgumentException("expected_revision required");
        bool hair = ctx.Method.StartsWith("hair_mesh_", StringComparison.Ordinal);
        void Guard()
        {
            if (hair) HairMesh.Guard(session, revision, token);
            else Outfit.Guard(session, revision, token);
        }
        Guard();
        if (ctx.Method == "outfit_probe")
        {
            ctx.Result = Outfit.Probe();
            yield break;
        }
        if (ctx.Method is "outfit_preview" or "hair_mesh_preview")
        {
            var path = CommandUtil.Arg(ctx, 3);
            ctx.Result = hair ? HairMesh.Preview(path) : Outfit.Preview(path);
            yield break;
        }
        if (ctx.Method is "outfit_cancel" or "hair_mesh_cancel")
        {
            ctx.Result = hair ? HairMesh.Cancel() : Outfit.Cancel();
            yield break;
        }
        bool remove = ctx.Method is "outfit_remove" or "hair_mesh_remove";
        if (hair) HairMesh.CheckCommit(remove);
        else Outfit.CheckCommit(remove);
        var checkpoint = GarmentMesh.NewPath(".vroid");
        Directory.CreateDirectory(Path.GetDirectoryName(checkpoint));
        var save = new CommandDispatcher.Context { Args = new[] { checkpoint } };
        yield return SessionHandlers.Save(save);
        if (save.Error != null) { ctx.Error = save.Error; yield break; }
        int version = Signals.ModelVersion;
        try
        {
            Guard();
            if (hair) HairMesh.Store(remove);
            else Outfit.Store(remove);
        }
        catch (Exception e) { ctx.Error = e.Message + "; checkpoint: " + checkpoint; yield break; }
        bool Ready() => Signals.ModelVersion != version && VroidState._modelReady && !VroidState._modelUpdating;
        yield return CommandUtil.WaitUntil(Ready, 30);
        string prefix = hair ? "HAIR_MESH" : "OUTFIT";
        if (!Ready()) { ctx.Error = prefix + "_TIMEOUT; checkpoint: " + checkpoint; yield break; }
        var status = hair ? HairMesh.Status() : Outfit.Status();
        string hash = null;
        yield return CommandUtil.StablePreview(value => hash = value);
        if (hash == null || status["error"] != null || (string)status["saved"] != (remove ? null : token) ||
            (bool)status["active"] == remove || status["preview"] != null)
        {
            ctx.Error = prefix + "_VERIFY: " + status["error"] + "; checkpoint: " + checkpoint;
            yield break;
        }
        status["stable_preview_hash"] = hash;
        status["checkpoint_path"] = checkpoint;
        ctx.Result = status;
    }
}
