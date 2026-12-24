using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;
using Skylight.VroidRuntime;
using static PortraitCheck;
using Mode = Skylight.VroidRuntime.VertexContourLighting.FaceMode;

public static class OutlineCheck
{
    public static void Run()
    {
        Directory.CreateDirectory("EdgeResults");
        Batch(Compare,"OUTLINE","Assets/MotionQA",1);
    }

    static void Compare(string path,Camera camera)
    {
        path=path.Replace('\\','/');
        if (!AssetDatabase.LoadAssetAtPath<GameObject>(path))
            AssetDatabase.ImportAsset(path,ImportAssetOptions.ForceUpdate|ImportAssetOptions.ForceSynchronousImport);
        var avatar=Object.Instantiate(AssetDatabase.LoadAssetAtPath<GameObject>(path));
        try {
            camera.renderingPath=RenderingPath.Forward;
            camera.orthographicSize=.168f;
            var meshes=avatar.GetComponentsInChildren<SkinnedMeshRenderer>();
            foreach(var mesh in meshes) { mesh.enabled=true;mesh.updateWhenOffscreen=true; }
            var original=meshes.SelectMany(m=>m.sharedMaterials).ToArray();
            var anim=avatar.GetComponent<Animator>();
            var left=anim.GetBoneTransform(HumanBodyBones.LeftEye);
            var right=anim.GetBoneTransform(HumanBodyBones.RightEye);
            var center=(left.position+right.position)*.5f-Vector3.up*.021f;
            var key=avatar.transform.forward+Vector3.up*.3f;
            var fit=avatar.AddComponent<VertexViewFit>();
            var ink=avatar.AddComponent<VertexContourLighting>();
            var cel=avatar.AddComponent<VertexCelLighting>();
            cel.noseStrength=1;
            var motion=avatar.AddComponent<VertexExpressionMotion>();
            int Buffers()=>camera.GetCommandBuffers(CameraEvent.AfterForwardOpaque).Length;
            int count=Buffers();
            byte[] Capture(Mode mode) {
                ink.faceMode=mode;
                ink.Apply(camera,key);
                Check(Buffers()==count+(mode==Mode.Silhouette?1:0),"command buffer lifetime");
                return Stable(camera);
            }
            foreach(int yaw in new[]{14,-14,0,32,45,86}) {
                if(yaw==45) motion.Apply(VertexExpressionMotion.Reaction.Smirk,1.7f);
                var view=Quaternion.Euler(0,-yaw,0)*avatar.transform.forward;
                camera.transform.position=center+view;
                camera.transform.rotation=Quaternion.LookRotation(-view,Vector3.up);
                fit.Apply(camera);
                camera.Render();
                cel.Apply(key,camera);
                var stock=Capture(Mode.MToon);
                var bare=Capture(Mode.Bare);
                var edge=Capture(Mode.Silhouette);
                Check(!stock.SequenceEqual(bare) && !bare.SequenceEqual(edge) && !edge.SequenceEqual(stock),"modes "+yaw);
                File.WriteAllBytes($"EdgeResults/Stock{yaw}.png",stock);
                File.WriteAllBytes($"EdgeResults/Bare{yaw}.png",bare);
                File.WriteAllBytes($"EdgeResults/Edge{yaw}.png",edge);
                var cheek=ink.cheekWidth;
                var chin=ink.chinWidth;
                ink.cheekWidth=ink.chinWidth=0;
                Check(bare.SequenceEqual(Capture(Mode.Silhouette)),"zero widths "+yaw);
                ink.cheekWidth=cheek;ink.chinWidth=chin;
                Check(edge.SequenceEqual(Capture(Mode.Silhouette)),"width restore "+yaw);
                if(yaw==14) {
                    ink.jawPressure=1;
                    var full=Capture(Mode.Silhouette);
                    Check(!edge.SequenceEqual(full),"jaw pressure");
                    File.WriteAllBytes("EdgeResults/Pressure14.png",full);
                    ink.jawPressure=.2f;
                    var color=ink.cheekColor;
                    ink.cheekColor=Color.green;
                    Check(!edge.SequenceEqual(Capture(Mode.Silhouette)),"cheek color");
                    ink.cheekColor=color;
                }
                if(yaw==86) {
                    ink.noseWidth=2;
                    Check(!edge.SequenceEqual(Capture(Mode.Silhouette)),"profile nose");
                    ink.noseWidth=0; ink.lipWidth=2;
                    Check(!edge.SequenceEqual(Capture(Mode.Silhouette)),"profile lip");
                    ink.lipWidth=0;
                }
                Check(stock.SequenceEqual(Capture(Mode.MToon)),"MToon restore "+yaw);
                if(yaw==45) motion.Release();
            }
            Capture(Mode.Silhouette);
            ink.Release();
            fit.Release();
            cel.Release();
            Check(Buffers()==count,"release");
            Check(original.SequenceEqual(meshes.SelectMany(m=>m.sharedMaterials)),"material restore");
        } finally { Object.DestroyImmediate(avatar); }
    }
}
