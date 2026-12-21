using System;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;
using UnityEngine.Rendering;

namespace Skylight.VroidRuntime
{
    [DisallowMultipleComponent, RequireComponent(typeof(Animator))]
    public sealed class EquipmentRig : MonoBehaviour
    {
        public enum Socket { Original, LeftHand, RightHand, Hips, Chest, Head }

        [Serializable]
        public sealed class Layer
        {
            public string id;
            public string[] parts = Array.Empty<string>();
            [Tooltip("Additional material names to hide whenever this layer is visible.")]
            public string[] covers = Array.Empty<string>();
            public bool visible = true;
            public Socket socket;
            public Vector3 offset, euler;
        }

        public Layer[] layers = Array.Empty<Layer>();
        readonly List<Surface> surfaces = new();
        readonly Dictionary<string, Slot> slots = new(StringComparer.Ordinal);

        sealed class Slot
        {
            public Surface surface;
            public int index;
            public int[] vertices;
            public bool assigned;
            public bool hidden;
        }

        sealed class Surface
        {
            public SkinnedMeshRenderer renderer;
            public Mesh original, copy;
            public Bounds bounds;
            public Transform[] bones;
            public Matrix4x4[] bind;
            public BoneWeight[] weights;
            public Slot[] parts;
            public readonly List<Transform> targets = new();
            public readonly List<Matrix4x4> poses = new();
            public BoneWeight[] remapped;

            public void Begin()
            {
                targets.Clear();
                poses.Clear();
                remapped = null;
                foreach (var part in parts) part.hidden = part.assigned = false;
            }

            public void Move(Layer layer, Slot[] selected, Transform target)
            {
                if (weights == null)
                {
                    foreach (var count in original.GetBonesPerVertex())
                        if (count > 4) throw new ArgumentException("More than four influences on " + renderer.name);
                    weights = original.boneWeights;
                }
                var used = new HashSet<int>();
                int source = -1;
                foreach (var slot in selected)
                {
                    if (slot.surface != this || weights.Length != original.vertexCount)
                        throw new ArgumentException("Expected a single skinned renderer for " + layer.id);
                    foreach (int v in slot.vertices)
                    {
                        var w = weights[v];
                        if (source < 0) source = w.boneIndex0;
                        if (source != w.boneIndex0 || w.weight0 < .99999f || source >= bind.Length)
                            throw new ArgumentException("Socket needs one rigid source bone for " + layer.id);
                        used.Add(v);
                    }
                }
                if (source < 0 || parts.Any(p => !selected.Contains(p) && p.vertices.Any(used.Contains)))
                    throw new ArgumentException("Empty or shared socket vertices in " + layer.id);
                if (remapped == null) remapped = (BoneWeight[])weights.Clone();
                var weight = new BoneWeight { boneIndex0 = bones.Length + targets.Count, weight0 = 1 };
                foreach (int v in used) remapped[v] = weight;
                targets.Add(target);
                poses.Add(Matrix4x4.TRS(layer.offset, Quaternion.Euler(layer.euler), Vector3.one) * bind[source]);
            }

            public void Apply()
            {
                if (targets.Count == 0 && !parts.Any(p => p.hidden))
                {
                    Restore();
                    return;
                }
                if (!copy) copy = Instantiate(original);
                foreach (var part in parts)
                {
                    var descriptor = original.GetSubMesh(part.index);
                    if (part.hidden) descriptor.indexCount = 0;
                    copy.SetSubMesh(part.index, descriptor, MeshUpdateFlags.DontRecalculateBounds);
                }
                if (remapped != null || copy.bindposeCount != bind.Length)
                {
                    copy.bindposes = bind.Concat(poses).ToArray();
                    copy.boneWeights = remapped ?? weights;
                }
                renderer.bones = targets.Count == 0 ? bones : bones.Concat(targets).ToArray();
                renderer.sharedMesh = copy;
                // A prop can leave the imported culling bounds when carried at arm's length.
                var box = bounds;
                if (targets.Count > 0) box.Expand(2f);
                renderer.localBounds = box;
            }

            public void Restore()
            {
                if (!copy || !renderer || renderer.sharedMesh != copy) return;
                renderer.sharedMesh = original;
                renderer.bones = bones;
                renderer.localBounds = bounds;
            }
        }

        void OnEnable()
        {
            if (layers.Length > 0) Refresh();
        }

