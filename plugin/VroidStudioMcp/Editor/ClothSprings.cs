using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Numerics;
using System.Text.Json.Nodes;

namespace VroidStudioMcp;

internal sealed class ClothSprings : SpringRig
{
    const int Columns = 12;

    ClothSprings(SpringFile file, int index) : base(file, "MCPOutfit_" + index) { }

    internal static object Apply(SpringFile file, string mode, Outfit.Part[] parts)
    {
        int panels = 0, chains = 0, spheres = 0;
        if (mode != "off" && parts != null)
        {
            try
            {
                List<int> groups = null;
                for (int i = 0; i < parts.Length; i++)
                {
                    if (string.IsNullOrEmpty(parts[i].hem)) continue;
                    var panel = new ClothSprings(file, i);
                    groups ??= panel.Colliders(out spheres);
                    chains += panel.Rig(i, parts[i].hem == "skirt", mode, groups);
                    panels++;
                }
            }
            catch (Exception e) { throw new InvalidDataException("VRM_EXPORT_CLOTH: " + e.Message, e); }
        }
        return new Dictionary<string, object>
        {
            ["mode"] = mode,
            ["panels"] = panels,
            ["chains"] = chains,
            ["weighted_bones"] = chains * Segments,
            ["added_colliders"] = spheres
        };
    }

    List<int> Colliders(out int count)
    {
        var ids = new List<int>();
        var physics = Physics();
        float width = Vector3.Distance(Origin(Slot("L_UpperLeg")), Origin(Slot("R_UpperLeg")));
        float scale = Math.Clamp(width / .154f, .65f, 1.5f);
        int total = 0;
        void Spheres(int slot, float radius, params Vector3[] offsets)
        {
            AddSpheres(physics, ids, "MCPCloth_", slot, radius * scale, offsets);
            total += offsets.Length;
        }
        Spheres(Slot("C_Hips"), .082f, new Vector3(-width * .36f, -.042f * scale, 0),
            new Vector3(width * .36f, -.042f * scale, 0));
        foreach (string side in new[] { "L_", "R_" })
        {
            int thigh = Slot(side + "UpperLeg"), calf = Slot(side + "LowerLeg");
            var upper = Origin(calf) - Origin(thigh);
            var lower = Origin(Slot(side + "Foot")) - Origin(calf);
            Spheres(thigh, .075f, upper * .08f, upper * .32f, upper * .56f);
            Spheres(thigh, .057f, upper * .76f, upper * .96f);
            Spheres(calf, .05f, lower * .12f, lower * .29f, lower * .46f, lower * .63f, lower * .80f);
        }
        count = total;
        return ids;
    }

    int Rig(int part, bool closed, string mode, List<int> groups)
    {
        var vertices = indices.Distinct().ToArray();
        if (vertices.Any(v => uv[v].X < 0 || uv[v].X > 1 || uv[v].Y < 0 || uv[v].Y > 1))
            throw new InvalidDataException("Expected a unit UV grid");
        var rows = vertices.GroupBy(v => MathF.Round(uv[v].Y, 5)).OrderBy(g => g.Key).ToArray();
        if (rows.Length < 9 || rows[0].Key != 0 || rows[^1].Key != 1)
            throw new InvalidDataException("Keep the generated waistband-to-hem UVs");
        var grid = rows.Select(g => g.OrderBy(v => uv[v].X).ToArray()).ToArray();
        int steps = grid[0].Length - 1;
        if (steps < Columns || steps % Columns != 0 ||
            grid.Any(row => row.Length != steps + 1 ||
                row.Where((v, k) => MathF.Abs(uv[v].X * steps - k) > .001f).Any() ||
                (closed && Vector3.Distance(positions[row[0]], positions[row[^1]]) > .001f)))
            throw new InvalidDataException("Keep the generated panel topology and UV seam");
        int hips = Slot("C_Hips");
        var physics = Physics();
        int count = closed ? Columns : Columns + 1;
        int first = joints.Count;
        var (stiffness, drag) = mode switch { "soft" => (1.1f, .38f), "firm" => (3.6f, .59f), _ => (2.1f, .48f) };
        // A longer coat must not freeze the cloth down to the thigh when the leg rises.
        float length = grid[0].Zip(grid[^1], (a, b) => positions[a].Y - positions[b].Y).Average();
        if (length < .12f) throw new InvalidDataException("Expected a hanging panel");
        float anchor = Math.Clamp(.018f / length, .015f, .10f);
        for (int i = 0; i < count; i++)
        {
            int column = i * steps / Columns;
            var path = new Vector3[Segments + 1];
            for (int k = 0; k <= Segments; k++)
            {
                float t = anchor + (1 - anchor) * k / Segments;
                int j = Array.FindIndex(rows, r => r.Key >= t);
                float f = (t - rows[j - 1].Key) / (rows[j].Key - rows[j - 1].Key);
                path[k] = Vector3.Lerp(positions[grid[j - 1][column]], positions[grid[j][column]], f);
            }
            string name = $"MCPCloth_{part}_{i:D2}";
            AddSpring(physics, name, Chain(name, hips, path), groups, stiffness, drag, .016f, .09f);
        }

        // Bilinear weights blend adjacent chains across the fabric and adjacent bones down it.
        foreach (int v in vertices)
        {
            float t = (uv[v].Y - anchor) * Segments / (1 - anchor);
            if (t <= 0)
            {
                weights[v] = Vector4.UnitX;
                slots[v] = new Slots((ushort)hips, 0, 0, 0);
                continue;
            }
            float u = uv[v].X * Columns;
            int left = Math.Min((int)u, Columns - 1), right = (left + 1) % count;
            float mix = u - left;
            float depth = t < .5f ? 2 * t : t + .5f;
            int n = Math.Min((int)depth, Segments - 1);
            float f = Math.Min(depth - n, 1);
            int a = first + left * Segments + n, b = first + right * Segments + n;
            var influences = new[] { (n == 0 ? hips : a - 1, (1-f)*(1-mix)), (a, f*(1-mix)),
                (n == 0 ? hips : b - 1, (1-f)*mix), (b, f*mix) };
            if (n == 0) { influences[0] = (hips, 1 - f); influences[2] = (0, 0); }
            Array.Sort(influences, (x, y) => y.Item2.CompareTo(x.Item2));
            ushort Joint(int k) => (ushort)(influences[k].Item2 == 0 ? 0 : influences[k].Item1);
            slots[v] = new Slots(Joint(0), Joint(1), Joint(2), Joint(3));
            weights[v] = new Vector4(influences[0].Item2, influences[1].Item2, influences[2].Item2, influences[3].Item2);
        }
        material["doubleSided"] = true;
        var extras = material["extras"] ??= new JsonObject();
        extras["MCPCloth"] = part;
        return count;
    }
}
