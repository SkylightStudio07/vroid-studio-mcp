using System;
using System.Linq;
using UnityEngine;

namespace Skylight.VroidRuntime
{
    [DefaultExecutionOrder(11950), DisallowMultipleComponent]
    public sealed class VertexWrench : MonoBehaviour
    {
        [Range(0,7)] public float travelMm;
        public bool raiseArm = true;
        public bool grip = true;
        [Serializable] class Joint { public string name; public float x,y,z,w; }
        [Serializable] class Pose { public Joint[] joints; }
        Transform[] bones;
        Quaternion[] rest, held;
        SkinnedMeshRenderer tool;
        float[] original;
        int[] channels;
        bool[] written;

        void Bind()
        {
            var mesh=GetComponentsInChildren<SkinnedMeshRenderer>(true)
                .Single(m=>m.sharedMesh && m.sharedMesh.GetBlendShapeIndex("WrenchTravel")>=0);
            channels=new[]{"WrenchTravel","WrenchHalfTurn","WrenchSin","WrenchSinReverse"}
                .Select(mesh.sharedMesh.GetBlendShapeIndex).ToArray();
            if(channels.Any(i=>i<0)) throw new InvalidOperationException("Incomplete Headset wrench");
            var pose=JsonUtility.FromJson<Pose>(Resources.Load<TextAsset>("HeadsetGrip").text);
            var all=GetComponentsInChildren<Transform>(true);
            bones=pose.joints.Select(q=>all.Single(t=>t.name==q.name)).ToArray();
            // UniVRM 1.0 mirrors the glTF X axis.
            held=pose.joints.Select(q=>new Quaternion(q.x,-q.y,-q.z,q.w)).ToArray();
            rest=bones.Select(t=>t.localRotation).ToArray();
            written=new bool[bones.Length];
            original=channels.Select(mesh.GetBlendShapeWeight).ToArray();
            tool=mesh;
        }

        public void Apply()
        {
            if(!tool) Bind();
            for(int i=0;i<bones.Length;i++) {
                bool active=grip && (raiseArm || i>=4);
                if(active) bones[i].localRotation=held[i];
                else if(written[i]) bones[i].localRotation=rest[i];
                written[i]=active;
            }
            float mm=Mathf.Clamp(travelMm,0,7);
            float angle=-2*Mathf.PI*mm*8.6f/24;
            tool.SetBlendShapeWeight(channels[0],100*mm/7);
            tool.SetBlendShapeWeight(channels[1],50*(1-Mathf.Cos(angle)));
            tool.SetBlendShapeWeight(channels[2],100*Mathf.Max(0,Mathf.Sin(angle)));
            tool.SetBlendShapeWeight(channels[3],100*Mathf.Max(0,-Mathf.Sin(angle)));
        }

        void LateUpdate() => Apply();
        void OnDisable() => Release();

        public void Release()
        {
            if(!tool) return;
            for(int i=0;i<bones.Length;i++) if(written[i] && bones[i]) bones[i].localRotation=rest[i];
            for(int i=0;i<channels.Length;i++) tool.SetBlendShapeWeight(channels[i],original[i]);
            tool=null;
        }
    }
}
