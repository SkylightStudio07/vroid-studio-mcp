using System;
using System.Text.RegularExpressions;

namespace Skylight.VroidRuntime
{
    internal static class VertexToonSlots
    {
        static readonly Regex Hair = new(@"^(?:FaceBridge_)?(?:0[1-6]|1[5-7])_|^(?:Fringe_Silk|Hairline_Details|Temple_Curls|Locks_Over_Cups|Wrapped_Crown|Wheat_Parting|Windfall_|Undercurl_|Breeze_)");
        static readonly Regex Fabric = new(@"^(?:FaceBridge_)?(?:21|22|24|26|27|28|29|30|34|35|46|47)_|^(?:Sleeve_|Rolled_Cuff_|Cropped_Jacket|Stand_Collar|Underbust_Wrap|Canvas_Pouches|Shoulder_Harness|Cross_Back|Workwear_Pocket_|Denim_Construction|Ripstop_|Boot_Rubber_)");

        internal static int Group(string material, string mesh)
        {
            if (material.Contains("_Face_00_SKIN") || material.Contains("_Body_00_SKIN")) return 0;
            if (material.Contains("_HAIR") || mesh == "BaseHair" || mesh.StartsWith("HairStrand-", StringComparison.Ordinal)) return 1;
            if (material.Contains("_CLOTH") || material.Contains("_Tops_") || material.Contains("_Bottoms_") || material.Contains("_Shoes_")) return 2;
            if (material.StartsWith("FaceBridge_", StringComparison.Ordinal) || mesh == "MCPFaceBridge.Details") {
                var name = material.Replace(' ', '_');
                if (Hair.IsMatch(name)) return 1;
                if (Fabric.IsMatch(name)) return 2;
            }
            return -1;
        }
    }
}
