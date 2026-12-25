using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;
using Skylight.VroidRuntime;
using static PortraitCheck;

public static class HairCheck
{
    public static void Run()
    {
        Directory.CreateDirectory("HairResults");
        Batch(Compare,"HAIR","Assets/MotionQA",1);
    }

    static void Compare(string path, Camera camera)
    {
        path=path.Replace('\\','/');
        if (!AssetDatabase.LoadAssetAtPath<GameObject>(path))
            AssetDatabase.ImportAsset(path,ImportAssetOptions.ForceUpdate|ImportAssetOptions.ForceSynchronousImport);
        var avatar=Object.Instantiate(AssetDatabase.LoadAssetAtPath<GameObject>(path));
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
            cel.sdfStrength=1;
            var hair=avatar.AddComponent<VertexHeadsetHair>();
            int Buffers()=>camera.GetCommandBuffers(CameraEvent.AfterForwardOpaque).Length;
            int count=Buffers();
            byte[] Capture(Vector3 key,float strength) {
                lamp.transform.rotation=Quaternion.LookRotation(-key,Vector3.up);
                cel.Apply(key,camera);
                ink.Apply(camera,key);
                hair.strength=strength;
                hair.Apply(camera,key);
                Check(Buffers()==count+(strength>0?2:1),"unexpected buffer count");
                return Stable(camera);
            }
            foreach(int yaw in new[]{0,16,45,86,145,180}) {
                var view=Quaternion.Euler(0,-yaw,0)*head.forward;
                camera.transform.position=center+view+head.up*.047f;
                camera.transform.rotation=Quaternion.LookRotation(-view,Vector3.up);
                camera.orthographicSize=yaw>=145?.34f:.204f;
                fit.Apply(camera);
                camera.Render();
                foreach(int angle in new[]{24,-78,140}) {
                    var key=Quaternion.AngleAxis(-angle,head.up)*head.forward+head.up*.91f;
                    var before=Capture(key,0);
                    var after=Capture(key,.95f);
                    Check(!before.SequenceEqual(after),"hair response "+yaw);
                    File.WriteAllBytes($"HairResults/Before{yaw}_{angle}.png",before);
                    File.WriteAllBytes($"HairResults/After{yaw}_{angle}.png",after);
                    if(yaw==0 && angle==24) {
                        hair.halfWidth=.009f;
                        Check(!after.SequenceEqual(Capture(key,.95f)),"width");
                        hair.halfWidth=.0049f;
                        hair.shine=0;
                        Check(!after.SequenceEqual(Capture(key,.95f)),"shine");
                        hair.shine=.94f;
                        Check(after.SequenceEqual(Capture(key,.95f)),"reset");
                        hair.Release();
                        Check(Buffers()==count+1,"release");
                        Check(after.SequenceEqual(Capture(key,.95f)),"rebind");
                    }
                    Check(before.SequenceEqual(Capture(key,0)),"zero restore");
                }
            }
            hair.Release();
            ink.Release();
            fit.Release();
            cel.Release();
            Check(!cel.FaceTexture,"release");
            Check(original.SequenceEqual(meshes.SelectMany(m=>m.sharedMaterials)),"material restore");
        } finally { Object.DestroyImmediate(avatar); }
    }
}
