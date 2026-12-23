using System.IO;
using System.Linq;
using Skylight.VroidRuntime;
using UnityEditor;
using UnityEngine;
using static PortraitCheck;

public static class ViewFitCheck
{
    public static void Run()
    {
        Directory.CreateDirectory("ViewResults");
        Batch((f,c)=>Each(f,c,false),"VIEWFIT","Assets/ViewQA",2);
    }

    public static void RunSculpt()
    {
        Directory.CreateDirectory("SculptResults");
        Batch((f,c)=>Each(f,c,true),"SCULPT","Assets/SculptQA",2);
    }

    public static void RunMidface()
    {
        Directory.CreateDirectory("SculptResults");
        Batch((f,c)=>Each(f,c,true,true),"MIDFACE","Assets/SculptQA",2);
    }

    public static void RunSmile()
    {
        Directory.CreateDirectory("SculptResults");
        Batch((f,c)=>Each(f,c,true,smile:true),"SMILE","Assets/SculptQA",2);
    }

    public static void RunLift()
    {
        Directory.CreateDirectory("SculptResults");
        Batch((f,c)=>Each(f,c,true,smile:true,lift:true),"LIFT","Assets/SculptQA",2);
    }

    static void Each(string file,Camera camera,bool sculpt,bool midface=false,bool smile=false,bool lift=false)
    {
        string name=Path.GetFileNameWithoutExtension(file);
        Check(name=="Before" || name==(sculpt?"Portrait":"View"),"unexpected VRM");
        string output=sculpt?"SculptResults/"+name:"ViewResults/";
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
            var left=animator.GetBoneTransform(HumanBodyBones.LeftEye);
            var right=animator.GetBoneTransform(HumanBodyBones.RightEye);
            var l0=left.localRotation;
            var r0=right.localRotation;
            var eye=(left.position+right.position)*.5f;
            var meshes=avatar.GetComponentsInChildren<SkinnedMeshRenderer>();
            foreach(var r in meshes) { r.enabled=true; r.updateWhenOffscreen=true; }
            var face=meshes.Single(r=>r.sharedMesh.GetBlendShapeIndex("Fcl_EYE_Close")>=0);
            var sm=face.sharedMesh;
            int count=sm.blendShapeCount;
            bool paired=lift && name=="Portrait";
            Check(count==(paired?79:sculpt || name=="View"?76:69),"shape count "+count);
            var cel=avatar.AddComponent<VertexCelLighting>();
            var ink=avatar.AddComponent<VertexContourLighting>();
            var fit=sculpt || name=="View"?avatar.AddComponent<VertexViewFit>():null;
            var key=avatar.transform.forward+Vector3.up*.3f;
            bool nose=midface && name=="Portrait";
            cel.Apply(key);
            int Index(string n) {
                int i=sm.GetBlendShapeIndex(n);
                Check(i>=0,n);
                return i;
            }
            void Place(float yaw,float pitch,bool perspective=false) {
                var aim=Quaternion.Euler(-pitch,yaw,0)*avatar.transform.forward;
                camera.orthographic=!perspective;
                camera.fieldOfView=25;
                camera.orthographicSize=.132f;
                camera.transform.position=eye+aim*(perspective?.72f:1)-Vector3.up*.021f;
                camera.transform.rotation=Quaternion.LookRotation(-aim,Vector3.up);
                ink.Apply(camera,key);
            }
            void Pose(string tag,float yaw,float pitch,string expression="",float weight=100,float gaze=0,float closure=0) {
                Place(yaw,pitch,tag=="Perspective");
                if (smile) {
                    cel.noseStrength=1;
                    cel.Apply(key,camera);
                }
                left.localRotation=l0*Quaternion.Euler(0,gaze,0);
                right.localRotation=r0*Quaternion.Euler(0,gaze,0);
                if(expression!="") face.SetBlendShapeWeight(Index(expression),weight*(1-closure));
                if(closure>0) face.SetBlendShapeWeight(Index(expression+"Closed"),weight*closure);
                if(expression=="TalkWarm") face.SetBlendShapeWeight(Index("Fcl_MTH_A"),.48f*weight);
                var basis=Posed(camera,face);
                if (!fit) File.WriteAllBytes("ViewResults/Before"+tag+".png",basis);
                else {
                    var old=Enumerable.Range(0,69).Select(face.GetBlendShapeWeight).ToArray();
                    fit.Apply(camera);
                    var on=Posed(camera,face);
                    if (nose) {
                        File.WriteAllBytes(output+"Static"+tag+".png",on);
                        cel.noseStrength=1;
                        cel.Apply(key,camera);
                        var dynamicFrame=Posed(camera,face);
                        if (tag=="Front" || tag=="Art" || tag=="Mirror")
                            Check(!on.SequenceEqual(dynamicFrame),"nose response "+tag);
                        if (tag=="Side" || tag=="Profile")
                            Check(on.SequenceEqual(dynamicFrame),"profile fade "+tag);
                        if (tag=="Art") {
                            byte[] prev=null;
                            foreach (var sign in new[] {-1,1}) {
                                cel.Apply(key+avatar.transform.right*sign,camera);
                                var sweep=Posed(camera,face);
                                if (prev!=null) Check(!prev.SequenceEqual(sweep),"key direction response");
                                File.WriteAllBytes(output+(sign<0?"LightLeft":"LightRight")+".png",sweep);
                                prev=sweep;
                            }
                        }
                        cel.noseStrength=0;
                        cel.Apply(key,camera);
                        if (tag=="Art") Check(on.SequenceEqual(Posed(camera,face)),"nose release");
                        File.WriteAllBytes(output+"Dynamic"+tag+".png",dynamicFrame);
                    }
                    if (tag=="Front") {
                        Check(Enumerable.Range(69,7).All(i=>face.GetBlendShapeWeight(i)==0),"front weights");
                    }
                    Check(on.SequenceEqual(basis)==(tag=="Front"),"view response "+tag);
                    Check(old.SequenceEqual(Enumerable.Range(0,69).Select(face.GetBlendShapeWeight)),"expression weights");
                    Check(left.localRotation==l0*Quaternion.Euler(0,gaze,0) &&
                          right.localRotation==r0*Quaternion.Euler(0,gaze,0),"gaze");
                    if(tag=="Blink") Check(face.GetBlendShapeWeight(Index("VertexViewOrbitPlus"))==0,"blink");
                    if(closure==1) Check(face.GetBlendShapeWeight(69)==0 && face.GetBlendShapeWeight(70)==0,"closed smile orbit");
                    File.WriteAllBytes(output+"Off"+tag+".png",basis);
                    File.WriteAllBytes(output+"On"+tag+".png",on);
                    fit.Release();
                    Check(Enumerable.Range(69,7).All(i=>face.GetBlendShapeWeight(i)==0),"release "+tag);
                    if (tag=="Turn") Check(basis.SequenceEqual(Posed(camera,face)),"restore pixels");
                }
                if(expression!="") face.SetBlendShapeWeight(Index(expression),0);
                if(closure>0) face.SetBlendShapeWeight(Index(expression+"Closed"),0);
                if(expression=="TalkWarm") face.SetBlendShapeWeight(Index("Fcl_MTH_A"),0);
            }
            Pose("Front",0,0);
            Pose("Art",16,4);
            Pose("Turn",34,0);
            Pose("Mirror",-34,0);
            Pose("Oblique",56,2);
            Pose("Side",86,0);
            Pose("Profile",-86,0);
            Pose("High",-15,27);
            Pose("Low",20,-26);
            Pose("Blink",35,0,"Fcl_EYE_Close");
            Pose("Half",35,0,"Fcl_EYE_Close",50);
            Pose("BlinkHigh",12,27,"Fcl_EYE_Close");
            Pose("Speak",32,6,"Fcl_MTH_A");
            Pose("Smile",-32,1,"Fcl_ALL_Joy");
            Pose("Wink",36,0,"Fcl_EYE_Close_L");
            Pose("Gaze",-34,0,"",0,11);
            Pose("Perspective",38,8);
            if (sculpt) {
                Pose("Signature",16,4,"Signature");
                Pose("Talk",29,2,"TalkWarm");
                Pose("Laugh",-14,6,"Laugh");
                Pose("Pout",12,-5,"Pout");
                Pose("Focus",21,-7,"Focus");
                Pose("GazeRight",31,0,"",100,-12);
            }
            if (smile) {
                Pose("SmirkHalf",16,4,"Smirk",50);
                Pose("Smirk",16,4,"Smirk");
                foreach (string vowel in new[] {"I","U","E","O"})
                    Pose("Vowel"+vowel,12,2,"Fcl_MTH_"+vowel);
            }
            if(lift) {
                Pose("Gentle",18,4,"Fcl_ALL_Fun");
                foreach(string pose in new[] {"Signature","Smirk","TalkWarm"}) {
                    Pose(pose+"Gaze",-28,6,pose,100,10);
                    if(!paired) continue;
                    Pose(pose+"Closing",-28,6,pose,100,10,.5f);
                    Pose(pose+"Closed",-28,6,pose,100,10,1);
                }
            }
            if (fit) {
                var last=new float[7];
                for (int a=-180;a<=180;a++) {
                    Place(a,0);
                    fit.Apply(camera);
                    for(int j=0;j<7;j++){
                        float w=face.GetBlendShapeWeight(69+j);
                        Check(w>=0 && w<=100 && Mathf.Abs(w-last[j])<6,"smooth orbit "+a);
                        if(Mathf.Abs(a)>121) Check(w==0,"rear");
                        last[j]=w;
                    }
                }
                fit.Release();
                int ix=Index("VertexViewProfile");
                face.SetBlendShapeWeight(ix,17);
                Place(45,0);
                fit.Apply(camera);
                fit.Release();
                Check(face.GetBlendShapeWeight(ix)==17,"restore existing weight");
            }
            ink.Release();
            cel.Release();
            Debug.Log((sculpt?"SCULPT_PASS ":"VIEWFIT_PASS ")+name);
        }
        finally { Object.DestroyImmediate(avatar); }
    }
}
