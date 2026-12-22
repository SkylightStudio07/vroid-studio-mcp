using System;
using System.IO;
using System.Linq;
using Skylight.VroidRuntime;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using Object = UnityEngine.Object;

public static class IrisCheck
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
                File.WriteAllBytes("IrisResults/Unstable.png", image);
                File.WriteAllBytes("IrisResults/Previous.png", previous);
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
        string prefix = "IrisResults/" + name;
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
            camera.transform.position = eye + dir;
            camera.transform.rotation = Quaternion.LookRotation(-dir, Vector3.up);
            var meshes = avatar.GetComponentsInChildren<SkinnedMeshRenderer>();
            foreach (var mesh in meshes)
            {
                mesh.enabled = true;
                mesh.updateWhenOffscreen = true;
            }
            var materials = meshes.SelectMany(m => m.sharedMaterials).ToArray();
            var baseline=Stable(camera);
            File.WriteAllBytes(prefix+"Static.png",baseline);
            var iris=avatar.AddComponent<VertexIrisLighting>();
            var a=dir+Vector3.left*.8f+Vector3.up*.5f;
            var b=dir+Vector3.right*.8f+Vector3.up*.5f;
            iris.Apply(camera,a);
            var atlasA=Read(iris.IrisTexture);
            var first=Stable(camera);
            File.WriteAllBytes(prefix+"Left.png",first);
            File.WriteAllBytes(prefix+"Atlas.png",atlasA);
            iris.Apply(camera,b);
            Check(!atlasA.SequenceEqual(Read(iris.IrisTexture)), "light response");
            var second=Stable(camera);
            File.WriteAllBytes(prefix+"Right.png",second);
            Check(!first.SequenceEqual(second), "visible reflection");
            for (int step=0; step<=12; step++)
            {
                iris.Apply(camera,Vector3.Lerp(a,b,step/12f));
                var frame=Stable(camera);
                if (step==0) Check(frame.SequenceEqual(first), "repeat left");
                if (step==12) Check(frame.SequenceEqual(second), "repeat right");
                File.WriteAllBytes(prefix+"Light"+step.ToString("00")+".png",frame);
            }
            var pos=camera.transform.position;
            var rotation=camera.transform.rotation;
            camera.transform.RotateAround(eye,Vector3.up,28f);
            iris.Apply(camera,a);
            Check(!atlasA.SequenceEqual(Read(iris.IrisTexture)), "view response");
            File.WriteAllBytes(prefix+"Angle.png",Stable(camera));
            camera.transform.SetPositionAndRotation(pos,rotation);
            iris.Release();
            var restored=Stable(camera);
            File.WriteAllBytes(prefix+"Restored.png",restored);
            Check(!iris.IrisTexture && baseline.SequenceEqual(restored), "restore");
            Check(materials.SequenceEqual(meshes.SelectMany(m => m.sharedMaterials)), "shared materials");
            Debug.Log("IRIS_PASS " + name);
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
        Directory.CreateDirectory("IrisResults");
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
        camera.orthographicSize = .060f;
        camera.clearFlags = CameraClearFlags.SolidColor;
        camera.backgroundColor = Color.white;
        camera.nearClipPlane = .01f;
        camera.farClipPlane = 3;
        camera.targetTexture = new RenderTexture(1152, 720, 24);
        var files=Directory.GetFiles("Assets/EyeQA","*.vrm");
        Check(files.Length==3,"three eye variants");
        foreach (var file in files) Each(file,camera);
        var rt=camera.targetTexture;
        camera.targetTexture=null;
        Object.DestroyImmediate(rt);
        Debug.Log("IRIS_SUCCESS");
    }
}
