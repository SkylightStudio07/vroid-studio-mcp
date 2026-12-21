using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using UnityEngine;
using VRoidCore.Editing.Query;

namespace VroidStudioMcp;

internal static class TextureProject
{
    sealed class Mapping
    {
        public double[][] source { get; set; }
        public double[][] target { get; set; }
        public double[][] second_target { get; set; }
        public string mode { get; set; } = "color";
        public string alpha { get; set; } = "preserve";
        public double opacity { get; set; } = 1;
        public double low { get; set; } = 60;
        public double high { get; set; } = 180;
        public double feather { get; set; }
        public double rim { get; set; } = .11;
        public double pupil { get; set; } = .25;
        public double aspect { get; set; } = 1.65;
        public double glint { get; set; } = .08;
    }

    readonly record struct Point(double x, double y);
    static double Side(Point a, Point b, Point c) =>
        (b.x-a.x)*(c.y-a.y) - (b.y-a.y)*(c.x-a.x);
    static double Distance(Point a, Point b, Point p) =>
        Math.Abs(Side(a,b,p)) / Math.Sqrt((b.x-a.x)*(b.x-a.x)+(b.y-a.y)*(b.y-a.y));

    static void Check(bool ok, string message)
    {
        if (!ok) throw new ArgumentException("INVALID_PROJECTION: " + message);
    }

    static Point[] Strip(double[][] rows, int width, int height)
    {
        Check(rows is { Length: >= 2 and <= 16 }, "use 2 to 16 cross sections");
        var strip = new Point[rows.Length * 2];
        for (int i = 0; i < rows.Length; i++)
        {
            var r = rows[i];
            Check(r is { Length: 4 } && r.All(double.IsFinite), "expected [x0,y0,x1,y1]");
            for (int j = 0; j < 2; j++)
            {
                var p = new Point(r[2*j], r[2*j+1]);
                Check(p.x >= 0 && p.x <= width && p.y >= 0 && p.y <= height, "outside PNG");
                strip[2*i+j] = p;
            }
        }
        int sign = Math.Sign(Side(strip[0], strip[2], strip[3]));
        for (int i = 0; i < strip.Length - 2; i += 2)
        {
            var q = new[] { strip[i], strip[i+2], strip[i+3], strip[i+1] };
            for (int k = 0; k < 4; k++)
                Check(sign*Side(q[k], q[(k+1)%4], q[(k+2)%4]) > .001, "folded or degenerate strip");
        }
        // Reject strips that turn back across an earlier section despite locally convex cells.
        var border = strip.Where((_,i) => i%2 == 0).Concat(strip.Where((_,i) => i%2 == 1).Reverse()).ToArray();
        for (int i = 0; i < border.Length; i++)
        for (int j = i+2; j < border.Length; j++)
        {
            if (i == 0 && j == border.Length-1) continue;
            var a = border[i]; var b = border[i+1];
            var c = border[j]; var d = border[(j+1)%border.Length];
            if (Math.Max(a.x,b.x) < Math.Min(c.x,d.x) || Math.Max(c.x,d.x) < Math.Min(a.x,b.x)
                || Math.Max(a.y,b.y) < Math.Min(c.y,d.y) || Math.Max(c.y,d.y) < Math.Min(a.y,b.y)) continue;
            Check(Side(a,b,c)*Side(a,b,d) > 0 || Side(c,d,a)*Side(c,d,b) > 0, "self-intersecting strip");
        }
        return strip;
    }

    static byte Byte(double v) => (byte)Math.Clamp(Math.Round(v), 0, 255);

