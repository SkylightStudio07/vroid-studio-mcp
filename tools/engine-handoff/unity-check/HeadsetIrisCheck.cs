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
        Batch((path,camera)=>Compare(path,camera,false),"HEADSETIRIS","Assets/MotionQA",1);
    }

    public static void RunLids()
    {
        Directory.CreateDirectory("LidResults");
        Batch((path,camera)=>Compare(path,camera,true),"HEADSETLIDS","Assets/MotionQA",1);
    }

    public static void RunAperture() => RunPair("Aperture");
    public static void RunGold() => RunPair("Gold");
    public static void RunLashes() => RunPair("Lashes");
    public static void RunAnchor() => RunPair("Anchor");
    public static void RunInk() => RunPair("Ink");

    static void RunPair(string mode)
    {
        string folder=mode+"Results";
        string label="HEADSET"+mode.ToUpperInvariant();
        Directory.CreateDirectory(folder);
        Batch((path,camera)=>Compare(path,camera,true),label,"Assets/"+mode+"QA",2);
        var files=Directory.GetFiles(folder,"Before*.png");
        Check(files.Length==(mode=="Anchor" || mode=="Lashes" || mode=="Gold" ? 22 : 16),"incomplete comparison");
        foreach(var file in files) {
            var other=Path.Combine(folder,"Portrait"+Path.GetFileName(file).Substring(6));
            var a=new Texture2D(2,2);
            var b=new Texture2D(2,2);
            try {
                Check(a.LoadImage(File.ReadAllBytes(file)) && b.LoadImage(File.ReadAllBytes(other)),"decode");
                var pixels=a.GetPixels32();
                var next=b.GetPixels32();
                Check(pixels.Length==next.Length,"frame size");
                int count=0, peak=0;
                for(int i=0;i<pixels.Length;i++) {
                    var x=pixels[i];
                    var y=next[i];
                    if(x.Equals(y)) continue;
                    count++;
                    peak=Mathf.Max(peak,Mathf.Abs(x.r-y.r),Mathf.Abs(x.g-y.g),Mathf.Abs(x.b-y.b),Mathf.Abs(x.a-y.a));
                }
                bool closed=Path.GetFileName(file).Contains("Closed");
                Debug.Log(label+" "+file+" changed pixels "+count+" peak "+peak);
                var pose=Path.GetFileNameWithoutExtension(file).Substring(6);
                bool same=mode=="Anchor"
                    ? !(pose=="Turn" || pose=="Other" || pose.StartsWith("Orbit"))
                    : closed && (mode=="Aperture" || mode=="Gold");
                Check(same ? count<=128 && peak<=1 : count>100,mode+" comparison "+file);
            } finally { Object.DestroyImmediate(a); Object.DestroyImmediate(b); }
        }
        Debug.Log(label+"_COMPARE_PASS");
    }

    static void Compare(string path, Camera camera, bool lids)
    {
        path=path.Replace('\\','/');
        if (!AssetDatabase.LoadAssetAtPath<GameObject>(path))
            AssetDatabase.ImportAsset(path,ImportAssetOptions.ForceUpdate|ImportAssetOptions.ForceSynchronousImport);
        Capture(lids,path,camera,0,0,0,24,0,"Warmup");
        Capture(lids,path,camera,0,0,0,24,0,"Front");
        Capture(lids,path,camera,32,0,0,24,0,"Turn");
        if (lids) Capture(true,path,camera,-32,0,0,24,0,"Other");
        if(path.StartsWith("Assets/AnchorQA/") || path.StartsWith("Assets/LashesQA/") || path.StartsWith("Assets/GoldQA/")) {
            Capture(true,path,camera,50,0,0,24,0,"Orbit50");
            Capture(true,path,camera,-50,0,0,24,0,"OrbitMinus50");
            Capture(true,path,camera,32,0,0,24,50,"OrbitHalf");
            Capture(true,path,camera,-32,0,0,24,100,"ClosedOther");
            Capture(true,path,camera,16,4,0,24,0,"OrbitArt");
            Capture(true,path,camera,32,0,6,24,0,"OrbitGaze");
        }
        Capture(lids,path,camera,0,23,0,24,0,"High");
        Capture(lids,path,camera,0,-30,0,24,0,"Low");
        Capture(lids,path,camera,0,0,-6,24,0,"Left");
        Capture(lids,path,camera,0,0,6,24,0,"Right");
        Capture(lids,path,camera,0,0,0,-78,0,"West");
        Capture(lids,path,camera,0,0,0,78,0,"East");
        Capture(lids,path,camera,0,0,0,140,0,"Backlit");
        Capture(lids,path,camera,0,0,0,24,52,"Half");
        Capture(lids,path,camera,0,0,0,24,100,"Closed");
        Capture(lids,path,camera,32,0,0,24,100,"ClosedTurn");
        foreach(var expression in new[]{"Signature","Smirk","TalkWarm"})
            Capture(lids,path,camera,0,0,6,24,100,expression+"Closed");
    }

    static void Capture(bool lids, string path, Camera camera, int yaw, int pitch, int gaze, int angle, int blink, string label)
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
            string results=path.StartsWith("Assets/GoldQA/") ? "GoldResults" :
                path.StartsWith("Assets/LashesQA/") ? "LashesResults" :
                path.StartsWith("Assets/AnchorQA/") ? "AnchorResults" :
                path.StartsWith("Assets/ApertureQA/") ? "ApertureResults" :
                path.StartsWith("Assets/InkQA/") ? "InkResults" : null;
            if(results!=null) hair.plumeStrength=1;
            hair.Apply(camera,key);
            camera.Render();
            var originalEyes=Stable(camera);
            iris.Apply(camera,key);
            var atlas=iris.IrisTexture;
            Check(atlas && atlas.width==2048 && atlas.height==1024,"Headset atlas");
            var before=originalEyes;
            if (lids) {
                before=Stable(camera);
                cel.headsetLids=true;
                cel.Apply(key,camera);
            }
            var after=Stable(camera);
            Check(before.SequenceEqual(after)==(blink==100),"iris visibility "+label);
            if(path.StartsWith("Assets/GoldQA/") && label=="Front") {
                foreach(var control in new[]{"irisLight","headsetRim","gloss","travel"}) {
                    var field=typeof(VertexIrisLighting).GetField(control);
                    var value=field.GetValue(iris);
                    field.SetValue(iris,0f);
                    iris.Apply(camera,key);
                    Check(!after.SequenceEqual(Stable(camera)),control);
                    field.SetValue(iris,value);
                }
                iris.Apply(camera,key);
                Check(after.SequenceEqual(Stable(camera)),"iris controls reset");
            }
            if(lids && label=="Front") {
                var slot=System.Array.FindIndex(face.sharedMaterials,m=>m.name.Contains("_FaceEyeline_"));
                var block=new MaterialPropertyBlock();
                face.GetPropertyBlock(block,slot);
                var lines=(RenderTexture)block.GetTexture("_MainTex");
                Check(lines && lines.width==2048 && lines.height==512,"line atlas");
                var probe=new Texture2D(2048,512,TextureFormat.RGBA32,false);
                try {
                    probe.LoadImage(Read(lines));
                    Check(probe.GetPixel(1420,512-77).a<.03f && probe.GetPixel(1420,512-168).a>.95f,
                        "lash gap and band coverage");
                } finally { Object.DestroyImmediate(probe); }
                foreach(var control in new[]{"lidShadow","lashInk","innerTip","lidFold","scleraTint"}) {
                    var field=typeof(VertexCelLighting).GetField(control);
                    var value=field.GetValue(cel);
                    field.SetValue(cel,0f);
                    cel.Apply(key,camera);
                    Check(!after.SequenceEqual(Stable(camera)),control);
                    field.SetValue(cel,value);
                }
                cel.Apply(key,camera);
                Check(after.SequenceEqual(Stable(camera)),"lid controls reset");
                int index=face.sharedMesh.GetBlendShapeIndex("Fcl_EYE_Close");
                face.SetBlendShapeWeight(index,100);
                cel.Apply(key,camera);
                face.GetPropertyBlock(block,slot);
                Check(block.GetTexture("_MainTex")!=lines,"closed lid slot");
                face.SetBlendShapeWeight(index,0);
                cel.Apply(key,camera);
                face.GetPropertyBlock(block,slot);
                Check(block.GetTexture("_MainTex")==lines && after.SequenceEqual(Stable(camera)),"reopen");
            } else if(label=="Front") {
                iris.Apply(camera,key);
                Check(atlas==iris.IrisTexture,"reuse");
                iris.gloss=0;
                iris.Apply(camera,key);
                Check(!after.SequenceEqual(Stable(camera)),"gloss");
                iris.gloss=.95f;
                iris.Apply(camera,key);
                Check(after.SequenceEqual(Stable(camera)),"gloss reset");
            }
            if(results!=null && label!="Warmup") {
                var prefix=Path.GetFileNameWithoutExtension(path);
                File.WriteAllBytes($"{results}/{prefix}{label}.png",after);
            } else if(label!="Warmup") {
                var folder=lids?"LidResults":"IrisResults";
                File.WriteAllBytes($"{folder}/Before{label}.png",before);
                File.WriteAllBytes($"{folder}/After{label}.png",after);
            }
            if (lids) {
                cel.headsetLids=false;
                cel.Apply(key,camera);
                Check(before.SequenceEqual(Stable(camera)),"lid restore "+label);
            }
            iris.Release();
            Check(!iris.IrisTexture && originalEyes.SequenceEqual(Stable(camera)),"iris restore "+label);
            hair.Release();
            ink.Release();
            fit.Release();
            cel.Release();
            Check(original.SequenceEqual(meshes.SelectMany(m=>m.sharedMaterials)),"material restore");
        } finally { Object.DestroyImmediate(avatar); }
    }
}
