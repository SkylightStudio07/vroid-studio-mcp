using System;
using System.Linq;
using UnityEngine;

namespace VroidStudioMcp;

// A horizontal convex envelope bridges the hollow between the legs. A ray cast
// there would pull the middle of a long T-shirt into the crotch.
internal sealed class TopFit
{
    const int Sides = 48;
    static readonly (float X, float Z)[] Directions = Enumerable.Range(0, Sides)
        .Select(i => MathF.Tau * i / Sides).Select(a => (MathF.Cos(a), MathF.Sin(a))).ToArray();
    readonly float bottom, step, waist, ribs, amount, length;
    readonly int rows;
    readonly float[,] support;
    float[,] smooth;

    internal TopFit(float hip, float waist, float ribs, float length, float amount)
    {
        this.waist = waist;
        this.ribs = ribs;
        this.length = length;
        this.amount = amount;
        bottom = hip - .60f * length;
        step = length / 40;
        rows = (int)MathF.Ceiling((ribs - bottom) / step) + 4;
        support = new float[rows, Sides];
    }

    internal void Include(Vector3[] points, int[] indices, Func<int, bool> protect)
    {
        var skip = Enumerable.Range(0, points.Length).Select(protect).ToArray();
        void Add(int row, float x, float z)
        {
            if (row < 0 || row >= rows) return;
            for (int j = 0; j < Sides; ++j)
            {
                var n = Directions[j];
                support[row, j] = MathF.Max(support[row, j], x * n.X + z * n.Z);
            }
        }
        // Sample the edges as well as the vertices. Sparse cloth rings can be
        // several rows apart. Each shared edge runs uphill in just one face.
        for (int i = 0; i < points.Length; ++i)
        {
            var p = points[i];
            if (!skip[i]) Add((int)MathF.Round((p.y - bottom) / step), p.x, p.z);
        }
        for (int i = 0; i < indices.Length; ++i)
        {
            int a = indices[i], b = indices[i % 3 == 2 ? i - 2 : i + 1];
            var p = points[a];
            var q = points[b];
            if (skip[a] || skip[b] || q.y <= p.y) continue;
            int first = Math.Max(0, (int)MathF.Ceiling((p.y - bottom) / step));
            for (int row = first; row < rows && bottom + row * step < q.y; ++row)
            {
                float t = (bottom + row * step - p.y) / (q.y - p.y);
                Add(row, p.x + t * (q.x - p.x), p.z + t * (q.z - p.z));
            }
        }
    }

    void Smooth()
    {
        smooth = new float[rows, Sides];
        for (int j = 0; j < Sides; ++j)
        {
            // Limit the slope at abrupt changes of layer or widely spaced rings.
            for (int i = 1; i < rows; ++i)
                support[i, j] = MathF.Max(support[i, j], support[i - 1, j] - step);
            for (int i = rows - 2; i >= 0; --i)
                support[i, j] = MathF.Max(support[i, j], support[i + 1, j] - step);
        }
        for (int i = 0; i < rows; ++i)
        for (int j = 0; j < Sides; ++j)
        for (int k = -2; k <= 2; ++k)
        {
            int r = Math.Clamp(i + k, 0, rows - 1);
            float width = support[r, (j + Sides - 1) % Sides] + 2 * support[r, j] + support[r, (j + 1) % Sides];
            smooth[i, j] += (3 - Math.Abs(k)) * width / 36;
        }
    }

    internal Vector3 Apply(Vector3 p, float originalY)
    {
        if (originalY >= ribs || p.y <= bottom) return p;
        if (smooth == null) Smooth();
        float row = (p.y - bottom) / step;
        int i = (int)row;
        if (i + 1 >= rows) return p;
        float Width(int j) => smooth[i, j] + (row - i) * (smooth[i + 1, j] - smooth[i, j]);
        float center = (Width(Sides / 4) - Width(3 * Sides / 4)) / 2;
        float x = p.x, z = p.z - center;
        float radius = MathF.Sqrt(x * x + z * z);
        // Interior fan centres on closed hems must remain inside the garment.
        if (radius < .10f * length) return p;
        x /= radius;
        z /= radius;
        float target = float.PositiveInfinity;
        for (int j = 0; j < Sides; ++j)
        {
            var n = Directions[j];
            float dot = x * n.X + z * n.Z;
            if (dot > 0) target = MathF.Min(target, (Width(j) + .025f * length - center * n.Z) / dot);
        }
        float t = Math.Clamp((ribs - originalY) / (ribs - waist + .11f * length), 0, 1);
        // Retain some of the original panel relief even at full fit. This also
        // keeps the radial derivative nonzero when transporting split normals.
        float shift = MathF.Max((target - radius) * amount * .94f, target - .009f * length - radius);
        shift *= t * t * (3 - 2 * t);
        return new Vector3(p.x + x * shift, p.y, p.z + z * shift);
    }
}
