using System;
using System.Collections.Generic;
using System.Linq;
using VRoidCore.Common.SpecificTypes;
using VRoidCore.Editing;
using VRoidCore.Editing.Query;
using VRoidCore.Editing.History.Command;
using VRoidCore.Editing.History.Command.AdvancedEdit;
using Advanced = VRoidCore.Editing.Query.AdvancedEdit;

namespace VroidStudioMcp;

internal static class HairTextures
{
    internal record Slot(string Key, string ImageId, bool Editable);

    internal static IEnumerable<Slot> Slots(string id)
    {
        var model = TextureEditor.Current().editingModel;
        var common = model.BaseCollection.Common;
        var material = new GetGlobalParametersQuery().Execute(model).HairMaterials[id];
        var maps = common.materials[material.BodyMaterialId].textureOverrideParameters;
        foreach (var key in new[] { "MainTexture", "ShadeTexture", "EmissionMapTexture", "NormalMapTexture", "OutlineWidthTexture" })
        {
            if (!maps.ContainsKey(key)) continue;
            string texture = maps[key]?.specificOverrideId;
            if (string.IsNullOrEmpty(texture) || !common.textures.ContainsKey(texture)) continue;
            string image = common.textures[texture].ImageIdOverride;
            if (!string.IsNullOrEmpty(image) && common.images.ContainsKey(image))
                yield return new Slot(key,image,common.images[image].Type == ImageType.EditableImage);
        }
    }

    internal static object Describe(string id) => Slots(id).Select(s => new Dictionary<string,object> {
        ["key"] = s.Key, ["image_id"] = s.ImageId, ["editable"] = s.Editable }).ToArray();

    internal static void AddOutline(SpecificCollection collection, Material body)
    {
        var common = collection.Common;
        var maps = body.textureOverrideParameters;
        var source = maps["EmissionMapTexture"].SpecificOverrideId;
        var copy = common.DuplicateTextureDeep(common,collection.Blob,collection.Blob,source);
        if (copy.ImageIdOverride == common.textures[source].ImageIdOverride ||
            common.images[copy.ImageIdOverride].Type != ImageType.EditableImage)
            throw new InvalidOperationException("Expected an independent editable width map");
        copy.Modifiers?.Clear();
        var slot = new TextureParameterOverride();
        slot.SetSpecificOverrideId(copy.Id);
        maps["OutlineWidthTexture"] = slot;
    }

    internal static long Prepare(string id)
    {
        var context = TextureEditor.Current();
        var command = new BeginHairMaterialAdvancedEditCommand(HairAppearance.Material(id),"Layer 1",false);
        Signals.Arm();
        context.ExecuteSyncCommand(command.Cast<ISyncCommand<Context.HistoryManagerContext,Model>>());
        context.FlushPendingHistory(false);
        return context._revision;
    }

    internal static IEnumerable<(EditableImagePath Path,string[] Keys)> Editable(string id)
    {
        var model = TextureEditor.Current().editingModel;
        var paths = new Dictionary<string,EditableImagePath>();
        void Visit(Advanced.ISection section)
        {
            var texture = section.TryCast<Advanced.Texture>();
            if (texture?.editableImagePath != null)
                paths[texture.editableImagePath.ImageId] = texture.editableImagePath;
            var category = section.TryCast<Advanced.TopCategory>();
            if (category != null) foreach (var child in category.childSections) Visit(child);
        }
        var slots = Slots(id).Where(s => s.Editable).ToArray();
        if (slots.Length == 0) yield break;
        var query = new Advanced.GetHairMaterialQuery(HairAppearance.Material(id)).Execute(model);
        foreach (var section in query.sections) Visit(section);
        foreach (var group in slots.GroupBy(s => s.ImageId))
        {
            if (!paths.TryGetValue(group.Key,out var path) && group.Any(s => s.Key == "OutlineWidthTexture") && paths.Count > 0)
                path = new EditableImagePath(paths.Values.First().TransferableId,group.Key);
            if (path != null && model.GetIsPathValid(path))
                yield return (path,group.Select(s => s.Key).ToArray());
        }
    }
}
