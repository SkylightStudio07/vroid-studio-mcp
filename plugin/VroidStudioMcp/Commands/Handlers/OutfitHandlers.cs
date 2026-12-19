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
        Outfit.Guard(session, revision, token);
        if (ctx.Method == "outfit_probe")
        {
            ctx.Result = Outfit.Probe();
            yield break;
        }
        if (ctx.Method == "outfit_preview")
        {
            ctx.Result = Outfit.Preview(CommandUtil.Arg(ctx, 3));
            yield break;
        }
        if (ctx.Method == "outfit_cancel")
        {
            ctx.Result = Outfit.Cancel();
            yield break;
        }
        bool remove = ctx.Method == "outfit_remove";
        Outfit.CheckCommit(remove);
        var checkpoint = GarmentMesh.NewPath(".vroid");
        Directory.CreateDirectory(Path.GetDirectoryName(checkpoint));
        var save = new CommandDispatcher.Context { Args = new[] { checkpoint } };
        yield return SessionHandlers.Save(save);
        if (save.Error != null) { ctx.Error = save.Error; yield break; }
        int version = Signals.ModelVersion;
        try
        {
            Outfit.Guard(session, revision, token);
            Outfit.Store(remove);
        }
        catch (Exception e) { ctx.Error = e.Message + "; checkpoint: " + checkpoint; yield break; }
        bool Ready() => Signals.ModelVersion != version && VroidState._modelReady && !VroidState._modelUpdating;
        yield return CommandUtil.WaitUntil(Ready, 30);
        if (!Ready()) { ctx.Error = "OUTFIT_TIMEOUT; checkpoint: " + checkpoint; yield break; }
        var status = Outfit.Status();
        string hash = null;
        yield return CommandUtil.StablePreview(value => hash = value);
        if (hash == null || status["error"] != null || (string)status["saved"] != (remove ? null : token) ||
            (bool)status["active"] == remove || status["preview"] != null)
        {
            ctx.Error = "OUTFIT_VERIFY: " + status["error"] + "; checkpoint: " + checkpoint;
            yield break;
        }
        status["stable_preview_hash"] = hash;
        status["checkpoint_path"] = checkpoint;
        ctx.Result = status;
    }
}
