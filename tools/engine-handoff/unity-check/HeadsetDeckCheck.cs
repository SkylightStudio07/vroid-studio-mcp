using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;
using Skylight.VroidRuntime;
using static PortraitCheck;

public static class HeadsetDeckCheck
{
    public static void Run() => Verify(false);
    public static void RunFlow() => Verify(true);

    static void Verify(bool flow)
    {
        Directory.CreateDirectory("DeckResults");
        Batch((path,cam)=>Compare(path,cam,flow),"HEADSETDECK","Assets/DeckQA",2);
        foreach (int yaw in new[]{0,90,135,180,-90}) {
            var before=File.ReadAllBytes($"DeckResults/Before{yaw}.png");
            var after=File.ReadAllBytes($"DeckResults/Portrait{yaw}.png");
            Check(!before.SequenceEqual(after),"visible ponytail change "+yaw);
        }
        Debug.Log(flow?"HEADSETFLOW_COMPARE_PASS":"HEADSETDECK_COMPARE_PASS");
    }

    static void CheckBinding(SkinnedMeshRenderer renderer)
    {
        var baked=new Mesh();
        try {
            renderer.BakeMesh(baked);
            var rest=baked.vertices;
            var materials=renderer.sharedMaterials;
            foreach (var (stem,part) in new[]{("VH_Long_Wave","Windfall"),("VH_Underflow","Undercurl"),("VH_Outer_Wave","Breeze")}) {
                int slot=System.Array.FindIndex(materials,m=>m.name.Contains(part+"_Body"));
                Check(slot>=0,part+" material");
                var indices=renderer.sharedMesh.GetIndices(slot).Distinct().ToArray();
                var bone=renderer.bones.Single(b=>b && b.name==stem+"_05");
                var original=bone.localRotation;
                bone.localRotation*=Quaternion.Euler(0,0,9);
                renderer.BakeMesh(baked);
                var posed=baked.vertices;
                var moved=indices.Count(i=>(posed[i]-rest[i]).sqrMagnitude>.000004f);
                Check(moved>100,stem+" skin binding");
                Debug.Log(stem+" displaced vertices "+moved);
                bone.localRotation=original;
                renderer.BakeMesh(baked);
                Check(baked.vertices.Zip(rest,(a,b)=>(a-b).sqrMagnitude).Max()<1e-10f,stem+" skin restore");
            }
        } finally { Object.DestroyImmediate(baked); }
    }

    static void Compare(string path,Camera camera,bool flow)
    {
        path=path.Replace('\\','/');
        if (!AssetDatabase.LoadAssetAtPath<GameObject>(path))
            AssetDatabase.ImportAsset(path,ImportAssetOptions.ForceUpdate|ImportAssetOptions.ForceSynchronousImport);
        var avatar=Object.Instantiate(AssetDatabase.LoadAssetAtPath<GameObject>(path));
        try {
            camera.renderingPath=RenderingPath.Forward;
            camera.orthographicSize=.635f;
            var meshes=avatar.GetComponentsInChildren<SkinnedMeshRenderer>();
            foreach(var mesh in meshes) { mesh.enabled=true; mesh.updateWhenOffscreen=true; }
            var original=meshes.SelectMany(m=>m.sharedMaterials).ToArray();
            var anim=avatar.GetComponent<Animator>();
            var head=anim.GetBoneTransform(HumanBodyBones.Head);
            var center=new Vector3(0,1.202f,0);
            var lamp=Object.FindFirstObjectByType<Light>();
            var fit=avatar.AddComponent<VertexViewFit>();
            var ink=avatar.AddComponent<VertexContourLighting>();
            ink.faceMode=VertexContourLighting.FaceMode.Silhouette;
            var cel=avatar.AddComponent<VertexCelLighting>();
            cel.noseStrength=1;
            cel.sdfStrength=1;
            cel.headsetLids=true;
            var hair=avatar.AddComponent<VertexHeadsetHair>();
            var iris=avatar.AddComponent<VertexIrisLighting>();
            var key=Quaternion.AngleAxis(-24,head.up)*head.forward+head.up*.91f;
            lamp.transform.rotation=Quaternion.LookRotation(-key,Vector3.up);
            var accessories=meshes.Single(m=>m.sharedMaterials.Any(mat=>mat.name.Contains("Windfall_Body")));
            CheckBinding(accessories);
            bool shaded=flow && Path.GetFileNameWithoutExtension(path)=="Portrait";
            if(shaded) {
                var uv=accessories.sharedMesh.uv2;
                var materials=accessories.sharedMaterials;
                for(int i=0;i<materials.Length;i++) {
                    if(!new[]{"_Windfall_","_Undercurl_","_Breeze_"}.Any(materials[i].name.Contains)) continue;
                    var indices=accessories.sharedMesh.GetIndices(i);
                    Check(uv.Length==accessories.sharedMesh.vertexCount &&
                        indices.Any(j=>uv[j].x>.7f) && indices.Any(j=>uv[j].x<.2f),"cavity "+i);
                }
                hair.plumeStrength=1;
            }
            foreach(int yaw in new[]{0,90,135,180,-90}) {
                var view=head.rotation*Quaternion.Euler(0,-yaw,0)*Vector3.forward;
                camera.transform.position=center+view;
                camera.transform.rotation=Quaternion.LookRotation(-view,head.up);
                fit.Apply(camera);
                cel.Apply(key,camera);
                ink.Apply(camera,key);
                hair.Apply(camera,key);
                iris.Apply(camera,key);
                Check(iris.IrisTexture,"iris texture");
                var image=Stable(camera);
                if(shaded && yaw==180) {
                    hair.plumeStrength=0;
                    hair.Apply(camera,key);
                    var plain=Stable(camera);
                    Check(!plain.SequenceEqual(image),"plume off");
                    File.WriteAllBytes("DeckResults/Geometry180.png",plain);
                    hair.plumeStrength=1;
                    hair.Apply(camera,key);
                    Check(Stable(camera).SequenceEqual(image),"plume restore");
                }
                File.WriteAllBytes("DeckResults/"+Path.GetFileNameWithoutExtension(path)+yaw+".png",image);
            }
            iris.Release();
            hair.Release();
            ink.Release();
            fit.Release();
            cel.Release();
            Check(original.SequenceEqual(meshes.SelectMany(m=>m.sharedMaterials)),"material restore");
        } finally { Object.DestroyImmediate(avatar); }
    }
}
