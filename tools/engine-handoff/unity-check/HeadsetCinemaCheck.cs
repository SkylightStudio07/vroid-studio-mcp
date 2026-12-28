using System.IO;
using System.Linq;
using Skylight.VroidRuntime;
using UnityEditor;
using UnityEngine;
using static PortraitCheck;

public static class HeadsetCinemaCheck
{
    public static void Run()
    {
        Directory.CreateDirectory("CinemaResults");
        Batch(Test,"CINEMA","Assets/GearQA",1);
    }

    static bool toon;
    public static void RunToon()
    {
        Directory.CreateDirectory("ToonResults");
        toon=true;
        try { Batch(Test,"TOON","Assets/GearQA",1); }
        finally { toon=false; }
    }

    static void Test(string path, Camera camera)
    {
        var avatar=Object.Instantiate(AssetDatabase.LoadAssetAtPath<GameObject>(path.Replace('\\','/')));
        try {
            foreach(var r in avatar.GetComponentsInChildren<SkinnedMeshRenderer>()) {
                r.enabled=true;
                r.updateWhenOffscreen=true;
            }
            var animator=avatar.GetComponent<Animator>();
            animator.GetBoneTransform(HumanBodyBones.RightUpperArm).localRotation=Quaternion.Euler(0,0,-68);
            avatar.AddComponent<VertexWrench>().Apply();
            camera.backgroundColor=new Color(.12f,.19f,.255f);
            camera.orthographicSize=.327f;
            var center=new Vector3(-.064f,1.412f,.1f);
            var view=Quaternion.Euler(-5,16,0)*Vector3.forward;
            camera.transform.position=center+view*1.5f;
            camera.transform.rotation=Quaternion.LookRotation(-view,Vector3.up);
            var key=new Vector3(-.42f,.5f,1);
            avatar.AddComponent<VertexIrisLighting>().Apply(camera,key);
            var cel=avatar.AddComponent<VertexCelLighting>();
            cel.headsetLids=true;
            cel.Apply(key,camera);
            var original=Stable(camera);
            if (toon) {
                File.WriteAllBytes("ToonResults/Before.png",original);
                var layer=avatar.AddComponent<VertexToon>();
                layer.Apply(camera);
                Debug.Log("TOON_SLOTS "+string.Join(",",layer.slots));
                Check(layer.slots.All(n=>n>0),"material groups");
                foreach(var group in new[]{"Skin","Hair","Fabric","Toon"}) {
                    layer.skin=group=="Skin" || group=="Toon" ? .78f : 0;
                    layer.hair=group=="Hair" || group=="Toon" ? .82f : 0;
                    layer.fabric=group=="Fabric" || group=="Toon" ? .88f : 0;
                    layer.Apply(camera);
                    var shot=Stable(camera);
                    File.WriteAllBytes("ToonResults/"+group+".png",shot);
                    Check(!original.SequenceEqual(shot),"toon "+group);
                }
                layer.enabled=false;
                Check(Stable(camera).SequenceEqual(original),"restore toon");
                return;
            }
            File.WriteAllBytes("CinemaResults/Before.png",original);
            var grade=camera.gameObject.AddComponent<VertexCinema>();
            byte[] prior=original;
            foreach(var mode in new[]{VertexCinema.Grade.Studio,VertexCinema.Grade.Dusk,VertexCinema.Grade.Night}) {
                grade.preset=mode;
                var image=Stable(camera);
                Check(!image.SequenceEqual(prior) && !image.SequenceEqual(original),"grade "+mode);
                File.WriteAllBytes("CinemaResults/"+mode+".png",image);
                prior=image;
            }
            grade.enabled=false;
            Check(Stable(camera).SequenceEqual(original),"restore camera");
        } finally { Object.DestroyImmediate(avatar); }
    }
}