        void OnDisable() => Release();

        public void Release()
        {
            foreach (var surface in surfaces)
            {
                surface.Restore();
                if (!surface.copy) continue;
                if (Application.isPlaying) Destroy(surface.copy);
                else DestroyImmediate(surface.copy);
            }
            surfaces.Clear();
            slots.Clear();
        }

        public void SetVisible(string id, bool visible)
        {
            var layer = layers.Single(l => l.id == id);
            bool old = layer.visible;
            layer.visible = visible;
            try { Refresh(); }
            catch { layer.visible = old; throw; }
        }

        public void Attach(string id, Socket socket, Vector3 offset = default, Vector3 euler = default)
        {
            var layer = layers.Single(l => l.id == id);
            var previous = (layer.socket, layer.offset, layer.euler);
            (layer.socket, layer.offset, layer.euler) = (socket, offset, euler);
            try { Refresh(); }
            catch { (layer.socket, layer.offset, layer.euler) = previous; throw; }
        }

        void Index()
        {
            foreach (var renderer in GetComponentsInChildren<SkinnedMeshRenderer>(true))
            {
                var mesh = renderer.sharedMesh;
                if (!mesh || !mesh.isReadable) continue;
                var materials = renderer.sharedMaterials;
                if (materials.Length != mesh.subMeshCount) continue;
                var names = materials.Select(m => m ? m.name : "").ToArray();
                if (!layers.Any(l => l.parts.Concat(l.covers).Any(names.Contains))) continue;
                var surface = new Surface {
                    renderer = renderer, bounds = renderer.localBounds, original = mesh,
                    bones = renderer.bones, bind = mesh.bindposes,
                    parts = new Slot[mesh.subMeshCount]
                };
                surfaces.Add(surface);
                for (int i = 0; i < names.Length; i++)
                {
                    var slot = surface.parts[i] = new Slot {
                        surface = surface, index = i, vertices = mesh.GetIndices(i).Distinct().ToArray()
                    };
                    if (!slots.TryAdd(names[i], slot)) slots[names[i]] = null;
                }
            }
        }

        Slot Find(string name)
        {
            if (!slots.TryGetValue(name, out var slot) || slot == null)
                throw new ArgumentException("Unknown, unreadable or ambiguous material: " + name);
            return slot;
        }

        public void Refresh()
        {
            if (!isActiveAndEnabled) throw new InvalidOperationException("Enable EquipmentRig first");
            if (layers.Any(l => l == null || string.IsNullOrWhiteSpace(l.id) || l.parts == null
                || l.parts.Length == 0 || l.covers == null || l.parts.Any(string.IsNullOrWhiteSpace)
                || l.covers.Any(string.IsNullOrWhiteSpace) || l.covers.Intersect(l.parts).Any())
                || layers.Select(l => l.id).Distinct().Count() != layers.Length)
                throw new ArgumentException("Use unique layer IDs and nonempty parts");
            if (surfaces.Count == 0) Index();
            foreach (var surface in surfaces)
            {
                if (!surface.renderer || (surface.renderer.sharedMesh != surface.original &&
                    surface.renderer.sharedMesh != surface.copy))
                    throw new InvalidOperationException("Renderer changed. Release and rebind equipment");
                surface.Begin();
            }
            var animator = GetComponent<Animator>();
            foreach (var layer in layers)
            {
                var selected = layer.parts.Select(Find).ToArray();
                foreach (var slot in selected)
                {
                    if (slot.assigned) throw new ArgumentException("Duplicate part in " + layer.id);
                    slot.assigned = true;
                    slot.hidden |= !layer.visible;
                }
                foreach (string name in layer.covers) Find(name).hidden |= layer.visible;
                if (layer.socket == Socket.Original) continue;
                if (!float.IsFinite(layer.offset.sqrMagnitude + layer.euler.sqrMagnitude))
                    throw new ArgumentException("Invalid socket offset");
                if (!Enum.IsDefined(typeof(Socket), layer.socket)) throw new ArgumentException("Unknown socket");
                var bone = (HumanBodyBones)Enum.Parse(typeof(HumanBodyBones), layer.socket.ToString());
                var target = animator.GetBoneTransform(bone);
                if (!target) throw new ArgumentException("Missing socket " + layer.socket);
                selected[0].surface.Move(layer, selected, target);
            }
            foreach (var surface in surfaces) surface.Apply();
        }
    }
}
