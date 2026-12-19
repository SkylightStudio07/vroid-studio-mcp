using System;
using System.IO;
using System.Collections.Generic;
using System.Linq;
using System.Numerics;
using System.Runtime.InteropServices;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace VroidStudioMcp;

// Only the app's dense, single-buffer GLB layout. Keep all stock buffer offsets intact.
internal sealed class SpringFile
{
    internal readonly JsonNode Root;
    readonly byte[] bytes;
    readonly int start, size;
    const int Magic = 0x46546C67, Json = 0x4E4F534A, Bin = 0x004E4942;

    internal SpringFile(string path)
    {
        bytes = File.ReadAllBytes(path);
        int Read(int offset) => BitConverter.ToInt32(bytes, offset);
        start = checked(28 + Read(12));
        if (Read(0) != Magic || Read(4) != 2 || Read(8) != bytes.Length || Read(16) != Json ||
            Read(start - 4) != Bin || Read(start - 8) != bytes.Length - start)
            throw new InvalidDataException("Unexpected VRM chunk layout");
        Root = JsonNode.Parse(bytes.AsSpan(20, start - 28));
        size = Read(start - 8);
        int length = (int)Root["buffers"][0]["byteLength"];
        if (Root["buffers"].AsArray().Count != 1 || length > size || size - length > 3 || size % 4 != 0)
            throw new InvalidDataException("Unexpected VRM buffer");
    }

    internal Memory<T> ReadArray<T>(JsonNode index, string type, int component) where T : unmanaged
    {
        var a = Root["accessors"][(int)index];
        var view = Root["bufferViews"][(int)a["bufferView"]];
        int stride = Marshal.SizeOf<T>(), count = (int)a["count"];
        int offset = (int?)a["byteOffset"] ?? 0, origin = (int?)view["byteOffset"] ?? 0;
        int end = checked(offset + count * stride);
        if ((int)view["buffer"] != 0 || (string)a["type"] != type || (int)a["componentType"] != component ||
            a["sparse"] != null || ((int?)view["byteStride"] ?? stride) != stride ||
            offset < 0 || origin < 0 || end > (int)view["byteLength"] || checked(origin + end) > size)
            throw new InvalidDataException("Unsupported spring mesh accessor " + index);
        return new Memory<T>(bytes.AsMemory(start + origin + offset, end - offset));
    }

    internal readonly struct Memory<T> where T : unmanaged
    {
        readonly System.Memory<byte> data;
        internal Memory(System.Memory<byte> data) => this.data = data;
        internal Span<T> Span => MemoryMarshal.Cast<byte, T>(data.Span);
        internal T this[int i] { get => Span[i]; set => Span[i] = value; }
    }

    internal int[] Indices(JsonNode index)
    {
        if ((int)Root["accessors"][(int)index]["componentType"] == 5123)
            return Array.ConvertAll(ReadArray<ushort>(index, "SCALAR", 5123).Span.ToArray(), x => (int)x);
        return ReadArray<int>(index, "SCALAR", 5125).Span.ToArray();
    }

    JsonNode skin;
    List<Matrix4x4> palette;
    int originalCount;

    internal List<Matrix4x4> Palette(JsonNode selected)
    {
        if (palette != null && skin != selected) throw new InvalidDataException("Expected one body skin");
        if (palette == null)
        {
            skin = selected;
            palette = ReadArray<Matrix4x4>(skin["inverseBindMatrices"], "MAT4", 5126).Span.ToArray().ToList();
            originalCount = palette.Count;
        }
        return palette;
    }

    internal void Write(string path)
    {
        if (palette == null || palette.Count == originalCount) return;
        var matrices = palette.ToArray();
        var extra = MemoryMarshal.AsBytes(matrices.AsSpan());
        var views = Root["bufferViews"].AsArray();
        var accessors = Root["accessors"].AsArray();
        views.Add(JsonSerializer.SerializeToNode(new { buffer = 0, byteOffset = size, byteLength = extra.Length }));
        skin["inverseBindMatrices"] = accessors.Count;
        accessors.Add(JsonSerializer.SerializeToNode(new
        {
            bufferView = views.Count - 1,
            componentType = 5126,
            type = "MAT4",
            count = matrices.Length
        }));
        int binLength = checked(size + extra.Length);
        Root["buffers"][0]["byteLength"] = binLength;
        var json = JsonSerializer.SerializeToUtf8Bytes(Root);
        int padded = (json.Length + 3) & ~3;
        string temp = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
        try
        {
            using (var writer = new BinaryWriter(new FileStream(temp, FileMode.CreateNew, FileAccess.Write)))
            {
                writer.Write(Magic);
                writer.Write(2);
                writer.Write(checked(28 + padded + binLength));
                writer.Write(padded);
                writer.Write(Json);
                writer.Write(json);
                for (int i = json.Length; i < padded; i++) writer.Write((byte)32);
                writer.Write(binLength);
                writer.Write(Bin);
                writer.Write(bytes, start, size);
                writer.Write(extra);
            }
            File.Move(temp, path, true);
        }
        finally { if (File.Exists(temp)) File.Delete(temp); }
    }
}
