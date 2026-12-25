using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;
using Skylight.VroidRuntime;
using static PortraitCheck;

public static class TiltCheck
{
    static readonly (int,int)[] Angles={(0,0),(45,0),(0,23),(32,23),(0,-15),(0,-30),(32,-25),(0,-35)};

    public static void Run()
    {
        Directory.CreateDirectory("TiltResults");
        Batch(Compare,"TILT","Assets/TiltQA",2);
    }

    static void Compare(string path, Camera camera)
    {
        path=path.Replace('\\','/');
        if (!AssetDatabase.LoadAssetAtPath<GameObject>(path))
            AssetDatabase.ImportAsset(path,ImportAssetOptions.ForceUpdate|ImportAssetOptions.ForceSynchronousImport);
        // Prime the material and camera state before comparing imported assets.
        Capture(path,camera,0,0);
        foreach(var (yaw,pitch) in Angles) {
            var bytes=Capture(path,camera,yaw,pitch);
            var file=Path.GetFileNameWithoutExtension(path);
            File.WriteAllBytes($"TiltResults/{file}_{yaw}_{pitch}.png",bytes);
        }
    }

    static byte[] Capture(string path, Camera camera, int yaw, int pitch)
    {
        // Avoid reusing a previous pose's skinning buffer in one editor tick.
        var avatar=Object.Instantiate(AssetDatabase.LoadAssetAtPath<GameObject>(path));
        try {
            camera.renderingPath=RenderingPath.Forward;
            camera.orthographicSize=.132f;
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
            var face=meshes.Single(r=>r.sharedMesh.GetBlendShapeIndex("VertexViewHigh")>=0);
            int high=face.sharedMesh.GetBlendShapeIndex("VertexViewHigh");
            int low=face.sharedMesh.GetBlendShapeIndex("VertexViewLow");
            var key=Quaternion.AngleAxis(-24,head.up)*head.forward+head.up*.91f;
            lamp.transform.rotation=Quaternion.LookRotation(-key,Vector3.up);
            var view=head.rotation*Quaternion.Euler(-pitch,-yaw,0)*Vector3.forward;
            camera.transform.position=center+view;
            camera.transform.rotation=Quaternion.LookRotation(-view,head.up);
            fit.Apply(camera);
            Check((face.GetBlendShapeWeight(high)>.01f)==(pitch>0),"high weight");
            Check((face.GetBlendShapeWeight(low)>.01f)==(pitch<0),"low weight");
            cel.Apply(key,camera);
            ink.Apply(camera,key);
            hair.Apply(camera,key);
            camera.Render();
            var bytes=Stable(camera);
            hair.Release();
            ink.Release();
            fit.Release();
            cel.Release();
            Check(original.SequenceEqual(meshes.SelectMany(m=>m.sharedMaterials)),"material restore");
            return bytes;
        } finally { Object.DestroyImmediate(avatar); }
    }
}
