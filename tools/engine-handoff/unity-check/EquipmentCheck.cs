// Run in a scratch project with UniVRM 1.0, the runtime package and six Vertex VRMs under Assets/EquipmentQA.
using System;
using System.IO;
using System.Linq;
using Skylight.VroidRuntime;
using UniVRM10;
using UnityEditor;
using UnityEngine;
using Object = UnityEngine.Object;
using Socket = Skylight.VroidRuntime.EquipmentRig.Socket;

public static class EquipmentCheck
{
    static void Check(bool condition, string label)
    {
        if (!condition) throw new InvalidOperationException("Failed check " + label);
    }

    public static void Run()
    {
        int tested = 0, sockets = 0;
        foreach (string path in Directory.GetFiles("Assets/EquipmentQA", "*.vrm"))
        {
            var avatar = Object.Instantiate(AssetDatabase.LoadAssetAtPath<GameObject>(path.Replace('\\', '/')));
            try
            {
                var renderer = avatar.GetComponentsInChildren<SkinnedMeshRenderer>().Single(r => r.name == "FaceBridgeAccessories");
                var original = renderer.sharedMesh;
                var bones = renderer.bones;
                var rig = avatar.AddComponent<EquipmentRig>();
                rig.layers = VertexLayers.Discover(avatar);
                Check(rig.layers.Length > 0, "discovery");
                var names = renderer.sharedMaterials.Select(m => m.name).ToList();
                foreach (var layer in rig.layers)
                {
                    rig.SetVisible(layer.id, false);
                    Check(renderer.sharedMesh != original, "instance isolation");
                    for (int i = 0; i < names.Count; i++)
                        Check(renderer.sharedMesh.GetIndexCount(i) == (layer.parts.Contains(names[i]) ? 0 :
                            original.GetIndexCount(i)), "visibility " + layer.id);
                    rig.SetVisible(layer.id, true);
                    Check(renderer.sharedMesh == original, "restore layer");
                }
                if (rig.layers.Length > 1)
                {
                    var first = rig.layers[0];
                    var second = rig.layers[1];
                    first.covers = second.parts;
                    rig.Refresh();
                    int slot = names.IndexOf(second.parts[0]);
                    Check(renderer.sharedMesh.GetIndexCount(slot) == 0, "cover");
                    rig.SetVisible(second.id, false);
                    rig.SetVisible(first.id, false);
                    Check(renderer.sharedMesh.GetIndexCount(slot) == 0, "independent visibility");
                    rig.SetVisible(second.id, true);
                    Check(renderer.sharedMesh.GetIndexCount(slot) > 0, "uncover");
                    first.covers = Array.Empty<string>();
                    rig.SetVisible(first.id, true);
                }
                var prop = rig.layers.SingleOrDefault(l => new[]{"Wrench","Rifle","Baton","Tour"}.Contains(l.id));
                if (prop != null)
                {
                    var animator = avatar.GetComponent<Animator>();
                    int vertex = original.GetTriangles(names.IndexOf(prop.parts[0]))[0];
                    var source = original.boneWeights[vertex].boneIndex0;
                    var point = original.bindposes[source].MultiplyPoint3x4(original.vertices[vertex]);
                    var mesh = new Mesh();
                    foreach (Socket socket in new[]{Socket.LeftHand, Socket.Hips, Socket.RightHand})
                    {
                        var offset = new Vector3(.1f, -.06f, .03f);
                        var rotation = new Vector3(0, 0, 23);
                        rig.Attach(prop.id, socket, offset, rotation);
                        renderer.BakeMesh(mesh);
                        var bone = animator.GetBoneTransform(Enum.Parse<HumanBodyBones>(socket.ToString()));
                        var want = bone.TransformPoint(offset + Quaternion.Euler(rotation) * point);
                        var got = renderer.transform.TransformPoint(mesh.vertices[vertex]);
                        Check(Vector3.Distance(want, got) < .0001f, $"socket {socket} {want} {got}");
                        Check(renderer.bones.Length == bones.Length + 1, "no accumulated joints");
                    }
                    Object.DestroyImmediate(mesh);
                    rig.Attach(prop.id, Socket.Original);
                    Check(renderer.sharedMesh == original && renderer.bones.SequenceEqual(bones), "restore bones");
                    sockets++;
                }
                var flexible = rig.layers.FirstOrDefault(l => l.id == "Drape");
                if (flexible != null)
                {
                    try { rig.Attach(flexible.id, Socket.Hips); throw new Exception("accepted flexible part"); }
                    catch (ArgumentException) { Check(flexible.socket == Socket.Original, "failed move rollback"); }
                }
                rig.SetVisible(rig.layers[0].id, false);
                var firstPart = rig.layers[0].parts[0];
                rig.layers[0].parts[0] = "missing";
                try { rig.SetVisible(rig.layers[0].id, true); throw new Exception("accepted missing part"); }
                catch (ArgumentException)
                {
                    Check(!rig.layers[0].visible && renderer.sharedMesh.GetIndexCount(names.IndexOf(firstPart)) == 0,
                        "invalid configuration restored");
                }
                rig.layers[0].parts[0] = firstPart;
                rig.Release();
                Check(renderer.sharedMesh == original, "release");
                var vrm = avatar.GetComponent<Vrm10Instance>();
                var runtime = vrm.Runtime;
                var e = runtime.Expression;
                var originalGaze = vrm.LookAtTargetType;
                float originalYaw = runtime.LookAt.Yaw;
                var mixer = avatar.AddComponent<AvatarMixer>();
                var custom = ExpressionKey.CreateCustom("Focus");
                e.SetWeight(custom, .12f);
                mixer.emotions = new[] { new AvatarMixer.Channel { name = "Focus", weight = .8f },
                    new AvatarMixer.Channel { name = "happy", weight = .8f } };
                mixer.aa = mixer.ih = .75f;
                mixer.blink = .25f;
                mixer.driveGaze = true;
                mixer.yaw = 12;
                mixer.Apply();
                runtime.Process();
                Check(e.GetWeight(custom) == .5f && e.GetWeight(ExpressionKey.Happy) == .5f, "emotion");
                Check(e.GetWeight(ExpressionKey.Aa) == .5f && e.GetWeight(ExpressionKey.Blink) == .25f, "speech and blink");
                Check(Mathf.Abs(runtime.LookAt.Yaw-12) < .001f, "gaze");
                var face = avatar.GetComponentsInChildren<SkinnedMeshRenderer>().Single(r => r.name == "Face");
                Check(Enumerable.Range(0, face.sharedMesh.blendShapeCount).Any(i =>
                    face.GetBlendShapeWeight(i) > 1), "applied face morph");
                mixer.emotions = Array.Empty<AvatarMixer.Channel>();
                mixer.driveGaze = false;
                mixer.Apply();
                runtime.Process();
                Check(vrm.LookAtTargetType == originalGaze && Mathf.Abs(runtime.LookAt.Yaw-originalYaw) < .001f,
                    "gaze restored");
                Check(e.GetWeight(custom) == .12f, "custom reset");
                e.SetWeight(custom, .4f);
                mixer.Apply();
                Check(e.GetWeight(custom) == .4f, "removed channel released");
                mixer.Release();
                Check(e.GetWeight(ExpressionKey.Aa) == 0 && e.GetWeight(ExpressionKey.Blink) == 0, "reset");
                Debug.Log($"QA PASS {path} layers={rig.layers.Length} socket={prop?.id}");
                tested++;
            }
            finally { Object.DestroyImmediate(avatar); }
        }
        Check(tested == 6 && sockets == 5, "fixture coverage");
    }
}
