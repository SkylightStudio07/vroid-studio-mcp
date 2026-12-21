using System.Linq;
using UniVRM10;
using UnityEditor;
using UnityEngine;

namespace Skylight.VroidRuntime
{
    public static class AvatarSetup
    {
        const string Menu = "GameObject/VRoid/Set up equipment and expressions";

        [MenuItem(Menu, true)]
        static bool CanSetup() => Selection.activeGameObject && Selection.activeGameObject.scene.IsValid()
            && Selection.activeGameObject.GetComponent<Vrm10Instance>();

        [MenuItem(Menu, false, 20)]
        static void Setup()
        {
            var avatar = Selection.activeGameObject;
            if (!avatar.TryGetComponent<EquipmentRig>(out _))
            {
                var rig = Undo.AddComponent<EquipmentRig>(avatar);
                Undo.RecordObject(rig, "Discover equipment");
                rig.layers = VertexLayers.Discover(avatar);
                PrefabUtility.RecordPrefabInstancePropertyModifications(rig);
            }
            if (!avatar.TryGetComponent<AvatarMixer>(out _))
            {
                var mixer = Undo.AddComponent<AvatarMixer>(avatar);
                Undo.RecordObject(mixer, "Set up expressions");
                mixer.emotions = new[] { "happy", "angry", "sad", "relaxed", "surprised" }
                    .Select(n => new AvatarMixer.Channel { name = n }).ToArray();
                PrefabUtility.RecordPrefabInstancePropertyModifications(mixer);
            }
        }
    }

    [CustomEditor(typeof(EquipmentRig))]
    public sealed class EquipmentInspector : Editor
    {
        public override void OnInspectorGUI()
        {
            DrawDefaultInspector();
            var rig = (EquipmentRig)target;
            if (Application.isPlaying)
            {
                if (GUILayout.Button("Apply equipment")) rig.Refresh();
                return;
            }
            if (rig.layers.Length == 0 && GUILayout.Button("Discover Vertex layers"))
            {
                Undo.RecordObject(rig, "Discover equipment");
                rig.layers = VertexLayers.Discover(rig.gameObject);
                PrefabUtility.RecordPrefabInstancePropertyModifications(rig);
            }
            if (EditorGUILayout.Foldout(showMaterials, "Available material names") != showMaterials)
                showMaterials = !showMaterials;
            if (showMaterials)
                foreach (var r in rig.GetComponentsInChildren<SkinnedMeshRenderer>(true))
                    foreach (var m in r.sharedMaterials)
                        if (m) EditorGUILayout.SelectableLabel(m.name, GUILayout.Height(18));
        }
        bool showMaterials;
    }
}
