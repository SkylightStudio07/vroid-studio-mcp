using System;
using System.IO;
using System.Linq;
using Skylight.VroidRuntime;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using Object = UnityEngine.Object;

public static class CelCheck
{
    static void Check(bool ok, string why)
    {
        if (!ok) throw new InvalidOperationException("Failed check " + why);
    }

    static byte[] Read(RenderTexture rt)
    {
        var old = RenderTexture.active;
        var tex = new Texture2D(rt.width, rt.height, TextureFormat.RGBA32, false);
        try
        {
            RenderTexture.active = rt;
            tex.ReadPixels(new Rect(0, 0, rt.width, rt.height), 0, 0);
            tex.Apply();
            return tex.EncodeToPNG();
        }
        finally { RenderTexture.active = old; Object.DestroyImmediate(tex); }
    }

    static byte[] Stable(Camera camera)
    {
        int count = 0;
        byte[] previous = null;
        for (int i = 0; i < 14; i++)
        {
            camera.Render();
            var image = Read(camera.targetTexture);
            if (i == 13) {
                File.WriteAllBytes("CelResults/Unstable.png", image);
                File.WriteAllBytes("CelResults/Previous.png", previous);
            }
            count = previous != null && image.SequenceEqual(previous) ? count + 1 : 1;
            if (count == 3 && image.Length > 15000) return image;
            previous = image;
        }
        throw new Exception("Unstable or blank camera");
    }

    static void Each(string file, Camera camera)
    {
        string name = Path.GetFileNameWithoutExtension(file);
        string prefix = "CelResults/" + name;
        var path = file.Replace('\\','/');
        var prefab = AssetDatabase.LoadAssetAtPath<GameObject>(path);
        if (!prefab)
        {
            // On a cold project import UniVRM may run before the MToon shader is available.
            AssetDatabase.ImportAsset(path, ImportAssetOptions.ForceSynchronousImport | ImportAssetOptions.ForceUpdate);
            prefab = AssetDatabase.LoadAssetAtPath<GameObject>(path);
        }
        Check(prefab, file);
        var avatar = Object.Instantiate(prefab);
        try
        {
            var anim = avatar.GetComponent<Animator>();
            Vector3 eye = (anim.GetBoneTransform(HumanBodyBones.LeftEye).position +
                anim.GetBoneTransform(HumanBodyBones.RightEye).position)*.5f;
            var dir = avatar.transform.forward;
            camera.transform.position = eye + dir + Vector3.up * .02f;
            camera.transform.rotation = Quaternion.LookRotation(-dir, Vector3.up);
            var meshes = avatar.GetComponentsInChildren<SkinnedMeshRenderer>();
            foreach (var mesh in meshes)
            {
                mesh.enabled = true;
                mesh.updateWhenOffscreen = true;
                Debug.Log("CEL_MESH " + mesh.name + " center " + mesh.bounds.center + " eye " + eye);
            }
            var materials = meshes.SelectMany(m => m.sharedMaterials).ToArray();
            var face = materials.Single(m => m.name.StartsWith("N00_000_00_Face_00_SKIN",StringComparison.Ordinal));
            Debug.Log("CEL_MATERIAL " + name + " " + face.shader.name + " " + face.mainTexture.width + " forward=" + dir);
            var baseline = Stable(camera);
            File.WriteAllBytes(prefix+"Before.png",baseline);
            var cel = avatar.AddComponent<VertexCelLighting>();
            cel.faceShade = 0;
            cel.rimStrength = 0;
            cel.fringeStrength = 0;
            cel.Apply(dir);
            var control = Read(cel.FaceTexture);
            File.WriteAllBytes(prefix+"AtlasControl.png",control);
            cel.fringeStrength = .76f;
            var a = dir + Vector3.left*.75f + Vector3.up*.65f;
            var b = dir + Vector3.right*.75f + Vector3.up*.65f;
            cel.Apply(a);
            var left = Read(cel.FaceTexture);
            File.WriteAllBytes(prefix+"AtlasLeft.png",left);
            var leftView=Stable(camera);
            File.WriteAllBytes(prefix+"Left.png",leftView);
            cel.Apply(b);
            var right = Read(cel.FaceTexture);
            File.WriteAllBytes(prefix+"AtlasRight.png",right);
            var rightView=Stable(camera);
            File.WriteAllBytes(prefix+"Right.png",rightView);
            Check(!left.SequenceEqual(right) && !right.SequenceEqual(control), "isolated shadow motion");
            Check(!leftView.SequenceEqual(rightView), "visible shadow motion");
            cel.faceShade=.12f;
            cel.rimStrength=.52f;
            cel.Apply(b);
            var full = Stable(camera);
            File.WriteAllBytes(prefix+"Full.png",full);
            Check(!full.SequenceEqual(rightView), "face and rim response");
            cel.Release();
            var restored=Stable(camera);
            File.WriteAllBytes(prefix+"Restored.png",restored);
            Check(cel.FaceTexture==null && restored.SequenceEqual(baseline), "restore");
            Check(materials.SequenceEqual(meshes.SelectMany(m => m.sharedMaterials)), "shared materials");
            Debug.Log("CEL_PASS " + name);
        }
        finally { Object.DestroyImmediate(avatar); }
    }

    public static void Run()
    {
        EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
        ShaderUtil.allowAsyncCompilation = false;
        Shader.SetGlobalVector("_Time",Vector4.zero);
        QualitySettings.antiAliasing=0;
        QualitySettings.shadows=ShadowQuality.Disable;
        Directory.CreateDirectory("CelResults");
        RenderSettings.ambientMode = AmbientMode.Flat;
        RenderSettings.ambientLight = new Color(.4f,.4f,.43f);
        var lamp = new GameObject("Key").AddComponent<Light>();
        lamp.type = LightType.Directional;
        lamp.intensity = .51f;
        lamp.transform.rotation = Quaternion.LookRotation(new Vector3(-.32f,-.5f,-1f));
        var camera = new GameObject("Camera").AddComponent<Camera>();
        camera.orthographic = true;
        camera.allowHDR=false;
        camera.allowMSAA=false;
        camera.useOcclusionCulling=false;
        camera.orthographicSize = .197f;
        camera.clearFlags = CameraClearFlags.SolidColor;
        camera.backgroundColor = Color.white;
        camera.nearClipPlane = .01f;
        camera.farClipPlane = 3;
        camera.targetTexture = new RenderTexture(768, 768, 24);
        var files=Directory.GetFiles("Assets/CelQA","*.vrm");
        Check(files.Length==3,"three UnityBase files");
        foreach (float intensity in new[] { .64f, .51f })
        {
            lamp.intensity = intensity;
            RenderSettings.ambientLight = intensity > .6f ? new Color(.6f,.6f,.65f) : new Color(.4f,.4f,.43f);
            foreach (var file in files) Each(file,camera);
        }
        var rt=camera.targetTexture;
        camera.targetTexture=null;
        Object.DestroyImmediate(rt);
        Debug.Log("CEL_SUCCESS");
    }
}
