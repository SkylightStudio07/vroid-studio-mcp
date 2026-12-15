using System;
using System.Collections.Generic;
using System.Linq;
using Il2CppInterop.Runtime.InteropTypes.Arrays;
using VRoidCore.Editing;
using VRoidCore.Editing.History.Command;
using VRoidCore.Common.SpecificTypes;
using Color = UnityEngine.Color;

namespace VroidStudioMcp;

internal static class ClothingColors
{
    internal const string Socks = "TransferableGroupType.N00.Level1.Socks";
    internal const string ShadeKey = "com.kokokoshka.clothing-shade.v1";

    internal static IEnumerable<string> Active(string group)
    {
        if (string.IsNullOrEmpty(group)) yield break;
        var entries = TextureEditor.Current().editingModel.GetActiveLeafTransferables();
        var items = new Il2CppReferenceArray<TransferableInfo>(entries.Count);
        entries.Values.CopyTo(items, 0);
        foreach (var item in items)
            if (item.GroupType == group && item.Type != "TransferableType.Common.AdditionalClothingSkinAlphaMask")
                yield return item.Id;
    }

    internal sealed record Slot(string Item, string Material, string Key)
    {
        internal bool Overlay => Material == null;
        internal Color? Read()
        {
            var collection = TextureEditor.Current().editingModel._transferables[Item].Collection;
            if (Overlay)
            {
                var blobs = collection.Blob.Blobs;
                if (!blobs.ContainsKey(ShadeKey)) return null;
                var rgb = blobs[ShadeKey];
                if (rgb.Length != 3) throw new InvalidOperationException("Invalid clothing shade");
                return new Color(rgb[0] / 255f, rgb[1] / 255f, rgb[2] / 255f);
            }
            var common = collection.Common;
            var mat = common.materials[Material];
            if (!mat.colorOverrideParameters.ContainsKey(Key)) return null;
            var id = mat.colorOverrideParameters[Key].overrideWithDisableFlag?.OverrideValueId;
            if (string.IsNullOrEmpty(id) || !common.colors.ContainsKey(id)) return null;
            return common.colors[id].Value;
        }

        internal string ReadHex() => ParamCodec.Hex(Read());

        internal void Set(Color color)
        {
            var ctx = TextureEditor.Current();
            var copy = ctx.editingModel._transferables[Item].CloneSpecificDeep();
            if (Overlay)
            {
                copy.Collection.Blob.Blobs[ShadeKey] = new Il2CppStructArray<byte>(
                    new[] { (byte)ParamCodec.Channel(color.r), (byte)ParamCodec.Channel(color.g), (byte)ParamCodec.Channel(color.b) });
            }
            else
            {
                var common = copy.Collection.Common;
                var id = common.materials[Material].colorOverrideParameters[Key].OverrideWithDisableFlag.OverrideValueId;
                var target = common.colors[id];
                color.a = target.Value.a;
                target.Value = color;
            }
            Signals.Arm();
            ctx.ExecuteSyncCommand(new ReplaceTransferableCommand(copy).Cast<ISyncCommand<Context.HistoryManagerContext, Model>>());
            ctx.FlushPendingHistory(false);
        }
    }

    internal static int Append(List<Parameters.ParamRef> list, string tab, string group)
    {
        int count = list.Count;
        void Add(Slot slot, string name, string part)
        {
            var color = slot.Read();
            if (color == null && !slot.Overlay) return;
            string id = $"{slot.Item}|{slot.Material}|{slot.Key}";
            list.Add(new Parameters.ParamRef { Index = list.Count, Kind = "color", Name = name, Label = name,
                Path = $"Outfit/{tab}/{part}/{name}", Id = id, ColorId = id, Group = part, Target = slot,
                Color = color, Value = ParamCodec.Hex(color) });
        }
        var model = TextureEditor.Current().editingModel;
        foreach (string item in Active(group).OrderBy(x => x, StringComparer.Ordinal))
        {
            var materials = model._transferables[item].Collection.Common.materials;
            var ids = new Il2CppStringArray(materials.Count);
            materials.Keys.CopyTo(ids, 0);
            foreach (string id in ids.OrderBy(x => x, StringComparer.Ordinal))
            {
                var name = materials[id].Asset?.ObjectName ?? id;
                Add(new Slot(item, id, "Color"), "Main Color", name);
                Add(new Slot(item, id, "ShadeColor"), "Shade Color", name);
            }
            if (group == Socks && materials.Count == 0 && ClothingShade.Layer(item) != null)
                Add(new Slot(item, null, "ShadeColor"), "Shade Color", "Overlay");
        }
        return list.Count - count;
    }
}
