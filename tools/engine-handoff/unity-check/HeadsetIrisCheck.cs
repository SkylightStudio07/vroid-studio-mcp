using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;
using Skylight.VroidRuntime;
using static PortraitCheck;

public static class HeadsetIrisCheck
{
    public static void Run()
    {
        Directory.CreateDirectory("IrisResults");
        Batch(Compare,"HEADSETIRIS","Assets/MotionQA",1);
    }

    static void Compare(string path, Camera camera)
    {
        path=path.Replace('\\','/');
        if (!AssetDatabase.LoadAssetAtPath<GameObject>(path))
            AssetDatabase.ImportAsset(path,ImportAssetOptions.ForceUpdate|ImportAssetOptions.ForceSynchronousImport);
        Capture(path,camera,0,0,0,24,0,"Warmup");
        Capture(path,camera,0,0,0,24,0,"Front");
        Capture(path,camera,32,0,0,24,0,"Turn");
        Capture(path,camera,0,23,0,24,0,"High");
        Capture(path,camera,0,-30,0,24,0,"Low");
        Capture(path,camera,0,0,-6,24,0,"Left");
        Capture(path,camera,0,0,6,24,0,"Right");
        Capture(path,camera,0,0,0,-78,0,"West");
        Capture(path,camera,0,0,0,78,0,"East");
        Capture(path,camera,0,0,0,140,0,"Backlit");
        Capture(path,camera,0,0,0,24,52,"Half");
        Capture(path,camera,0,0,0,24,100,"Closed");
        Capture(path,camera,32,0,0,24,100,"ClosedTurn");
        foreach(var expression in new[]{"Signature","Smirk","TalkWarm"})
            Capture(path,camera,0,0,6,24,100,expression+"Closed");
    }

    static void Capture(string path, Camera camera, int yaw, int pitch, int gaze, int angle, int blink, string label)
    {
        // Avoid reusing a previous pose's skinning buffer in one editor tick.
        var avatar=Object.Instantiate(AssetDatabase.LoadAssetAtPath<GameObject>(path));
        try {
            camera.renderingPath=RenderingPath.Forward;
            camera.orthographicSize=.094f;
            var meshes=avatar.GetComponentsInChildren<SkinnedMeshRenderer>();
            foreach(var mesh in meshes) { mesh.enabled=true; mesh.updateWhenOffscreen=true; }
            var original=meshes.SelectMany(m=>m.sharedMaterials).ToArray();
            var anim=avatar.GetComponent<Animator>();
            var head=anim.GetBoneTransform(HumanBodyBones.Head);
            var center=(anim.GetBoneTransform(HumanBodyBones.LeftEye).position+
                        anim.GetBoneTransform(HumanBodyBones.RightEye).position)*.5f;
            var lamp=Object.FindFirstObjectByType<Light>();
            var fit=avatar.AddComponent<VertexViewFit>();
            var ink=avatar.AddComponent<VertexContourLighting>();
            ink.faceMode=VertexContourLighting.FaceMode.Silhouette;
            var cel=avatar.AddComponent<VertexCelLighting>();
            cel.noseStrength=1;
            cel.sdfStrength=1;
            var hair=avatar.AddComponent<VertexHeadsetHair>();
            var face=meshes.Single(r=>r.sharedMesh.GetBlendShapeIndex("VertexViewHigh")>=0);
            var iris=avatar.AddComponent<VertexIrisLighting>();
            var key=Quaternion.AngleAxis(-angle,head.up)*head.forward+head.up*.91f;
            lamp.transform.rotation=Quaternion.LookRotation(-key,Vector3.up);
            var view=head.rotation*Quaternion.Euler(-pitch,-yaw,0)*Vector3.forward;
            camera.transform.position=center+view;
            camera.transform.rotation=Quaternion.LookRotation(-view,head.up);
            foreach(var bone in new[]{HumanBodyBones.LeftEye,HumanBodyBones.RightEye})
                anim.GetBoneTransform(bone).localRotation*=Quaternion.Euler(0,-gaze,0);
            string closure=label.EndsWith("Closed") && label!="Closed" ? label : "Fcl_EYE_Close";
            face.SetBlendShapeWeight(face.sharedMesh.GetBlendShapeIndex(closure),blink);
            fit.Apply(camera);
            cel.Apply(key,camera);
            ink.Apply(camera,key);
            hair.Apply(camera,key);
            camera.Render();
            var before=Stable(camera);
            iris.Apply(camera,key);
            var atlas=iris.IrisTexture;
            Check(atlas && atlas.width==2048 && atlas.height==1024,"Headset atlas");
            var after=Stable(camera);
            Check(before.SequenceEqual(after)==(blink==100),"iris visibility "+label);
            if(label=="Front") {
                iris.Apply(camera,key);
                Check(atlas==iris.IrisTexture,"reuse");
                iris.gloss=0;
                iris.Apply(camera,key);
                Check(!after.SequenceEqual(Stable(camera)),"gloss");
                iris.gloss=.95f;
                iris.Apply(camera,key);
                Check(after.SequenceEqual(Stable(camera)),"gloss reset");
            }
            if(label!="Warmup") {
                File.WriteAllBytes($"IrisResults/Before{label}.png",before);
                File.WriteAllBytes($"IrisResults/After{label}.png",after);
            }
            iris.Release();
            Check(!iris.IrisTexture && before.SequenceEqual(Stable(camera)),"iris restore "+label);
            hair.Release();
            ink.Release();
            fit.Release();
            cel.Release();
            Check(original.SequenceEqual(meshes.SelectMany(m=>m.sharedMaterials)),"material restore");
        } finally { Object.DestroyImmediate(avatar); }
    }
}
