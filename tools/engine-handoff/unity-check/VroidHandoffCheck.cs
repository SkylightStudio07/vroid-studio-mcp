// Verification fixture for tools/engine-handoff: copy into <project>/Assets/Editor and run
//   Unity -batchmode -quit -projectPath <project> -executeMethod VroidHandoffCheck.Run -handoffAsset Assets/.../name.vrm -handoffReport <file> [-handoffShots <dir>]
using System;
using System.IO;
using System.Linq;
using System.Text;
using UnityEditor;
using UnityEngine;

public static class VroidHandoffCheck
{
    static string Argument(string name)
    {
        var args = Environment.GetCommandLineArgs();
        int index = Array.IndexOf(args, name);
        return index >= 0 && index + 1 < args.Length ? args[index + 1] : null;
    }

    // Front views with a plain background. The model faces +Z after import, so the camera looks along -Z.
    static void Render(GameObject prefab, Bounds bounds, string directory)
    {
        Directory.CreateDirectory(directory);
        var instance = UnityEngine.Object.Instantiate(prefab);
        var light = new GameObject("light").AddComponent<Light>();
        light.type = LightType.Directional; light.intensity = 0.6f; light.transform.rotation = Quaternion.Euler(20f, 180f, 0f);
        var camera = new GameObject("camera").AddComponent<Camera>();
        camera.clearFlags = CameraClearFlags.SolidColor; camera.backgroundColor = new Color(0.82f, 0.84f, 0.88f);
        camera.orthographic = true; camera.nearClipPlane = 0.01f; camera.farClipPlane = 10f;
        var animator = instance.GetComponent<Animator>();
        var headBone = animator != null && animator.isHuman ? animator.GetBoneTransform(HumanBodyBones.Head) : null;
        float top = headBone != null ? headBone.position.y + 0.2f : bounds.max.y;
        var views = new (string name, float centerY, float halfHeight, float yaw)[]
        {
            ("face-front", top - 0.13f, 0.13f, 0f), ("face-left", top - 0.13f, 0.13f, 35f), ("face-right", top - 0.13f, 0.13f, -35f), ("eyes-front", top - 0.14f, 0.05f, 0f),
            ("upper-front", top - 0.33f, 0.34f, 0f), ("body-front", bounds.center.y, bounds.extents.y * 1.05f, 0f), ("body-back", bounds.center.y, bounds.extents.y * 1.05f, 180f),
        };
        var texture = new RenderTexture(1024, 1024, 24, RenderTextureFormat.ARGB32) { antiAliasing = 4 };
        var image = new Texture2D(1024, 1024, TextureFormat.RGB24, false);
        foreach (var view in views)
        {
            var center = new Vector3(bounds.center.x, view.centerY, bounds.center.z);
            var direction = Quaternion.Euler(0f, view.yaw, 0f) * Vector3.forward;
            camera.transform.position = center + direction * 3f; camera.transform.LookAt(center);
            camera.orthographicSize = view.halfHeight; camera.targetTexture = texture; camera.Render();
            RenderTexture.active = texture; image.ReadPixels(new Rect(0, 0, 1024, 1024), 0, 0); image.Apply(); RenderTexture.active = null;
            File.WriteAllBytes(Path.Combine(directory, view.name + ".png"), image.EncodeToPNG());
        }
        // Closed eyes through the raw blend shape on every renderer that carries it.
        foreach (var renderer in instance.GetComponentsInChildren<SkinnedMeshRenderer>(true))
        {
            int shape = renderer.sharedMesh == null ? -1 : renderer.sharedMesh.GetBlendShapeIndex("Fcl_EYE_Close");
            if (shape < 0) continue;
            // Batch mode does not re-skin on a weight change alone; draw a baked copy instead.
            renderer.SetBlendShapeWeight(shape, renderer.sharedMesh.GetBlendShapeFrameWeight(shape, 0));
            var baked = new Mesh(); renderer.BakeMesh(baked);
            var copy = new GameObject(renderer.name + ".blink"); copy.transform.SetParent(instance.transform, false);
            copy.transform.SetPositionAndRotation(renderer.transform.position, renderer.transform.rotation);
            copy.AddComponent<MeshFilter>().sharedMesh = baked; copy.AddComponent<MeshRenderer>().sharedMaterials = renderer.sharedMaterials;
            renderer.enabled = false;
        }
        {
            var center = new Vector3(bounds.center.x, top - 0.14f, bounds.center.z);
            camera.transform.position = center + Vector3.forward * 3f; camera.transform.LookAt(center);
            camera.orthographicSize = 0.05f; camera.targetTexture = texture; camera.Render();
            RenderTexture.active = texture; image.ReadPixels(new Rect(0, 0, 1024, 1024), 0, 0); image.Apply(); RenderTexture.active = null;
            File.WriteAllBytes(Path.Combine(directory, "eyes-blink.png"), image.EncodeToPNG());
        }
        camera.targetTexture = null;
        UnityEngine.Object.DestroyImmediate(instance); UnityEngine.Object.DestroyImmediate(camera.gameObject); UnityEngine.Object.DestroyImmediate(light.gameObject);
    }