    // Sample in premultiplied RGBA to exclude hidden matte colors at transparent edges.
    static (double r, double g, double b, double a) Sample(Color32[] source, int w, int h, double x, double y)
    {
        x = Math.Clamp(x-.5, 0, w-1);
        y = Math.Clamp(y-.5, 0, h-1);
        int u = (int)x, v = (int)y;
        double fx = x-u, fy = y-v;
        double a = 0, r = 0, g = 0, b = 0;
        for (int j = 0; j < 2; j++)
        for (int i = 0; i < 2; i++)
        {
            var c = source[(h-1-Math.Min(v+j,h-1))*w + Math.Min(u+i,w-1)];
            double weight = (i == 0 ? 1-fx : fx)*(j == 0 ? 1-fy : fy)*c.a/255;
            a += weight;
            r += weight*c.r;
            g += weight*c.g;
            b += weight*c.b;
        }
        if (a > 0) { r /= a; g /= a; b /= a; }
        return (r,g,b,a);
    }

    static void Blend((double r, double g, double b, double a) sample, byte[] pixels,
        int index, Mapping map, double edge)
    {
        var (r,g,b,a) = sample;
        double luminance = .2126*r + .7152*g + .0722*b;
        double t = Math.Clamp((luminance-map.low)/(map.high-map.low), 0, 1);
        t = t*t*(3-2*t);
        a *= map.mode == "ink" ? 1-t : map.mode == "light" ? t : 1;
        double amount = map.opacity*(map.feather > 0 ? Math.Min(1, edge/map.feather) : 1);
        double old = pixels[index+3]/255.0, mix = a*amount;
        if (map.alpha == "preserve")
        {
            if (old == 0) return;
        }
        else
        {
            double next = mix + old*(1-(map.alpha == "replace" ? amount : mix));
            pixels[index+3] = Byte(next*255);
            if (next == 0) return;
            mix /= next;
        }
        pixels[index] = Byte(pixels[index]*(1-mix)+r*mix);
        pixels[index+1] = Byte(pixels[index+1]*(1-mix)+g*mix);
        pixels[index+2] = Byte(pixels[index+2]*(1-mix)+b*mix);
    }

    // Reconstruct a complete iris from a small, partly occluded color sample.
    sealed class Iris
    {
        readonly record struct Ink(double r, double g, double b)
        {
            public double Brightness => .2126*r + .7152*g + .0722*b;
            public Ink Mix(Ink other, double t) =>
                new(r+(other.r-r)*t, g+(other.g-g)*t, b+(other.b-b)*t);
            public string Hex => $"#{Byte(r):X2}{Byte(g):X2}{Byte(b):X2}";
        }
        readonly Ink dark, shade, color, light;
        readonly Mapping map;
        public string[] Palette => new[] { dark.Hex, shade.Hex, color.Hex, light.Hex };

        public Iris(Color32[] source, int w, int h, Point[] src, Mapping settings)
        {
            map = settings;
            var samples = new List<Ink>();
            for (int i = 0; i < 64; i++)
            for (int j = 0; j < 64; j++)
            {
                double u = (i+.5)/64*(src.Length/2-1), v = (j+.5)/64;
                int k = 2*(int)u;
                u -= (int)u;
                int mid = u > v ? 2 : 1;
                double a = 1-Math.Max(u,v), b = Math.Abs(u-v), c = Math.Min(u,v);
                var p = Sample(source,w,h, a*src[k].x+b*src[k+mid].x+c*src[k+3].x,
                    a*src[k].y+b*src[k+mid].y+c*src[k+3].y);
                if (p.a > .5) samples.Add(new Ink(p.r,p.g,p.b));
            }
            Check(samples.Count >= 32, "select a visible iris");
            samples.Sort((a,b) => a.Brightness.CompareTo(b.Brightness));
            Ink Band(double lo, double hi)
            {
                var band = samples.GetRange((int)(lo*samples.Count), Math.Max(1,(int)((hi-lo)*samples.Count)));
                return new Ink(band.Average(s=>s.r),band.Average(s=>s.g),band.Average(s=>s.b));
            }
            dark = Band(.01,.08);
            shade = Band(.16,.29);
            color = Band(.54,.77);
            light = Band(.88,.96);
        }

