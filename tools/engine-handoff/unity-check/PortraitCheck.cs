using System;
using System.IO;
using System.Linq;
using Skylight.VroidRuntime;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using Object = UnityEngine.Object;

public static class PortraitCheck
{
    internal static void Check(bool ok, string why)
    {
        if (!ok) throw new InvalidOperationException("Failed check " + why);
    }

    internal static byte[] Read(RenderTexture rt)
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

    internal static byte[] Stable(Camera camera)
    {
        int count = 0;
        byte[] previous = null;
        for (int i = 0; i < 14; i++)
        {
            camera.Render();
            var source = camera.targetTexture;
            var resolved = RenderTexture.GetTemporary(source.width/2,source.height/2,0);
            byte[] image;
            var active=RenderTexture.active;
            try
            {
                Graphics.Blit(source,resolved);
                image=Read(resolved);
            }
            finally
            {
                RenderTexture.active=active;
                RenderTexture.ReleaseTemporary(resolved);
            }
            if (i == 13) {
                File.WriteAllBytes("PortraitResults/Unstable.png", image);
                File.WriteAllBytes("PortraitResults/Previous.png", previous);
            }
            count = previous != null && image.SequenceEqual(previous) ? count + 1 : 1;
            if (count == 3 && image.Length > 15000) return image;
            previous = image;
        }
        throw new Exception("Unstable or blank camera");
    }

    // Camera.Render in a single editor tick may reuse the previous skinning buffer.
    internal static byte[] Posed(Camera camera, SkinnedMeshRenderer face)
    {
        var go = new GameObject("Posed face");
        var mesh = new Mesh();
        bool visible=face.enabled;
        try
        {
            face.BakeMesh(mesh);
            go.transform.SetParent(face.transform,false);
            go.AddComponent<MeshFilter>().sharedMesh=mesh;
            var renderer=go.AddComponent<MeshRenderer>();
            var mats=face.sharedMaterials;
            renderer.sharedMaterials=mats;
            var block=new MaterialPropertyBlock();
            for (int i=0;i<mats.Length;i++)
            {
                face.GetPropertyBlock(block,i);
                if (!block.isEmpty) renderer.SetPropertyBlock(block,i);
            }
            face.enabled=false;
            return Stable(camera);
        }
        finally
        {
            face.enabled=visible;
            Object.DestroyImmediate(go);
            Object.DestroyImmediate(mesh);
        }
    }