    public static void Run()
    {
        string asset = Argument("-handoffAsset"), report = Argument("-handoffReport");
        var json = new StringBuilder("{");
        int exit = 1;
        try
        {
            AssetDatabase.ImportAsset(asset, ImportAssetOptions.ForceUpdate);
            var importer = AssetImporter.GetAtPath(asset);
            var root = AssetDatabase.LoadAssetAtPath<GameObject>(asset);
            json.Append("\"asset\":\"" + asset + "\",\"importer\":\"" + (importer == null ? "" : importer.GetType().FullName) + "\"");
            json.Append(",\"prefab\":" + (root != null ? "true" : "false"));
            if (root != null)
            {
                var renderers = root.GetComponentsInChildren<SkinnedMeshRenderer>(true);
                var animator = root.GetComponent<Animator>();
                var bounds = renderers.Select(r => r.bounds).Aggregate((a, b) => { a.Encapsulate(b); return a; });
                json.Append(",\"renderers\":" + renderers.Length);
                json.Append(",\"vertices\":" + renderers.Sum(r => r.sharedMesh == null ? 0 : r.sharedMesh.vertexCount));
                json.Append(",\"blend_shapes\":" + renderers.Sum(r => r.sharedMesh == null ? 0 : r.sharedMesh.blendShapeCount));
                json.Append(",\"materials\":" + renderers.SelectMany(r => r.sharedMaterials).Distinct().Count());
                json.Append(",\"missing_materials\":" + renderers.SelectMany(r => r.sharedMaterials).Count(m => m == null || m.shader == null || m.shader.name == "Hidden/InternalErrorShader"));
                json.Append(",\"shaders\":[" + string.Join(",", renderers.SelectMany(r => r.sharedMaterials).Where(m => m != null).Select(m => "\"" + m.shader.name + "\"").Distinct()) + "]");
                json.Append(",\"humanoid\":" + (animator != null && animator.avatar != null && animator.avatar.isHuman && animator.avatar.isValid ? "true" : "false"));
                json.Append(",\"height\":" + bounds.size.y.ToString("0.###", System.Globalization.CultureInfo.InvariantCulture));
                json.Append(",\"components\":[" + string.Join(",", root.GetComponents<Component>().Where(c => c != null).Select(c => "\"" + c.GetType().FullName + "\"")) + "]");
                string shots = Argument("-handoffShots");
                if (shots != null) Render(root, bounds, shots);
                exit = 0;
            }
        }
        catch (Exception e)
        {
            json.Append((json.Length > 1 ? "," : "") + "\"error\":\"" + e.GetType().Name + ": " + e.Message.Replace("\\", "/").Replace("\"", "'") + "\"");
        }
        json.Append("}");
        File.WriteAllText(report, json.ToString());
        EditorApplication.Exit(exit);
    }
}
