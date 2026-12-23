using System.IO;
using System.Linq;
using Skylight.VroidRuntime;
using UnityEditor;
using UnityEngine;
using static PortraitCheck;
using Reaction = Skylight.VroidRuntime.VertexExpressionMotion.Reaction;

public static class MotionCheck
{
    public static void Run()
    {
        Directory.CreateDirectory("MotionResults");
        Batch(CheckClip,"MOTION","Assets/MotionQA",1);
    }

    static void CheckClip(string path,Camera camera)
    {
        path=path.Replace('\\','/');
        var prefab=AssetDatabase.LoadAssetAtPath<GameObject>(path);
        if(!prefab) {
            AssetDatabase.ImportAsset(path,ImportAssetOptions.ForceUpdate|ImportAssetOptions.ForceSynchronousImport);
            prefab=AssetDatabase.LoadAssetAtPath<GameObject>(path);
        }
        Check(prefab,"Headset portrait");
        var avatar=Object.Instantiate(prefab);
        try {
            var anim=avatar.GetComponent<Animator>();
            var head=anim.GetBoneTransform(HumanBodyBones.Head);
            var l=anim.GetBoneTransform(HumanBodyBones.LeftEye);
            var r=anim.GetBoneTransform(HumanBodyBones.RightEye);
            var h0=head.localRotation;
            var l0=l.localRotation;
            var r0=r.localRotation;
            var meshes=avatar.GetComponentsInChildren<SkinnedMeshRenderer>();
            foreach(var m in meshes) {m.enabled=true;m.updateWhenOffscreen=true;}
            var face=meshes.Single(m=>m.sharedMesh.GetBlendShapeIndex("SignatureClosed")>=0);
            var aim=Quaternion.Euler(-3,-10,0)*avatar.transform.forward;
            camera.transform.position=(l.position+r.position)*.5f+aim-Vector3.up*.021f;
            camera.transform.rotation=Quaternion.LookRotation(-aim,Vector3.up);
            camera.orthographicSize=.168f;
            var motion=avatar.AddComponent<VertexExpressionMotion>();
            var cel=avatar.AddComponent<VertexCelLighting>();
            cel.noseStrength=1;
            var ink=avatar.AddComponent<VertexContourLighting>();
            var fit=avatar.AddComponent<VertexViewFit>();
            var key=avatar.transform.forward+Vector3.up*.3f;
            int Index(string n)=>face.sharedMesh.GetBlendShapeIndex(n);
            float Weight(string n)=>face.GetBlendShapeWeight(Index(n))*.01f;
            byte[] Capture() {
                fit.Apply(camera);
                // Refresh skinned hair before the UV shadow pass in this editor tick.
                camera.Render();
                cel.Apply(key,camera);
                ink.Apply(camera,key);
                return Posed(camera,face);
            }
            // Warm up the shaders before testing the unchanged pose.
            Capture();
            var start=Capture();
            File.WriteAllBytes("MotionResults/Rest.png",start);
            using var traces=new StreamWriter("MotionResults/Samples.jsonl");
            foreach(Reaction id in System.Enum.GetValues(typeof(Reaction))) {
                var clip=VertexExpressionMotion.GetClip(id);
                var name=clip.expression;
                motion.Play(id);
                motion.loop=false;
                for(int frame=0;frame<=Mathf.RoundToInt(clip.duration*60);frame++) {
                    float t=frame/60f;
                    var f=clip.Sample(t);
                    motion.Apply(id,t);
                    Check(Mathf.Abs(Weight(name)+Weight(name+"Closed")-f.strength)<.0001f,"smile amplitude");
                    Check(Mathf.Abs(Weight("Fcl_EYE_Close")+Weight(name+"Closed")-f.blink)<.0001f,"closure");
                    Check(Mathf.Abs(Weight("Fcl_MTH_A")-f.strength*f.speech)<.0001f,"speech");
                    Check(Quaternion.Angle(l0*Quaternion.Euler(0,-f.gaze,0),l.localRotation)<.08f,"gaze");
                    traces.WriteLine(JsonUtility.ToJson(f));
                }
                for(int j=0;j<clip.marks.Length;j++) {
                    var t=clip.marks[j];
                    motion.Apply(id,t);
                    var pixels=Capture();
                    bool neutral=j==0||j==clip.marks.Length-1;
                    File.WriteAllBytes($"MotionResults/Unity-{(int)id}-{j}.png",pixels);
                    Check(start.SequenceEqual(pixels)==neutral,"pose "+name+" "+j);
                    if(clip.Sample(t).blink>.99f)
                        Check(face.GetBlendShapeWeight(69)==0 && face.GetBlendShapeWeight(70)==0,"socket");
                }
                motion.Tick(clip.duration+.12f);
                Check(!motion.playing && motion.seconds==clip.duration,"stop");
                motion.loop=true;
                motion.Play(id);
                motion.Tick(clip.duration+.125f);
                Check(Mathf.Abs(motion.seconds-.125f)<.0001f,"wrap");
            }
            motion.Release();
            fit.Release();
            Check(head.localRotation==h0 && l.localRotation==l0 && r.localRotation==r0,"restore rotations");
            Check(start.SequenceEqual(Capture()),"restore face");
            var views=new (float yaw,float pitch)[] {
                (0,0),(-32,0),(32,0),(85,0),(0,23),(0,-15),(0,-30),(32,-25)
            };
            for(int i=0;i<views.Length;i++) {
                var (yaw,pitch)=views[i];
                var direction=Quaternion.Euler(-pitch,-yaw,0)*avatar.transform.forward;
                camera.transform.position=(l.position+r.position)*.5f+direction-Vector3.up*.021f;
                camera.transform.rotation=Quaternion.LookRotation(-direction,Vector3.up);
                var pixels=Capture();
                Check(pixels.SequenceEqual(Capture()) && pixels.SequenceEqual(Capture()),"angle "+i);
                File.WriteAllBytes($"MotionResults/Angle-{i+1}.png",pixels);
            }
            face.SetBlendShapeWeight(Index("Signature"),22);
            motion.Apply(Reaction.Smirk,1);
            motion.Release();
            Check(Mathf.Abs(Weight("Signature")-.22f)<.0001f,"restore expression");
            fit.Release();
            ink.Release();
            cel.Release();
        }
        finally { Object.DestroyImmediate(avatar); }
    }
}
