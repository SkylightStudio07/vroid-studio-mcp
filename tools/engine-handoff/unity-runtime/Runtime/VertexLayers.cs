using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;

namespace Skylight.VroidRuntime
{
    public static class VertexLayers
    {
        public static EquipmentRig.Layer[] Discover(GameObject avatar)
        {
            var names = avatar.GetComponentsInChildren<SkinnedMeshRenderer>(true)
                .SelectMany(r => r.sharedMaterials).Where(m => m).Select(m => m.name)
                .Where(n => n.StartsWith("FaceBridge_", StringComparison.Ordinal)).Distinct().ToArray();
            var result = new List<EquipmentRig.Layer>();
            void Add(string id, params string[] prefixes)
            {
                var parts = names.Where(n => prefixes.Any(p => n.StartsWith("FaceBridge_" + p,
                    StringComparison.Ordinal))).ToArray();
                if (parts.Length > 0) result.Add(new EquipmentRig.Layer { id = id, parts = parts });
            }
            Add("Wrench", "50_Wrench_", "51_Wrench_", "52_Wrench_", "53_Wrench_");
            Add("Mask", "10_Mask_", "11_Mask_", "12_Mask_", "13_Mask_", "14_Mask_");
            Add("Baton", "60_Nightstick", "61_Pearl_Dots");
            Add("Rifle", "60_Midnight_Silhouette", "61_Graphite_Trims", "62_Angled_Inlay");
            Add("Tour", "70_Tour_");
            Add("Drape", "71_Drape_");
            Add("Tools", "Tools_L");
            Add("Badge", "Pass_Holder", "Staff_Pass", "Service_Clip", "36_Maintenance_Tag", "37_Badge_Clip");
            Add("Belt", "40_Field_Belt", "41_Belt_Pouches", "42_Silver_Loops", "Utility_Belt", "Pouch_Rig");
            Add("Vest", "30_Waistcoat", "31_Breastplate", "32_Rear_Panel", "33_Cummerbund",
                "34_Shoulder_Straps", "36_Northstar_Emblem", "37_Front_Utility", "38_Shoulder_Unit");
            Add("Outerwear", "21_Sleeve_", "22_Rolled_Cuff_", "23_Shoulder_Zip_", "24_Cropped_Jacket",
                "24_Lantern_", "25_Cuff_", "26_Utility_Sleeve_", "30_Bolero", "30_Mantle", "31_Hem_and_Seams",
                "32_Edge_Binding", "33_Sunrise_Facing", "34_Pearl_Revers", "35_Press_Studs",
                "45_Godet_", "46_Storm_Lining_", "47_Storm_Fasteners_");
            return result.ToArray();
        }
    }
}
