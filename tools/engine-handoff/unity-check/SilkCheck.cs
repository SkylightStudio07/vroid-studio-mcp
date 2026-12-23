using System.IO;
using System.Linq;
using Skylight.VroidRuntime;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;
using static PortraitCheck;

public static class SilkCheck
{
    public static void Run()
    {
        Directory.CreateDirectory("SilkResults");
        Batch(Each,"SILK");
    }

    static void Each(string file,Camera camera)
    {
        string name=Path.GetFileNameWithoutExtension(file);
        string prefix="SilkResults/"+name;
        var path=file.Replace('\\','/');
        var prefab=AssetDatabase.LoadAssetAtPath<GameObject>(path);
        if (!prefab) {
            AssetDatabase.ImportAsset(path,ImportAssetOptions.ForceSynchronousImport|ImportAssetOptions.ForceUpdate);
            prefab=AssetDatabase.LoadAssetAtPath<GameObject>(path);
        }
        Check(prefab,file);
        var avatar=Object.Instantiate(prefab);
        try
        {
            var animator=avatar.GetComponent<Animator>();
            var eye=(animator.GetBoneTransform(HumanBodyBones.LeftEye).position+
                     animator.GetBoneTransform(HumanBodyBones.RightEye).position)*.5f;
            var dir=avatar.transform.forward;
            camera.orthographicSize=.171f;
            camera.transform.position=eye+dir;
            camera.transform.rotation=Quaternion.LookRotation(-dir,Vector3.up);
            var meshes=avatar.GetComponentsInChildren<SkinnedMeshRenderer>();
            foreach(var mesh in meshes) {
                mesh.enabled=true;
                mesh.updateWhenOffscreen=true;
            }
            var materials=meshes.SelectMany(m=>m.sharedMaterials).ToArray();
            var original=Stable(camera);
            var iris=avatar.AddComponent<VertexIrisLighting>();
            var portrait=avatar.AddComponent<VertexPortraitLighting>();
            var silk=avatar.AddComponent<VertexSilkLighting>();
            int buffers=camera.GetCommandBuffers(CameraEvent.AfterForwardOpaque).Length;
            var key=dir*.81f+Vector3.up*.73f;
            var span=camera.transform.right*1.13f;
            var gloss=silk.gloss;
            var skin=portrait.skinLight;
            var ear=portrait.earTransmission;
            byte[] Save(string label)
            {
                var image=Stable(camera);
                File.WriteAllBytes(prefix+label+".png",image);
                return image;
            }
            void Compare(string label,Vector3 light)
            {
                iris.Apply(camera,light);
                silk.gloss=0;
                silk.Apply(camera,light);
                portrait.skinLight=portrait.earTransmission=0;
                portrait.Apply(light);
                var basis=Save("Base"+label);
                portrait.skinLight=skin;
                portrait.earTransmission=ear;
                portrait.Apply(light);
                var skinOnly=Save("Skin"+label);
                Check(label=="Angle142" || !basis.SequenceEqual(skinOnly),"visible skin "+label);
                silk.gloss=gloss;
                silk.Apply(camera,light);
                Check(!skinOnly.SequenceEqual(Save("Light"+label)),"visible strands "+label);
                Check(camera.GetCommandBuffers(CameraEvent.AfterForwardOpaque).Length==buffers+1,"single highlight pass");
            }
            for (int i=0;i<13;i++) Compare(i.ToString("00"),key+span*((i-6)/6f));
            var pos=camera.transform.position;
            var rot=camera.transform.rotation;
            foreach (var yaw in new[]{-41,41,142}) {
                camera.transform.RotateAround(eye,Vector3.up,yaw);
                Compare("Angle"+yaw,yaw==142 ? -dir+Vector3.up*.6f+span*.4f : key);
                camera.transform.SetPositionAndRotation(pos,rot);
            }
            portrait.earTransmission=0;
            portrait.Apply(-dir);
            var noEar=Read(portrait.FaceTexture);
            portrait.earTransmission=ear;
            portrait.Apply(-dir);
            Check(!noEar.SequenceEqual(Read(portrait.FaceTexture)),"backlit ear atlas");
            iris.Apply(camera,key);
            portrait.Apply(key);
            silk.Apply(camera,key);
            var center=Stable(camera);
            silk.Apply(camera,key+span);
            Check(!center.SequenceEqual(Stable(camera)),"hair light independent of skin");
            silk.Release();
            Check(camera.GetCommandBuffers(CameraEvent.AfterForwardOpaque).Length==buffers,"remove command buffer");
            Check(Stable(camera).SequenceEqual(File.ReadAllBytes(prefix+"Skin06.png")),"remove highlights");
            iris.Release();
            portrait.Release();
            Check(original.SequenceEqual(Stable(camera)),"restore");
            Check(materials.SequenceEqual(meshes.SelectMany(m=>m.sharedMaterials)),"shared materials");
            Debug.Log("SILK_PASS "+name);
        }
        finally { Object.DestroyImmediate(avatar); }
    }
}