        static double Ramp(double a, double b, double t)
        {
            double v = Math.Clamp((t-a)/(b-a),0,1);
            return v*v*(3-2*v);
        }

        static double Radius(double x, double y) => Math.Sqrt(x*x+y*y);

        public (double, double, double, double) Draw(double u, double v)
        {
            double x = u*2-1, y = v*2-1, r = Radius(x,y);
            double d = Radius(x,(y+.075)/map.aspect);
            var paint = dark.Mix(shade, Ramp(-.95,-.26,y))
                .Mix(color, Ramp(-.42,.08,y+.14*x*x))
                .Mix(light, Ramp(.05,.74,y));
            double arc = Radius(x*1.05,y-.03);
            double glow = Ramp(.28,.57,arc)*(1-Ramp(.59,.72,arc))*Ramp(.05,.43,y);
            var white = new Ink(255,255,255);
            paint = paint.Mix(white,.38*glow);
            if (map.rim > 0) paint = paint.Mix(dark,Ramp(1-map.rim-.012,1-map.rim+.012,r));
            var pupil = dark.Mix(shade,.48*Ramp(-.15,.35,y)*(1-Ramp(.4,1,d/map.pupil)));
            paint = paint.Mix(pupil,1-Ramp(map.pupil-.009,map.pupil+.009,d));
            if (map.glint > 0)
            {
                double main = Radius(x+.17,y+.32);
                double small = Radius(x-.46,y-.38);
                paint = paint.Mix(white,1-Ramp(map.glint-.008,map.glint+.008,main))
                    .Mix(white,.88*(1-Ramp(map.glint*.38-.006,map.glint*.38+.006,small)));
            }
            return (paint.r,paint.g,paint.b,1);
        }
    }