    static void Each(string file, Camera camera)
    {
        string name = Path.GetFileNameWithoutExtension(file);
        string prefix = "PortraitResults/" + name;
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
            camera.transform.position = eye + dir - .024f*Vector3.up;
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
            var portrait=avatar.AddComponent<VertexPortraitLighting>();
            var face=meshes.Single(m=>m.sharedMesh.GetBlendShapeIndex("VertexLidUp")>=0);
            var left=anim.GetBoneTransform(HumanBodyBones.LeftEye);
            var right=anim.GetBoneTransform(HumanBodyBones.RightEye);
            int up=face.sharedMesh.GetBlendShapeIndex("VertexLidUp");
            int down=face.sharedMesh.GetBlendShapeIndex("VertexLidDown");
            int blink=face.sharedMesh.GetBlendShapeIndex("Fcl_EYE_Close");
            Check(blink>=0 && down>=0,"lid bindings");
            var a=dir*.55f-camera.transform.right+Vector3.up*.55f;
            var b=dir*.55f+camera.transform.right+Vector3.up*.55f;
            var density=portrait.fringeStrength;
            portrait.fringeStrength=0;
            portrait.Apply(a);
            var unshadowed=Read(portrait.FaceTexture);
            var hair=meshes.Single(r=>r.sharedMaterials.Any(m=>m && m.name.StartsWith("FaceBridge_02_Ivory_Fringe",StringComparison.Ordinal)));
            hair.enabled=false;
            portrait.fringeStrength=density;
            portrait.Apply(a);
            Check(unshadowed.SequenceEqual(Read(portrait.FaceTexture)),"disabled fringe renderer");
            hair.enabled=true;
            portrait.Apply(a);
            Check(face.GetBlendShapeWeight(up)+face.GetBlendShapeWeight(down)<.1f,"rest pitch");
            var faceA=Read(portrait.FaceTexture);
            Check(!faceA.SequenceEqual(unshadowed),"caster depth");
            var neckA=Read(portrait.NeckTexture);
            var lit=Stable(camera);
            Check(!lit.SequenceEqual(baseline),"visible face shading");
            portrait.Apply(b);
            Check(!faceA.SequenceEqual(Read(portrait.FaceTexture)),"face response");
            Check(!neckA.SequenceEqual(Read(portrait.NeckTexture)),"neck response");
            Check(!lit.SequenceEqual(Stable(camera)),"visible light sweep");
            portrait.Release();
            Check(Stable(camera).SequenceEqual(baseline),"face restore");
            for (int i=0;i<=12;i++) {
                var light=Vector3.Lerp(a,b,i/12f);
                iris.Apply(camera,light);
                var frame=Stable(camera);
                string number=i.ToString("00");
                File.WriteAllBytes(prefix+"Base"+number+".png",frame);
                portrait.fringeStrength=0;
                portrait.Apply(light);
                var plain=Stable(camera);
                File.WriteAllBytes(prefix+"Plain"+number+".png",plain);
                portrait.fringeStrength=density;
                portrait.Apply(light);
                var shaded=Stable(camera);
                Check(!plain.SequenceEqual(shaded),"visible fringe "+number);
                File.WriteAllBytes(prefix+"Light"+number+".png",shaded);
                if (i==0 || i==12) {
                    var position=camera.transform.position;
                    var rotation=camera.transform.rotation;
                    camera.transform.RotateAround(eye,Vector3.up,i==0?28:-28);
                    File.WriteAllBytes(prefix+"Angle"+number+".png",Stable(camera));
                    camera.transform.SetPositionAndRotation(position,rotation);
                }
                portrait.fringeStrength=0;
                portrait.Apply(light);
                Check(Stable(camera).SequenceEqual(plain),"shadow reset");
                portrait.Release();
                portrait.fringeStrength=density;
            }
            var leftRest=left.localRotation;
            var rightRest=right.localRotation;
            foreach (int sign in new[]{1,-1}) {
                left.localRotation=leftRest*Quaternion.Euler(-sign*8,0,0);
                right.localRotation=rightRest*Quaternion.Euler(-sign*8,0,0);
                portrait.Apply(a);
                Check(face.GetBlendShapeWeight(sign==1?up:down)>65,"lid direction");
                Check(face.GetBlendShapeWeight(sign==1?down:up)==0,"opposite lid");
                iris.Apply(camera,a);
                string label=sign==1?"Up":"Down";
                var follow=Posed(camera,face);
                File.WriteAllBytes(prefix+label+".png",follow);
                portrait.lidFollow=0;
                portrait.Apply(a);
                var fixedLids=Posed(camera,face);
                Check(!fixedLids.SequenceEqual(follow),"visible lid follow");
                File.WriteAllBytes(prefix+"Base"+label+".png",fixedLids);
                portrait.lidFollow=1;
            }
            face.SetBlendShapeWeight(blink,100);
            portrait.Apply(a);
            Check(face.GetBlendShapeWeight(down)==0 && face.GetBlendShapeWeight(up)==0,"closure precedence");
            left.localRotation=leftRest;
            right.localRotation=rightRest;
            face.SetBlendShapeWeight(blink,0);
            portrait.Apply(a);
            iris.Apply(camera,a);
            var neutral=Read(iris.IrisTexture);
            face.SetBlendShapeWeight(blink,50);
            portrait.Apply(a);
            var before=Posed(camera,face);
            File.WriteAllBytes(prefix+"BaseHalf.png",before);
            iris.Apply(camera,a);
            Check(!neutral.SequenceEqual(Read(iris.IrisTexture)),"moving lid shade");
            var half=Posed(camera,face);
            Check(!before.SequenceEqual(half),"visible lid shade");
            File.WriteAllBytes(prefix+"Half.png",half);
            face.SetBlendShapeWeight(blink,0);
            portrait.Release();
            iris.Release();
            Check(!portrait.FaceTexture && !portrait.NeckTexture && !iris.IrisTexture,"release");
            Check(baseline.SequenceEqual(Stable(camera)),"restore");
            Check(materials.SequenceEqual(meshes.SelectMany(m => m.sharedMaterials)), "shared materials");
            Debug.Log("PORTRAIT_PASS " + name);
        }
        finally { Object.DestroyImmediate(avatar); }
    }

    public static void Run() => Batch(Each,"PORTRAIT");

    internal static void Batch(Action<string,Camera> test,string label,string folder="Assets/EyeQA",int expected=3)
    {
        EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
        ShaderUtil.allowAsyncCompilation = false;
        Shader.SetGlobalVector("_Time",Vector4.zero);
        QualitySettings.antiAliasing=0;
        QualitySettings.shadows=ShadowQuality.Disable;
        Directory.CreateDirectory("PortraitResults");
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
        camera.orthographicSize = .134f;
        camera.clearFlags = CameraClearFlags.SolidColor;
        camera.backgroundColor = Color.white;
        camera.nearClipPlane = .01f;
        camera.farClipPlane = 3;
        camera.targetTexture = new RenderTexture(2200, 1640, 24) { filterMode=FilterMode.Bilinear };
        var files=Directory.GetFiles(folder,"*.vrm");
        Check(files.Length==expected,"unexpected VRM count in "+folder);
        foreach (var file in files) test(file,camera);
        var rt=camera.targetTexture;
        camera.targetTexture=null;
        Object.DestroyImmediate(rt);
        Debug.Log(label+"_SUCCESS");
    }
}
