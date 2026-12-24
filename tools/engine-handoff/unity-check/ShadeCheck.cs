using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;
using Skylight.VroidRuntime;
using static PortraitCheck;

public static class ShadeCheck
{
    public static void Run()
    {
        Directory.CreateDirectory("ShadeResults");
        Batch(Compare,"SHADE","Assets/MotionQA",1);
    }

    static void Compare(string path, Camera camera)
    {
        path=path.Replace('\\','/');
        if (!AssetDatabase.LoadAssetAtPath<GameObject>(path))
            AssetDatabase.ImportAsset(path,ImportAssetOptions.ForceUpdate|ImportAssetOptions.ForceSynchronousImport);
        var avatar=Object.Instantiate(AssetDatabase.LoadAssetAtPath<GameObject>(path));
        var probe=new Texture2D(2,2);
        try {
            camera.renderingPath=RenderingPath.Forward;
            camera.orthographicSize=.168f;
            var meshes=avatar.GetComponentsInChildren<SkinnedMeshRenderer>();
            foreach(var mesh in meshes) { mesh.enabled=true; mesh.updateWhenOffscreen=true; }
            var original=meshes.SelectMany(m=>m.sharedMaterials).ToArray();
            var anim=avatar.GetComponent<Animator>();
            var head=anim.GetBoneTransform(HumanBodyBones.Head);
            var center=(anim.GetBoneTransform(HumanBodyBones.LeftEye).position+
                        anim.GetBoneTransform(HumanBodyBones.RightEye).position)*.5f-Vector3.up*.021f;
            var lamp=Object.FindFirstObjectByType<Light>();
            var fit=avatar.AddComponent<VertexViewFit>();
            var ink=avatar.AddComponent<VertexContourLighting>();
            ink.faceMode=VertexContourLighting.FaceMode.Silhouette;
            var cel=avatar.AddComponent<VertexCelLighting>();
            cel.noseStrength=1;
            byte[] Capture(Vector3 key,float strength) {
                lamp.transform.rotation=Quaternion.LookRotation(-key,Vector3.up);
                cel.sdfStrength=strength;
                cel.Apply(key,camera);
                ink.Apply(camera,key);
                return Stable(camera);
            }
            foreach(int yaw in new[]{0,16,45,86}) {
                var view=Quaternion.Euler(0,-yaw,0)*head.forward;
                camera.transform.position=center+view;
                camera.transform.rotation=Quaternion.LookRotation(-view,Vector3.up);
                fit.Apply(camera);
                camera.Render();
                foreach(int angle in new[]{24,-78,78,140}) {
                    var key=Quaternion.AngleAxis(-angle,head.up)*head.forward+head.up*.42f;
                    var before=Capture(key,0);
                    var after=Capture(key,1);
                    Check(!before.SequenceEqual(after),"shade response");
                    File.WriteAllBytes($"ShadeResults/Before{yaw}_{angle}.png",before);
                    File.WriteAllBytes($"ShadeResults/After{yaw}_{angle}.png",after);
                    if(yaw==0 && Mathf.Abs(angle)==78) {
                        probe.LoadImage(Read(cel.FaceTexture));
                        float delta=probe.GetPixelBilinear(.66f,.32f).g-probe.GetPixelBilinear(.34f,.32f).g;
                        Check(delta*Mathf.Sign(angle)>.06f,"UV light direction "+delta);
                        cel.sdfSoftness=.078f;
                        Check(!after.SequenceEqual(Capture(key,1)),"penumbra");
                        cel.sdfSoftness=.021f;
                        Check(after.SequenceEqual(Capture(key,1)),"penumbra reset");
                    }
                    Check(before.SequenceEqual(Capture(key,0)),"zero restore");
                }
            }
            ink.Release();
            fit.Release();
            cel.Release();
            Check(!cel.FaceTexture,"release");
            Check(original.SequenceEqual(meshes.SelectMany(m=>m.sharedMaterials)),"material restore");
        } finally { Object.DestroyImmediate(probe); Object.DestroyImmediate(avatar); }
    }
}
