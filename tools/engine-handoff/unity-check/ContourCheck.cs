using System.IO;
using System.Linq;
using Skylight.VroidRuntime;
using UnityEditor;
using UnityEngine;
using static PortraitCheck;

public static class ContourCheck
{
    public static void Run()
    {
        Directory.CreateDirectory("InkResults");
        Batch(Each,"CONTOUR","Assets/InkQA",2);
    }

    static void Each(string file,Camera camera)
    {
        var name=Path.GetFileNameWithoutExtension(file);
        Check(name=="Before" || name=="Contour","expected Before and Contour");
        string path=file.Replace('\\','/');
        var prefab=AssetDatabase.LoadAssetAtPath<GameObject>(path);
        if (!prefab) {
            AssetDatabase.ImportAsset(path,ImportAssetOptions.ForceUpdate|ImportAssetOptions.ForceSynchronousImport);
            prefab=AssetDatabase.LoadAssetAtPath<GameObject>(path);
        }
        Check(prefab,path);
        var avatar=Object.Instantiate(prefab);
        try {
            var animator=avatar.GetComponent<Animator>();
            var eye=(animator.GetBoneTransform(HumanBodyBones.LeftEye).position+
                     animator.GetBoneTransform(HumanBodyBones.RightEye).position)*.5f;
            var meshes=avatar.GetComponentsInChildren<SkinnedMeshRenderer>();
            foreach(var r in meshes) { r.enabled=true; r.updateWhenOffscreen=true; }
            var materials=meshes.SelectMany(m=>m.sharedMaterials).ToArray();
            var dir=avatar.transform.forward;
            var side=avatar.transform.right;
            var ink=name=="Contour"?avatar.AddComponent<VertexContourLighting>():null;
            var cel=avatar.AddComponent<VertexCelLighting>();
            byte[] Save(string label)
            {
                var image=Stable(camera);
                File.WriteAllBytes("InkResults/"+label+".png",image);
                return image;
            }
            foreach(string view in new[]{"Front","Turn","Side","High","Rear","Near","Far","Backlight","Left","Right"}) {
                camera.orthographic=view!="Near" && view!="Far";
                camera.fieldOfView=25;
                camera.orthographicSize=view=="Near"?.114f:.163f;
                camera.farClipPlane=10;
                var focus=eye-Vector3.up*(view=="Far"?.39f:.01f);
                float yaw=view switch { "Turn"=>36,"Side"=>83,"Rear"=>145,_=>0 };
                var aim=Quaternion.AngleAxis(yaw,Vector3.up)*dir;
                if(view=="High") aim=(aim+.48f*Vector3.up).normalized;
                camera.transform.position=focus+aim*(view=="Far"?4.7f:view=="Near"?.61f:1f);
                camera.transform.rotation=Quaternion.LookRotation(-aim,Vector3.up);
                var key=view switch { "Backlight"=>-dir,"Left"=>side,"Right"=>-side,_=>dir+.26f*Vector3.up };
                var initial=Save(name+view);
                if (view=="Front" || view=="Turn") {
                    cel.Apply(key);
                    var shaded=Save(name+"Cel"+view);
                    if (ink) {
                        ink.Apply(camera,key);
                        var both=Save("LiveCel"+view);
                        Check(!shaded.SequenceEqual(both),"cel plus contour");
                        ink.Release();
                        Check(shaded.SequenceEqual(Stable(camera)),"restore cel");
                        cel.Release();
                        ink.Apply(camera,key);
                        cel.Apply(key);
                        Check(both.SequenceEqual(Stable(camera)),"bind order");
                        cel.Release();
                        ink.Release();
                    }
                    cel.Release();
                    Check(initial.SequenceEqual(Stable(camera)),"restore both");
                }
                if (!ink) continue;
                ink.Apply(camera,key);
                var result=Save("Live"+view);
                Check(!initial.SequenceEqual(result),"visible "+view);
                if (view=="Front") {
                    ink.lashInk=0;
                    ink.Apply(camera,key);
                    Check(!result.SequenceEqual(Stable(camera)),"lash response");
                    ink.lashInk=.6f;
                    ink.Apply(camera,-dir);
                    Check(!result.SequenceEqual(Stable(camera)),"backlight");
                    ink.Apply(camera,side);
                    var left=Stable(camera);
                    ink.Apply(camera,-side);
                    Check(!left.SequenceEqual(Stable(camera)),"cheek lighting");
                    ink.Apply(camera,key);
                    Check(result.SequenceEqual(Stable(camera)),"repeat");
                }
                if (view=="Far" || view=="Near") {
                    ink.distanceCompensation=0;
                    ink.Apply(camera,key);
                    Check(!result.SequenceEqual(Stable(camera)),"distance response");
                    ink.distanceCompensation=.78f;
                }
                ink.Release();
                Check(initial.SequenceEqual(Stable(camera)),"restore "+view);
                Check(materials.SequenceEqual(meshes.SelectMany(r=>r.sharedMaterials)),"shared materials");
            }
            camera.orthographic=true;
            Debug.Log("CONTOUR_PASS "+name);
        }
        finally { Object.DestroyImmediate(avatar); }
    }
}
