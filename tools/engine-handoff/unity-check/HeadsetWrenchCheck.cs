using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;
using Skylight.VroidRuntime;
using static PortraitCheck;

public static class HeadsetWrenchCheck
{
    public static void Run()
    {
        Directory.CreateDirectory("GearResults");
        Batch(Test,"HEADSETGEAR","Assets/GearQA",1);
    }

    static void Test(string path, Camera camera)
    {
        path=path.Replace('\\','/');
        if(!AssetDatabase.LoadAssetAtPath<GameObject>(path))
            AssetDatabase.ImportAsset(path,ImportAssetOptions.ForceUpdate|ImportAssetOptions.ForceSynchronousImport);
        foreach(var pose in new[]{"Front","Grip","Tight","Side","Rear","HipSocket","Hidden","Restore"}) {
            var avatar=Object.Instantiate(AssetDatabase.LoadAssetAtPath<GameObject>(path));
            try {
                foreach(var r in avatar.GetComponentsInChildren<SkinnedMeshRenderer>()) {
                    r.enabled=true;
                    r.updateWhenOffscreen=true;
                }
                var animator=avatar.GetComponent<Animator>();
                var wrist=animator.GetBoneTransform(HumanBodyBones.LeftHand);
                var original=wrist.localRotation;
                animator.GetBoneTransform(HumanBodyBones.RightUpperArm).localRotation=Quaternion.Euler(0,0,-68);
                var rig=avatar.AddComponent<EquipmentRig>();
                rig.layers=VertexLayers.Discover(avatar);
                Check(rig.layers.Single(l=>l.id=="Wrench").parts.Length==4,"wrench parts");
                var tool=avatar.AddComponent<VertexWrench>();
                tool.travelMm=pose=="Tight"?7:0;
                tool.Apply();
                Check(Quaternion.Angle(wrist.localRotation,original)>5,"wrist grip");
                if(pose=="Hidden") rig.SetVisible("Wrench",false);
                if(pose=="HipSocket") {
                    rig.Attach("Wrench",EquipmentRig.Socket.Hips,new Vector3(-.093f,-.01f,.092f),new Vector3(-90,0,0));
                    tool.grip=false;
                    tool.Apply();
                    animator.GetBoneTransform(HumanBodyBones.LeftUpperArm).localRotation=Quaternion.Euler(0,0,56);
                }
                if(pose=="Restore") {
                    tool.Release();
                    Check(Quaternion.Angle(wrist.localRotation,original)<.01f,"release wrist");
                    tool.Apply();
                }
                bool close=pose=="Grip" || pose=="Tight" || pose=="Hidden";
                camera.orthographicSize=close ? .16f : .49f;
                var center=close?new Vector3(-.31f,1.341f,.277f):new Vector3(-.04f,1.26f,.1f);
                if(pose=="Side") center.x=0;
                var view=pose=="Side"?Vector3.left:pose=="Rear"?Vector3.back:Vector3.forward;
                camera.transform.position=center+view*1.5f;
                camera.transform.rotation=Quaternion.LookRotation(-view,Vector3.up);
                var key=new Vector3(-.32f,.5f,1);
                avatar.AddComponent<VertexIrisLighting>().Apply(camera,key);
                var cel=avatar.AddComponent<VertexCelLighting>();
                cel.headsetLids=true;
                cel.Apply(key,camera);
                File.WriteAllBytes("GearResults/"+pose+".png",Stable(camera));
            } finally { Object.DestroyImmediate(avatar); }
        }
        byte[] ReadFrame(string name)=>File.ReadAllBytes("GearResults/"+name+".png");
        Check(!ReadFrame("Grip").SequenceEqual(ReadFrame("Tight")),"adjustable jaw");
        Check(!ReadFrame("Grip").SequenceEqual(ReadFrame("Hidden")),"hide wrench");
        Check(ReadFrame("Front").SequenceEqual(ReadFrame("Restore")),"restore wrench");
    }
}