    internal static object Preview(string id, string layer, string input, string output, string recipe)
    {
        Check(recipe is { Length: > 0 and <= 8192 }, "expected JSON mapping");
        Mapping map;
        try { map = JsonSerializer.Deserialize<Mapping>(recipe); }
        catch (JsonException) { throw new ArgumentException("INVALID_PROJECTION: invalid JSON mapping"); }
        Check(map != null && map.mode is "color" or "ink" or "light" or "iris" &&
            map.alpha is "preserve" or "over" or "replace", "unsupported mode or alpha");
        Check(map.low >= 0 && map.high <= 255 && map.high > map.low &&
            map.opacity is >= 0 and <= 1 && map.feather is >= 0 and <= 512, "invalid settings");
        string path = TextureEditor.AllowedPath(output);
        if (File.Exists(path)) throw new IOException("OUTPUT_EXISTS: choose a new PNG");
        var content = new GetRasterLayerContentQuery(TextureEditor.Layer(id, layer)).Execute(TextureEditor.Current().editingModel);
        int w = content.size.x, h = content.size.y;
        Check(w > 0 && h > 0 && (long)w*h <= TextureEditor.MaxPixels, "invalid layer dimensions");
        var first = Strip(map.target, w, h);
        var targets = new List<Point[]> { first };
        if (map.second_target != null)
        {
            var second = Strip(map.second_target, w, h);
            Check(map.mode == "iris" && second.Length == first.Length &&
                first.Max(p => p.x) <= second.Min(p => p.x), "use separate left and right iris rectangles");
            targets.Add(second);
        }
        byte[] png = TextureEditor.Input(input);
        var texture = TextureEditor.Decode(png);
        int sw = texture.width, sh = texture.height;
        Color32[] source;
        try { source = texture.GetPixels32().ToArray(); }
        finally { UnityEngine.Object.Destroy(texture); }
        var src = Strip(map.source, sw, sh);
        Check(src.Length == first.Length, "point count mismatch");
        Iris iris = null;
        if (map.mode == "iris")
        {
            Check(map.alpha == "preserve" && map.rim is >= 0 and <= .3 && map.pupil is >= .05 and <= .5
                && map.aspect is >= .5 and <= 2.5 && map.glint is >= 0 and <= .2,
                "iris requires preserved alpha and valid rim, pupil, aspect and glint");
            iris = new Iris(source, sw, sh, src, map);
        }
        byte[] pixels = content.rgbaBytes;
        var visited = new bool[w*h];
        int changed = 0, alpha = 0, xmin = w, ymin = h, xmax = -1, ymax = -1;
        long budget = 8_388_608;
        foreach (var dst in targets)
        for (int k = 0; k < dst.Length-2; k += 2)
        {
            var q = dst[k..(k+4)];
            int left = (int)q.Min(p => p.x), right = (int)Math.Ceiling(q.Max(p => p.x));
            int top = (int)q.Min(p => p.y), bottom = (int)Math.Ceiling(q.Max(p => p.y));
            budget -= (long)(right-left)*(bottom-top);
            Check(budget >= 0, "reduce target area to at most 8 Mi pixels across sections");
            for (int y = top; y < bottom; y++)
            for (int x = left; x < right; x++)
            {
                int index = (h-1-y)*w+x;
                if (visited[index]) continue;
                var p = new Point(x+.5, y+.5);
                int mid = Side(q[0], q[3], p)*Side(q[0], q[3], q[2]) >= 0 ? 2 : 1;
                double area = Side(q[0], q[mid], q[3]);
                double a = Side(q[mid], q[3], p)/area;
                double b = Side(q[3], q[0], p)/area;
                double c = 1-a-b;
                if (a < -1e-9 || b < -1e-9 || c < -1e-9) continue;
                visited[index] = true;
                double edge = Math.Min(Distance(q[0],q[2],p), Distance(q[1],q[3],p));
                if (k == 0) edge = Math.Min(edge, Distance(q[0],q[1],p));
                if (k+4 == dst.Length) edge = Math.Min(edge, Distance(q[2],q[3],p));
                int offset = index*4;
                uint old = BitConverter.ToUInt32(pixels, offset);
                byte oldAlpha = pixels[offset+3];
                var sample = iris == null
                    ? Sample(source, sw, sh, a*src[k].x+b*src[k+mid].x+c*src[k+3].x,
                        a*src[k].y+b*src[k+mid].y+c*src[k+3].y)
                    : iris.Draw((k/2+c+(mid == 2 ? b : 0))/(src.Length/2-1), c+(mid == 1 ? b : 0));
                Blend(sample, pixels, offset, map, edge);
                if (BitConverter.ToUInt32(pixels, offset) == old) continue;
                changed++;
                if (pixels[offset+3] != oldAlpha) alpha++;
                xmin = Math.Min(xmin,x); ymin = Math.Min(ymin,y);
                xmax = Math.Max(xmax,x); ymax = Math.Max(ymax,y);
            }
        }
        var candidate = new Texture2D(w,h,TextureFormat.RGBA32,false);
        byte[] encoded;
        try
        {
            candidate.LoadRawTextureData(pixels);
            candidate.Apply();
            encoded = ImageConversion.EncodeToPNG(candidate);
        }
        finally { UnityEngine.Object.Destroy(candidate); }
        Check(encoded.Length <= TextureEditor.MaxBytes, "output exceeds PNG byte limit");
        Directory.CreateDirectory(Path.GetDirectoryName(path));
        using (var file = new FileStream(path,FileMode.CreateNew,FileAccess.Write)) file.Write(encoded);
        return new Dictionary<string,object> {
            ["texture_path"] = path, ["revision"] = TextureEditor.Revision, ["width"] = w, ["height"] = h,
            ["source_sha256"] = TextureEditor.Hash(png), ["pixel_sha256"] = TextureEditor.Hash(pixels),
            ["changed_pixels"] = changed, ["alpha_changes"] = alpha, ["palette"] = iris?.Palette,
            ["bounds"] = changed == 0 ? null : new[] { xmin,ymin,xmax+1,ymax+1 }
        };
    }
}
